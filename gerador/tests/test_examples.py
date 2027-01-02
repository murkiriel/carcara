"""O exemplo que abre um estado no navegador (exemplos/view_map.py): lê o PMTiles certo, serve o que a página pede e
não aceita um arquivo que não confere. Sem internet."""
import gzip
import hashlib
import importlib.util
import io
import json
import sys
import tarfile
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from carcara import mvt
from tests import pmtiles_builder

REPO = Path(__file__).resolve().parent.parent.parent
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "bairro.pmtiles"


def load():
    spec = importlib.util.spec_from_file_location("view_map", REPO / "exemplos" / "view_map.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["view_map"] = module
    spec.loader.exec_module(module)
    return module


view_map = load()


def tile(text: str) -> bytes:
    return gzip.compress(text.encode(), mtime=0)


class Folder(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def pack(self, tiles, name="a.pmtiles", maxzoom=15, leaf_size=None):
        path = self.folder / name
        path.write_bytes(pmtiles_builder.archive(tiles, 0, maxzoom, leaf_size))
        return path


class PackTest(Folder):
    def test_tile_ids_follow_the_format(self):
        # Os exemplos da especificação do PMTiles v3: os quatro tiles do zoom 1 seguem a curva de Hilbert.
        self.assertEqual([0, 1, 2, 3, 4], [view_map.tile_id(0, 0, 0), view_map.tile_id(1, 0, 0),
                                           view_map.tile_id(1, 0, 1), view_map.tile_id(1, 1, 1),
                                           view_map.tile_id(1, 1, 0)])

    def test_finds_every_tile_through_leaf_directories(self):
        wanted = {view_map.tile_id(6, x, y): tile(f"{x}/{y}") for x in range(20, 26) for y in range(30, 36)}
        pack = view_map.Pack(self.pack(wanted, leaf_size=4))
        for x in range(20, 26):
            for y in range(30, 36):
                self.assertEqual(tile(f"{x}/{y}"), pack.tile(6, x, y))
        self.assertIsNone(pack.tile(6, 0, 0))
        self.assertIsNone(pack.tile(7, 40, 60))
        self.assertIsNone(pack.tile(6, 64, 0))

    def test_a_run_of_equal_tiles_is_one_entry(self):
        sea = tile("mar")
        pack = view_map.Pack(self.pack({view_map.tile_id(2, 0, 0) + i: sea for i in range(5)}))
        self.assertEqual(sea, pack.tile(2, 1, 1))

    def test_reads_the_real_archive_of_the_tests(self):
        pack = view_map.Pack(FIXTURE)
        west, south, east, north = pack.bounds
        self.assertLess(west, east)
        self.assertLess(south, north)
        x, y = mvt.tile_at((south + north) / 2, (west + east) / 2, pack.maxzoom)
        self.assertIsNotNone(pack.tile(pack.maxzoom, x, y))


class ServerTest(Folder):
    def setUp(self):
        super().setUp()
        resources = self.folder / "recursos"
        (resources / "styles").mkdir(parents=True)
        style = {"name": "Carcará claro", "glyphs": "{recursos}/fonts/{fontstack}/{range}.pbf",
                 "sources": {"carcara": {"type": "vector", "url": "{tiles}", "attribution": "OSM"}}, "layers": []}
        (resources / "styles" / "light.json").write_text(json.dumps(style), encoding="utf-8")
        (self.folder / "segredo.txt").write_text("fora da pasta", encoding="utf-8")
        state = self.pack({view_map.tile_id(12, 1, 1): tile("estado")}, "uf.pmtiles", maxzoom=13)
        base = self.pack({view_map.tile_id(3, 1, 1): tile("base"), view_map.tile_id(12, 1, 1): tile("outro")},
                         "base.pmtiles", maxzoom=9)
        the_map = view_map.Map([state, base], resources, self.folder / "lib")
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), view_map.handler(the_map))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.root = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def get(self, path):
        with urllib.request.urlopen(self.root + path, timeout=10) as answer:
            return answer.status, answer.headers, answer.read()

    def test_state_first_then_the_base_and_empty_outside(self):
        status, headers, body = self.get("/tiles/12/1/1.mvt")
        self.assertEqual((200, "gzip", b"estado"), (status, headers["Content-Encoding"], gzip.decompress(body)))
        self.assertEqual(b"base", gzip.decompress(self.get("/tiles/3/1/1.mvt")[2]))
        self.assertEqual(204, self.get("/tiles/5/1/1.mvt")[0])

    def test_style_points_to_this_server_and_stops_at_the_state_zoom(self):
        style = json.loads(self.get("/estilo/light.json")[2])
        source = style["sources"]["carcara"]
        self.assertEqual([self.root + "/tiles/{z}/{x}/{y}.mvt"], source["tiles"])
        self.assertEqual((13, "OSM"), (source["maxzoom"], source["attribution"]))
        self.assertNotIn("url", source)
        self.assertTrue(style["glyphs"].startswith(self.root + "/recursos/fonts/"))
        self.assertEqual([["light", "Carcará claro"]], json.loads(self.get("/info.json")[2])["styles"])

    def test_page_opens(self):
        self.assertIn(b"maplibre-gl.mjs", self.get("/")[2])

    def test_nothing_outside_the_resources_folder_is_served(self):
        for path in ("/recursos/../segredo.txt", "/recursos/%2e%2e/segredo.txt", "/lib/../segredo.txt",
                     "/estilo/../segredo.json"):
            with self.assertRaises(urllib.error.HTTPError, msg=path):
                self.get(path)


class DownloadTest(unittest.TestCase):
    def test_a_file_that_does_not_match_the_sha256_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "origem"
            source.write_bytes(b"mapa")
            dest = Path(folder) / "baixado" / "arquivo"
            with self.assertRaises(RuntimeError):
                view_map.download(source.as_uri(), dest, "0" * 64)
            self.assertFalse(dest.exists())
            view_map.download(source.as_uri(), dest, hashlib.sha256(b"mapa").hexdigest())
            self.assertEqual(b"mapa", dest.read_bytes())

    def test_resources_never_write_outside_the_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / "r.tar.gz"
            with tarfile.open(archive, "w:gz") as tar:
                for name in ("styles/light.json", "../fora", "/absoluto"):
                    info = tarfile.TarInfo(name)
                    info.size = 2
                    tar.addfile(info, io.BytesIO(b"{}"))
            dest = view_map.extract_resources(archive, Path(folder) / "dentro" / "recursos")
            self.assertTrue((dest / "styles" / "light.json").is_file())
            self.assertFalse((Path(folder) / "dentro" / "fora").exists())
            self.assertFalse((dest / "absoluto").exists())

    def test_library_versions_are_checked_by_hash(self):
        for name, sha256 in view_map.MAPLIBRE_FILES.items():
            self.assertRegex(sha256, r"^[0-9a-f]{64}$", name)


if __name__ == "__main__":
    unittest.main()
