"""Confere a idade da geração publicada e põe a issue "Publicação parada" de acordo. Roda todo dia, pelo workflow vigia.

    python scripts/watch.py --run-url https://github.com/.../runs/123

Abre a issue quando a geração publicada tem mais de 9 dias (ela é semanal), comenta uma vez por semana enquanto seguir
assim e fecha quando sair uma geração nova. A lógica fica em carcara/alert.py; o gh precisa de GH_TOKEN com permissão
de escrever issues.
"""
from __future__ import annotations

import argparse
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
    result, detail = alert.stale_outcome(*schedule.read_published(args.catalog), moment, commit_date())
    done = alert.sync(gh, result, args.run_url, moment, alert.STALE, detail)
    print(f"{detail} -> {result}; issue \"{alert.STALE.title}\": {done}")


if __name__ == "__main__":
    main()
