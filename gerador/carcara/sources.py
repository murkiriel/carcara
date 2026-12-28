"""O que vem de fora: o índice de builds da Protomaps e a malha das UFs do IBGE (a cópia versionada, conferida).

O build é escolhido sempre pelo índice (`builds.json`), nunca por um endereço montado com a data: a Protomaps guarda
os builds da última semana e avisa que os endereços podem mudar. Um build de outra versão maior do esquema é
recusado, para a troca de versão ser uma decisão e não um acidente. O índice só sabe quando o arquivo subiu; a data dos
dados e as camadas são lidas do próprio build, antes de baixar os 5 GB.
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from . import config, extraction, net, schedule
from .util import file_hash

# Espera base entre tentativas, em segundos (multiplicada pelo número da tentativa). Os testes zeram.
RETRY_DELAY = 10

# O metadado em que fica a data do planeta do OpenStreetMap de que os tiles foram feitos (escrito pelo Planetiler).
OSM_DATE = "planetiler:osm:osmosisreplicationtime"

# Quanto uma data de fora pode estar adiante do relógio daqui sem ser um erro.
_CLOCK_SLACK = timedelta(hours=1)

# O `key` do índice vira parte de um endereço e de nomes locais: só um nome de arquivo simples.
_BUILD_KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*\.pmtiles$")
_REQUIRED_BUILD_FIELDS = ("key", "size", "b3sum", "uploaded", "version")


def latest_build() -> Dict[str, Any]:
    """A entrada mais recente do índice de builds: {key, url, size, b3sum, uploaded, version}."""
    text = net.fetch_text(config.BUILDS_INDEX_URL, delay=RETRY_DELAY)
    try:
        index = json.loads(text)
    except ValueError as e:
        raise RuntimeError(f"o índice de builds não é JSON: {config.BUILDS_INDEX_URL}") from e
    entries = [e for e in index if isinstance(e, dict)] if isinstance(index, list) else []
    if not entries:
        raise RuntimeError(f"o índice de builds veio vazio ou em outro formato: {config.BUILDS_INDEX_URL}")
    entry = max(entries, key=lambda e: str(e.get("uploaded") or ""))
    missing = [field for field in _REQUIRED_BUILD_FIELDS if not entry.get(field)]
    if missing:
        raise RuntimeError(f"o build mais recente veio sem {', '.join(missing)}: {entry}")
    key, version = str(entry["key"]), str(entry["version"])
    if not _BUILD_KEY.match(key):
        raise RuntimeError(f"nome de build inesperado no índice: {key!r}")
    if version.split(".")[0] != str(config.TILESET_MAJOR_VERSION):
        raise RuntimeError(f"o build {key} é do esquema {version}; o gerador só aceita a versão maior "
                           f"{config.TILESET_MAJOR_VERSION}")
    return {"key": key, "url": config.BUILD_BASE_URL + key, "size": int(entry["size"]),
            "b3sum": str(entry["b3sum"]), "uploaded": str(entry["uploaded"]), "version": version}


_BUILD_ID = re.compile(r"^\d{4}-\d{2}-\d{2}-[0-9a-f]{8}$")


def build_id(build: Dict[str, object]) -> str:
    """O nome da geração feita deste build: a data em que ele foi publicado e o começo do seu b3sum."""
    identifier = f"{str(build['uploaded'])[:10]}-{str(build['b3sum'])[:8]}"
    if not _BUILD_ID.match(identifier):
        raise ValueError(f"não dá para nomear a geração a partir deste build: {build}")
    return identifier


def _age(what: str, moment: datetime, now: Optional[datetime]) -> timedelta:
    """Há quanto tempo foi `moment` (`now` injetável nos testes). Lança se ele está no futuro: uma data adiantada
    passaria por qualquer limite de idade e, publicada, barraria as gerações seguintes como mais antigas que ela."""
    age = (now or datetime.now(timezone.utc)) - moment
    if age < -_CLOCK_SLACK:
        raise RuntimeError(f"{what} está no futuro: {moment.isoformat()}")
    return age


def check_build_age(build: Dict[str, object], now: Optional[datetime] = None) -> None:
    """Falha se o build mais novo do índice tem mais de `config.MAX_BUILD_AGE_DAYS` dias (`now` injetável nos
    testes). Sem isto, uma Protomaps parada viraria uma "geração de domingo" com dados de dias atrás e a data de hoje."""
    try:
        uploaded = datetime.fromisoformat(str(build["uploaded"]).replace("Z", "+00:00"))
    except ValueError as e:
        raise RuntimeError(f"a data do build não é legível: {build['uploaded']!r}") from e
    if uploaded.tzinfo is None:
        uploaded = uploaded.replace(tzinfo=timezone.utc)
    age = _age("a data do build mais novo da Protomaps", uploaded, now)
    if age > timedelta(days=config.MAX_BUILD_AGE_DAYS):
        raise RuntimeError(f"o build mais novo da Protomaps é de {str(build['uploaded'])[:10]} (há {age.days} dias, "
                           f"o limite é {config.MAX_BUILD_AGE_DAYS}); a Protomaps parou?")


def _build_metadata(build: Dict[str, Any], attempts: int = 3) -> Dict[str, object]:
    """Os metadados do arquivo do build, lidos pelo endereço dele."""
    for attempt in range(1, attempts + 1):
        try:
            return extraction.metadata(str(build["url"]))
        except RuntimeError as e:  # a ferramenta não diz se foi a rede
            if attempt == attempts:
                raise
            print(f"[build] {str(e).splitlines()[0]}; tentando de novo")
            time.sleep(RETRY_DELAY * attempt)
    raise AssertionError("attempts tem de ser pelo menos 1")


def check_build_contents(build: Dict[str, Any], now: Optional[datetime] = None) -> str:
    """Confere o que o arquivo do build diz dele mesmo e devolve a data dos dados do OpenStreetMap, como está nele.

    Lança se a versão não é a do índice, se falta uma camada do esquema (config.SCHEMA_LAYERS) ou se os dados não têm
    data, são do futuro ou têm mais de `config.MAX_OSM_AGE_DAYS` dias (`now` injetável nos testes)."""
    metadata, key = _build_metadata(build), build["key"]
    if str(metadata.get("version")) != str(build["version"]):
        raise RuntimeError(f"o build {key} é do esquema {metadata.get('version')}, e o índice diz {build['version']}")
    layers = metadata.get("vector_layers")
    found = {layer.get("id") for layer in layers if isinstance(layer, dict)} if isinstance(layers, list) else set()
    missing = [layer for layer in config.SCHEMA_LAYERS if layer not in found]
    if missing:
        raise RuntimeError(f"o build {key} veio sem as camadas {', '.join(missing)} do esquema")
    date = str(metadata.get(OSM_DATE) or "")
    try:
        replicated = schedule.parse_utc(date)
    except ValueError as e:
        raise RuntimeError(f"o build {key} não diz a data dos dados do OpenStreetMap ({OSM_DATE}: {date!r})") from e
    age = _age(f"a data dos dados do OpenStreetMap no build {key}", replicated, now)
    if age > timedelta(days=config.MAX_OSM_AGE_DAYS):
        raise RuntimeError(f"os dados do OpenStreetMap no build {key} são de {date[:10]} (há {age.days} dias, o limite "
                           f"é {config.MAX_OSM_AGE_DAYS}), embora o build tenha subido em {str(build['uploaded'])[:10]}")
    return date


def already_published(build: Dict[str, object], published: Optional[dict]) -> bool:
    """O catálogo publicado já é feito deste mesmo build? Vale o nome da geração ou o b3sum do build."""
    if not published:
        return False
    source = published.get("source")
    checksum = source.get("checksum") if isinstance(source, dict) else None
    return published.get("build_id") == build_id(build) or checksum == build["b3sum"]


def mesh_problem(path: Path) -> Optional[str]:
    """O que há de errado com o arquivo da malha das UFs, ou None se é um GeoJSON com as 27 UFs.

    Uma API pode responder 200 com uma página de erro; sem esta conferência ela seria gravada e quebraria todas as
    gerações seguintes até alguém apagar o arquivo à mão."""
    try:
        gj = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return f"não é JSON ({e.__class__.__name__})"
    features = gj.get("features") if isinstance(gj, dict) else None
    if not isinstance(features, list):
        return "sem a lista `features`"
    codes = {str((f.get("properties") or {}).get("codarea")) for f in features if isinstance(f, dict)}
    missing = sorted(state for code, state in config.IBGE_STATE_CODES.items() if code not in codes)
    return f"faltam as UFs {', '.join(missing)}" if missing else None


def ibge_mesh() -> Path:
    """A malha das UFs (GeoJSON das 27 UFs, código IBGE em `codarea`): a cópia versionada, config.IBGE_MESH_COPY,
    conferida pelas 27 UFs e pelo sha256 do config. Nada é baixado, como no Andorinha: a mesma malha gera sempre a
    mesma divisão dos pacotes, e a geração não depende da API do IBGE (que deixou de responder ao Actions em
    2026-11-04)."""
    copy = config.IBGE_MESH_COPY
    problem = mesh_problem(copy)
    if problem is not None:
        raise RuntimeError(f"a malha do IBGE em {copy.name} não serve ({problem})")
    sha256 = file_hash(copy, "sha256")
    if sha256 != config.IBGE_MESH_COPY_SHA256:
        raise RuntimeError(f"{copy.name} mudou (sha256 {sha256}, o config espera {config.IBGE_MESH_COPY_SHA256}): "
                           "uma malha nova muda a divisão dos pacotes; confira e atualize o IBGE_MESH_COPY_SHA256")
    print(f"[ibge] malha das UFs: {copy.name}, 27 UFs, sha256 confere")
    return copy
