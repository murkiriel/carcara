"""As travas da publicação e o fluxo inteiro, com `gh` e `git` falsos: NENHUM teste aqui publica nada."""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from carcara import catalog, config, publishing, quality  # noqa: E402
from tests.test_publishing_release import FakeGh  # noqa: E402

TAG = "2026-10-01-2b7e7669"
README = (f"# Projeto\n\n{catalog.SITUATION_START}\nNada.\n{catalog.SITUATION_END}\n\n"
          f"{catalog.START_MARKER}\nNenhuma geração.\n{catalog.END_MARKER}\n\nresto\n")


class World(unittest.TestCase):
    """Uma geração completa de mentira em disco (as 27 UFs com um byte ou dois cada), e um repositório de mentira."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dist = Path(self._tmp.name) / "dist"
        self.repo = Path(self._tmp.name) / "repo"
        self.dist.mkdir()
        self.repo.mkdir()
        (self.repo / "README.md").write_text(README, encoding="utf-8")
        self.cat = self.catalog_of(sorted(config.STATES))
        catalog.save(self.cat, self.dist / "catalogo.json")
        self.log = []

    def tearDown(self):
        self._tmp.cleanup()

    def entry(self, name, tiles=1000, light=None):
        path = self.dist / name
        path.write_bytes(name.encode() * 3)
        entry = {"file": name, "bytes": path.stat().st_size, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                 "tiles": tiles, "minzoom": 0, "maxzoom": 15}
        if light:
            entry["light"] = self.entry(light, tiles=300)
        return entry

    def catalog_of(self, states, build_id=TAG, timestamp="2026-10-01T08:53:09.033Z"):
        return {
            "schema": 1, "build_id": build_id, "built_at": "2026-10-01T17:30:00Z", "generator_commit": "abc1234",
            "tileset": {"name": "protomaps-basemap", "version": "4.15.2", "extensions": []},
            "source": {"kind": "protomaps-build", "timestamp": timestamp, "url": "u", "checksum": "c",
                       "osm_timestamp": "2026-10-01T04:00:00Z"},
            "tile_format": "mvt", "tile_compression": "gzip",
            "release_url": f"https://github.com/exemplo/mapa/releases/download/{build_id}/",
            "attribution": "© colaboradores do OpenStreetMap",
            "resources": {k: v for k, v in self.entry("carcara-recursos.tar.gz").items()
                          if k in ("file", "bytes", "sha256")},
            "base": self.entry("carcara-base.pmtiles"),
            "states": {state: {"name": config.STATES[state],
                               **self.entry(f"carcara-{state}.pmtiles", light=f"carcara-{state}-leve.pmtiles")}
                       for state in states},
        }

    def problems(self, cat=None, published=None, **options):
        return publishing.check(cat or self.cat, published, self.dist, log=self.log.append, **options)


class CheckTest(World):
    def test_a_complete_generation_can_be_published(self):
        self.assertEqual([], self.problems())

    def test_every_file_of_the_catalog_is_listed(self):
        names = [entry["file"] for entry in publishing.files(self.cat)]
        self.assertEqual(27 + 27 + 2, len(names))
        self.assertEqual(len(names), len(set(names)))
        for name in ("carcara-recursos.tar.gz", "carcara-base.pmtiles", "carcara-GO.pmtiles",
                     "carcara-GO-leve.pmtiles"):
            self.assertIn(name, names)

    def test_generation_that_fell_midway_is_not_published(self):
        (self.dist / config.IN_PROGRESS_MARKER).write_text("x")
        self.assertTrue(any("caiu no meio" in p for p in self.problems()))

    def test_partial_generation_is_not_published(self):
        partial = self.catalog_of(["DF", "GO"])
        problems = self.problems(cat=partial)
        self.assertEqual(1, len(problems), problems)
        self.assertIn("parcial", problems[0])
        self.assertIn("25", problems[0])

    def test_missing_file_blocks(self):
        (self.dist / "carcara-GO-leve.pmtiles").unlink()
        self.assertEqual(1, len(self.problems()))
        self.assertIn("carcara-GO-leve.pmtiles", self.problems()[0])

    def test_file_changed_after_the_catalog_blocks(self):
        (self.dist / "carcara-GO.pmtiles").write_bytes(b"x" * (self.cat["states"]["GO"]["bytes"]))
        problems = self.problems()
        self.assertEqual(1, len(problems), problems)
        self.assertIn("sha256", problems[0])

    def test_file_at_the_release_limit_blocks(self):
        with mock.patch.object(config, "MAX_ASSET_BYTES", 30):
            problems = self.problems()
        self.assertTrue(problems)
        self.assertTrue(all("limite" in p for p in problems))

    def test_catalog_of_another_schema_blocks(self):
        self.cat["schema"] = 2
        self.assertTrue(any("schema" in p for p in self.problems()))

    def test_catalog_of_another_tileset_version_blocks(self):
        self.cat["tileset"]["version"] = "5.0.0"
        self.assertTrue(any("5.0.0" in p for p in self.problems()))

    def test_build_id_out_of_format_blocks(self):
        # O build_id vira etiqueta de release, e a limpeza só reconhece o formato AAAA-MM-DD-xxxxxxxx.
        self.cat["build_id"] = "teste"
        self.assertTrue(any("build_id" in p for p in self.problems()))

    def test_drop_against_the_published_catalog_blocks(self):
        published = json.loads(json.dumps(self.cat))
        published["build_id"] = "2026-09-02-aaaaaaaa"
        published["source"]["timestamp"] = "2026-09-02T09:00:00.000Z"
        published["states"]["GO"]["tiles"] = 2000
        problems = self.problems(published=published)
        self.assertEqual(1, len(problems), problems)
        self.assertIn("carcara-GO.pmtiles", problems[0])
        self.assertEqual([], self.problems(published=published, accept_drop=True))
        self.assertTrue(any("--accept-drop" in line for line in self.log))

    def test_state_that_vanished_from_the_new_catalog_is_a_problem(self):
        published = json.loads(json.dumps(self.cat))
        published["build_id"] = "2026-09-02-aaaaaaaa"
        published["source"]["timestamp"] = "2026-09-02T09:00:00.000Z"
        del self.cat["states"]["AC"]
        problems = self.problems(published=published)
        self.assertTrue(any("AC" in p for p in problems), problems)

    def test_older_build_than_the_published_one_blocks(self):
        published = json.loads(json.dumps(self.cat))
        published["build_id"] = "2026-10-20-aaaaaaaa"
        published["source"]["timestamp"] = "2026-10-20T09:00:00.000Z"
        problems = self.problems(published=published)
        self.assertEqual(1, len(problems), problems)
        self.assertIn("mais antigo", problems[0])
        self.assertEqual([], self.problems(published=published, accept_older=True))


class FakeGit:
    def __init__(self, email="12345+alguem@users.noreply.github.com"):
        self.commands = []
        self.email = email
        self.fail = None  # a ação que sempre falha ("push", "pull"...)
        self.fail_at = set()  # {(ação, número da chamada)} que falham; a 1ª de "pull" e de "push" é a do ensaio
        self.branch = "main"

    def __call__(self, *args):
        self.commands.append(list(args))
        if args[0] == self.fail or (args[0], self.actions().count(args[0])) in self.fail_at:
            return 1, "", f"git {args[0]} recusado"
        if args[:2] == ("rev-parse", "--abbrev-ref"):
            return 0, self.branch + "\n", ""
        if args[:2] == ("config", "user.email"):
            return 0, self.email + "\n", ""
        return 0, "", ""

    def actions(self):
        return [c[0] for c in self.commands]


# O que o git faz numa publicação sem percalços: o ensaio do envio antes da release; o commit e o envio depois dela.
REHEARSAL = ["rev-parse", "pull", "push"]
DELIVERY = ["add", "commit", "pull", "push"]


class PublishGenerationBase(World):
    def setUp(self):
        super().setUp()
        self.gh = FakeGh()
        self.git = FakeGit()
        mock.patch.object(publishing, "RETRY_DELAY", 0).start()
        self.addCleanup(mock.patch.stopall)
        self.listing = []  # o que o `gh release list` devolve para a limpeza

        gh = self.gh

        def gh_with_list(args):
            if args[1] == "list":
                gh.commands.append(list(args))
                return 0, json.dumps(self.listing), ""
            if args[1] == "delete":
                gh.commands.append(list(args))
                self.listing = [r for r in self.listing if r["tagName"] != args[2]]
                return 0, "", ""
            return gh(args)
        self.call = gh_with_list

    def publish(self, commit=True, push=True, keep=3):
        return publishing.publish_generation(self.cat, self.dist, self.repo, self.call, self.git, commit=commit,
                                             push=push, keep=keep, log=self.log.append)


class PublishGenerationTest(PublishGenerationBase):
    def test_release_goes_up_with_every_file_and_is_published(self):
        self.publish()
        release = self.gh.releases[TAG]
        self.assertFalse(release["draft"])
        # os 56 do catálogo, o LICENCA-DADOS.txt, o próprio catálogo e o SHA256SUMS.txt
        self.assertEqual(59, len(release["assets"]))

    def test_the_catalog_goes_up_after_the_packages_and_is_the_one_of_the_repository(self):
        """É o que o contrato comum promete (docs/CATALOGO.md): quem guarda uma geração leva junto o índice dela, que a
        raiz do repositório troca toda semana."""
        self.publish()
        written = (self.repo / "catalogo.json").read_bytes()
        self.assertEqual((len(written), hashlib.sha256(written).hexdigest()),
                         self.gh.releases[TAG]["assets"]["catalogo.json"])
        self.assertEqual(["catalogo.json", "SHA256SUMS.txt"], self.gh.uploads()[-2:])

    def test_a_resumed_draft_does_not_keep_the_catalog_of_the_other_attempt(self):
        self.gh.fail_upload_of["catalogo.json"] = 3
        with self.assertRaises(publishing.GhError):
            self.publish()
        self.gh.releases[TAG]["assets"]["catalogo.json"] = (len((self.dist / "catalogo.json").read_bytes()), "0" * 64)
        self.gh.commands.clear()
        self.publish()
        # Os pacotes são os mesmos; o catálogo tem outra hora, e a lista de sha256 sobe depois dele.
        self.assertEqual(["catalogo.json", "SHA256SUMS.txt"], self.gh.uploads())
        self.assertFalse(self.gh.releases[TAG]["draft"])

    def test_license_file_goes_up_beside_the_packages(self):
        """Como no Andorinha: quem baixa só os arquivos da release recebe a licença e a atribuição."""
        self.publish()
        self.assertIn(publishing.LICENSE_FILE, self.gh.releases[TAG]["assets"])
        written = (self.dist / publishing.LICENSE_FILE).read_text(encoding="utf-8")
        self.assertEqual(publishing.license_text(self.cat), written)

    def test_license_file_is_not_in_the_catalog(self):
        """O catálogo e a conferência continuam só com os pacotes: quem lê o catálogo não vê o arquivo."""
        self.assertNotIn(publishing.LICENSE_FILE, [entry["file"] for entry in publishing.files(self.cat)])

    def test_license_says_who_to_credit_and_where_the_data_came_from(self):
        text = publishing.license_text(self.cat)
        for expected in (config.ATTRIBUTION, "ODbL", "CC BY 4.0", TAG, self.cat["source"]["url"],
                         self.cat["source"]["osm_timestamp"], "IBGE", "openstreetmap.org/copyright"):
            self.assertIn(expected, text)

    def test_license_carries_the_full_odbl_text(self):
        """Sozinho, sem o repositório: o texto inteiro da licença vai junto."""
        odbl = (config.REPO / "LICENSE").read_text(encoding="utf-8")
        self.assertIn(odbl.strip(), publishing.license_text(self.cat))

    def test_catalog_and_readme_only_change_after_the_release_is_public(self):
        seen = {}
        original = self.git.__call__

        def spy(*args):
            if args[0] == "add":
                seen["draft_when_committing"] = self.gh.releases[TAG]["draft"]
            return original(*args)
        publishing.publish_generation(self.cat, self.dist, self.repo, self.call, spy, commit=True, push=True, keep=3,
                                      log=self.log.append)
        self.assertFalse(seen["draft_when_committing"])
        self.assertEqual(TAG, json.loads((self.repo / "catalogo.json").read_text(encoding="utf-8"))["build_id"])
        readme = (self.repo / "README.md").read_text(encoding="utf-8")
        self.assertIn("carcara-GO-leve.pmtiles", readme)
        self.assertTrue(readme.startswith("# Projeto"))
        self.assertTrue(readme.endswith("resto\n"))

    def test_commit_has_only_the_catalog_and_the_readme(self):
        self.publish()
        self.assertEqual(REHEARSAL + DELIVERY, self.git.actions())
        self.assertEqual(["add", "catalogo.json", "README.md"], self.git.commands[3])
        commit = self.git.commands[4]
        self.assertEqual(["commit", "-m", f"Geração {TAG}", "--", "catalogo.json", "README.md"], commit)

    def test_the_branch_is_synced_before_the_push_and_the_push_comes_after(self):
        self.publish()
        self.assertEqual(["pull", "--rebase", "origin", "main"], self.git.commands[5])
        self.assertEqual(["push"], self.git.commands[6])
        self.assertIn("git pull --rebase origin main e git push", self.log)

    def test_the_push_is_rehearsed_before_anything_goes_up(self):
        """Sem permissão ou credencial para o push, o catálogo não teria como sair, e a release já estaria no ar."""
        rehearsed = []

        def gh(args):
            rehearsed.append(self.git.commands[-1])
            return self.call(args)
        publishing.publish_generation(self.cat, self.dist, self.repo, gh, self.git, commit=True, push=True, keep=3,
                                      log=self.log.append)
        self.assertEqual(["push", "--dry-run"], rehearsed[0])
        self.assertEqual(REHEARSAL, self.git.actions()[:3])

    def test_a_push_that_would_be_refused_stops_before_the_release(self):
        for action in ("pull", "push"):
            with self.subTest(action):
                self.git.fail = action
                with self.assertRaises(publishing.NotReady) as ctx:
                    self.publish()
                self.assertIn(f"git {action} recusado", str(ctx.exception))
                self.assertEqual({}, self.gh.releases)
                self.assertFalse((self.repo / "catalogo.json").exists())

    def test_the_rebase_follows_the_branch_that_is_checked_out(self):
        self.git.branch = "teste"
        self.publish()
        self.assertEqual(["pull", "--rebase", "origin", "teste"], self.git.commands[1])
        self.assertEqual(["pull", "--rebase", "origin", "teste"], self.git.commands[5])

    def test_a_refused_push_is_synced_again_and_tried_once_more(self):
        self.git.fail_at = {("push", 2)}
        self.publish()
        self.assertEqual(REHEARSAL + DELIVERY + ["pull", "push"], self.git.actions())
        self.assertTrue(any("::warning::" in line and "push recusado" in line for line in self.log), self.log)
        self.assertIn("list", [c[1] for c in self.gh.commands])  # com o push aceito, a limpeza das antigas segue

    def test_a_pull_that_fails_is_tried_again(self):
        """Com a release já no ar, uma queda de rede no pull deixava o catálogo na geração anterior."""
        self.git.fail_at = {("pull", 2), ("pull", 3)}
        self.publish()
        self.assertEqual(REHEARSAL + ["add", "commit", "pull", "rebase", "pull", "rebase", "pull", "push"],
                         self.git.actions())

    def test_three_refused_pushes_fail_and_nothing_is_pruned(self):
        self.git.fail_at = {("push", 2), ("push", 3), ("push", 4)}
        with self.assertRaises(publishing.GitError) as ctx:
            self.publish()
        self.assertIn("3 tentativas", str(ctx.exception))
        self.assertEqual(REHEARSAL + ["add", "commit"] + ["pull", "push"] * 3, self.git.actions())
        self.assertNotIn("list", [c[1] for c in self.gh.commands])

    def test_rebase_that_cannot_be_done_is_aborted_and_fails_without_pushing(self):
        self.git.fail_at = {("pull", 2), ("pull", 3), ("pull", 4)}
        with self.assertRaises(publishing.GitError) as ctx:
            self.publish()
        self.assertIn("pull --rebase", str(ctx.exception))
        self.assertEqual(REHEARSAL + ["add", "commit"] + ["pull", "rebase"] * 3, self.git.actions())
        self.assertEqual(["rebase", "--abort"], self.git.commands[-1])

    def test_a_failure_with_the_release_up_says_so_and_what_to_do(self):
        # É o que aparece no log do run que a issue aponta: sem isto, parece que nada foi publicado.
        for failures in ({("commit", 1)}, {("push", 2), ("push", 3), ("push", 4)}):
            with self.subTest(failures):
                self.git.commands.clear()
                self.git.fail_at = failures
                with self.assertRaises(publishing.GitError) as ctx:
                    self.publish()
                self.assertIn(f"a release {TAG} já está no ar", str(ctx.exception))
                self.assertIn("rode de novo", str(ctx.exception))

    def test_checkout_without_a_branch_stops_before_the_release(self):
        self.git.branch = "HEAD"
        with self.assertRaises(publishing.NotReady):
            self.publish()
        self.assertEqual({}, self.gh.releases)
        self.assertEqual(["rev-parse"], self.git.actions())

    def test_readme_without_the_markers_stops_before_the_release(self):
        """O README é gravado depois de a release ir ao ar: sem conferir antes, um marcador apagado à mão publicaria uma
        release nova por dia, cada uma sem catálogo que apontasse para ela."""
        (self.repo / "README.md").write_text("# Projeto\n\nsem as tabelas\n", encoding="utf-8")
        with self.assertRaises(publishing.NotReady) as ctx:
            self.publish()
        self.assertIn("README", str(ctx.exception))
        self.assertEqual({}, self.gh.releases)
        self.assertFalse((self.repo / "catalogo.json").exists())
        self.assertNotIn("add", self.git.actions())

    def test_release_already_public_and_equal_goes_straight_to_the_catalog(self):
        # A publicação que caiu entre a release e o push do catálogo: o disparo seguinte gera de novo, e a release
        # (publicada, igual) é aproveitada em vez de recusada.
        self.publish(commit=False, push=False)
        self.gh.commands.clear()
        self.log.clear()
        (self.repo / "catalogo.json").unlink()
        self.cat["built_at"] = "2026-10-01T23:40:00Z"  # gerada de novo do mesmo build: só a hora muda
        self.publish()
        self.assertEqual([], [c for c in self.gh.commands if c[1] in ("create", "upload", "edit")])  # nada mexido
        self.assertTrue(any("já estava publicada" in line for line in self.log), self.log)
        self.assertEqual(TAG, json.loads((self.repo / "catalogo.json").read_text(encoding="utf-8"))["build_id"])
        self.assertEqual(REHEARSAL + DELIVERY, self.git.actions())

    def test_release_already_public_but_different_is_still_refused(self):
        self.publish(commit=False, push=False)
        self.gh.releases[TAG]["assets"]["carcara-GO.pmtiles"] = (7, "0" * 64)
        self.git.commands.clear()
        (self.repo / "catalogo.json").unlink()
        with self.assertRaises(publishing.ReleaseAlreadyPublished) as ctx:
            self.publish()
        self.assertIn("carcara-GO.pmtiles", str(ctx.exception))
        self.assertFalse((self.repo / "catalogo.json").exists())
        self.assertEqual(REHEARSAL, self.git.actions())

    def test_failed_release_leaves_the_repository_untouched(self):
        self.gh.fail_upload_of["carcara-MG.pmtiles"] = 3
        with self.assertRaises(publishing.GhError):
            self.publish()
        self.assertFalse((self.repo / "catalogo.json").exists())
        self.assertEqual(README, (self.repo / "README.md").read_text(encoding="utf-8"))
        self.assertEqual(REHEARSAL, self.git.actions())

    def test_without_commit_the_files_are_written_and_git_is_not_called(self):
        self.publish(commit=False, push=False)
        self.assertTrue((self.repo / "catalogo.json").exists())
        self.assertEqual([], self.git.commands)

    def test_old_releases_are_pruned_only_after_the_push(self):
        old = ["2026-06-05-aaaaaaaa", "2026-07-04-bbbbbbbb", "2026-08-02-cccccccc"]
        self.listing = [{"tagName": t, "isDraft": False, "publishedAt": f"{t[:10]}T07:40:00Z"} for t in old + [TAG]]
        self.publish()
        deletes = [c[2] for c in self.gh.commands if c[1] == "delete"]
        self.assertEqual(["2026-06-05-aaaaaaaa"], deletes)
        position = [c[1] for c in self.gh.commands].index("delete")
        self.assertEqual("list", self.gh.commands[position - 1][1])
        self.assertIn("push", self.git.actions())

    def test_no_pruning_without_push(self):
        self.listing = [{"tagName": t, "isDraft": False, "publishedAt": "x"} for t in
                        ("2026-06-05-aaaaaaaa", "2026-07-04-bbbbbbbb", "2026-08-02-cccccccc", TAG)]
        self.publish(commit=True, push=False)
        self.assertEqual(["add", "commit"], self.git.actions())  # sem --push, nada é enviado
        self.assertNotIn("delete", [c[1] for c in self.gh.commands])
        self.assertNotIn("list", [c[1] for c in self.gh.commands])

    def test_pruning_failure_is_a_warning_not_a_failure(self):
        self.listing = "isto não é uma lista"
        self.publish()
        self.assertTrue(any("releases antigas não apagadas" in line for line in self.log), self.log)
        self.assertFalse(self.gh.releases[TAG]["draft"])

    def test_git_failure_is_raised_with_what_git_said(self):
        self.git.fail_at = {("push", 2), ("push", 3), ("push", 4)}
        with self.assertRaises(publishing.GitError) as ctx:
            self.publish()
        self.assertIn("git push recusado", str(ctx.exception))
        self.assertNotIn("delete", [c[1] for c in self.gh.commands])  # sem push, o catálogo publicado não mudou

    def test_release_notes_credit_the_data(self):
        self.publish()
        create = next(c for c in self.gh.commands if c[1] == "create")
        notes = create[create.index("--notes") + 1]
        self.assertIn("OpenStreetMap", notes)
        self.assertIn("4.15.2", notes)
        self.assertIn(f"Carcará {TAG}", create[create.index("--title") + 1])


class ExtrasTest(PublishGenerationBase):
    """O SHA256SUMS.txt, o "o que mudou" da release e a tabela de docs/QUALIDADE.md."""

    OLD = "2026-09-24-aaaaaaaa"
    QUALITY = f"# Qualidade\n\n{quality.START}\nNada.\n{quality.END}\n\nresto\n"

    def published_before(self):
        """Uma geração anterior no catalogo.json do repositório: GO era menor."""
        previous = json.loads(json.dumps(self.cat))
        previous["build_id"] = self.OLD
        previous["source"]["osm_timestamp"] = "2026-09-24T04:00:00Z"
        previous["resources"]["sha256"] = "0" * 64
        previous["states"]["GO"]["bytes"] //= 2
        catalog.save(previous, self.repo / "catalogo.json")

    def notes(self):
        create = next(c for c in self.gh.commands if c[1] == "create")
        return create[create.index("--notes") + 1]

    def quality_file(self, text=None):
        path = self.repo / "docs" / "QUALIDADE.md"
        path.parent.mkdir(exist_ok=True)
        path.write_text(text or self.QUALITY, encoding="utf-8")
        return path

    def test_the_checksum_list_covers_everything_the_release_has(self):
        self.publish()
        assets = self.gh.releases[TAG]["assets"]
        lines = (self.dist / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()
        listed = {name: digest for digest, name in (line.split("  ") for line in lines)}
        self.assertEqual({name: digest for name, (_, digest) in assets.items() if name != "SHA256SUMS.txt"}, listed)

    @unittest.skipIf(shutil.which("sha256sum") is None, "sem o sha256sum")
    def test_sha256sum_accepts_the_list(self):
        """O comando que o SECURITY.md manda rodar, numa pasta só com alguns dos arquivos."""
        self.publish()
        folder = Path(self._tmp.name) / "baixado"
        folder.mkdir()
        for name in ("carcara-DF.pmtiles", "SHA256SUMS.txt"):
            shutil.copy(self.dist / name, folder / name)
        done = subprocess.run(["sha256sum", "-c", "--ignore-missing", "SHA256SUMS.txt"], cwd=folder,
                              capture_output=True, text=True, env={**os.environ, "LC_ALL": "C"})
        self.assertEqual((0, "carcara-DF.pmtiles: OK\n"), (done.returncode, done.stdout), done.stderr)

    def test_release_notes_say_what_changed_since_the_previous_one(self):
        self.published_before()
        self.publish()
        notes = self.notes()
        for expected in (f"Desde a geração {self.OLD}:", "de 2026-09-24 para 2026-10-01", "GO +", "mudaram",
                         "OpenStreetMap"):
            self.assertIn(expected, notes)

    def test_first_generation_has_no_change_lines(self):
        self.publish()
        self.assertNotIn("Desde a geração", self.notes())

    def test_a_previous_catalog_that_cannot_be_compared_does_not_stop_the_publication(self):
        for broken in ("{", '{"build_id": "2026-09-24-aaaaaaaa"}', "[]"):
            self.setUp()
            (self.repo / "catalogo.json").write_text(broken, encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                self.publish()
            self.assertNotIn("Desde a geração", self.notes(), broken)
            self.assertFalse(self.gh.releases[TAG]["draft"], broken)

    def test_the_quality_table_is_rewritten_and_goes_in_the_same_commit(self):
        self.published_before()
        path = self.quality_file()
        self.publish()
        text = path.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# Qualidade") and text.endswith("resto\n"))
        self.assertIn(TAG, text)
        self.assertIn(self.OLD, text)
        self.assertIn("+100,0%", text)  # o pacote de GO dobrou
        self.assertIn(["add", "catalogo.json", "README.md", "docs/QUALIDADE.md"], self.git.commands)
        commit = next(c for c in self.git.commands if c[0] == "commit")
        self.assertEqual(["--", "catalogo.json", "README.md", "docs/QUALIDADE.md"], commit[-4:])

    def test_a_quality_file_without_the_markers_is_only_a_warning(self):
        path = self.quality_file("# sem a tabela\n")
        self.publish()
        self.assertEqual("# sem a tabela\n", path.read_text(encoding="utf-8"))
        self.assertTrue(any(line.startswith("::warning::docs/QUALIDADE.md") for line in self.log), self.log)
        self.assertIn(["add", "catalogo.json", "README.md"], self.git.commands)
        self.assertFalse(self.gh.releases[TAG]["draft"])

    def test_the_file_of_the_repository_takes_the_table(self):
        text = (config.REPO / publishing.QUALITY_FILE).read_text(encoding="utf-8")
        rendered = quality.render(text, self.cat)
        self.assertIn("| Acre (AC) |", rendered)
        self.assertIn(f"**{TAG}**", rendered)


@unittest.skipIf(shutil.which("git") is None, "sem o git")
class RealGitTest(World):
    """O commit do catálogo com o `git` de verdade, no arranjo do GitHub Actions: um checkout raso da ponta do `main` e um
    commit de outra pessoa que entra enquanto a geração roda."""

    def setUp(self):
        super().setUp()
        mock.patch.object(publishing, "RETRY_DELAY", 0).start()
        self.addCleanup(mock.patch.stopall)
        folder = Path(self._tmp.name)
        # Nada da configuração de quem roda os testes entra aqui.
        self.env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "LC_ALL": "C"}
        for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
            self.env.pop(name, None)
        self.origin, self.person, self.robot = folder / "origem.git", folder / "pessoa", folder / "robo"
        self.git(folder, "init", "-q", "--bare", "-b", "main", str(self.origin))
        self.git(folder, "clone", "-q", self.origin.as_uri(), str(self.person))
        self.git(self.person, "checkout", "-q", "-B", "main")
        self.commit(self.person, "README.md", README, "começo")
        self.commit(self.person, "LICENSE", "licença", "licença")
        self.git(self.person, "push", "-q", "-u", "origin", "main")
        self.git(folder, "clone", "-q", "--depth", "1", self.origin.as_uri(), str(self.robot))

    def git(self, folder, *args):
        code, output, error = self.run_git(folder, *args)
        self.assertEqual(0, code, f"git {args}: {error}")
        return output

    def run_git(self, folder, *args):
        identity = ["-c", "user.name=alguem", "-c", "user.email=12345+alguem@users.noreply.github.com"]
        done = subprocess.run(["git", "-C", str(folder), *identity, *args], capture_output=True, text=True,
                              encoding="utf-8", env=self.env)
        return done.returncode, done.stdout, done.stderr

    def commit(self, folder, name, text, message):
        (folder / name).write_text(text, encoding="utf-8")
        self.git(folder, "add", name)
        self.git(folder, "commit", "-q", "-m", message)

    def publish(self, meanwhile=None):
        """A publicação; `meanwhile` roda enquanto a release sobe, depois do ensaio do envio."""
        gh = FakeGh()

        def with_company(args):
            if args[1] == "create" and meanwhile:
                meanwhile()
            return gh(args)
        publishing.publish_generation(self.cat, self.dist, self.robot, with_company,
                                      lambda *args: self.run_git(self.robot, *args), commit=True, push=True, keep=0,
                                      log=self.log.append)

    def person_pushes(self, text, message):
        self.commit(self.person, "README.md", text, message)
        self.git(self.person, "push", "-q")

    def published(self, name):
        return self.git(self.origin, "show", f"main:{name}")

    def test_a_commit_that_entered_meanwhile_is_kept(self):
        self.publish(lambda: self.person_pushes(README.replace("resto", "resto novo"), "texto"))
        self.assertEqual(f"Geração {TAG}\ntexto\nlicença\ncomeço\n", self.git(self.origin, "log", "--format=%s", "main"))
        self.assertEqual(TAG, json.loads(self.published("catalogo.json"))["build_id"])
        self.assertIn("carcara-GO-leve.pmtiles", self.published("README.md"))
        self.assertTrue(self.published("README.md").endswith("resto novo\n"))

    def test_a_commit_that_entered_during_the_generation_is_seen_before_the_release(self):
        # O README da ponta, e não o do checkout: uma tabela mexida à mão durante a geração nem chega a dar conflito.
        self.person_pushes(README.replace("Nenhuma geração.", "Escrito à mão."), "tabela à mão")
        self.publish()
        self.assertIn("carcara-GO-leve.pmtiles", self.published("README.md"))
        self.assertNotIn("Escrito à mão.", self.published("README.md"))

    def test_markers_removed_during_the_generation_stop_before_the_release(self):
        self.person_pushes("# Projeto\n", "sem tabelas")
        with self.assertRaises(publishing.NotReady):
            self.publish(lambda: self.fail("a release não podia ter sido criada"))

    def test_a_conflict_fails_without_leaving_the_checkout_in_the_middle(self):
        with self.assertRaises(publishing.GitError) as ctx:
            self.publish(lambda: self.person_pushes(README.replace("Nenhuma geração.", "Escrito à mão."), "à mão"))
        self.assertIn("já está no ar", str(ctx.exception))
        self.assertIn("Escrito à mão.", self.published("README.md"))
        self.assertEqual("", self.git(self.robot, "status", "--porcelain"))
        self.assertEqual("main", self.git(self.robot, "rev-parse", "--abbrev-ref", "HEAD").strip())


class CommandLineTest(World):
    """scripts/publish.py, com o `gh` e o `git` falsos."""

    def setUp(self):
        super().setUp()
        spec = importlib.util.spec_from_file_location("publish_script", config.GENERATOR_DIR / "scripts" / "publish.py")
        self.script = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.script)
        self.gh, self.git = FakeGh(), FakeGit()
        for target, name, value in ((config, "DIST", self.dist), (config, "REPO", self.repo),
                                    (publishing, "gh_real", self.gh), (publishing, "git_real", self.git),
                                    (publishing, "RETRY_DELAY", 0)):
            mock.patch.object(target, name, value).start()
        self.addCleanup(mock.patch.stopall)

    def run_script(self, *args):
        output, errors = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "argv", ["publish.py", *args]), contextlib.redirect_stdout(output), \
                contextlib.redirect_stderr(errors):
            code = self.script.main()
        return code, output.getvalue(), errors.getvalue()

    def test_a_readme_that_cannot_be_written_is_explained_and_nothing_goes_up(self):
        (self.repo / "README.md").write_text("# Projeto\n", encoding="utf-8")
        (self.repo / "LICENSE").write_text("ODbL", encoding="utf-8")
        code, _, errors = self.run_script("--release", "--commit", "--push")
        self.assertEqual(1, code)
        self.assertIn("Publicação interrompida: o README", errors)
        self.assertEqual({}, self.gh.releases)

    def test_only_checks_without_the_release_option(self):
        code, output, _ = self.run_script()
        self.assertEqual(0, code)
        self.assertIn("Nada publicado", output)
        self.assertEqual([], self.gh.commands)


class IdentityTest(unittest.TestCase):
    def test_personal_address_blocks_the_commit(self):
        git = FakeGit(email="alguem@exemplo.com")
        self.assertIsNotNone(publishing.commit_identity_problem(git))

    def test_anonymous_address_passes(self):
        self.assertIsNone(publishing.commit_identity_problem(FakeGit()))


if __name__ == "__main__":
    unittest.main()
