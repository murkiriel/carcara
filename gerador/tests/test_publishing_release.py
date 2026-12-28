"""Publicação da release com um `gh` falso em memória: NENHUM teste aqui chama o GitHub nem o programa gh."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from carcara import config, publishing  # noqa: E402

TAG = "2026-10-01-2b7e7669"


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class FakeGh:
    """Imita as respostas do `gh release ...` usadas pela publicação. `fail_upload_of`: {arquivo: quantas vezes o envio
    dele ainda falha}, como uma conexão que cai no meio. `fail_at`: {(ação, número da chamada)} que respondem com um
    erro do servidor. `corrupt_upload_of`: nomes que sobem com o tamanho certo e o conteúdo errado. `without_digest`: o
    GitHub não informa o sha256 dos arquivos."""

    def __init__(self):
        self.releases = {}  # tag -> {"draft": bool, "assets": {nome: (tamanho, sha256)}}
        self.commands = []
        self.fail_upload_of = {}
        self.fail_at = set()
        self.corrupt_upload_of = set()
        self.without_digest = False
        self.fixed_error = None  # (código, stderr) devolvido para qualquer comando

    def __call__(self, args):
        self.commands.append(list(args))
        if self.fixed_error:
            return self.fixed_error[0], "", self.fixed_error[1]
        action, tag = args[1], args[2]
        if (action, self.actions().count(action)) in self.fail_at:
            return 1, "", "HTTP 502: Bad Gateway (https://api.github.com/)"
        rel = self.releases.get(tag)
        if action == "view":
            if rel is None:
                return 1, "", "release not found"
            assets = [{"name": name, "size": size, **({} if self.without_digest else {"digest": f"sha256:{digest}"})}
                      for name, (size, digest) in rel["assets"].items()]
            return 0, json.dumps({"isDraft": rel["draft"], "assets": assets}), ""
        if action == "create":
            self.releases[tag] = {"draft": "--draft" in args, "assets": {}}
            return 0, "", ""
        if action == "upload":
            path = Path(args[3])
            if self.fail_upload_of.get(path.name):
                self.fail_upload_of[path.name] -= 1
                return 1, "", f"upload of {path.name} failed: connection reset"
            if path.name in rel["assets"] and "--clobber" not in args:
                return 1, "", f"asset {path.name} already exists"
            digest = "0" * 64 if path.name in self.corrupt_upload_of else sha256_of(path)
            self.corrupt_upload_of.discard(path.name)
            rel["assets"][path.name] = (path.stat().st_size, digest)
            return 0, "", ""
        if action == "edit":
            rel["draft"] = False
            return 0, "", ""
        return 1, "", f"comando inesperado: {args}"

    def actions(self):
        return [c[1] for c in self.commands]

    def uploads(self):
        return [Path(c[3]).name for c in self.commands if c[1] == "upload"]


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        folder = Path(self._tmp.name)
        self.files = []
        for name, size in (("carcara-base.pmtiles", 300), ("carcara-DF.pmtiles", 200), ("carcara-DF-leve.pmtiles", 100)):
            (folder / name).write_bytes(name.encode() * size)
            self.files.append((folder / name, sha256_of(folder / name)))
        self.gh = FakeGh()
        mock.patch.object(publishing, "RETRY_DELAY", 0).start()
        self.addCleanup(mock.patch.stopall)

    def tearDown(self):
        self._tmp.cleanup()

    def publish(self):
        return publishing.publish_release(self.gh, TAG, self.files, "Carcará", "notas")

    def expected_assets(self):
        return {path.name: (path.stat().st_size, digest) for path, digest in self.files}

    def test_publishes_from_scratch_as_draft_then_publishes(self):
        self.publish()
        rel = self.gh.releases[TAG]
        self.assertFalse(rel["draft"])
        self.assertEqual(self.expected_assets(), rel["assets"])
        actions = [c[1] for c in self.gh.commands]
        self.assertEqual("create", actions[1])
        self.assertIn("--draft", self.gh.commands[1])
        self.assertEqual("edit", actions[-1])  # publicar é a última coisa

    def test_interrupted_upload_is_resumed(self):
        self.gh.fail_upload_of["carcara-DF.pmtiles"] = 3
        with self.assertRaises(publishing.GhError):
            self.publish()
        rel = self.gh.releases[TAG]
        self.assertTrue(rel["draft"])  # nada foi publicado pela metade
        self.gh.commands.clear()
        self.publish()  # rodar de novo retoma em vez de recusar
        self.assertFalse(rel["draft"])
        self.assertEqual(3, len(rel["assets"]))
        self.assertNotIn("carcara-base.pmtiles", self.gh.uploads())  # o que já tinha subido não sobe de novo

    def test_an_upload_that_fails_is_tried_again(self):
        """São uns 10 minutos e 58 envios: um que cai não pode jogar fora a geração inteira."""
        self.gh.fail_upload_of["carcara-DF.pmtiles"] = 2
        self.publish()
        self.assertFalse(self.gh.releases[TAG]["draft"])
        self.assertEqual(self.expected_assets(), self.gh.releases[TAG]["assets"])
        tries = [c for c in self.gh.commands if c[1] == "upload" and c[3].endswith("carcara-DF.pmtiles")]
        # O envio que caiu pode ter deixado o arquivo pela metade na release: a nova tentativa o substitui.
        self.assertEqual([True, True, True], ["--clobber" in c for c in tries])

    def test_reading_and_publishing_the_release_are_tried_again_too(self):
        # A 2ª leitura é a conferência depois de tudo no ar; sem outra tentativa, 6 GB enviados ficariam em rascunho.
        self.gh.fail_at = {("view", 1), ("view", 3), ("edit", 1)}
        self.publish()
        self.assertFalse(self.gh.releases[TAG]["draft"])

    def test_creating_the_release_is_not_tried_again(self):
        # Se a resposta se perdeu, a release foi criada: criar de novo deixaria dois rascunhos com a mesma etiqueta.
        self.gh.fail_at = {("create", 1)}
        with self.assertRaises(publishing.GhError):
            self.publish()
        self.assertEqual(["view", "create"], self.gh.actions())

    def test_asset_with_wrong_size_is_reuploaded(self):
        self.gh.releases[TAG] = {"draft": True, "assets": {"carcara-base.pmtiles": (7, "0" * 64)}}
        self.publish()
        self.assertEqual(self.expected_assets()["carcara-base.pmtiles"],
                         self.gh.releases[TAG]["assets"]["carcara-base.pmtiles"])
        reupload = [c for c in self.gh.commands if c[1] == "upload" and c[3].endswith("carcara-base.pmtiles")]
        self.assertIn("--clobber", reupload[0])

    def test_asset_with_the_right_size_and_wrong_content_is_reuploaded(self):
        size = self.files[0][0].stat().st_size
        self.gh.releases[TAG] = {"draft": True, "assets": {"carcara-base.pmtiles": (size, "0" * 64)}}
        self.publish()
        self.assertEqual(["carcara-base.pmtiles", "carcara-DF.pmtiles", "carcara-DF-leve.pmtiles"], self.gh.uploads())
        self.assertFalse(self.gh.releases[TAG]["draft"])

    def test_upload_that_arrives_corrupted_keeps_the_release_a_draft(self):
        # O tamanho bate, o sha256 não: a release não pode ser publicada com esse arquivo.
        self.gh.corrupt_upload_of.add("carcara-DF.pmtiles")
        with self.assertRaises(publishing.GhError) as ctx:
            self.publish()
        self.assertIn("carcara-DF.pmtiles", str(ctx.exception))
        self.assertTrue(self.gh.releases[TAG]["draft"])
        self.assertNotIn("edit", [c[1] for c in self.gh.commands])

    def test_release_without_checksums_is_not_published(self):
        # Sem o sha256 informado pelo GitHub não há como conferir o que subiu: melhor não publicar.
        self.gh.without_digest = True
        with self.assertRaises(publishing.GhError) as ctx:
            self.publish()
        self.assertIn("sha256", str(ctx.exception))
        self.assertTrue(self.gh.releases[TAG]["draft"])

    def test_already_published_release_with_other_files_is_blocked(self):
        self.gh.releases[TAG] = {"draft": False, "assets": {}}
        with self.assertRaises(publishing.ReleaseAlreadyPublished) as ctx:
            self.publish()
        self.assertIn("carcara-base.pmtiles", str(ctx.exception))
        self.assertEqual(["view"], [c[1] for c in self.gh.commands])

    def test_already_published_release_with_one_file_changed_is_blocked(self):
        self.publish()
        self.gh.releases[TAG]["assets"]["carcara-DF.pmtiles"] = (7, "0" * 64)
        self.gh.commands.clear()
        with self.assertRaises(publishing.ReleaseAlreadyPublished) as ctx:
            self.publish()
        self.assertIn("carcara-DF.pmtiles", str(ctx.exception))
        self.assertEqual(["view"], [c[1] for c in self.gh.commands])

    def test_already_published_release_with_the_same_files_is_accepted_and_untouched(self):
        self.assertFalse(self.publish())  # a primeira vez publica
        self.gh.commands.clear()
        self.assertTrue(self.publish())  # a segunda reconhece e não mexe em nada
        self.assertEqual(["view"], [c[1] for c in self.gh.commands])

    def test_already_published_release_without_checksums_is_not_trusted(self):
        self.publish()
        self.gh.without_digest = True
        with self.assertRaises(publishing.ReleaseAlreadyPublished):
            self.publish()

    def test_already_published_release_with_an_extra_file_is_still_equal(self):
        self.publish()
        self.gh.releases[TAG]["assets"]["LEIAME.txt"] = (3, "a" * 64)
        self.assertTrue(self.publish())

    def test_gh_error_shows_command_and_stderr(self):
        self.gh.fixed_error = (1, "HTTP 401: Bad credentials")
        with self.assertRaises(publishing.GhError) as ctx:
            self.publish()
        message = str(ctx.exception)
        self.assertIn("Bad credentials", message)
        self.assertIn("release view", message)

    def test_no_login_is_not_mistaken_for_missing_release(self):
        self.gh.fixed_error = (1, "HTTP 401: Bad credentials")
        with self.assertRaises(publishing.GhError):
            publishing.release_state(self.gh, TAG)
        self.assertEqual(1, len(self.gh.commands))  # não tentou criar nada


class RealCommandsTest(unittest.TestCase):
    """O `gh` e o `git` de verdade têm limite de tempo: uma conexão parada não segura a publicação até o fim do job."""

    def test_a_command_that_does_not_end_is_a_failure_with_the_reason(self):
        for real, arguments, limit in ((lambda: publishing.gh_real(["release", "upload", TAG, "x"]), "release upload",
                                        config.UPLOAD_TIMEOUT),
                                       (lambda: publishing.git_real("push"), "push", config.TOOL_TIMEOUT)):
            expired = subprocess.TimeoutExpired(["x"], limit)
            with mock.patch.object(subprocess, "run", side_effect=expired) as run:
                code, _, error = real()
            self.assertEqual(limit, run.call_args.kwargs["timeout"])
            self.assertNotEqual(0, code)
            self.assertIn(f"{limit // 60} minutos", error)
            self.assertIn(arguments, " ".join(run.call_args.args[0]))


class RulesTest(unittest.TestCase):
    def test_anonymous_identity(self):
        self.assertIsNone(publishing.identity_problem("12345+alguem@users.noreply.github.com"))
        self.assertIsNotNone(publishing.identity_problem("alguem@exemplo.com"))
        self.assertIsNotNone(publishing.identity_problem(""))

    def test_older_generation_is_blocked(self):
        def cat(build_id, timestamp):
            return {"build_id": build_id, "source": {"timestamp": timestamp}}
        published = cat("2026-10-01-aaaaaaaa", "2026-10-01T08:53:09.033Z")
        older = cat("2026-09-30-bbbbbbbb", "2026-09-30T08:58:27.530Z")
        newer = cat("2026-10-30-cccccccc", "2026-10-30T09:00:00.000Z")
        self.assertEqual(1, len(publishing.older_generation(published, older)))
        self.assertEqual([], publishing.older_generation(published, newer))
        self.assertEqual([], publishing.older_generation(None, older))

    def test_inconsistent_flags(self):
        self.assertIsNone(publishing.flags_problem(release=False, commit=False, push=False))
        self.assertIsNone(publishing.flags_problem(release=True, commit=True, push=True))
        self.assertIsNotNone(publishing.flags_problem(release=False, commit=True, push=False))
        self.assertIsNotNone(publishing.flags_problem(release=True, commit=False, push=True))


if __name__ == "__main__":
    unittest.main()
