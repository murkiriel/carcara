"""Confere a geração publicada e põe as issues "Publicação parada" e "Release diferente do catálogo" de acordo. Roda todo
dia, pelo workflow vigia.

    python scripts/watch.py --run-url https://github.com/.../runs/123

A primeira issue abre quando a geração publicada tem mais de 9 dias (ela é semanal); a segunda, quando a release dela
não tem algum arquivo do catálogo, ou o tem com outro conteúdo. As duas ganham um comentário por semana enquanto seguir
assim e fecham sozinhas. A lógica fica em carcara/alert.py; o gh precisa de GH_TOKEN com permissão de escrever issues.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from carcara import alert, config, schedule  # noqa: E402


def last_commit(repo: Path = config.REPO) -> Optional[datetime]:
    """A data do último commit do checkout, ou None (sem git, ou fora de um repositório)."""
    try:
        r = subprocess.run(["git", "-C", str(repo), "log", "-1", "--format=%ct"], capture_output=True, text=True)
        return datetime.fromtimestamp(int(r.stdout), timezone.utc)
    except (OSError, ValueError):
        return None


def main(argv: Optional[Sequence[str]] = None, gh: alert.Gh = alert.gh_real, now: Optional[datetime] = None,
         commit_date: Callable[[], Optional[datetime]] = last_commit) -> None:
    for stream in (sys.stdout, sys.stderr):  # acentos certos também com a saída redirecionada para arquivo
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run-url", required=True, help="link da execução")
    parser.add_argument("--catalog", type=Path, default=config.REPO / "catalogo.json",
                        help="catálogo publicado (padrão: o da raiz do repositório)")
    args = parser.parse_args(argv)

    moment = now or datetime.now(timezone.utc)

    def report(notice: alert.Notice, result: str, detail: str) -> None:
        done = alert.sync(gh, result, args.run_url, moment, notice, detail)
        print(f"{detail} -> {result}; issue \"{notice.title}\": {done}")

    status, built_at = schedule.read_published(args.catalog)
    report(alert.STALE, *alert.stale_outcome(status, built_at, moment, commit_date()))
    if status == schedule.OK:  # sem um catálogo que dê para ler não há o que comparar, e a issue de cima já diz
        published = json.loads(args.catalog.read_text(encoding="utf-8"))
        report(alert.BROKEN, *alert.release_outcome(gh, published))


if __name__ == "__main__":
    main()
