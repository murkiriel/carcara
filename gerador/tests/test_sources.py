import hashlib
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from carcara import config, extraction, net, sources  # noqa: E402
from carcara.util import file_hash  # noqa: E402
from tests.fake_server import FakeServer  # noqa: E402


def fake_mesh(exclude=()) -> bytes:
    """GeoJSON no formato da API de malhas do IBGE: uma feição por UF, código em `codarea`."""
    features = [{"type": "Feature", "properties": {"codarea": code},
                 "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}}
                for code in config.IBGE_STATE_CODES if code not in exclude]
    return json.dumps({"type": "FeatureCollection", "features": features}).encode()


BUILD = {"key": "20261001.pmtiles", "url": "https://exemplo.invalid/20261001.pmtiles", "size": 1,
         "b3sum": "2b7e7669" + "0" * 56, "uploaded": "2026-10-01T08:53:09.033Z", "version": "4.15.2"}


class BuildAgeTest(unittest.TestCase):
    """sources.check_build_age: com o relógio injetado, nunca o de verdade."""

    def check(self, now, build=BUILD):
        sources.check_build_age(build, now)

    def test_fresh_build_passes(self):
        self.check(datetime(2026, 10, 1, 20, 0, tzinfo=timezone.utc))

    def test_limit_is_in_the_config(self):
        self.assertEqual(4, config.MAX_BUILD_AGE_DAYS)

    def test_build_just_inside_the_limit_passes(self):
        self.check(datetime(2026, 10, 5, 8, 53, tzinfo=timezone.utc))  # 3 dias, 23 h e 59 min

    def test_old_build_fails_saying_the_date_and_asking_about_protomaps(self):
        with self.assertRaises(RuntimeError) as ctx:
            self.check(datetime(2026, 10, 6, 9, 0, tzinfo=timezone.utc))
        self.assertIn("o build mais novo da Protomaps é de 2026-10-01", str(ctx.exception))
        self.assertIn("a Protomaps parou?", str(ctx.exception))

    def test_unreadable_date_fails(self):
        with self.assertRaises(RuntimeError):
            self.check(datetime(2026, 10, 2, tzinfo=timezone.utc), dict(BUILD, uploaded="ontem"))

    def test_build_from_the_future_fails(self):
        """Uma data adiantada no índice viraria o build mais novo até ela chegar, e, publicada, barraria as gerações
        seguintes como mais antigas que ela."""
        with self.assertRaises(RuntimeError) as ctx:
            self.check(datetime(2026, 9, 30, 9, 0, tzinfo=timezone.utc))
        self.assertIn("futuro", str(ctx.exception))

    def test_a_clock_a_little_behind_is_not_the_future(self):
        self.check(datetime(2026, 10, 1, 8, 30, tzinfo=timezone.utc))

    def test_without_the_injected_clock_the_real_one_is_used(self):
        with self.assertRaises(RuntimeError):  # 2026-10-01 já é velho para o relógio de verdade
            sources.check_build_age(BUILD)


def build_metadata(**fields):
    """O que interessa dos metadados de um build de verdade."""
    metadata = {"version": "4.15.2", "planetiler:osm:osmosisreplicationtime": "2026-10-01T04:00:00Z",
                "vector_layers": [{"id": layer, "minzoom": 0, "maxzoom": 15} for layer in config.SCHEMA_LAYERS]}
    metadata.update(fields)
    return {key: value for key, value in metadata.items() if value is not None}


class BuildContentsTest(unittest.TestCase):
    """sources.check_build_contents: o que o arquivo do build diz dele, antes de baixar os 5 GB. O índice só traz a data
    em que o arquivo subiu."""

    now = datetime(2026, 10, 2, 9, 0, tzinfo=timezone.utc)

    def setUp(self):
        self.metadata = mock.patch.object(extraction, "metadata", return_value=build_metadata()).start()
        mock.patch.object(sources, "RETRY_DELAY", 0).start()
        self.addCleanup(mock.patch.stopall)

    def check(self, **fields):
        if fields:
            self.metadata.return_value = build_metadata(**fields)
        return sources.check_build_contents(BUILD, self.now)

    def assertRefused(self, *fragments, **fields):
        with self.assertRaises(RuntimeError) as ctx:
            self.check(**fields)
        for fragment in fragments:
            self.assertIn(fragment, str(ctx.exception))

    def test_gives_the_date_of_the_data(self):
        self.assertEqual("2026-10-01T04:00:00Z", self.check())
        self.metadata.assert_called_once_with(BUILD["url"])

    def test_fresh_build_with_old_data_is_refused(self):
        """O build subiu ontem, mas com o planeta de um mês atrás: seria "dados velhos com a data de hoje"."""
        self.assertRefused("2026-09-01", "OpenStreetMap",
                           **{"planetiler:osm:osmosisreplicationtime": "2026-09-01T04:00:00Z"})

    def test_data_as_old_as_the_oldest_accepted_build_passes(self):
        # Um build no limite de 4 dias traz dados de umas 5 horas antes dele.
        self.assertEqual(config.MAX_BUILD_AGE_DAYS + 1, config.MAX_OSM_AGE_DAYS)
        self.assertEqual("2026-09-28T04:00:00Z",
                         self.check(**{"planetiler:osm:osmosisreplicationtime": "2026-09-28T04:00:00Z"}))

    def test_without_the_date_of_the_data_it_is_refused(self):
        # A release, o README e o contrato publicariam a data em branco.
        for value in (None, "", "ontem", "2026-10-01"):
            self.assertRefused("data", **{"planetiler:osm:osmosisreplicationtime": value})

    def test_data_from_the_future_is_refused(self):
        self.assertRefused("futuro", **{"planetiler:osm:osmosisreplicationtime": "2026-10-09T04:00:00Z"})

    def test_version_other_than_the_one_in_the_index_is_refused(self):
        self.assertRefused("4.15.2", "4.14.0", version="4.14.0")

    def test_build_without_a_layer_of_the_schema_is_refused(self):
        layers = [layer for layer in build_metadata()["vector_layers"] if layer["id"] not in ("pois", "water")]
        self.assertRefused("pois", "water", vector_layers=layers)
        self.assertRefused("roads", vector_layers=None)

    def test_a_new_layer_is_not_a_problem(self):
        self.check(vector_layers=[*build_metadata()["vector_layers"], {"id": "transit"}])

    def test_network_failure_is_tried_again(self):
        self.metadata.side_effect = [RuntimeError("EOF"), build_metadata()]
        self.assertEqual("2026-10-01T04:00:00Z", self.check())

    def test_three_network_failures_stop(self):
        self.metadata.side_effect = RuntimeError("EOF")
        self.assertRefused("EOF")
        self.assertEqual(3, self.metadata.call_count)


class PublishedBuildTest(unittest.TestCase):
    def test_no_published_catalog_means_something_new(self):
        self.assertFalse(sources.already_published(BUILD, None))

    def test_same_build_id(self):
        self.assertTrue(sources.already_published(BUILD, {"build_id": "2026-10-01-2b7e7669"}))

    def test_same_checksum(self):
        self.assertTrue(sources.already_published(BUILD, {"build_id": "x", "source": {"checksum": BUILD["b3sum"]}}))

    def test_newer_build(self):
        published = {"build_id": "2026-09-30-aaaaaaaa", "source": {"checksum": "a" * 64}}
        self.assertFalse(sources.already_published(BUILD, published))

    def test_catalog_without_source_does_not_break(self):
        self.assertFalse(sources.already_published(BUILD, {"build_id": "2026-09-30-aaaaaaaa", "source": None}))


class MeshTest(unittest.TestCase):
    """sources.ibge_mesh: a malha é a cópia versionada, conferida (27 UFs e sha256) e sem nenhum acesso à rede, como
    no Andorinha.

    Até 2026-11-09 a malha vinha da API do IBGE; de 2026-11-04 em diante a API não respondeu aos executores do
    GitHub Actions e todas as gerações agendadas falharam."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.copy = Path(self._tmp.name) / "ibge_malha_uf.json"
        self._patches = [mock.patch.object(config, "IBGE_MESH_COPY", self.copy),
                         mock.patch.object(net, "download", side_effect=AssertionError("baixou a malha")),
                         mock.patch.object(net, "fetch_text", side_effect=AssertionError("acessou a rede"))]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def write_copy(self, content: bytes, sha256: str = "") -> None:
        self.copy.write_bytes(content)
        patch = mock.patch.object(config, "IBGE_MESH_COPY_SHA256", sha256 or hashlib.sha256(content).hexdigest())
        patch.start()
        self._patches.append(patch)

    def test_good_copy_is_used_without_network(self):
        self.write_copy(fake_mesh())
        self.assertEqual(self.copy, sources.ibge_mesh())

    def test_copy_missing_a_state_stops(self):
        self.write_copy(fake_mesh(exclude=("53",)))  # sem o DF
        with self.assertRaises(RuntimeError) as ctx:
            sources.ibge_mesh()
        self.assertIn("DF", str(ctx.exception))

    def test_copy_that_is_not_json_stops(self):
        self.write_copy(b"<html><body>Servico indisponivel</body></html>")
        with self.assertRaises(RuntimeError) as ctx:
            sources.ibge_mesh()
        self.assertIn("JSON", str(ctx.exception))

    def test_missing_copy_stops(self):
        with self.assertRaises(RuntimeError) as ctx:
            sources.ibge_mesh()
        self.assertIn(self.copy.name, str(ctx.exception))

    def test_copy_changed_without_new_sha256_stops(self):
        """Uma malha diferente muda a divisão dos pacotes: só entra com o sha256 novo no config, de propósito."""
        self.write_copy(fake_mesh(), sha256="0" * 64)
        with self.assertRaises(RuntimeError) as ctx:
            sources.ibge_mesh()
        self.assertIn("sha256", str(ctx.exception))


class VersionedMeshTest(unittest.TestCase):
    """A cópia da malha que vai no repositório (config.IBGE_MESH_COPY)."""

    def test_has_the_27_states(self):
        self.assertIsNone(sources.mesh_problem(config.IBGE_MESH_COPY))

    def test_is_the_reviewed_file(self):
        """Trocar a cópia é decisão consciente: baixar da URL do config, conferir e atualizar o sha256."""
        self.assertEqual(config.IBGE_MESH_COPY_SHA256, file_hash(config.IBGE_MESH_COPY, "sha256"))

    def test_is_the_mesh_of_the_published_generations(self):
        """A mesma malha que gerou as releases de outubro e a do Andorinha: a divisão dos pacotes não muda."""
        self.assertEqual("4435b2e0e62de6d68f5c5387e01efc31655242948ae9434b78a3b5b05582e497",
                         config.IBGE_MESH_COPY_SHA256)

    def test_is_versioned_outside_data(self):
        """gerador/data/ fica fora do git; a cópia não pode morar lá."""
        self.assertNotIn("data", config.IBGE_MESH_COPY.relative_to(config.GENERATOR_DIR).parts)

    def test_generation_uses_the_real_copy(self):
        with mock.patch.object(net, "download", side_effect=AssertionError("baixou a malha")):
            self.assertEqual(config.IBGE_MESH_COPY, sources.ibge_mesh())


def build(key, uploaded, version="4.15.2", **extra):
    entry = {"key": key, "size": 138_000_000_000, "md5sum": "x", "b3sum": "ab" * 32, "uploaded": uploaded,
             "version": version}
    entry.update(extra)
    return entry


class LatestBuildTest(unittest.TestCase):
    """sources.latest_build: a entrada mais recente do índice de builds, só se for do esquema esperado."""

    def setUp(self):
        self.server = FakeServer().__enter__()
        self._patches = [mock.patch.object(config, "BUILDS_INDEX_URL", self.server.url("/builds.json")),
                         mock.patch.object(config, "BUILD_BASE_URL", "https://exemplo.invalid/"),
                         mock.patch.object(sources, "RETRY_DELAY", 0)]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in self._patches:
            p.stop()
        self.server.__exit__(None, None, None)

    def publish(self, entries):
        self.server.files["/builds.json"] = json.dumps(entries).encode()

    def test_picks_the_most_recent_upload(self):
        # O índice não vem em ordem: a escolha é pela data de envio, não pela posição.
        self.publish([build("20230918.pmtiles", "2023-09-18T10:00:00.000Z", version="3.0.0"),
                      build("20261001.pmtiles", "2026-10-01T08:53:09.033Z"),
                      build("20260930.pmtiles", "2026-09-30T08:58:27.530Z")])
        latest = sources.latest_build()
        self.assertEqual("20261001.pmtiles", latest["key"])
        self.assertEqual("https://exemplo.invalid/20261001.pmtiles", latest["url"])
        self.assertEqual("4.15.2", latest["version"])
        self.assertEqual("ab" * 32, latest["b3sum"])
        self.assertEqual("2026-10-01T08:53:09.033Z", latest["uploaded"])
        self.assertEqual(138_000_000_000, latest["size"])

    def test_other_major_version_is_refused(self):
        self.publish([build("20270101.pmtiles", "2027-01-01T09:00:00.000Z", version="5.0.0"),
                      build("20261001.pmtiles", "2026-10-01T08:53:09.033Z")])
        with self.assertRaises(RuntimeError) as ctx:
            sources.latest_build()
        self.assertIn("5.0.0", str(ctx.exception))

    def test_empty_index_is_refused(self):
        self.publish([])
        with self.assertRaises(RuntimeError):
            sources.latest_build()

    def test_index_that_is_not_a_list_is_refused(self):
        self.server.files["/builds.json"] = b"<html>manutencao</html>"
        with self.assertRaises(RuntimeError):
            sources.latest_build()

    def test_entry_without_b3sum_is_refused(self):
        entry = build("20261001.pmtiles", "2026-10-01T08:53:09.033Z")
        del entry["b3sum"]
        self.publish([entry])
        with self.assertRaises(RuntimeError) as ctx:
            sources.latest_build()
        self.assertIn("b3sum", str(ctx.exception))

    def test_key_with_path_is_refused(self):
        # O `key` vira parte de um endereço: só um nome de arquivo simples é aceito.
        self.publish([build("../outro/20261001.pmtiles", "2026-10-01T08:53:09.033Z")])
        with self.assertRaises(RuntimeError):
            sources.latest_build()


if __name__ == "__main__":
    unittest.main()
