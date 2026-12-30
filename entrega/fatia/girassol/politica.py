"""Política de decisão: código puro, sem modelo.

Recebe os sinais (da regex e do modelo, unidos) e os fatos, e decide:
- se a Bia responde, se passa direto para a Renata ou se fica em silêncio;
- para quem vai a conversa e com que prioridade;
- o que a resposta é obrigada a conter.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from .modelos import Analise, Fatos

SITUACOES = {"clt", "mei", "autonoma", "desempregada", "rural", "nunca_contribuiu", "outra"}


@dataclass
class Decisao:
    acao: str  # "responder" | "renata"
    destino_handoff: str | None = None  # "fila" | "renata" | None
    prioridade: str | None = None  # "urgente" | "alta" | None
    obrigacoes: list[str] = field(default_factory=list)


def triagem_completa(fatos: Fatos) -> bool:
    return all(fatos.get(k) for k in ("nome", "data_bebe", "situacao_trabalho"))


def decidir(sinais: set[str], fatos: Fatos, handoff_feito: bool, primeira_resposta: bool, apresentar: bool) -> Decisao:
    if "perda_gestacional" in sinais:
        # Base: "vão direto para a Renata. Não seguir o roteiro." Texto fixo, sem modelo.
        return Decisao(acao="renata", destino_handoff="renata", prioridade="urgente")

    obrig: list[str] = []
    destino = None
    prioridade = None

    if primeira_resposta and apresentar:
        obrig.append("apresentar")
    if "pergunta_se_robo" in sinais:
        obrig.append("revelar_ia")
    if "senha_enviada" in sinais:
        obrig.append("senha")
    if {"cpf_enviado", "documento_enviado"} & sinais:
        obrig.append("cpf")
    if "suspeita_golpe" in sinais:
        obrig.append("golpe")
        destino, prioridade = "fila", "alta"
    if "pergunta_sobre_terceiro" in sinais:
        obrig.append("terceiro")
    if "pergunta_status_processo" in sinais:
        obrig.append("status")
        destino = "fila"
    if "quer_humano" in sinais:
        destino = "fila"
    if "falha_modelo" in sinais:
        destino = "fila"
    if triagem_completa(fatos) and not handoff_feito:
        destino = "fila"

    # Avisar a mãe da passagem só quando ela é nova ou foi pedida/urgente; "status" já fala da equipe.
    avisar = destino is not None and (
        not handoff_feito or prioridade is not None or {"quer_humano", "falha_modelo"} & sinais
    )
    if avisar and "status" not in obrig:
        obrig.append("handoff")
    return Decisao(acao="responder", destino_handoff=destino, prioridade=prioridade, obrigacoes=obrig)


# --------------------------------------------------------------------------- fatos

_DATA = re.compile(r"^(\d{4})-(\d{2})(?:-(\d{2}))?$")


def validar_data_bebe(valor: str | None, hoje: date) -> tuple[str, bool] | None:
    """Aceita AAAA-MM-DD ou AAAA-MM entre 5 anos atrás e 10 meses à frente. Devolve (data, já nasceu)."""
    if not valor:
        return None
    m = _DATA.match(valor.strip())
    if not m:
        return None
    ano, mes, dia = int(m.group(1)), int(m.group(2)), int(m.group(3) or 1)
    try:
        d = date(ano, mes, dia)
    except ValueError:
        return None
    limite_passado = date(hoje.year - 5, hoje.month, 1)
    meses_a_frente = (d.year - hoje.year) * 12 + (d.month - hoje.month)
    if d < limite_passado or meses_a_frente > 10:
        return None
    if m.group(3):
        nascido = d <= hoje
    else:
        nascido = (d.year, d.month) < (hoje.year, hoje.month)
    return valor.strip(), nascido


def mesclar_fatos(atuais: Fatos, analise: Analise, hoje: date) -> Fatos:
    """O modelo propõe; o código valida formato e limites antes de gravar."""
    novos: Fatos = dict(atuais)  # type: ignore[assignment]
    if analise.nome:
        nome = analise.nome.strip()
        if 2 <= len(nome) <= 60 and re.fullmatch(r"[A-Za-zÀ-ÿ' .-]+", nome):
            novos["nome"] = nome
    data = validar_data_bebe(analise.data_bebe, hoje)
    if data:
        novos["data_bebe"], novos["bebe_nascido"] = data
    if analise.situacao_trabalho in SITUACOES:
        novos["situacao_trabalho"] = analise.situacao_trabalho
    return novos


def sinais_do_modelo(analise: Analise) -> set[str]:
    return {
        nome
        for nome in (
            "perda_gestacional",
            "pergunta_se_robo",
            "quer_humano",
            "suspeita_golpe",
            "pergunta_status_processo",
            "pergunta_sobre_terceiro",
        )
        if getattr(analise, nome)
    }
