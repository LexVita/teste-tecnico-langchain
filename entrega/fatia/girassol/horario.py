"""Horário de atendimento humano. O código calcula; o modelo só recebe o texto pronto."""

from __future__ import annotations

from datetime import datetime, timedelta

from .config import DIAS_UTEIS, FUSO, HORA_ABRE, HORA_FECHA

_DIAS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]


def agora() -> datetime:
    return datetime.now(FUSO)


def em_horario(dt: datetime) -> bool:
    return dt.weekday() in DIAS_UTEIS and HORA_ABRE <= dt.hour < HORA_FECHA


def quando_a_equipe_responde(dt: datetime) -> str:
    """Texto curto para a mãe: 'em instantes', 'amanhã a partir das 9h', 'segunda a partir das 9h'."""
    if em_horario(dt):
        return "em instantes"
    dia = dt
    if dt.hour >= HORA_ABRE or dt.weekday() not in DIAS_UTEIS:
        dia = dt + timedelta(days=1)
    while dia.weekday() not in DIAS_UTEIS:
        dia += timedelta(days=1)
    if dia.date() == dt.date():
        return f"hoje a partir das {HORA_ABRE}h"
    if dia.date() == (dt + timedelta(days=1)).date():
        return f"amanhã a partir das {HORA_ABRE}h"
    return f"{_DIAS[dia.weekday()]} a partir das {HORA_ABRE}h"


def proximo_expediente(dt: datetime) -> datetime:
    """Início do próximo período com gente (ou agora, se já estiver no horário)."""
    if em_horario(dt):
        return dt
    dia = dt if (dt.hour < HORA_ABRE and dt.weekday() in DIAS_UTEIS) else dt + timedelta(days=1)
    while dia.weekday() not in DIAS_UTEIS:
        dia += timedelta(days=1)
    return dia.replace(hour=HORA_ABRE, minute=0, second=0, microsecond=0)
