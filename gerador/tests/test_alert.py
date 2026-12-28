"""Os avisos em issues fixas, abertas, comentadas e fechadas pelos workflows: "Geração falhando", da geração agendada
que falhou, e as duas do vigia, "Publicação parada" e "Release diferente do catálogo", com datas e releases falsas.
Nenhum teste chama o `gh` de verdade."""
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path

GENERATOR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(GENERATOR))
from carcara import alert, schedule  # noqa: E402

RUN = "https://github.com/murkiriel/carcara/actions/runs/123"
NOW = datetime(2026, 11, 15, 6, 17, tzinfo=timezone.utc)


def load_script(name):
    spec = importlib.util.spec_from_file_location(f"{name}_script", GENERATOR / "scripts" / f"{name}.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    return script


class FakeGh:
    """Imita o `gh issue list/create/comment/close` e o `gh release view` usados pelos avisos. `now` é o relógio do
    "GitHub"."""

    def __init__(self, now=NOW):
        self.now = now
        self.issues = {}  # número -> {"title", "state", "body", "comments", "updatedAt"}
        self.releases = {}  # etiqueta -> {"isDraft", "assets"}, como o gh as mostra
        self.commands = []
        self.fixed_error = None  # (código, stderr) para qualquer comando
        self.release_error = None  # o mesmo, só para o `release view`

    def add(self, title, state="OPEN", author="app/github-actions"):
        """Uma issue de `author`: o robô do Actions, como o gh o escreve, ou o login de uma pessoa."""
        number = len(self.issues) + 1
        self.issues[number] = {"title": title, "state": state, "body": "", "comments": [], "updatedAt": self.stamp(),
                               "author": {"login": author, "is_bot": author.startswith("app/")}}
        return number

    def stamp(self):
        return self.now.strftime("%Y-%m-%dT%H:%M:%SZ")

    def value(self, args, flag):
        return args[args.index(flag) + 1]

    def __call__(self, args):
        self.commands.append(list(args))
        if self.fixed_error:
            return self.fixed_error[0], "", self.fixed_error[1]
        action = args[1]
        if args[0] == "release":
            if self.release_error:
                return self.release_error[0], "", self.release_error[1]
            if action != "view" or args[2] not in self.releases:
                return 1, "", "release not found\n"
            fields = self.value(args, "--json").split(",")
            return 0, json.dumps({field: self.releases[args[2]][field] for field in fields}), ""
        if action == "list":
            state = self.value(args, "--state").upper()
            fields = self.value(args, "--json").split(",")
            found = [{"number": n, **i} for n, i in self.issues.items() if i["state"] == state]
            return 0, json.dumps([{field: i[field] for field in fields} for i in found]), ""
        if action == "create":
            number = self.add(self.value(args, "--title"))
            self.issues[number]["body"] = self.value(args, "--body")
            return 0, f"https://github.com/x/y/issues/{number}\n", ""
        number = int(args[2])
        self.issues[number]["updatedAt"] = self.stamp()
        if action == "comment":
            self.issues[number]["comments"].append(self.value(args, "--body"))
            return 0, "", ""
        if action == "close":
            self.issues[number]["state"] = "CLOSED"
            self.issues[number]["comments"].append(self.value(args, "--comment"))
            return 0, "", ""
        return 1, "", f"comando inesperado: {args}"


class OutcomeTest(unittest.TestCase):
    """Os resultados dos jobs (success, failure, cancelled, skipped) viram falhou, ok ou nada."""

    def test_generation_that_failed(self):
        self.assertEqual("falhou", alert.outcome("success", "failure"))

    def test_interval_that_failed(self):
        self.assertEqual("falhou", alert.outcome("failure", "skipped"))

    def test_generation_that_passed(self):
        self.assertEqual("ok", alert.outcome("success", "success"))

    def test_not_the_time_to_generate(self):
        """O dia a dia: o interval diz "ainda não" e o build é pulado. Não é falha nem sucesso."""
        self.assertEqual("nada", alert.outcome("success", "skipped"))

    def test_cancelled_is_how_a_job_that_ran_out_of_time_ends(self):
        """O aviso só roda em execução agendada: o cancelamento à mão de um disparo à mão nem chega aqui."""
        self.assertEqual("falhou", alert.outcome("success", "cancelled"))
        self.assertEqual("falhou", alert.outcome("cancelled", "skipped"))


class SyncTest(unittest.TestCase):
    def setUp(self):
        self.gh = FakeGh()

    def sync(self, result):
        return alert.sync(self.gh, result, RUN, NOW)

    def open_ones(self):
        return [i for i in self.gh.issues.values() if i["state"] == "OPEN"]

    def test_first_failure_opens_the_issue(self):
        self.assertEqual("aberta", self.sync("falhou"))
        [issue] = self.open_ones()
        self.assertEqual(alert.TITLE, issue["title"])
        self.assertIn(RUN, issue["body"])
        self.assertIn("2026-11-15", issue["body"])

    def test_next_failure_comments_on_the_same_issue(self):
        number = self.gh.add(alert.TITLE)
        self.assertEqual("comentada", self.sync("falhou"))
        self.assertEqual(1, len(self.gh.issues))
        self.assertIn(RUN, self.gh.issues[number]["comments"][0])

    def test_success_closes_the_issue(self):
        number = self.gh.add(alert.TITLE)
        self.assertEqual("fechada", self.sync("ok"))
        self.assertEqual("CLOSED", self.gh.issues[number]["state"])
        self.assertIn(RUN, self.gh.issues[number]["comments"][-1])

    def test_success_without_an_issue_does_nothing(self):
        self.assertEqual("nada", self.sync("ok"))
        self.assertEqual({}, self.gh.issues)

    def test_nothing_to_report_does_not_call_gh(self):
        """Duas vezes por dia o build é pulado: nem a lista de issues é lida."""
        self.gh.add(alert.TITLE)
        self.assertEqual("nada", self.sync("nada"))
        self.assertEqual([], self.gh.commands)

    def test_a_closed_issue_is_not_reused(self):
        self.gh.add(alert.TITLE, state="CLOSED")
        self.assertEqual("aberta", self.sync("falhou"))
        self.assertEqual(1, len(self.open_ones()))

    def test_only_the_exact_title_counts(self):
        other = self.gh.add(alert.TITLE + " no fork")
        self.assertEqual("aberta", self.sync("falhou"))
        self.assertEqual([], self.gh.issues[other]["comments"])
        self.assertEqual(2, len(self.open_ones()))

    def test_an_issue_with_the_same_title_opened_by_someone_else_is_left_alone(self):
        """O repositório é público: qualquer pessoa pode abrir uma issue com este título, e fechá-la quando quiser."""
        other = self.gh.add(alert.TITLE, author="visitante")
        self.assertEqual("nada", self.sync("ok"))
        self.assertEqual("aberta", self.sync("falhou"))
        self.assertEqual("comentada", self.sync("falhou"))
        self.assertEqual("fechada", self.sync("ok"))
        self.assertEqual(("OPEN", []), (self.gh.issues[other]["state"], self.gh.issues[other]["comments"]))

    def test_gh_error_shows_what_gh_said(self):
        self.gh.fixed_error = (1, "HTTP 403: Resource not accessible by integration")
        with self.assertRaises(alert.AlertError) as ctx:
            self.sync("falhou")
        self.assertIn("403", str(ctx.exception))


class ScriptTest(unittest.TestCase):
    """scripts/alert.py, a linha de comando do workflow, com o gh falso injetado."""

    def setUp(self):
        self.script = load_script("alert")
        self.gh = FakeGh()

    def run_script(self, interval, generate):
        out = io.StringIO()
        with redirect_stdout(out):
            self.script.main(["--interval", interval, "--generate", generate, "--run-url", RUN], gh=self.gh)
        return out.getvalue()

    def test_failure_opens_the_issue(self):
        log = self.run_script("success", "failure")
        self.assertIn("aberta", log)
        self.assertEqual(1, len(self.gh.issues))

    def test_skipped_build_does_nothing(self):
        self.assertIn("nada", self.run_script("success", "skipped"))
        self.assertEqual([], self.gh.commands)


BUILT_AT = "2026-12-20T12:24:32Z"  # uma geração de domingo
BUILT = schedule.parse_utc(BUILT_AT)


class StaleOutcomeTest(unittest.TestCase):
    """A idade da geração publicada: mais de 9 dias é publicação parada."""

    def outcome(self, days, status=schedule.OK, built_at=BUILT_AT, **kwargs):
        return alert.stale_outcome(status, built_at, BUILT + timedelta(days=days), **kwargs)

    def test_the_whole_week_and_the_next_sunday_are_ok(self):
        for days in (0, 1, 6.9, 7, 7.5, 8, 9):
            self.assertEqual("ok", self.outcome(days)[0], days)

    def test_more_than_nine_days_is_stale(self):
        result, detail = self.outcome(9.01)
        self.assertEqual("falhou", result)
        self.assertIn(f"{BUILT_AT} (9,0 dias)", detail)
        self.assertIn("mais velha que o limite de 9 dias", detail)

    def test_without_a_catalog_the_schedule_never_generates(self):
        """O interval diz "não gera" e passa verde: sem o vigia, ninguém veria."""
        result, detail = self.outcome(0, status=schedule.MISSING, built_at=None)
        self.assertEqual("falhou", result)
        self.assertIn("falta o catalogo.json", detail)

    def test_an_unreadable_catalog_is_stale(self):
        for status, built_at in ((schedule.UNREADABLE, None), (schedule.OK, "20/12/2026")):
            result, detail = self.outcome(0, status=status, built_at=built_at)
            self.assertEqual("falhou", result)
            self.assertIn("não tem uma data legível", detail)

    def test_a_stale_detail_says_when_github_turns_the_schedules_off(self):
        detail = self.outcome(10, last_commit=BUILT + timedelta(minutes=5))[1]
        self.assertIn("até 2027-02-18 (60 dias depois do último)", detail)

    def test_a_recent_one_does_not_talk_about_it(self):
        self.assertNotIn("desliga", self.outcome(1, last_commit=BUILT)[1])


class WatchTest(unittest.TestCase):
    """scripts/watch.py, a linha de comando do workflow vigia, com o gh, o relógio e o catálogo falsos."""

    def setUp(self):
        self.script = load_script("watch")
        self.gh = FakeGh(BUILT)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.catalog = Path(folder.name) / "catalogo.json"
        self.publish(BUILT)

    def publish(self, moment):
        """Uma geração no ar: o catálogo na raiz e a release dele, com os mesmos arquivos e mais um que ele não cita."""
        self.commit = moment
        self.tag = f"{moment:%Y-%m-%d}-0a1b2c3d"
        names = ["carcara-base.pmtiles", "carcara-GO.pmtiles", "carcara-GO-leve.pmtiles", "carcara-recursos.tar.gz"]
        files = [{"url": f"https://github.com/x/y/releases/download/{self.tag}/{name}", "bytes": 1000 + n,
                  "sha256": f"{n:064x}"} for n, name in enumerate(names)]
        self.catalog.write_text(json.dumps({"build_id": self.tag, "built_at": moment.strftime("%Y-%m-%dT%H:%M:%SZ"),
                                            "contract": {"files": files}}), encoding="utf-8")
        self.assets = [{"name": name, "size": f["bytes"], "digest": f"sha256:{f['sha256']}", "state": "uploaded"}
                       for name, f in zip(names, files)]
        self.assets.append({"name": "LICENCA-DADOS.txt", "size": 5, "digest": "sha256:" + "f" * 64})
        self.gh.releases[self.tag] = {"isDraft": False, "assets": self.assets}

    def watch(self, now):
        self.gh.now = now
        out = io.StringIO()
        with redirect_stdout(out):
            self.script.main(["--run-url", RUN, "--catalog", str(self.catalog)], gh=self.gh, now=now,
                             commit_date=lambda: self.commit)
        return out.getvalue()

    def every_day(self, first, last, delay=lambda n: timedelta(0)):
        """Um disparo por dia às 20:43 UTC, do dia `first` ao `last` depois da geração. Devolve {dia: o que fez}, só
        dos dias em que fez alguma coisa."""
        done = {}
        for n in range(first, last + 1):
            moment = datetime(2026, 12, 20, 20, 43, tzinfo=timezone.utc) + timedelta(days=n) + delay(n)
            log = self.watch(moment)
            for what in ("aberta", "comentada", "fechada"):
                if f": {what}\n" in log:
                    done[n] = what
        return done

    def test_a_normal_life_never_opens_an_issue(self):
        """Doze semanas com a geração saindo no domingo, na segunda ou na terça (as novas tentativas)."""
        for week in range(12):
            self.publish(BUILT + timedelta(days=7 * week + (0, 0, 1, 2)[week % 4]))
            next_one = 7 * (week + 1) + (0, 0, 1, 2)[(week + 1) % 4]
            for n in range(7 * week + (0, 0, 1, 2)[week % 4], next_one):
                self.watch(BUILT + timedelta(days=n, hours=8))
        self.assertEqual({}, self.gh.issues)

    def test_silence_shows_up_between_the_ninth_and_the_tenth_day(self):
        """O gerar parou de rodar (desligado, com erro no arquivo, sem disparar): nada mais avisaria."""
        done = self.every_day(1, 9)
        self.assertEqual({9: "aberta"}, done)
        [issue] = self.gh.issues.values()
        self.assertEqual("Publicação parada", issue["title"])
        self.assertLess(self.gh.now - BUILT, timedelta(days=10))
        for text in (BUILT_AT, "9,3 dias", RUN, "actions/workflows/gerar.yml", "Enable workflow", "Run workflow",
                     "até 2027-02-18"):
            self.assertIn(text, issue["body"])

    def test_a_stopped_publication_is_remembered_once_a_week_until_github_turns_everything_off(self):
        done = self.every_day(1, 60)
        self.assertEqual(9, min(done))
        reminders = [n for n, what in done.items() if what == "comentada"]
        self.assertEqual([16, 23, 30, 37, 44, 51, 58], reminders)
        self.assertEqual(1, len(self.gh.issues))
        self.assertIn("Segue parada", self.gh.issues[1]["comments"][0])

    def test_late_schedules_do_not_change_the_weekly_rhythm(self):
        """Os disparos chegam a atrasar 10 horas: ainda é uma lembrança por semana, nem duas nem nenhuma."""
        done = self.every_day(1, 60, delay=lambda n: timedelta(hours=(0, 10, 3, 7, 1)[n % 5]))
        days = sorted(done)
        self.assertEqual(9, days[0])
        self.assertTrue(all(7 <= b - a <= 8 for a, b in zip(days, days[1:])), days)

    def test_a_new_generation_closes_the_issue(self):
        self.every_day(1, 12)
        self.publish(BUILT + timedelta(days=13))
        self.assertEqual({13: "fechada"}, self.every_day(13, 20))
        self.assertEqual("CLOSED", self.gh.issues[1]["state"])
        self.assertIn("A publicação voltou", self.gh.issues[1]["comments"][-1])

    def test_a_missing_catalog_opens_the_issue_on_the_same_day(self):
        self.catalog.unlink()
        self.assertEqual({1: "aberta"}, self.every_day(1, 1))

    def test_someone_else_cannot_silence_the_watch(self):
        """Uma issue alheia com o título do vigia, aberta no dia em que a publicação para e com um comentário por dia, faria
        cada conferência dizer "avisada há pouco"."""
        self.every_day(1, 8)
        other = self.gh.add("Publicação parada", author="visitante")
        for n in range(9, 20):
            self.gh.issues[other]["updatedAt"] = (BUILT + timedelta(days=n)).strftime("%Y-%m-%dT%H:%M:%SZ")
            self.every_day(n, n)
        self.assertEqual([], self.gh.issues[other]["comments"])
        self.assertEqual("app/github-actions", self.gh.issues[2]["author"]["login"])

    def titles(self, state="OPEN"):
        return [i["title"] for i in self.gh.issues.values() if i["state"] == state]

    def test_a_file_that_left_the_release_is_noticed_on_the_same_day(self):
        """O catálogo segue apontando para ele: sem isto, só quem tentasse baixar aquele estado descobriria."""
        lost = self.assets.pop(1)
        self.assertEqual({1: "aberta"}, self.every_day(1, 6))  # aberta uma vez, e nos outros dias só confere
        [issue] = self.gh.issues.values()
        self.assertEqual("Release diferente do catálogo", issue["title"])
        for text in (self.tag, "carcara-GO.pmtiles", RUN, "Run workflow", "actions/workflows/gerar.yml"):
            self.assertIn(text, issue["body"])
        self.assertNotIn("carcara-base.pmtiles", issue["body"])
        self.assertEqual([], issue["comments"])
        self.assets.append(lost)
        self.assertEqual({7: "fechada"}, self.every_day(7, 8))

    def test_a_file_with_other_content_is_noticed(self):
        for changed in ({"size": 7}, {"digest": "sha256:" + "0" * 63 + "9"}):
            with self.subTest(changed):
                self.gh.issues.clear()
                original = dict(self.assets[2])
                self.assets[2].update(changed)
                self.assertEqual({1: "aberta"}, self.every_day(1, 1))
                self.assertIn("carcara-GO-leve.pmtiles", self.gh.issues[1]["body"])
                self.assets[2].update(original)

    def test_a_release_that_is_gone_or_went_back_to_draft_is_noticed(self):
        for state, releases in (("apagada", {}), ("rascunho", {self.tag: {"isDraft": True, "assets": self.assets}})):
            with self.subTest(state):
                self.gh.issues.clear()
                self.gh.releases = releases
                self.assertEqual({1: "aberta"}, self.every_day(1, 1))
                self.assertIn(f"a release {self.tag}, a do catálogo publicado, não está no ar", self.gh.issues[1]["body"])

    def test_many_files_missing_do_not_make_a_long_message(self):
        self.assets.clear()
        catalog = json.loads(self.catalog.read_text(encoding="utf-8"))
        catalog["contract"]["files"] *= 14
        self.assertIn("carcara-GO.pmtiles", alert.release_outcome(self.gh, catalog)[1])
        self.assertIn("e outros 51", alert.release_outcome(self.gh, catalog)[1])

    def test_without_the_digest_the_size_is_what_can_be_compared(self):
        for asset in self.assets:
            asset["digest"] = None
        self.assertEqual({}, self.every_day(1, 1))
        self.assets[0]["size"] += 1
        self.assertEqual({1: "aberta"}, self.every_day(1, 1))

    def test_no_answer_from_github_is_not_a_broken_release(self):
        """O job fica vermelho e o dia seguinte confere de novo; a idade já foi conferida antes."""
        self.gh.release_error = (1, "HTTP 502: Bad Gateway (https://api.github.com/)")
        with self.assertRaises(alert.AlertError):
            self.watch(BUILT + timedelta(days=10))
        self.assertEqual(["Publicação parada"], self.titles())

    def test_without_a_readable_catalog_there_is_only_the_other_issue(self):
        self.gh.releases.clear()
        for text in ("{", "[]", '{"built_at": 5}'):
            with self.subTest(text):
                self.gh.issues.clear()
                self.catalog.write_text(text, encoding="utf-8")
                self.every_day(1, 1)
                self.assertEqual(["Publicação parada"], self.titles())

    def test_does_not_touch_the_generation_issue(self):
        other = self.gh.add("Geração falhando")
        self.every_day(1, 20)
        self.assertEqual([], self.gh.issues[other]["comments"])

    def test_the_last_commit_comes_from_git(self):
        moment = self.script.last_commit()
        self.assertTrue(moment is None or moment <= datetime.now(timezone.utc) + timedelta(days=1))
        with tempfile.TemporaryDirectory() as folder:
            self.assertIsNone(self.script.last_commit(Path(folder)))  # fora de um repositório
            git = ["git", "-C", folder, "-c", "user.name=teste", "-c", "user.email=teste@example.org"]
            subprocess.run([*git, "init", "-q"], check=True)
            subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "um"], check=True,
                           env={**os.environ, "GIT_COMMITTER_DATE": BUILT_AT})
            self.assertEqual(BUILT, self.script.last_commit(Path(folder)))


if __name__ == "__main__":
    unittest.main()
