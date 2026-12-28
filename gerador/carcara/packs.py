"""Os pacotes de uma geração: um por estado, o leve de cada estado, e a base do país.

- O pacote do estado é recortado do build da Protomaps pelo polígono da UF com a margem, até o zoom 15.
- O pacote leve é recortado do pacote do estado já no disco, só até o zoom 13: não baixa nada a mais.
- A base é recortada do build pelo polígono do Brasil, até o zoom 9.

O que já foi feito fica anotado em `pacotes.json`, um pacote por vez: se a geração cair no meio, a execução seguinte
do mesmo build continua de onde parou. Com outro build, ou outra receita (`_recipe`), tudo começa de novo, e nada da
geração anterior fica misturado com a nova.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import archive, config, extraction, regions
from .util import file_hash

BASE = "base"
BASE_FILE = "carcara-base.pmtiles"
MANIFEST = "pacotes.json"


def state_file(state: str) -> str:
    return f"carcara-{state}.pmtiles"


def light_file(state: str) -> str:
    return f"carcara-{state}-leve.pmtiles"


def _record(path: Path, summary: extraction.Estimate, maxzoom: int, seconds: float, by_region: bool) -> Dict[str, Any]:
    """Confere o arquivo recém-recortado e devolve o que se sabe dele.

    Num recorte por polígono (`by_region`), o pacote tem de ter todos os tiles da área. O build da Protomaps tem um tile
    em todo endereço do mundo, do zoom 0 ao 15 (1.431.655.765, a pirâmide inteira, no de 2026-12-27), e nas 11 gerações
    publicadas até ali nenhum pacote mudou de contagem: um tile a menos é um buraco no mapa. A ferramenta não acusa (só
    escreve as duas contas), e a trava de queda só veria a partir de 5%. Sem polígono (o leve, tirado do completo já
    conferido), a conta da ferramenta é a do mundo inteiro e não serve de comparação."""
    extraction.verify(path)
    header = extraction.header(path)
    if (header.minzoom, header.maxzoom) != (0, maxzoom):
        raise RuntimeError(f"{path.name} saiu com os zooms {header.minzoom} a {header.maxzoom}; o pedido era 0 a "
                           f"{maxzoom}")
    if by_region and header.addressed_tiles != summary.region_tiles:
        raise RuntimeError(f"{path.name} saiu com {header.addressed_tiles} tiles, e a área pedida tem "
                           f"{summary.region_tiles}: faltam tiles no build, e cada um seria um buraco no mapa")
    return {"file": path.name, "bytes": path.stat().st_size, "sha256": file_hash(path),
            "tiles": header.addressed_tiles, "tile_entries": header.tile_entries,
            "minzoom": header.minzoom, "maxzoom": header.maxzoom, "bounds": list(header.bounds),
            "transfer_bytes": summary.transfer_bytes, "requests": summary.requests, "seconds": round(seconds, 1)}


def _reusable(dist: Path, pack: Optional[Dict[str, Any]]) -> bool:
    """O pacote anotado ainda está no disco, do mesmo tamanho?"""
    if not pack:
        return False
    path = dist / str(pack["file"])
    return path.is_file() and path.stat().st_size == pack["bytes"]


def _recipe(build: Dict[str, object]) -> Dict[str, object]:
    """O que decide os bytes de um pacote. Um que já está no disco só serve se saiu da mesma receita."""
    return {"build": build["key"], "b3sum": build["b3sum"], "mesh_sha256": config.IBGE_MESH_COPY_SHA256,
            "margin": config.STATE_MARGIN_DEG, "maxzoom": config.MAX_ZOOM, "light_maxzoom": config.LIGHT_MAX_ZOOM,
            "base_maxzoom": config.BASE_MAX_ZOOM, "attribution": config.EMBEDDED_ATTRIBUTION,
            "pmtiles": config.PMTILES_VERSION}


def _load_manifest(dist: Path, build: Dict[str, object]) -> Dict[str, Dict[str, Any]]:
    """Os pacotes já feitos com esta receita. Se o que há no disco é de outra, apaga tudo e começa de novo."""
    path = dist / MANIFEST
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
        if manifest["recipe"] == _recipe(build):
            return dict(manifest["packs"])
    except (OSError, ValueError, KeyError, TypeError):
        pass
    for old in [*dist.glob("carcara-*.pmtiles"), *dist.glob("carcara-*.pmtiles.parcial"), path]:
        old.unlink(missing_ok=True)
    return {}


def _save_manifest(dist: Path, build: Dict[str, object], done: Dict[str, Dict[str, Any]]) -> None:
    text = json.dumps({"build": build, "recipe": _recipe(build), "packs": done}, ensure_ascii=False, indent=2) + "\n"
    (dist / MANIFEST).write_text(text, encoding="utf-8")


def _extract(source: str, dest: Path, maxzoom: int, region: Optional[Path]) -> extraction.Estimate:
    """O recorte com o crédito, e todo tile dele aberto. O que foi conferido é o arquivo final: o crédito regrava o
    arquivo, e o sha256 (`_record`) vem logo depois."""
    summary = extraction.extract(source, dest, maxzoom, region)
    extraction.set_attribution(dest, config.EMBEDDED_ATTRIBUTION)
    try:
        archive.check_tiles(dest)
    except archive.DamagedTile:
        dest.unlink(missing_ok=True)
        raise
    return summary


def _extract_with_retry(source: str, dest: Path, maxzoom: int, region: Optional[Path]) -> extraction.Estimate:
    """O recorte, com mais uma tentativa se o `pmtiles extract` falhar ou um tile vier estragado e a origem for remota. O
    runner é novo a cada execução e não guarda o que já foi recortado: sem isto, um tropeço de rede no 26º estado
    perderia a geração toda. Cada tentativa começa do zero (a `extract` apaga o `.parcial`). Recorte de arquivo local
    (o pacote leve) não repete: lá a rede não tem culpa, e repetir só atrasaria o erro."""
    remote = source.startswith(("http://", "https://"))
    attempts = config.CUT_ATTEMPTS if remote else 1
    for attempt in range(1, attempts + 1):
        try:
            return _extract(source, dest, maxzoom, region)
        except (extraction.ExtractError, archive.DamagedTile) as e:
            if attempt == attempts:
                raise
            reason = str(e).splitlines()[-1][:200]
            print(f"[pacotes] {dest.name}: o recorte falhou ({reason}); tentativa {attempt + 1} de {attempts} em "
                  f"{config.CUT_RETRY_DELAY} s", flush=True)
            time.sleep(config.CUT_RETRY_DELAY)
    raise AssertionError("inalcançável")  # o laço sempre devolve ou lança


def _cut(source: str, dest: Path, maxzoom: int, region: Optional[Path]) -> Dict[str, Any]:
    start = time.monotonic()
    summary = _extract_with_retry(source, dest, maxzoom, region)
    return _record(dest, summary, maxzoom, time.monotonic() - start, by_region=region is not None)


def generate(build: Dict[str, object], region_paths: Dict[str, Path], states: List[str], dist: Path,
             light: bool = True) -> Dict[str, Dict[str, Any]]:
    """Recorta os pacotes de `states` e a base. Devolve {UF ou "base": pacote}; o leve vai em `pacote["light"]`."""
    unknown = [state for state in states if state not in config.STATES]
    if unknown:
        raise ValueError(f"UF desconhecida: {', '.join(unknown)}")
    dist.mkdir(parents=True, exist_ok=True)
    done = _load_manifest(dist, build)
    url = str(build["url"])

    for name in [*states, BASE]:
        is_base = name == BASE
        pack = done.get(name)
        if pack is None or not _reusable(dist, pack):
            file_name = BASE_FILE if is_base else state_file(name)
            maxzoom = config.BASE_MAX_ZOOM if is_base else config.MAX_ZOOM
            region = region_paths[regions.COUNTRY if is_base else name]
            print(f"[pacotes] {name}: recortando até o zoom {maxzoom}...", flush=True)
            pack = _cut(url, dist / file_name, maxzoom, region)
            pack["light"] = None
            print(f"[pacotes] {name}: {pack['tiles']} tiles, {pack['bytes'] / 1e6:.1f} MB em {pack['seconds']} s",
                  flush=True)
        else:
            print(f"[pacotes] {name}: já feito nesta geração", flush=True)
        if is_base or not light:
            if pack.get("light"):
                (dist / str(pack["light"]["file"])).unlink(missing_ok=True)
            pack["light"] = None
        elif not _reusable(dist, pack.get("light")):
            # Do arquivo completo que já está no disco: o leve não custa nenhum pedido ao build.
            pack["light"] = _cut(str(dist / str(pack["file"])), dist / light_file(name), config.LIGHT_MAX_ZOOM, None)
            pack["light"]["transfer_bytes"] = 0
            pack["light"]["requests"] = 0
            print(f"[pacotes] {name}: leve com {pack['light']['bytes'] / 1e6:.1f} MB", flush=True)
        done[name] = pack
        _save_manifest(dist, build, done)
    return {name: done[name] for name in [*states, BASE]}
