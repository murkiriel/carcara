"""Avisos em issues fixas do repositório: "Geração falhando" e "Publicação parada", como no Andorinha, no Sabiá e no
Pardal.

De 2026-11-04 a 2026-11-09, as gerações agendadas falharam duas vezes por dia (a API do IBGE não respondia ao
Actions) sem ninguém saber: o GitHub só manda e-mail para quem editou o cron por último, e só com as notificações de
Actions ligadas. Uma issue notifica quem acompanha o repositório e fica visível na página dele.

O mesmo desenho para as duas: falhou, abre a issue (ou comenta nela, se já estiver aberta), com o link da execução; deu
certo, comenta e fecha, se estiver aberta; não houve o que conferir, não faz nada, nem consulta o GitHub.
- "Geração falhando": o job `alert` do workflow gerar chama scripts/alert.py no fim de toda execução agendada. Falhou
  quando o interval ou o generate falhou ou foi cancelado (passar do tempo); passou quando a geração gerou e publicou.
- "Publicação parada": o workflow vigia, separado, chama scripts/watch.py todo dia. Falhou quando a geração publicada
  (`built_at` do catalogo.json) tem mais de `STALE_DAYS` dias. Pega o silêncio, que a outra não vê: o gerar desligado,
  o agendamento que não dispara, o interval que diz "ainda não" por engano. Fica fora do gerar porque um aviso que
  roda dentro dele cala junto com ele.

Só a stdlib, o config e o schedule: os jobs rodam no python3 da máquina, sem instalar as dependências do gerador.
"""
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, Optional, Sequence, Tuple

from . import config, schedule

# A geração é semanal, no domingo: a próxima já devia ter saído 7 dias depois, e mais 2 dias de folga para um
# agendamento atrasado (horas, em 2026-11) e para uma falha que o disparo seguinte conserta. Conferido todo dia, o
# silêncio aparece entre o 9º e o 10º dia.
STALE_DAYS = 9

# Num repositório público sem atividade por tanto tempo, o GitHub desliga todos os agendamentos, inclusive o do vigia
# (gerador/FONTES.md, "Agendamento do GitHub"). Commit conta como atividade, também o do robô.
IDLE_DAYS = 60

# O autor das issues dos avisos, como o gh o escreve: o robô do Actions. Um login de pessoa não tem barra.
ROBOT = "app/github-actions"

Gh = Callable[[Sequence[str]], Tuple[int, str, str]]


class AlertError(RuntimeError):
    """Um comando do gh falhou; a mensagem traz o comando e o que o gh disse."""


def gh_real(args: Sequence[str]) -> Tuple[int, str, str]:
    """O `gh` de verdade, no repositório do projeto."""
    r = subprocess.run(["gh", *args, "--repo", config.GITHUB_REPO], capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def _run(gh: Gh, args: Sequence[str]) -> str:
    code, output, error = gh(list(args))
    if code != 0:
        raise AlertError(f"gh {' '.join(args[:2])} falhou (código {code}): {error.strip() or output.strip()}")
    return output


@dataclass(frozen=True)
class Notice:
    """Uma issue fixa: o título e os textos de abrir, comentar e fechar, onde entram `{when}`, `{run_url}` e
    `{detail}`. `quiet` é o silêncio mínimo entre dois comentários de "segue falhando"; zero comenta a cada falha."""
    title: str
    opening: str
    again: str
    closing: str
    quiet: timedelta = timedelta(0)


GENERATION = Notice(
    "Geração falhando",
    "A geração agendada de {when} falhou: {run_url}\n\n"
    "O motivo fica no relatório da geração (geracao.json), nos artefatos da execução, por 14 dias. A release publicada "
    "continua valendo. O disparo seguinte tenta de novo; cada nova falha comenta aqui, e esta issue fecha sozinha na "
    "primeira geração agendada que passar.",
    "Falhou de novo em {when}: {run_url}",
    "A geração agendada de {when} passou: {run_url}")

STALE = Notice(
    "Publicação parada",
    "Em {when}, {detail}\n\n"
    "A geração é semanal, no domingo, e a última já devia ter saído. O que conferir, nesta ordem:\n\n"
    "1. O workflow [gerar](" + config.REPOSITORY_URL + "/actions/workflows/gerar.yml). Se ele estiver desligado, o "
    "botão \"Enable workflow\" religa o agendamento.\n"
    "2. A última execução agendada dele. Se falhou, o motivo está nela e na issue \"Geração falhando\"; se passou sem "
    "gerar, o job interval diz por quê.\n"
    "3. Se não há execução nos últimos dias, o agendamento do GitHub não disparou. O botão \"Run workflow\", com "
    "\"publish\" marcado, gera e publica na hora.\n\n"
    "Execução que conferiu: {run_url}\n\n"
    "A conferência é diária: enquanto a publicação seguir parada, comenta aqui uma vez por semana, e fecha esta issue "
    "sozinha quando sair uma geração nova.",
    "Segue parada em {when}: {detail} ({run_url})",
    "A publicação voltou em {when}: {detail} ({run_url})",
    quiet=timedelta(days=6, hours=12))  # uma vez por semana, com folga para o agendamento que atrasa

TITLE = GENERATION.title


def outcome(interval: str, generate: str) -> str:
    """'falhou', 'ok' ou 'nada', a partir dos resultados dos jobs (success, failure, cancelled, skipped). O job do aviso só
    roda em execução agendada (o `if` do workflow), e ali 'cancelled' conta como falha: é como termina o job que passa do
    timeout-minutes ("GitHub automatically cancels it"). Pulado (o interval disse "ainda não") não diz nada."""
    if {interval, generate} & {"failure", "cancelled"}:
        return "falhou"
    if generate == "success":
        return "ok"
    return "nada"


def stale_outcome(status: str, built_at: Optional[str], now: datetime,
                  last_commit: Optional[datetime] = None) -> Tuple[str, str]:
    """('falhou' ou 'ok', detalhe) para a idade da geração publicada (`schedule.read_published`). Sem catálogo, ou
    com um que não dá para ler, também é 'falhou': nos dois casos o agendamento não gera
    (`schedule.generation_due`). Com a data do último commit, o detalhe de uma publicação parada diz quando o GitHub
    desliga os agendamentos."""
    if status == schedule.MISSING:
        problem = "não há geração publicada: falta o catalogo.json na raiz, e sem ele o agendamento nunca gera."
    else:
        try:
            days = (now - schedule.parse_utc(built_at)).total_seconds() / 86400
        except ValueError:
            problem = "o catalogo.json publicado não tem uma data legível, e sem ela o agendamento não gera."
        else:
            age = f"a geração publicada é de {built_at} (" + f"{days:.1f}".replace(".", ",") + " dias)"
            if days <= STALE_DAYS:
                return "ok", age
            problem = f"{age}, mais velha que o limite de {STALE_DAYS} dias."
    if last_commit is not None:
        off = (last_commit + timedelta(days=IDLE_DAYS)).strftime("%Y-%m-%d")
        problem += (f" Sem nenhum commit no repositório até {off} ({IDLE_DAYS} dias depois do último), o GitHub "
                    "desliga todos os agendamentos, inclusive o desta conferência, e aí nada mais avisa.")
    return "falhou", problem


def open_issue(gh: Gh, title: str = TITLE) -> Optional[Dict[str, Any]]:
    """A issue aberta pelo robô com o título exato (`number` e `updatedAt`), ou None. O repositório é público: uma issue
    de outra pessoa com o mesmo título calaria o aviso. A lista, e não a busca, que demora a ver issue nova."""
    issues = json.loads(_run(gh, ["issue", "list", "--state", "open", "--limit", "200",
                                  "--json", "number,title,updatedAt,author"]))
    found = [i for i in issues if i.get("title") == title and (i.get("author") or {}).get("login") == ROBOT]
    return min(found, key=lambda i: i["number"]) if found else None


def sync(gh: Gh, result: str, run_url: str, now: datetime, notice: Notice = GENERATION, detail: str = "") -> str:
    """Põe a issue de `notice` de acordo com o resultado. Devolve o que fez: aberta, comentada, avisada há pouco,
    fechada ou nada."""
    if result not in ("falhou", "ok"):
        return "nada"
    text = dict(when=now.strftime("%Y-%m-%d %H:%M UTC"), run_url=run_url, detail=detail)
    issue = open_issue(gh, notice.title)
    if result == "falhou":
        if issue is None:
            _run(gh, ["issue", "create", "--title", notice.title, "--body", notice.opening.format(**text)])
            return "aberta"
        if notice.quiet and now - schedule.parse_utc(issue["updatedAt"]) < notice.quiet:
            return "avisada há pouco"
        _run(gh, ["issue", "comment", str(issue["number"]), "--body", notice.again.format(**text)])
        return "comentada"
    if issue is None:
        return "nada"
    _run(gh, ["issue", "close", str(issue["number"]), "--comment", notice.closing.format(**text)])
    return "fechada"
