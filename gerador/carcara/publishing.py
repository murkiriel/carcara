"""As travas e a subida da publicação: o que precisa estar certo antes de uma geração ir para a release e para o
catálogo, e a própria release.

A linha de comando fica em scripts/publish.py; aqui só a lógica, testável sem o GitHub: o `gh` entra como uma função
`gh(args) -> (código, stdout, stderr)` e o `git` como `git(*args) -> (código, stdout, stderr)`, e os testes passam
versões falsas.

A release é criada como RASCUNHO, sem arquivos; cada pacote que ainda não está lá (ou está com outro tamanho ou
outro conteúdo) sobe; só com todos presentes, do tamanho certo e com o sha256 que o catálogo diz, ela é publicada.
Uma queda no meio deixa um rascunho que ninguém vê, e rodar de novo retoma do que falta; antes disso, cada passo que
pode ser repetido sem mudar o resultado (ler, enviar, publicar) tem três tentativas. Release já publicada com a mesma
etiqueta não é mexida: se ela tem os mesmos arquivos, com o mesmo tamanho e o mesmo sha256 do catálogo novo
(uma publicação que caiu entre a release e o push do catálogo), segue-se direto para o commit do catálogo; se difere
em qualquer arquivo, é recusada.

Junto sobem o LICENCA-DADOS.txt, o catalogo.json e, por último, o SHA256SUMS.txt, a lista para conferir o que se
baixou. Só depois de a release estar no ar o catalogo.json e as tabelas de situação e de downloads do README mudam: ninguém lê
um catálogo que aponta para arquivos que ainda não existem. Por isso o que pode impedir essa gravação (um push que seria
recusado, um README sem os marcadores) é conferido antes de subir o primeiro arquivo. E só depois do push desse catálogo
as releases antigas são apagadas (`prune_releases`): ficam a do catálogo e as anteriores mais recentes.

A tabela de docs/QUALIDADE.md vai no mesmo commit do catálogo. Ela e o "o que mudou" do texto da release são enfeite:
se falharem, viram aviso e a geração sai do mesmo jeito.
"""
from __future__ import annotations

import json
import re
import subprocess
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from . import catalog, config, quality, validation
from .util import file_hash

Gh = Callable[[Sequence[str]], Tuple[int, str, str]]
Git = Callable[..., Tuple[int, str, str]]

ANONYMOUS_SUFFIX = "@users.noreply.github.com"
ROOT_FILES = ["catalogo.json", "README.md"]
QUALITY_FILE = "docs/QUALIDADE.md"
CHECKSUMS_FILE = "SHA256SUMS.txt"

# Tentativas do que pode ser repetido, e a espera base entre elas, em segundos (multiplicada pelo número da tentativa).
# Os testes zeram a espera. O `gh` repete sozinho um envio que falha, mas com 0,2 s de intervalo.
ATTEMPTS = 3
RETRY_DELAY = 10
# Os erros do `gh` que não passam tentando de novo: os 4xx, menos o tempo esgotado (408) e o excesso de pedidos (429).
_PERMANENT_ERROR = re.compile(r"not found|HTTP 4(?!08|29)\d\d", re.IGNORECASE)


class GhError(RuntimeError):
    """Um comando do gh falhou; a mensagem traz o comando e o que o gh disse."""


class GitError(RuntimeError):
    """Um comando do git falhou; a mensagem traz o comando e o que o git disse."""


class NotReady(RuntimeError):
    """O repositório não tem como receber o catálogo desta geração. Lançado antes de subir qualquer arquivo."""


class ReleaseAlreadyPublished(RuntimeError):
    """Já existe uma release publicada (não rascunho) com esta etiqueta."""


def _command(command: List[str], limit: int) -> Tuple[int, str, str]:
    """(código, stdout, stderr) de um programa. Passar de `limit` segundos é uma falha como as outras: sem limite, uma
    conexão parada seguraria a publicação até o job ser cancelado."""
    try:
        done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=limit)
    except subprocess.TimeoutExpired:
        return 124, "", f"passou de {limit // 60} minutos sem terminar"
    return done.returncode, done.stdout, done.stderr


def gh_real(args: Sequence[str]) -> Tuple[int, str, str]:
    """O `gh` de verdade, no repositório do projeto."""
    return _command(["gh", *args, "--repo", config.GITHUB_REPO], config.UPLOAD_TIMEOUT)


def git_real(*args: str) -> Tuple[int, str, str]:
    """O `git` de verdade, no repositório do projeto."""
    return _command(["git", "-C", str(config.REPO), *args], config.TOOL_TIMEOUT)


def _run(gh: Gh, args: Sequence[str], attempts: int = 1) -> str:
    """A saída de um comando do gh, ou GhError. `attempts` maior que 1 é só para o que pode ser repetido sem mudar o
    resultado: criar uma release, por exemplo, não pode (a resposta que se perdeu deixaria duas)."""
    for attempt in range(1, attempts + 1):
        code, output, error = gh(list(args))
        if code == 0:
            return output
        reason = error.strip() or output.strip()
        if attempt == attempts or _PERMANENT_ERROR.search(reason):
            break
        print(f"[release] gh {' '.join(args[:2])} falhou ({reason}); tentando de novo", flush=True)
        time.sleep(RETRY_DELAY * attempt)
    raise GhError(f"gh {' '.join(args)} falhou (código {code}): {reason}")


def release_state(gh: Gh, tag: str) -> Tuple[str, Dict[str, Tuple[int, Optional[str]]]]:
    """('inexistente' | 'rascunho' | 'publicada', {arquivo: (tamanho, sha256 ou None)}). Só 'release not found'
    conta como inexistente: sem rede ou sem login é erro, para nunca tentar criar uma release por engano."""
    try:
        data = json.loads(_run(gh, ["release", "view", tag, "--json", "isDraft,assets"], ATTEMPTS))
    except GhError as e:
        if "not found" in str(e).lower():
            return "inexistente", {}
        raise
    assets = {}
    for asset in data.get("assets", []):
        digest = str(asset.get("digest") or "")
        assets[asset["name"]] = (int(asset["size"]), digest[7:] if digest.startswith("sha256:") else None)
    return ("rascunho" if data.get("isDraft") else "publicada"), assets


def publish_release(gh: Gh, tag: str, files: List[Tuple[Path, str]], title: str, notes: str,
                    catalog_file: Optional[Path] = None, checksums_file: Optional[Path] = None) -> bool:
    """Cria (ou retoma) o rascunho, sobe o que falta e publica. `files` = [(arquivo, sha256 esperado)]; o
    `catalog_file` e o `checksums_file` sobem depois deles, mas não contam para dizer se uma release publicada é a
    mesma: refeito do mesmo build, o catálogo muda na hora da geração, e a lista de sha256 muda com ele.

    Devolve True se a release JÁ estava publicada com exatamente estes arquivos (nada foi subido: quem chama segue para
    o catálogo). Levanta ReleaseAlreadyPublished (publicada, mas com arquivos diferentes) ou GhError; enquanto algo não
    conferir, a release continua rascunho."""
    state, assets = release_state(gh, tag)
    if state == "publicada":
        different = [path.name for path, sha256 in files if assets.get(path.name) != (path.stat().st_size, sha256)]
        if different:
            raise ReleaseAlreadyPublished(f"a release {tag} já está publicada e difere do catálogo novo em "
                                          f"{', '.join(different[:5])}"
                                          f"{' e outros' if len(different) > 5 else ''}; gere de novo (outro "
                                          "build_id) ou apague-a antes")
        return True
    files = [*files, *((path, file_hash(path)) for path in (catalog_file, checksums_file) if path is not None)]
    if state == "inexistente":
        _run(gh, ["release", "create", tag, "--draft", "--title", title, "--notes", notes])
        assets = {}
    for path, sha256 in files:
        size = path.stat().st_size
        if assets.get(path.name) == (size, sha256):
            continue  # já subiu inteiro numa tentativa anterior
        print(f"[release] subindo {path.name} ({size / 1e6:.1f} MB)...", flush=True)
        # --clobber: um envio que caiu pode ter deixado o arquivo pela metade na release, e o novo o substitui.
        _run(gh, ["release", "upload", tag, str(path), "--clobber"], ATTEMPTS)
    _, assets = release_state(gh, tag)
    unverifiable = [path.name for path, _ in files if assets.get(path.name, (0, ""))[1] is None]
    if unverifiable:
        raise GhError(f"o GitHub não informou o sha256 de {', '.join(unverifiable[:5])} na release {tag}: não dá para "
                      "conferir o que subiu, e a release continua rascunho")
    wrong = [path.name for path, sha256 in files if assets.get(path.name) != (path.stat().st_size, sha256)]
    if wrong:
        raise GhError(f"a release {tag} continua sem {', '.join(wrong[:5])} (ou com outro tamanho ou outro conteúdo); "
                      "rode de novo")
    _run(gh, ["release", "edit", tag, "--draft=false"], ATTEMPTS)
    return False


class PruneRefused(RuntimeError):
    """A limpeza não apaga nada: a release do catálogo publicado não está no ar."""


# Só releases com a etiqueta no formato do build_id (data + 8 primeiros caracteres do b3sum do build) são desta
# automação.
BUILD_ID_TAG = re.compile(r"^\d{4}-\d{2}-\d{2}-[0-9a-f]{8}$")


def _age_key(release: dict) -> Tuple[str, str]:
    """Ordem das gerações: a data do build_id e, no mesmo dia, a hora da publicação."""
    return release["tagName"][:10], release.get("publishedAt") or ""


def releases_to_delete(releases: List[dict], current_tag: str, keep: int) -> List[str]:
    """Etiquetas a apagar, da mais antiga para a mais nova. Ficam a release do catálogo publicado (`current_tag`) e
    as `keep - 1` gerações publicadas mais recentes além dela; saem as demais e os rascunhos órfãos (uma subida que
    caiu deixa um rascunho que a geração seguinte, com outro build_id, nunca retoma). Release com etiqueta fora do
    formato do build_id nunca entra. `keep` 0 (ou menos) desliga a limpeza."""
    if keep <= 0:
        return []
    ours = [r for r in releases if BUILD_ID_TAG.match(r["tagName"]) and r["tagName"] != current_tag]
    published = sorted((r for r in ours if not r.get("isDraft")), key=_age_key, reverse=True)
    doomed = published[keep - 1:] + [r for r in ours if r.get("isDraft")]
    return [r["tagName"] for r in sorted(doomed, key=_age_key)]


def prune_releases(gh: Gh, current_tag: str, keep: int, dry_run: bool = False) -> List[str]:
    """Apaga as releases antigas (e as etiquetas delas) e devolve as etiquetas apagadas; com `dry_run`, só devolve
    o que apagaria. Levanta PruneRefused, sem apagar nada, se a release do catálogo não estiver publicada: é o sinal
    de que o catálogo e as releases não batem."""
    if keep <= 0:
        return []
    releases = json.loads(_run(gh, ["release", "list", "--limit", "1000", "--json", "tagName,isDraft,publishedAt"]))
    current = next((r for r in releases if r["tagName"] == current_tag), None)
    if current is None or current.get("isDraft"):
        raise PruneRefused(f"a release {current_tag} do catálogo não está publicada; nenhuma release foi apagada")
    drafts = {r["tagName"] for r in releases if r.get("isDraft")}
    doomed = releases_to_delete(releases, current_tag, keep)
    if not dry_run:
        for tag in doomed:
            print(f"[release] apagando a release antiga {tag}...")
            # um rascunho ainda não tem etiqueta no git
            _run(gh, ["release", "delete", tag, "--yes"] + ([] if tag in drafts else ["--cleanup-tag"]))
    return doomed


def prune_after_publish(gh: Gh, current_tag: str, keep: int) -> Tuple[List[str], Optional[str]]:
    """A limpeza no fim de uma publicação: (etiquetas apagadas, aviso). Nunca levanta: a geração já está publicada,
    e o que falhar aqui a próxima publicação tenta de novo."""
    try:
        return prune_releases(gh, current_tag, keep), None
    except (GhError, PruneRefused, ValueError, KeyError, TypeError) as e:
        return [], f"releases antigas não apagadas: {e}"


def identity_problem(email: str) -> Optional[str]:
    """Commits do projeto só com o e-mail anônimo do GitHub."""
    if not email.strip().endswith(ANONYMOUS_SUFFIX):
        return f"o git deste repositório está com o e-mail '{email.strip()}', não o anônimo (*{ANONYMOUS_SUFFIX})"
    return None


def commit_identity_problem(git: Git) -> Optional[str]:
    """O mesmo, lendo o e-mail configurado no repositório."""
    return identity_problem(git("config", "user.email")[1])


def older_generation(published: Optional[dict], updated: dict) -> List[str]:
    """Barra publicar por cima uma geração feita de um build mais antigo que o da publicada."""
    if published and updated["source"]["timestamp"] < published["source"]["timestamp"]:
        return [f"a geração {updated['build_id']} vem de um build de {updated['source']['timestamp']}, mais antigo "
                f"que o da publicada ({published['build_id']}, {published['source']['timestamp']})"]
    return []


def flags_problem(release: bool, commit: bool, push: bool, prune: bool = False,
                  dry_run: bool = False) -> Optional[str]:
    if prune and (release or commit or push):
        return "--prune roda sozinho: a publicação (--release --commit --push) já faz a limpeza no fim"
    if dry_run and not prune:
        return "--dry-run só faz sentido com --prune"
    if commit and not release:
        return "--commit só faz sentido com --release (o catálogo só muda depois que a release sobe)"
    if push and not commit:
        return "--push só faz sentido com --commit"
    return None


def packs_of(cat: dict) -> Dict[str, dict]:
    """{'base': {...}, 'GO': {...}, ...}: os pacotes de tiles do catálogo, cada estado com o seu `light`."""
    return {"base": cat["base"], **cat["states"]}


def files(cat: dict) -> List[dict]:
    """Todo arquivo que a release precisa ter, com `file`, `bytes` e `sha256`: os recursos, a base, e o completo e o
    leve de cada estado."""
    out = [cat["resources"], cat["base"]]
    for state in sorted(cat["states"]):
        entry = cat["states"][state]
        out.append(entry)
        if entry.get("light"):
            out.append(entry["light"])
    return out


def check(cat: dict, published: Optional[dict], dist: Path, accept_drop: bool = False, accept_older: bool = False,
          log: Callable[[str], None] = print) -> List[str]:
    """Tudo o que impede publicar a geração `cat`, que está em `dist` (vazio = pode publicar)."""
    problems = []
    if (dist / config.IN_PROGRESS_MARKER).exists():
        problems.append("a geração ainda roda ou caiu no meio: rode python generate.py de novo")
    if cat.get("schema") != catalog.SCHEMA:
        problems.append(f"catálogo com schema {cat.get('schema')}; o gerador escreve o {catalog.SCHEMA}")
    if not BUILD_ID_TAG.match(str(cat.get("build_id"))):
        problems.append(f"build_id fora do formato AAAA-MM-DD-xxxxxxxx: {cat.get('build_id')!r}")
    version = str(cat["tileset"]["version"])
    if version.split(".")[0] != str(config.TILESET_MAJOR_VERSION):
        problems.append(f"catálogo do esquema {version}; o gerador só publica a versão maior "
                        f"{config.TILESET_MAJOR_VERSION}")
    missing_states = sorted(set(config.STATES) - set(cat["states"]))
    if missing_states:
        problems.append(f"geração parcial: faltam {len(missing_states)} das {len(config.STATES)} UFs "
                        f"({', '.join(missing_states)})")
    for entry in files(cat):
        path = dist / entry["file"]
        if not path.exists():
            problems.append(f"falta {entry['file']}")
        elif path.stat().st_size >= config.MAX_ASSET_BYTES:
            problems.append(f"{entry['file']}: {path.stat().st_size / 1e9:.2f} GB, acima do limite de um arquivo de "
                            "release")
        elif path.stat().st_size != entry["bytes"] or file_hash(path) != entry["sha256"]:
            problems.append(f"o tamanho ou o sha256 de {entry['file']} não bate com o catálogo")
    problems += validation.check_drop(packs_of(cat), published, accept_drop, log)
    if not accept_older:
        problems += older_generation(published, cat)
    return problems


def checksums(files: Sequence[Tuple[Path, str]]) -> str:
    """O SHA256SUMS.txt: uma linha por arquivo, no formato que o `sha256sum -c` lê."""
    return "".join(f"{sha256}  {path.name}\n" for path, sha256 in files)


def release_notes(cat: dict, previous: Optional[dict] = None) -> str:
    """O texto da release: o que é, o que mudou desde a geração `previous` e o crédito."""
    try:
        changed = quality.changes(cat, previous)
    except (KeyError, TypeError, ValueError, AttributeError, ZeroDivisionError) as e:
        print(f"::warning::texto da release sem o que mudou: {e.__class__.__name__}: {e}", flush=True)
        changed = []
    since = "\n".join(changed) + "\n\n" if changed else ""
    return (f"Mapa base do Brasil por estado, em PMTiles, no esquema {cat['tileset']['name']} "
            f"{cat['tileset']['version']}. Recortado do build da Protomaps de {cat['source']['timestamp'][:10]}, com "
            f"dados do OpenStreetMap de {cat['source']['osm_timestamp'][:10]}. Índice: catalogo.json na raiz do "
            f"repositório.\n\n{since}{cat['attribution']}")


LICENSE_FILE = "LICENCA-DADOS.txt"


def license_text(cat: dict) -> str:
    """A licença e a atribuição de uma geração, para ir na release ao lado dos pacotes, como no Andorinha: quem baixa
    só os arquivos recebe o aviso. O texto da ODbL vai inteiro (o LICENSE da raiz do repositório)."""
    odbl = (config.REPO / "LICENSE").read_text(encoding="utf-8").strip()
    source = cat["source"]
    return (f"Carcará, geração {cat['build_id']}: mapa base vetorial do Brasil por estado, em PMTiles, no esquema "
            f"{cat['tileset']['name']} {cat['tileset']['version']}.\n\n"
            f"{config.ATTRIBUTION}\n\n"
            "Os pacotes desta release são uma base de dados derivada do OpenStreetMap, distribuída sob a Open "
            "Database License (ODbL) 1.0, cujo texto inteiro segue abaixo. Cite \"© colaboradores do "
            "OpenStreetMap\" (https://www.openstreetmap.org/copyright). Quem publicar uma base derivada destes "
            "pacotes precisa mantê-la sob a ODbL.\n\n"
            "A camada de cobertura do solo (landcover, zooms 0 a 7) vem do ESA WorldCover, sob CC BY 4.0 "
            "(https://creativecommons.org/licenses/by/4.0/), com o crédito acima.\n\n"
            "Dados de origem:\n"
            f"- Build da Protomaps de {source['timestamp']}, com dados do OpenStreetMap de {source['osm_timestamp']}: "
            f"{source['url']}\n"
            "- Recorte por estado: malha de UFs do IBGE, https://servicodados.ibge.gov.br/api/docs/malhas, sob "
            f"CC BY 4.0 ({config.IBGE_MESH_LICENSE_URL})\n\n"
            f"Gerador (código sob MIT): https://github.com/{config.GITHUB_REPO}\n\n"
            f"{'=' * 78}\n\n{odbl}\n")


def _git(git: Git, command: Sequence[str]) -> str:
    code, output, error = git(*command)
    if code != 0:
        raise GitError(f"git {' '.join(command)} falhou: {error.strip() or output.strip()}")
    return output


def _branch(git: Git) -> str:
    """O branch do checkout, para onde o catálogo vai. Lança NotReady se não há um."""
    branch = _git(git, ["rev-parse", "--abbrev-ref", "HEAD"]).strip()
    if not branch or branch == "HEAD":
        raise NotReady("o checkout está sem branch; não dá para enviar o catálogo")
    return branch


def _sync_and_push(git: Git, branch: str, rehearsal: bool) -> Optional[str]:
    """Um `git pull --rebase` e um `git push`. Devolve o que deu errado, ou None."""
    pull = ["pull", "--rebase", "origin", branch]
    for command in (pull, ["push", "--dry-run"] if rehearsal else ["push"]):
        code, output, error = git(*command)
        if code != 0:
            if command is pull:
                git("rebase", "--abort")  # não deixa o checkout no meio de um rebase
            return f"git {' '.join(command)} falhou: {error.strip() or output.strip()}"
    return None


def push_with_retry(git: Git, branch: str, log: Callable[[str], None] = print, rehearsal: bool = False) -> None:
    """Envia o commit do catálogo. O checkout é da ponta do branch no começo do job, e a geração leva uns 20 minutos:
    um commit que entrou nesse meio tempo faria o push ser recusado, com a release já no ar e o catálogo não. Por
    isso, antes de cada push, `git pull --rebase` do mesmo branch (os commits do robô só mexem em catalogo.json e
    README.md). Um push recusado, ou uma queda de rede em qualquer dos dois, é tentado de novo do começo.

    No ensaio (`rehearsal`), o push é o `--dry-run`: fala com o GitHub e mostra a falta de credencial ou de permissão,
    mas não envia nada."""
    for attempt in range(1, ATTEMPTS + 1):
        log(f"git pull --rebase origin {branch} e git push{' --dry-run' if rehearsal else ''}")
        problem = _sync_and_push(git, branch, rehearsal)
        if problem is None:
            return
        if attempt == ATTEMPTS:
            raise GitError(f"{problem} ({attempt} tentativas)")
        log(f"::warning::{problem}; sincroniza e tenta de novo")
        time.sleep(RETRY_DELAY * attempt)


def _published_catalog(repo: Path) -> Optional[dict]:
    """O catalogo.json que está publicado, ou None se não há um que se leia."""
    try:
        return json.loads((repo / ROOT_FILES[0]).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _write_quality(repo: Path, cat: dict, previous: Optional[dict], log: Callable[[str], None]) -> List[str]:
    """Reescreve a tabela de docs/QUALIDADE.md e devolve [o arquivo] para o commit, ou [] se não deu."""
    path = repo / QUALITY_FILE
    try:
        path.write_text(quality.render(path.read_text(encoding="utf-8"), cat, previous), encoding="utf-8")
    except (OSError, KeyError, TypeError, ValueError, AttributeError, ZeroDivisionError) as e:
        log(f"::warning::{QUALITY_FILE} não atualizado: {e}")
        return []
    return [QUALITY_FILE]


def publish_generation(cat: dict, dist: Path, repo: Path, gh: Gh, git: Git, commit: bool, push: bool, keep: int,
                       log: Callable[[str], None] = print) -> None:
    """Sobe a release da geração `cat` (os arquivos do catálogo, o LICENCA-DADOS.txt, o próprio catálogo e o
    SHA256SUMS.txt, gravados em `dist`), e só então grava o catálogo, as tabelas do README e a de docs/QUALIDADE.md em
    `repo`; com `commit`, faz o commit só desses arquivos; com `push`, envia e apaga as releases antigas. Lança NotReady, sem subir nada, se o
    catálogo não teria como ser enviado ou se o README não tem como recebê-lo."""
    tag = cat["build_id"]
    branch = _branch(git) if push else ""
    if push:
        try:
            push_with_retry(git, branch, log, rehearsal=True)
        except GitError as e:
            raise NotReady(f"o catálogo não teria como ser enviado: {e}") from e
    readme = repo / ROOT_FILES[1]  # lido depois da sincronização do ensaio: é o da ponta do branch
    try:
        readme_text = catalog.render_readme(readme.read_text(encoding="utf-8"), cat)
    except (OSError, ValueError) as e:
        raise NotReady(str(e)) from e
    previous = _published_catalog(repo)  # a geração que esta substitui, antes de o arquivo mudar
    license_path = dist / LICENSE_FILE
    license_path.write_text(license_text(cat), encoding="utf-8", newline="\n")
    uploads = [(dist / entry["file"], entry["sha256"]) for entry in files(cat)]
    uploads.append((license_path, file_hash(license_path)))
    catalog.save(cat, dist / ROOT_FILES[0])
    sums = dist / CHECKSUMS_FILE
    sums.write_text(checksums([*uploads, (dist / ROOT_FILES[0], file_hash(dist / ROOT_FILES[0]))]),
                    encoding="utf-8", newline="\n")
    if publish_release(gh, tag, uploads, f"Carcará {tag}", release_notes(cat, previous), dist / ROOT_FILES[0], sums):
        log(f"Release {tag} já estava publicada, com os mesmos {len(uploads) - 1} arquivos e o {LICENSE_FILE}: "
            "segue para o catálogo.")
    else:
        log(f"Release {tag} publicada com {len(uploads) - 1} arquivos, o {LICENSE_FILE}, o {ROOT_FILES[0]} e o "
            f"{CHECKSUMS_FILE}.")

    catalog.save(cat, repo / ROOT_FILES[0])
    readme.write_text(readme_text, encoding="utf-8")
    log(f"catalogo.json e as tabelas de situação e de downloads do README gravados ({repo})")
    written = [*ROOT_FILES, *_write_quality(repo, cat, previous, log)]
    if commit:
        try:
            for command in (["add", *written], ["commit", "-m", f"Geração {tag}", "--", *written]):
                _git(git, command)
            if push:
                push_with_retry(git, branch, log)
        except GitError as e:
            raise GitError(f"{e}\nAtenção: a release {tag} já está no ar, e o catálogo publicado ainda é o anterior; "
                           "rode de novo (com o mesmo build, a release é aproveitada)") from e
    if push:  # só agora o catálogo publicado aponta para a geração nova
        deleted, warning = prune_after_publish(gh, tag, keep)
        if deleted:
            log(f"Releases antigas apagadas: {', '.join(deleted)}.")
        if warning:
            log(f"::warning::{warning}")
