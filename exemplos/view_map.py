#!/usr/bin/env python3
"""Abre um ou mais estados do Carcará no navegador, no seu computador. Só precisa do Python 3 (testado no 3.12).

    python3 view_map.py                 # o Distrito Federal, o menor para experimentar
    python3 view_map.py SE              # outro estado
    python3 view_map.py DF GO --leve    # dois estados, nos pacotes leves (até o zoom 13)
    python3 view_map.py --pacote carcara-MG.pmtiles    # um pacote que você já baixou

Na primeira vez, baixa o catálogo, os pacotes, o pacote de recursos e o MapLibre GL JS para a pasta `carcara-mapa/`,
confere o sha256 de cada um e abre http://127.0.0.1:8000. Dali em diante funciona sem internet.

O que ele é: um servidor de tiles pequeno, que procura cada tile `{z}/{x}/{y}` nos pacotes (o dos estados e, fora
deles, a base do país). É o caminho que o guia recomenda para juntar vários estados (docs/CONSUMO.md). Escuta só em
127.0.0.1.

Mapa: © colaboradores do OpenStreetMap (ODbL) e © ESA WorldCover. Este exemplo: MIT.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import mmap
import shutil
import struct
import sys
import tarfile
import threading
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from typing import Dict, List, Optional, Sequence, Tuple

CATALOG_URL = "https://raw.githubusercontent.com/Murkiriel/carcara/main/catalogo.json"
# O desenhador, numa versão fixa: cada arquivo é conferido pelo sha256 antes de ser usado.
MAPLIBRE_URL = "https://unpkg.com/maplibre-gl@6.23.1/dist/"
MAPLIBRE_FILES = {
    "maplibre-gl.mjs": "f99eb3be858d8282bb7d02c7b5523e733b5a1dbd2ed9fcd80ca0439d9ee2b2f5",
    "maplibre-gl-worker.mjs": "e3fcb6ebf12f6192267019387b9d430c84303a78102e8270340f5366099dbd57",
    "maplibre-gl.css": "f93fe18e5d97ae0253cd2466781e5fb0f44504f89506b8d7a6eb5913c10a5f08",
}
STYLE_ORDER = ("dirigir-dia", "dirigir-noite", "light", "dark", "white", "grayscale", "black")
MIME = {".mjs": "text/javascript", ".css": "text/css", ".json": "application/json", ".png": "image/png",
        ".pbf": "application/x-protobuf"}


# --- Leitura de um PMTiles (versão 3: https://github.com/protomaps/PMTiles/blob/main/spec/v3/spec.md) --------------

def tile_id(z: int, x: int, y: int) -> int:
    """O número do tile no arquivo: a posição na curva de Hilbert do zoom, depois de todos os zooms de cima."""
    position, side = 0, (1 << z) >> 1
    while side:
        rx, ry = int(x & side > 0), int(y & side > 0)
        position += side * side * ((3 * rx) ^ ry)
        if not ry:
            if rx:
                x, y = side - 1 - x, side - 1 - y
            x, y = y, x
        side >>= 1
    return (4 ** z - 1) // 3 + position


def _directory(data: bytes) -> List[Tuple[int, int, int, int]]:
    """As entradas de um diretório: (primeiro tile, repetições, posição, tamanho). Zero repetições: é uma folha."""
    numbers, value, shift = [], 0, 0
    for byte in gzip.decompress(data):
        value |= (byte & 0x7F) << shift
        shift += 7
        if byte < 0x80:
            numbers.append(value)
            value = shift = 0
    count = numbers[0]
    steps, runs, lengths, offsets = (numbers[1 + count * i:1 + count * (i + 1)] for i in range(4))
    entries, identifier, after = [], 0, 0
    for step, run, length, offset in zip(steps, runs, lengths, offsets):
        identifier += step
        start = after if offset == 0 else offset - 1  # zero: logo depois do anterior
        after = start + length
        entries.append((identifier, run, start, length))
    return entries


class Pack:
    """Um arquivo .pmtiles aberto, lido no lugar."""

    def __init__(self, path: Path) -> None:
        self.path = path
        with open(path, "rb") as file:
            self.data = mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ)
        if self.data[:8] != b"PMTiles\x03":
            raise ValueError(f"{path.name} não é um PMTiles v3")
        (self.root_at, self.root_len, _, _, self.leaves_at, _, self.tiles_at) = struct.unpack("<7Q", self.data[8:64])
        self.minzoom, self.maxzoom = self.data[100], self.data[101]
        west, south, east, north = (v / 1e7 for v in struct.unpack("<4i", self.data[102:118]))
        self.bounds = (west, south, east, north)
        self._cache: Dict[Tuple[int, int], List[Tuple[int, int, int, int]]] = {}

    def _entries(self, at: int, length: int) -> List[Tuple[int, int, int, int]]:
        found = self._cache.get((at, length))
        if found is None:
            found = self._cache[(at, length)] = _directory(self.data[at:at + length])
        return found

    def tile(self, z: int, x: int, y: int) -> Optional[bytes]:
        """Os bytes do tile como estão no arquivo (em gzip, nos pacotes do Carcará), ou None."""
        if not (self.minzoom <= z <= self.maxzoom and 0 <= x < 1 << z and 0 <= y < 1 << z):
            return None
        wanted, at, length = tile_id(z, x, y), self.root_at, self.root_len
        for _ in range(4):  # a raiz e, no máximo, três níveis de folhas
            entries = self._entries(at, length)
            low, high = 0, len(entries)
            while low < high:  # a última entrada que começa em `wanted` ou antes
                middle = (low + high) // 2
                if entries[middle][0] <= wanted:
                    low = middle + 1
                else:
                    high = middle
            if not low:
                return None
            first, run, start, size = entries[low - 1]
            if run:
                if wanted >= first + run:
                    return None
                return self.data[self.tiles_at + start:self.tiles_at + start + size]
            at, length = self.leaves_at + start, size
        return None


# --- Download --------------------------------------------------------------------------------------------------------

def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def download(url: str, dest: Path, sha256: Optional[str] = None) -> Path:
    """Baixa `url` em `dest`, conferindo o sha256. Um arquivo que já está lá e confere não é baixado de novo."""
    if dest.is_file() and (sha256 is None or sha256_of(dest) == sha256):
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    print(f"baixando {dest.name}...", flush=True)
    request = urllib.request.Request(url, headers={"User-Agent": "view_map.py"})
    with urllib.request.urlopen(request, timeout=60) as answer, open(part, "wb") as out:
        shutil.copyfileobj(answer, out, 1 << 20)
    if sha256 is not None and sha256_of(part) != sha256:
        part.unlink()
        raise RuntimeError(f"o sha256 de {dest.name} não confere: baixe de novo")
    part.replace(dest)
    return dest


def load_catalog(folder: Path) -> dict:
    """O catálogo mais novo; sem internet, o que ficou guardado."""
    dest = folder / "catalogo.json"
    try:
        request = urllib.request.Request(CATALOG_URL, headers={"User-Agent": "view_map.py"})
        with urllib.request.urlopen(request, timeout=20) as answer:
            data = answer.read()
        json.loads(data)
        folder.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    except (OSError, ValueError) as error:
        if not dest.is_file():
            raise RuntimeError(f"não consegui baixar o catálogo: {error}") from error
        print("sem acesso ao catálogo novo: usando o guardado", flush=True)
    return json.loads(dest.read_text(encoding="utf-8"))


def extract_resources(archive: Path, dest: Path) -> Path:
    """Abre o pacote de recursos em `dest`: só arquivos comuns, com caminho relativo e sem "..". """
    if (dest / ".completo").is_file():
        return dest
    with tarfile.open(archive, "r:gz") as tar:
        for member in tar:
            parts = PurePosixPath(member.name).parts
            if not member.isfile() or not parts or ".." in parts or parts[0] == "/" or "\\" in member.name:
                continue
            target = dest.joinpath(*parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            source = tar.extractfile(member)
            assert source is not None  # isfile()
            target.write_bytes(source.read())
    (dest / ".completo").write_text("", encoding="utf-8")
    return dest


def fetch(folder: Path, states: Sequence[str], light: bool, local: Sequence[Path]) -> Tuple[List[Path], Path]:
    """(pacotes na ordem de busca: os dos estados e a base; pasta dos recursos abertos)."""
    catalog = load_catalog(folder)
    release, build = catalog["release_url"], catalog["build_id"]

    def get(entry: dict) -> Path:
        return download(release + entry["file"], folder / build / entry["file"], entry["sha256"])

    packs = list(local)
    for state in states:
        if state not in catalog["states"]:
            raise RuntimeError(f"UF desconhecida: {state}")
        entry = catalog["states"][state]
        packs.append(get(entry["light"] if light else entry))
    packs.append(get(catalog["base"]))
    return packs, extract_resources(get(catalog["resources"]), folder / build / "recursos")


# --- Servidor ----------------------------------------------------------------------------------------------------------

PAGE = """<!doctype html>
<html lang="pt-BR">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Carcará</title>
<link rel="icon" href="data:,">
<link rel="stylesheet" href="/lib/maplibre-gl.css">
<style>html, body, #mapa { height: 100%; margin: 0 } #estilo { position: absolute; z-index: 1; top: 8px; left: 8px }</style>
<select id="estilo" aria-label="Estilo"></select>
<div id="mapa"></div>
<script type="module">
import * as maplibregl from "/lib/maplibre-gl.mjs";
maplibregl.setWorkerUrl("/lib/maplibre-gl-worker.mjs");
const info = await (await fetch("/info.json")).json();
const select = document.getElementById("estilo");
for (const [id, name] of info.styles) select.add(new Option(name, id));
const asked = new URLSearchParams(location.search).get("estilo");
if (info.styles.some(([id]) => id === asked)) select.value = asked;
const map = new maplibregl.Map({
  container: "mapa", style: `/estilo/${select.value}.json`, center: info.center, zoom: info.zoom, hash: true,
  attributionControl: { compact: false },
});
map.addControl(new maplibregl.NavigationControl());
map.addControl(new maplibregl.ScaleControl());
select.onchange = () => map.setStyle(`/estilo/${select.value}.json`);
map.on("idle", () => { document.title = "Carcará (pronto)"; });
</script>
"""


class Map:
    """O que o servidor entrega: os tiles dos pacotes, os estilos com os endereços dele e os arquivos da pasta."""

    def __init__(self, packs: Sequence[Path], resources: Path, libraries: Path) -> None:
        self.packs = [Pack(path) for path in packs]
        self.resources, self.libraries = resources.resolve(), libraries.resolve()
        # Pacotes completos e leves juntos: pede só até onde todos os estados têm dado (a base não conta).
        states = [pack for pack in self.packs if pack.maxzoom > 9] or self.packs
        self.maxzoom = min(pack.maxzoom for pack in states)
        self.first = states[0]
        self.lock = threading.Lock()

    def tile(self, z: int, x: int, y: int) -> Optional[bytes]:
        with self.lock:  # o cache de diretórios é um só
            for pack in self.packs:
                found = pack.tile(z, x, y)
                if found is not None:
                    return found
        return None

    def styles(self) -> List[Tuple[str, str]]:
        found = {path.stem: path for path in (self.resources / "styles").glob("*.json")}
        order = sorted(found, key=lambda s: (STYLE_ORDER.index(s) if s in STYLE_ORDER else len(STYLE_ORDER), s))
        return [(s, json.loads(found[s].read_text(encoding="utf-8")).get("name", s)) for s in order]

    def style(self, name: str, root: str) -> Optional[bytes]:
        """O estilo pronto com `{recursos}` e `{tiles}` trocados pelos endereços deste servidor."""
        if name not in {s for s, _ in self.styles()}:
            return None
        text = (self.resources / "styles" / f"{name}.json").read_text(encoding="utf-8")
        style = json.loads(text.replace("{recursos}", root + "/recursos"))
        source = style["sources"]["carcara"]
        source.pop("url", None)
        source.update(tiles=[root + "/tiles/{z}/{x}/{y}.mvt"], minzoom=0, maxzoom=self.maxzoom)
        return json.dumps(style).encode("utf-8")

    def info(self) -> bytes:
        west, south, east, north = self.first.bounds
        data = {"center": [(west + east) / 2, (south + north) / 2], "zoom": 9, "styles": self.styles()}
        return json.dumps(data).encode("utf-8")

    def file(self, root: Path, relative: str) -> Optional[bytes]:
        path = (root / relative).resolve()
        if root not in path.parents or not path.is_file():
            return None
        return path.read_bytes()


def handler(the_map: Map) -> type:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args: object) -> None:  # um pedido por tile encheria o terminal
            pass

        def _send(self, body: Optional[bytes], kind: str, encoding: Optional[str] = None) -> None:
            if body is None:
                self.send_response(404 if kind else 204)  # tile que nenhum pacote tem: vazio, não é erro
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            if encoding:
                self.send_header("Content-Encoding", encoding)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            path = urllib.parse.unquote(self.path.split("?", 1)[0].split("#", 1)[0])
            assert isinstance(self.server, ThreadingHTTPServer)
            root = f"http://127.0.0.1:{self.server.server_port}"
            parts = path.strip("/").split("/")
            if path == "/":
                self._send(PAGE.encode("utf-8"), "text/html; charset=utf-8")
            elif path == "/info.json":
                self._send(the_map.info(), "application/json")
            elif len(parts) == 4 and parts[0] == "tiles":
                try:
                    tile = the_map.tile(int(parts[1]), int(parts[2]), int(parts[3].split(".")[0]))
                except ValueError:
                    tile = None
                self._send(tile, "application/x-protobuf" if tile else "",
                           "gzip" if tile and tile[:2] == b"\x1f\x8b" else None)
            elif len(parts) == 2 and parts[0] == "estilo":
                self._send(the_map.style(parts[1].split(".")[0], root), "application/json")
            elif parts[0] in ("recursos", "lib") and len(parts) > 1:
                folder = the_map.resources if parts[0] == "recursos" else the_map.libraries
                self._send(the_map.file(folder, "/".join(parts[1:])),
                           MIME.get(PurePosixPath(path).suffix, "application/octet-stream"))
            else:
                self._send(None, "text/plain")

    return Handler


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Abre estados do Carcará no navegador, sem internet.")
    parser.add_argument("estados", nargs="*", metavar="UF", help="siglas dos estados (padrão: DF)")
    parser.add_argument("--leve", action="store_true", help="usa os pacotes leves (até o zoom 13)")
    parser.add_argument("--pacote", action="append", default=[], type=Path, help="um .pmtiles já baixado")
    parser.add_argument("--pasta", type=Path, default=Path("carcara-mapa"), help="onde guardar o que baixar")
    parser.add_argument("--porta", type=int, default=8000)
    parser.add_argument("--nao-abrir", action="store_true", help="não abre o navegador")
    args = parser.parse_args(argv)
    states = [s.upper() for s in args.estados] or ([] if args.pacote else ["DF"])
    try:
        libraries = args.pasta / "maplibre-gl-6.23.1"
        for name, sha256 in MAPLIBRE_FILES.items():
            download(MAPLIBRE_URL + name, libraries / name, sha256)
        packs, resources = fetch(args.pasta, states, args.leve, args.pacote)
        server = ThreadingHTTPServer(("127.0.0.1", args.porta), handler(Map(packs, resources, libraries)))
    except (RuntimeError, ValueError, OSError) as error:
        print(f"erro: {error}", file=sys.stderr)
        return 1
    address = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"mapa em {address} (Ctrl+C para sair)", flush=True)
    if not args.nao_abrir:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    return 0


if __name__ == "__main__":
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="replace")
    sys.exit(main())
