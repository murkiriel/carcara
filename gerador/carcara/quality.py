"""As medidas da geração que interessam a quem usa: a tabela de docs/QUALIDADE.md e o que mudou desde a anterior, para
o texto da release. Só com o que o catálogo já diz: nada aqui abre um pacote.

Os dois são enfeite da publicação: quem chama trata qualquer falha como aviso, e a geração sai do mesmo jeito.
"""
from __future__ import annotations

import datetime
from typing import List, Optional

from . import catalog

# O trecho de docs/QUALIDADE.md que cada publicação reescreve; o resto do arquivo é escrito à mão, com data.
START = "<!-- medidas:start -->"
END = "<!-- medidas:end -->"


def _percent(new: int, old: int) -> str:
    change = round(100 * (new - old) / old, 1)
    return f"{change:+.1f}%".replace(".", ",") if change else "0,0%"


def _thousands(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def _gb(size: int) -> str:
    return f"{size / 1e9:.2f}".replace(".", ",") + " GB"


def _age(cat: dict) -> int:
    """Dias entre os dados do OpenStreetMap e a geração."""
    data = datetime.date.fromisoformat(cat["source"]["osm_timestamp"][:10])
    return (datetime.date.fromisoformat(cat["built_at"][:10]) - data).days


def _totals(cat: dict) -> tuple:
    states = cat["states"].values()
    return (sum(entry["bytes"] for entry in states),
            sum(entry["light"]["bytes"] for entry in states if entry.get("light")))


def _other(cat: dict, previous: Optional[dict]) -> Optional[dict]:
    """A geração com que comparar: a publicada antes, se for outra."""
    return previous if previous and previous.get("build_id") != cat["build_id"] else None


def table(cat: dict, previous: Optional[dict] = None) -> str:
    previous = _other(cat, previous)
    since = f"`{previous['build_id']}`" if previous else "não há anterior para comparar"
    days = _age(cat)
    age = "menos de um dia" if days == 0 else "1 dia" if days == 1 else f"{days} dias"
    lines = [
        f"Geração **{cat['build_id']}**, feita em {cat['built_at'][:10]} com dados do OpenStreetMap de "
        f"{cat['source']['osm_timestamp'][:10]} (idade dos dados na geração: {age}). A última coluna é a mudança no "
        f"tamanho do pacote completo desde a geração anterior ({since}); uma queda de mais de 5% nos bytes ou nos tiles "
        "barra a publicação.",
        "",
        "| Pacote | Completo | Leve | Tiles | Desde a anterior |",
        "|---|---:|---:|---:|---:|",
    ]
    rows = [("Base (o país)", cat["base"], previous["base"] if previous else None)]
    rows += [(f"{entry['name']} ({state})", entry, (previous or {}).get("states", {}).get(state))
             for state, entry in sorted(cat["states"].items())]
    for name, entry, old in rows:
        light = catalog._mb(entry["light"]["bytes"]) if entry.get("light") else ""
        change = _percent(entry["bytes"], old["bytes"]) if old else ""
        lines.append(f"| {name} | {catalog._mb(entry['bytes'])} | {light} | {_thousands(entry['tiles'])} | {change} |")
    full, light_total = _totals(cat)
    lines.append(f"| **Soma dos {len(cat['states'])}** | {_gb(full)} | {_gb(light_total)} | | |")
    return "\n".join(lines)


def render(text: str, cat: dict, previous: Optional[dict] = None) -> str:
    """O docs/QUALIDADE.md de uma geração."""
    if START not in text or END not in text:
        raise ValueError(f"o texto não tem os marcadores {START} e {END}")
    return catalog.update_readme(text, table(cat, previous), START, END)


def changes(cat: dict, previous: Optional[dict]) -> List[str]:
    """O que mudou desde a geração `previous`, em poucas linhas para o texto da release. Vazio sem anterior."""
    previous = _other(cat, previous)
    if not previous:
        return []
    lines = [f"Desde a geração {previous['build_id']}:",
             f"- dados do OpenStreetMap: de {previous['source']['osm_timestamp'][:10]} para "
             f"{cat['source']['osm_timestamp'][:10]};"]
    (full, light), (old_full, old_light) = _totals(cat), _totals(previous)
    sizes = f"- estados completos: {_gb(full)} ({_percent(full, old_full)})"
    if old_light:
        sizes += f"; leves: {_gb(light)} ({_percent(light, old_light)})"
    lines.append(sizes + ";")
    moved = []
    for state, entry in cat["states"].items():
        old = previous["states"].get(state)
        if old and _percent(entry["bytes"], old["bytes"]) != "0,0%":
            moved.append((abs(entry["bytes"] - old["bytes"]) / old["bytes"], state,
                          _percent(entry["bytes"], old["bytes"])))
    if moved:
        top = ", ".join(f"{state} {change}" for _, state, change in sorted(moved, key=lambda m: (-m[0], m[1]))[:3])
        lines.append(f"- onde o pacote mais mudou de tamanho: {top};")
    same = cat["resources"]["sha256"] == previous["resources"]["sha256"]
    lines.append(f"- fontes, ícones e estilos: {'os mesmos' if same else 'mudaram (baixe o recursos de novo)'}.")
    if cat["tileset"]["version"] != previous["tileset"]["version"]:
        lines.append(f"- esquema dos tiles: de {previous['tileset']['version']} para {cat['tileset']['version']}.")
    return lines
