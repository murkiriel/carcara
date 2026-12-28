"""O conteúdo de um arquivo PMTiles: todo tile descompacta inteiro?

O `pmtiles verify` confere os diretórios e, como diz a ajuda dele, não olha o conteúdo dos tiles. E o `pmtiles extract`
copia o que o servidor manda sem conferir: aceita uma resposta 200 (o arquivo desde o começo) a um pedido de pedaço, e
não compara o ETag de um pedido com o do seguinte. Uma resposta errada, ou um build trocado no meio do recorte, viraria
tiles de lixo debaixo de um diretório certo. Cada tile é um gzip, que leva o CRC-32 e o tamanho do que guarda:
descompactar todos acusa qualquer mudança no conteúdo. Só escapam os bits que ninguém lê (a data, o nível e o sistema no
cabeçalho do gzip, e o enchimento do último byte comprimido), e trocá-los não muda o tile.

Só a leitura que isto pede, com a stdlib. O formato: https://github.com/protomaps/PMTiles/blob/main/spec/v3/spec.md
"""
from __future__ import annotations

import mmap
import struct
import zlib
from pathlib import Path
from typing import Iterator, List, Tuple

# "PMTiles", a versão, a posição e o tamanho das quatro seções (raiz, metadados, folhas, tiles) e as três contagens
# (tiles endereçados, entradas, conteúdos distintos).
_HEADER = struct.Struct("<7sB11Q")


class DamagedTile(RuntimeError):
    """Um tile guardado não descompacta inteiro, ou os diretórios não levam a todos."""


def _inflate(data: bytes) -> bytes:
    """O que há num gzip que ocupa `data` inteiro. É o zlib que confere o CRC-32 e o tamanho."""
    stream = zlib.decompressobj(16 + zlib.MAX_WBITS)
    content = stream.decompress(data)
    if not stream.eof or stream.unused_data:
        raise ValueError("o gzip não termina onde devia")
    return content


def _varints(data: bytes) -> List[int]:
    values, value, shift = [], 0, 0
    for byte in data:
        if byte < 0x80:
            values.append(value | byte << shift)
            value = shift = 0
        else:
            value |= (byte & 0x7F) << shift
            shift += 7
    return values


def _directory(data: bytes) -> Iterator[Tuple[int, int, int]]:
    """(repetições, posição, tamanho) de cada entrada de um diretório; com zero repetições, a entrada é uma folha."""
    numbers = _varints(_inflate(data))
    count = numbers[0]
    runs, lengths, offsets = (numbers[1 + count * column:1 + count * (column + 1)] for column in (1, 2, 3))
    if len(offsets) != count:
        raise ValueError("diretório incompleto")
    after = 0  # onde termina a entrada anterior: é o que a posição zero quer dizer
    for index, (run, length, offset) in enumerate(zip(runs, lengths, offsets)):
        start = after if offset == 0 and index else offset - 1
        after = start + length
        yield run, start, length


def _contents(archive, root: Tuple[int, int], leaves: int) -> Iterator[Tuple[int, int]]:
    """(posição na seção de tiles, tamanho) de cada entrada de tile, na ordem dos diretórios."""
    for run, offset, length in _directory(archive[root[0]:root[0] + root[1]]):
        if run:
            yield offset, length
        else:
            yield from _contents(archive, (leaves + offset, length), leaves)


def _check(archive) -> int:
    if archive[:7] != b"PMTiles":
        raise ValueError("não é um PMTiles")
    (_, _, root, root_bytes, _, _, leaves, _, tiles, _, _, _, expected) = _HEADER.unpack(archive[:_HEADER.size])
    opened = set()
    for offset, length in _contents(archive, (root, root_bytes), leaves):
        if offset in opened:
            continue  # o mesmo conteúdo serve a vários tiles (mar, mata)
        opened.add(offset)
        try:
            _inflate(archive[tiles + offset:tiles + offset + length])
        except (ValueError, zlib.error) as e:
            raise ValueError(f"o tile guardado na posição {tiles + offset} ({length} bytes) não descompacta: {e}") from e
    if len(opened) != expected:
        raise ValueError(f"os diretórios levam a {len(opened)} conteúdos, e o cabeçalho diz {expected}")
    return len(opened)


def check_tiles(path: Path) -> int:
    """Descompacta cada conteúdo guardado em `path` e devolve quantos são. Lança DamagedTile no primeiro que não abre."""
    try:
        with open(path, "rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as archive:
            return _check(archive)
    except (ValueError, IndexError, struct.error, zlib.error) as e:
        raise DamagedTile(f"{path.name}: {e}") from e
