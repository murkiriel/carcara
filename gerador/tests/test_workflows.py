"""Os workflows do GitHub Actions: o que precisa continuar valendo neles, lido do texto dos arquivos (sem YAML)."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from carcara import config, publishing  # noqa: E402

WORKFLOWS = Path(__file__).resolve().parent.parent.parent / ".github" / "workflows"


def workflows():
    return {f.name: f.read_text(encoding="utf-8").replace("\r\n", "\n") for f in sorted(WORKFLOWS.glob("*.yml"))}


def code_lines(text: str):
    """As linhas do workflow sem os comentários (um comentário pode citar justamente o que não se deve fazer)."""
    return [line for line in text.splitlines() if not line.lstrip().startswith("#")]


def jobs(text: str):
    """{job: o trecho dele} de um workflow, sem os comentários."""
    _, _, body = "\n".join(code_lines(text) + [""]).partition("\njobs:\n")
    parts = re.split(r"(?m)^  (\w[\w-]*):\n", body)
    return dict(zip(parts[1::2], parts[2::2]))


class RunnerTest(unittest.TestCase):
    def test_there_are_workflows(self):
        self.assertEqual(["gerar.yml", "testes.yml", "vigia.yml"], list(workflows()))

    def test_runner_image_is_pinned(self):
        """Imagem com versão, nunca `-latest`: quando o GitHub troca a imagem por trás do `ubuntu-latest`, o que foi
        testado numa máquina passa a rodar em outra."""
        for name, text in workflows().items():
            images = re.findall(r"^\s*runs-on:\s*(\S+)\s*$", text, flags=re.MULTILINE)
            self.assertTrue(images, f"{name}: nenhum runs-on")
            for image in images:
                self.assertRegex(image, r"^ubuntu-\d+\.\d+$", f"{name}: runs-on {image}")

    def test_actions_are_pinned_by_commit_sha(self):
        """Toda action pelo SHA de 40 caracteres do commit, com a tag exata em comentário (decisão D14): uma etiqueta
        como `@v7` pode ser movida pelo dono da action, e o mesmo workflow passaria a rodar outro código."""
        for name, text in workflows().items():
            uses = re.findall(r"^\s*-?\s*uses:\s*(.+?)\s*$", "\n".join(code_lines(text)), flags=re.MULTILINE)
            self.assertTrue(uses, f"{name}: nenhuma action")
            for action in uses:
                self.assertRegex(action, r"^actions/[\w-]+@[0-9a-f]{40} # v\d+\.\d+\.\d+$", f"{name}: {action}")

    def test_each_action_has_a_single_pin(self):
        """A mesma action no mesmo commit em todos os workflows: subir a versão é trocar todas juntas."""
        pins = {}
        for _name, text in workflows().items():
            for action, sha, tag in re.findall(r"uses:\s*([\w-]+/[\w-]+)@(\S+)\s*#\s*(\S+)", text):
                pins.setdefault(action, set()).add((sha, tag))
        self.assertTrue(pins)
        for action, found in pins.items():
            self.assertEqual(1, len(found), f"{action}: {sorted(found)}")

    def test_dependencies_are_installed_only_with_hashes(self):
        """Todo `pip install` dos workflows instala um requirements travado (o da geração ou o das ferramentas de
        verificação) e confere o hash de cada pacote (decisão D14): nada é resolvido de novo na hora."""
        allowed = {"run: pip install --require-hashes -r requirements.txt",
                   "run: pip install --require-hashes -r requirements-dev.txt"}
        for name, text in workflows().items():
            installs = [line.strip() for line in code_lines(text) if "pip install" in line]
            for line in installs:
                self.assertIn(line, allowed, f"{name}: {line}")


class TokenTest(unittest.TestCase):
    """O token que o Actions dá a cada run: quem pode o quê com ele, em todos os workflows."""

    def test_nothing_can_write_unless_its_job_says_so(self):
        """Uma permissão no topo vale para todos os jobs: a de escrever no repositório chegava também ao que só lê a data
        do catálogo e a qualquer job que alguém acrescentasse."""
        for name, text in workflows().items():
            top = "\n".join(code_lines(text)).split("\njobs:\n", 1)[0]
            self.assertRegex(top, r"(?m)^permissions:\n  contents: read$", name)
            self.assertNotIn("write", top.split("\npermissions:\n", 1)[1], name)

    def test_only_the_generation_job_writes_to_the_repository(self):
        writers = [(name, job) for name, text in workflows().items() for job, body in jobs(text).items()
                   if "contents: write" in body]
        self.assertEqual([("gerar.yml", "generate")], writers)

    def test_no_checkout_leaves_the_token_on_disk(self):
        """O padrão da action deixa o token no disco do executor, ao alcance de tudo o que rodar depois dela: o programa
        `pmtiles`, as dependências, o que vem no pull request de um desconhecido."""
        for name, text in workflows().items():
            for job, body in jobs(text).items():
                checkouts = re.findall(r"uses: actions/checkout@[^\n]*\n((?: {8,}[^\n]*\n)*)", body)
                self.assertEqual(1, len(checkouts), f"{name}: {job}")
                self.assertIn("persist-credentials: false", checkouts[0], f"{name}: {job}")

    def test_the_token_is_handed_only_to_the_steps_that_use_it(self):
        for name, text in workflows().items():
            for job, body in jobs(text).items():
                before_the_steps = body.split("    steps:\n", 1)[0]
                self.assertNotIn("github.token", before_the_steps, f"{name}: {job}")
                self.assertNotIn("secrets.", body, f"{name}: {job}")


def publish_step_env() -> dict:
    """As variáveis do passo "Publicar", como o YAML as entrega (só os três jeitos de escrever que ele usa)."""
    body = jobs(workflows()["gerar.yml"])["generate"]
    step = body.split("- name: Publicar\n", 1)[1].split("        run: |", 1)[0]
    found = {}
    for name, value in re.findall(r"(?m)^          (\w+): (.+)$", step.split("        env:\n", 1)[1]):
        if value.startswith("'"):
            value = value[1:-1].replace("''", "'")
        elif value.startswith('"'):
            value = value[1:-1]
        found[name] = value
    return found


@unittest.skipIf(shutil.which("git") is None or shutil.which("sh") is None, "sem o git ou o sh")
class PushCredentialTest(unittest.TestCase):
    """O push do catálogo sem o token no disco: o git tem de achar a credencial no ambiente do passo."""

    def fill(self, host: str, extra: Optional[dict] = None):
        """O que o git responde quando precisa da senha de `host`, com o ambiente do passo "Publicar"."""
        environment = {name: value for name, value in publish_step_env().items() if name.startswith("GIT_")}
        with tempfile.TemporaryDirectory() as home:
            environment.update({"PATH": os.environ["PATH"], "HOME": home, "GIT_CONFIG_NOSYSTEM": "1",
                                "GIT_TERMINAL_PROMPT": "0", "GH_TOKEN": "senha-de-mentira", **(extra or {})})
            done = subprocess.run(["git", "credential", "fill"], input=f"protocol=https\nhost={host}\n\n", cwd=home,
                                  env=environment, capture_output=True, text=True, timeout=60)
            left = [path.name for path in Path(home).iterdir()]
        return done.returncode, done.stdout, left

    def test_git_gets_the_token_of_the_step_for_github(self):
        code, output, left = self.fill("github.com")
        self.assertEqual(0, code)
        self.assertIn("username=x-access-token\n", output)
        self.assertIn("password=senha-de-mentira\n", output)
        self.assertEqual([], left)  # nada escrito no disco

    def test_no_other_host_gets_it(self):
        code, output, _ = self.fill("exemplo.org")
        self.assertNotEqual(0, code)
        self.assertNotIn("senha-de-mentira", output)


class SealTest(unittest.TestCase):
    """O selo de origem vem depois de publicar e não derruba a publicação."""

    def test_the_seal_comes_after_publishing_and_cannot_fail_it(self):
        body = jobs(workflows()["gerar.yml"])["generate"]
        step = body.split("- name: Selo de origem\n", 1)[1]
        self.assertGreater(body.index("- name: Selo de origem"), body.index("- name: Publicar"))
        self.assertIn("if: steps.publicar.outcome == 'success'", step)
        self.assertIn("continue-on-error: true", step)
        self.assertIn("actions/attest-build-provenance@", step)
        self.assertIn(f"subject-checksums: gerador/{config.DIST.relative_to(config.GENERATOR_DIR).as_posix()}/"
                      f"{publishing.CHECKSUMS_FILE}", step)

    def test_only_the_generation_job_can_seal(self):
        for permission in ("id-token: write", "attestations: write"):
            found = [(name, job) for name, text in workflows().items() for job, body in jobs(text).items()
                     if permission in body]
            self.assertEqual([("gerar.yml", "generate")], found, permission)


class TimeTest(unittest.TestCase):
    def test_every_job_has_a_time_limit(self):
        """Sem limite, um job preso segura o executor por 6 horas, que é o padrão do GitHub."""
        for name, text in workflows().items():
            self.assertTrue(jobs(text), name)
            for job, body in jobs(text).items():
                self.assertRegex(body, r"(?m)^    timeout-minutes: \d+(?:   #.*)?$", f"{name}: {job}")

    def test_the_log_shows_what_was_running_when_the_time_ran_out(self):
        """O Python guarda o que escreve quando a saída não é um terminal: no job morto pelo tempo, o log terminaria antes
        do estado que travou."""
        top = "\n".join(code_lines(workflows()["gerar.yml"])).split("\njobs:\n", 1)[0]
        self.assertRegex(top, r'(?m)^env:\n  PYTHONUNBUFFERED: "1"(?:   #.*)?$')


class TestsWorkflowTest(unittest.TestCase):
    def setUp(self):
        self.text = workflows()["testes.yml"]
        self.code = "\n".join(code_lines(self.text))

    def test_runs_the_whole_suite(self):
        self.assertIn("python -m unittest discover -s tests -t .", self.code)

    def test_installs_the_pinned_tool_with_the_checked_script(self):
        # A ferramenta vem do script que confere o sha256, nunca de um download solto no YAML.
        self.assertIn("python scripts/install_pmtiles.py", self.code)
        self.assertNotIn("curl", self.code)
        self.assertNotIn("wget", self.code)

    def test_installs_the_pinned_requirements(self):
        # O requirements-dev.txt traz as dependências da geração nas mesmas versões, mais o ruff e o mypy.
        self.assertIn("pip install --require-hashes -r requirements-dev.txt", self.code)

    def test_checks_style_and_types_of_the_code_and_of_the_tests(self):
        # Sem caminhos na linha de comando: o que cada ferramenta confere fica em ruff.toml e mypy.ini.
        self.assertRegex(self.code, r"run: python -m ruff check --config ruff\.toml \. \.\./exemplos\n")
        self.assertRegex(self.code, r"run: python -m mypy\n")

    def test_never_publishes_nor_generates(self):
        for forbidden in ("gh release", "publish.py", "generate.py", "git push"):
            self.assertNotIn(forbidden, self.code, forbidden)


def job(text: str, name: str) -> str:
    """O trecho de um job: da linha `  nome:` até o próximo job (ou o fim do arquivo)."""
    match = re.search(rf"^  {name}:\n(.*?)(?=^  \w[\w-]*:\n|\Z)", text, flags=re.MULTILINE | re.DOTALL)
    return match.group(1) if match else ""


def step(job_text: str, name: str) -> str:
    """O trecho de um passo: do `- name:` dele até o próximo passo."""
    start = job_text.index(f"- name: {name}")
    following = re.search(r"^      - ", job_text[start + 1:], flags=re.MULTILINE)
    return job_text[start:start + 1 + following.start()] if following else job_text[start:]


class GenerationWorkflowTest(unittest.TestCase):
    """O workflow gerar roda todo dia e só segue para a geração quando a publicada é de antes do último domingo."""

    def setUp(self):
        self.text = workflows()["gerar.yml"]
        self.code = "\n".join(code_lines(self.text))
        self.interval = job(self.code, "interval")
        self.generate = job(self.code, "generate")

    def test_runs_every_day_away_from_minute_zero(self):
        """O GitHub atrasa e descarta disparos no começo da hora, quando está sob carga."""
        match = re.search(r'(?m)^  schedule:\n\s+- cron: "(\d+) (\d+) \* \* \*"', self.code)
        self.assertIsNotNone(match, "falta o cron diário")
        self.assertNotEqual("0", match.group(1))

    def test_can_still_be_started_by_hand(self):
        self.assertIn("  workflow_dispatch:\n", self.code)

    def test_manual_run_does_not_publish_by_default(self):
        # A opção inteira, linha a linha: um `default: false` de outra opção mais abaixo não serve.
        self.assertRegex(self.code, r"\n      publish:\n        description: [^\n]+\n        type: boolean\n"
                                    r"        default: false\n")

    def test_shrink_guard_is_on_by_default(self):
        """A trava do pacote que encolheu só sai quando alguém marca a opção; no agendamento, nunca."""
        self.assertRegex(self.code, r"\n      accept_drop:\n        description: [^\n]+\n        type: boolean\n"
                                    r"        default: false\n")
        self.assertIn("ACCEPT_DROP: ${{ inputs.accept_drop == true && '--accept-drop' || '' }}", self.generate)

    def test_interval_job_asks_the_tested_rule(self):
        self.assertTrue(self.interval, "falta o job interval")
        self.assertIn("scripts/due.py", self.interval)
        self.assertIn("run: ${{ steps.age.outputs.run }}", self.interval)

    def test_published_date_comes_from_the_checkout(self):
        """Com o repositório privado, raw.githubusercontent.com responde 404: a data sumiria."""
        self.assertIn("actions/checkout@", self.interval)
        self.assertNotIn("raw.githubusercontent.com", self.code)

    def test_scheduled_run_reads_the_catalog_of_the_branch_tip(self):
        """Um disparo agendado que espera na fila atrás de uma publicação tem de ver o catálogo novo, não o do
        commit em que foi disparado."""
        for name in ("interval", "generate"):
            self.assertIn("ref: ${{ github.event_name == 'schedule' && 'main' || github.ref }}", job(self.code, name),
                          name)

    def test_manual_run_always_generates(self):
        self.assertIn("github.event_name != 'schedule' && '--manual' || ''", self.interval)

    def test_a_fork_does_not_generate_on_schedule(self):
        self.assertIn("if: github.event_name != 'schedule' || github.repository == 'Murkiriel/carcara'", self.interval)

    def test_the_official_repository_is_the_one_the_generator_publishes_to(self):
        # O `==` das expressões do Actions ignora maiúsculas, e o GITHUB_REPOSITORY segue a grafia atual do login
        # (que pode mudar sem o workflow mudar): a comparação aqui é a mesma.
        self.assertIn(f"github.repository == '{config.GITHUB_REPO}'".lower(), self.interval.lower())

    def test_generation_waits_for_the_interval_job(self):
        self.assertIn("needs: interval\n", self.generate)
        self.assertIn("if: needs.interval.outputs.run == 'true'\n", self.generate)

    def test_scheduled_run_publishes_and_manual_only_if_asked(self):
        self.assertIn("PUBLISH: ${{ github.event_name == 'schedule' || inputs.publish == true }}", self.generate)
        publish_step = step(self.generate, "Publicar")
        self.assertIn("if: env.PUBLISH == 'true' && steps.gerar.outputs.nada_novo != 'true'\n", publish_step)
        self.assertIn("python scripts/publish.py --release --commit --push", publish_step)

    def test_publishing_is_skipped_when_the_build_is_already_published(self):
        """O generate.py grava nada_novo=true em $GITHUB_OUTPUT quando o build já está publicado: o passo "Gerar" tem
        de ter o id que o passo "Publicar" lê, ou o if olharia para um passo que não existe."""
        generate_step = step(self.generate, "Gerar")
        self.assertIn("id: gerar\n", generate_step)
        self.assertIn("nada_novo", self.text)

    def test_robot_commits_with_the_anonymous_address(self):
        publish_step = step(self.generate, "Publicar")
        self.assertRegex(publish_step, r'git config user\.email "[^"]+@users\.noreply\.github\.com"')

    def test_one_generation_at_a_time(self):
        self.assertRegex(self.code, r"(?m)^concurrency:\n  group: generate\n  cancel-in-progress: false")

    def test_generates_with_the_pinned_tool_and_requirements(self):
        self.assertIn("pip install --require-hashes -r requirements.txt", self.generate)
        self.assertIn("python scripts/install_pmtiles.py", self.generate)
        self.assertIn("python generate.py", self.generate)
        self.assertNotIn("curl", self.code)
        self.assertNotIn("wget", self.code)

    def test_nothing_speeds_up_the_requests_to_the_build(self):
        self.assertNotIn("download-threads", self.code)
        self.assertNotIn("DOWNLOAD_THREADS", self.code)

    def test_what_the_person_types_never_goes_straight_into_a_command(self):
        """As opções do disparo à mão chegam aos comandos por variável de ambiente, nunca coladas no texto do
        comando: o que alguém digita no formulário não pode virar parte do script."""
        in_run = False
        for line in self.text.splitlines():
            stripped = line.strip()
            if stripped.startswith(("run: |", "run: >")):
                in_run, indent = True, len(line) - len(line.lstrip())
                continue
            if in_run and stripped and len(line) - len(line.lstrip()) <= indent:
                in_run = False
            if in_run or stripped.startswith("run: "):
                self.assertNotIn("${{ inputs.", line, line)
                self.assertNotIn("${{ github.event.inputs.", line, line)

    def test_report_is_kept_even_when_the_generation_fails(self):
        # Os dois passos: o que junta os arquivos e o que os envia. Com um só deles, uma geração que falha fica sem
        # relatório, que é justamente quando ele faz falta.
        collect = step(self.generate, "Guardar o relatório da geração")
        self.assertIn("if: always()\n", collect)
        self.assertIn("geracao.json", collect)
        upload = self.generate[self.generate.index("- uses: actions/upload-artifact@"):]
        upload = upload[:upload.index("      - name: ")]
        self.assertIn("if: always()\n", upload)
        self.assertIn("retention-days:", upload)


class FailureAlertTest(unittest.TestCase):
    """Uma geração agendada que falha abre a issue "Geração falhando" (ou comenta nela), e a primeira que dá certo a
    fecha, como no Andorinha. A lógica fica em scripts/alert.py (testada em test_alert.py); aqui, só a ligação."""

    def setUp(self):
        self.text = workflows()["gerar.yml"]
        self.code = "\n".join(code_lines(self.text))
        self.alert = job(self.code, "alert")

    def test_there_is_an_alert_job(self):
        self.assertNotEqual("", self.alert, "falta o job alert")

    def test_runs_after_both_jobs_even_when_they_fail(self):
        self.assertIn("needs: [interval, generate]\n", self.alert)
        self.assertRegex(self.alert, r"if: always\(\) && ")

    def test_only_on_schedule_and_only_in_the_official_repository(self):
        self.assertIn("github.event_name == 'schedule'", self.alert)
        self.assertIn(f"github.repository == '{config.GITHUB_REPO}'".lower(), self.alert.lower())  # sem caixa, como o Actions

    def test_hands_the_job_results_to_the_tested_script(self):
        self.assertIn("scripts/alert.py", self.alert)
        for value in ("${{ needs.interval.result }}", "${{ needs.generate.result }}", "${{ github.run_id }}"):
            self.assertIn(value, self.alert)

    def test_only_the_alert_job_writes_issues(self):
        top = self.code.split("\njobs:\n", 1)[0]
        self.assertNotIn("issues:", top)
        self.assertRegex(self.alert, r"(?m)^    permissions:\n      contents: read\n      issues: write\b")
        self.assertNotIn("issues:", job(self.code, "generate"))


class WatchWorkflowTest(unittest.TestCase):
    """O vigia da geração publicada: as issues "Publicação parada" e "Release diferente do catálogo". A lógica fica em
    scripts/watch.py (testada, com datas e releases falsas, em test_alert.py); aqui, só a ligação."""

    def setUp(self):
        self.text = workflows()["vigia.yml"]
        self.code = "\n".join(code_lines(self.text))

    def crons(self, name):
        return re.findall(r'(?m)^\s+- cron: "(\d+) (\d+) \* \* \*"', "\n".join(code_lines(workflows()[name])))

    def test_is_not_part_of_the_generation_workflow(self):
        """Dentro do gerar, o aviso calaria junto com ele: desligado, com erro no arquivo ou sem disparar."""
        self.assertNotIn("watch.py", workflows()["gerar.yml"])
        self.assertNotIn("workflow_run", self.code)

    def test_runs_every_day_after_the_generation_ones_and_away_from_minute_zero(self):
        [(minute, hour)] = self.crons("vigia.yml")
        self.assertNotEqual("0", minute)
        self.assertGreater(int(hour), max(int(h) for _m, h in self.crons("gerar.yml")))
        self.assertIn("  workflow_dispatch:\n", self.code)

    def test_only_in_the_official_repository(self):
        self.assertIn(f"if: github.repository == '{config.GITHUB_REPO}'".lower(), self.code.lower())

    def test_reads_the_catalog_of_the_branch_tip(self):
        self.assertRegex(self.code, r"uses: actions/checkout@\S+ # \S+\n\s+with:\n(?: +[^\n]+\n)*? +ref: main\n")

    def test_hands_the_run_to_the_tested_script(self):
        self.assertIn("scripts/watch.py --run-url", self.code)
        self.assertIn("${{ github.run_id }}", self.code)

    def test_can_only_read_the_repository_and_write_issues(self):
        self.assertRegex(jobs(self.text)["age"], r"(?m)^    permissions:\n      contents: read\n      issues: write[^\n]*\n    \w")


if __name__ == "__main__":
    unittest.main()
