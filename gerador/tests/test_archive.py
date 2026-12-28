import gzip
import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from carcara import archive  # noqa: E402
from tests import mvt_builder, pmtiles_builder  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "bairro.pmtiles"


def tiles(count: int, first: int = pmtiles_builder.tile_id(2)) -> dict:
    """`count` tiles diferentes, a partir do id `first`."""
    return {first + i: mvt_builder.tile({"roads": i + 1, "earth": 1}) for i in range(count)}


def data_offset(content: bytes) -> int:
    return struct.unpack("<Q", content[56:64])[0]


class CheckTilesTest(unittest.TestCase):
    """O `pmtiles verify` não olha o conteúdo dos tiles: quem pega um byte fora do lugar é o CRC de cada gzip."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "carcara-DF.pmtiles"

    def tearDown(self):
        self._tmp.cleanup()

    def check(self, content: bytes) -> int:
        self.path.write_bytes(content)
        return archive.check_tiles(self.path)

    def assertDamaged(self, content: bytes, *fragments):
        with self.assertRaises(archive.DamagedTile) as ctx:
            self.check(content)
        for fragment in ("carcara-DF.pmtiles", *fragments):
            self.assertIn(fragment, str(ctx.exception))

    def test_every_tile_of_a_real_file_opens(self):
        self.assertEqual(2, archive.check_tiles(FIXTURE))

    def test_one_byte_changed_in_a_real_file_is_found(self):
        content = bytearray(FIXTURE.read_bytes())
        content[data_offset(content) + 20_000] ^= 0x01
        self.assertDamaged(bytes(content), "não descompacta")

    def test_any_bit_changed_in_a_tile_is_found_or_changes_nothing(self):
        """Os que passam são os que ninguém lê: do cabeçalho do gzip, o aviso de texto (byte 3), a data, o nível e o sistema;
        e o enchimento do último byte comprimido, logo antes dos 8 do CRC e do tamanho."""
        tile = mvt_builder.tile({"roads": 3, "earth": 1})
        content = pmtiles_builder.archive({pmtiles_builder.tile_id(2): tile}, 2, 2)
        start, unseen = data_offset(content), set()
        for position in range(len(tile)):
            for bit in range(8):
                changed = bytearray(content)
                changed[start + position] ^= 1 << bit
                try:
                    self.check(bytes(changed))
                except archive.DamagedTile:
                    continue
                self.assertEqual(gzip.decompress(tile), gzip.decompress(bytes(changed[start:start + len(tile)])))
                unseen.add(position)
        self.assertEqual({*range(3, 10), len(tile) - 9}, unseen)

    def test_tiles_are_found_through_leaf_directories(self):
        # Os pacotes de estado têm folhas (a raiz só cabe em 16 kB); a do arquivo real de teste não tem nenhuma.
        content = pmtiles_builder.archive(tiles(7), 2, 2, leaf_size=3)
        self.assertEqual(7, self.check(content))
        broken = bytearray(content)
        broken[-3] ^= 0xFF  # o fim do último tile, que só a terceira folha aponta
        self.assertDamaged(bytes(broken))

    def test_content_used_by_several_tiles_counts_once(self):
        sea = mvt_builder.tile({"water": 1})
        first = pmtiles_builder.tile_id(3)
        content = pmtiles_builder.archive({**{first + i: sea for i in range(5)}, first + 5: mvt_builder.tile({"roads": 1}),
                                           first + 9: sea}, 3, 3)
        self.assertEqual(2, self.check(content))

    def test_bytes_from_the_start_of_the_file_in_place_of_the_tiles(self):
        """O que ficaria se o servidor respondesse 200, com o arquivo desde o começo, a um pedido de pedaço: o
        `pmtiles extract` aceita e copia."""
        content = pmtiles_builder.archive(tiles(3), 2, 2)
        start = data_offset(content)
        size = len(content) - start
        self.assertDamaged(content[:start] + (content * 3)[:size], "não descompacta")

    def test_file_cut_short(self):
        content = pmtiles_builder.archive(tiles(3), 2, 2)
        self.assertDamaged(content[:-10])
        self.assertDamaged(content[:100])
        self.assertDamaged(b"")

    def test_tile_with_something_after_the_gzip_is_damaged(self):
        first = pmtiles_builder.tile_id(2)
        self.assertDamaged(pmtiles_builder.archive({first: mvt_builder.tile({"roads": 1}) + b"sobra"}, 2, 2))

    def test_directories_that_do_not_reach_every_content(self):
        # Se a leitura pulasse uma folha, os tiles dela passariam sem conferir: as contas têm de fechar.
        content = bytearray(pmtiles_builder.archive(tiles(3), 2, 2))
        content[88:96] = struct.pack("<Q", 4)
        self.assertDamaged(bytes(content), "3", "4")

    def test_something_else_is_not_an_archive(self):
        self.assertDamaged(b"<html>" + b" " * 200, "PMTiles")


if __name__ == "__main__":
    unittest.main()
