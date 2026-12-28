"""Monta arquivos PMTiles v3 pequenos para os testes, com folhas de diretório se pedirem. O `pmtiles verify` de verdade
aceita o que sai daqui (test_extraction_real.py)."""
import gzip
import struct
from typing import Dict, List, Optional, Tuple

from tests.mvt_builder import varint

Entry = Tuple[int, int, int, int]  # tile_id, repetições, tamanho, posição


def tile_id(z: int) -> int:
    """O primeiro id do zoom `z`: a soma dos tiles dos zooms de cima."""
    return (4 ** z - 1) // 3


def directory(entries: List[Entry]) -> bytes:
    out = varint(len(entries))
    last = 0
    for identifier, _, _, _ in entries:
        out += varint(identifier - last)
        last = identifier
    out += b"".join(varint(run) for _, run, _, _ in entries)
    out += b"".join(varint(length) for _, _, length, _ in entries)
    expected = None
    for _, _, length, offset in entries:
        out += varint(0 if offset == expected else offset + 1)
        expected = offset + length
    return gzip.compress(out, mtime=0)


def archive(tiles: Dict[int, bytes], minzoom: int, maxzoom: int, leaf_size: Optional[int] = None) -> bytes:
    """Um arquivo com `tiles` ({id: conteúdo guardado}); com `leaf_size`, as entradas vão em folhas desse tamanho."""
    data, positions, entries = b"", {}, []
    for identifier, content in sorted(tiles.items()):
        if content not in positions:
            positions[content] = len(data)
            data += content
        offset = positions[content]
        if entries and entries[-1][3] == offset and entries[-1][0] + entries[-1][1] == identifier:
            entries[-1] = (entries[-1][0], entries[-1][1] + 1, len(content), offset)
        else:
            entries.append((identifier, 1, len(content), offset))
    root, leaves = entries, b""
    if leaf_size:
        root = []
        for start in range(0, len(entries), leaf_size):
            leaf = directory(entries[start:start + leaf_size])
            root.append((entries[start][0], 0, len(leaf), len(leaves)))  # repetição 0 = aponta para uma folha
            leaves += leaf
    root_bytes, metadata = directory(root), gzip.compress(b"{}", mtime=0)
    root_at = 127
    metadata_at = root_at + len(root_bytes)
    leaves_at = metadata_at + len(metadata)
    data_at = leaves_at + len(leaves)
    header = b"PMTiles\x03" + struct.pack("<11Q", root_at, len(root_bytes), metadata_at, len(metadata), leaves_at,
                                          len(leaves), data_at, len(data), len(tiles), len(entries), len(positions))
    # clustered, gzip por dentro, gzip nos tiles, MVT, os zooms, o retângulo e o centro
    header += struct.pack("<6B4iB2i", 1, 2, 2, 1, minzoom, maxzoom, -480000000, -160000000, -470000000, -150000000,
                          minzoom, -475000000, -155000000)
    return header + root_bytes + metadata + leaves + data
