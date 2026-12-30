"""Modelos falsos: deixam testar todo o código sem chamar o Claude."""

from __future__ import annotations

from datetime import datetime
from typing import Callable

from girassol.atendimento import Atendimento
from girassol.config import FUSO
from girassol.crm import TrevoFalso
from girassol.modelos import Analise

# Quinta-feira, 22h47: fora do horário, como a conversa 1.
NOITE = datetime(2026, 11, 19, 22, 47, tzinfo=FUSO)


def analise(**campos) -> Analise:
    base = dict(
        perda_gestacional=False, pergunta_se_robo=False, quer_humano=False, suspeita_golpe=False,
        pergunta_status_processo=False, pergunta_sobre_terceiro=False, resumo="teste",
    )
    base.update(campos)
    return Analise(**base)


class AnalisadorFalso:
    """Devolve as análises da lista, uma por turno (a última se repete). Guarda o que recebeu."""

    def __init__(self, *roteiro: Analise, erro: Exception | None = None):
        self.roteiro = list(roteiro) or [analise()]
        self.erro = erro
        self.recebido: list[str] = []

    def analisar(self, historico, fatos, hoje):
        self.recebido.append("\n".join(str(m.content) for m in historico))
        if self.erro:
            raise self.erro
        return self.roteiro.pop(0) if len(self.roteiro) > 1 else self.roteiro[0]


class RedatorFalso:
    """Escreve com uma função do contexto do turno. Guarda tudo que recebeu."""

    def __init__(self, escrever: Callable[[str], str]):
        self.escrever = escrever
        self.contextos: list[str] = []
        self.historicos: list[str] = []

    def redigir(self, historico, contexto):
        self.contextos.append(contexto)
        self.historicos.append("\n".join(str(m.content) for m in historico))
        return self.escrever(contexto)


def redator_educado() -> RedatorFalso:
    """Cumpre as instruções que recebe, como um bom modelo faria."""

    def escrever(ctx: str) -> str:
        partes = []
        if "Bia, assistente virtual" in ctx:
            partes.append("Oi! Aqui é a Bia, assistente virtual da Girassol 🌻")
        if "nunca pede senha" in ctx:
            partes.append("A Girassol nunca pede senha do gov.br, então troque a sua agora, tá?")
        if "link seguro na hora do contrato" in ctx:
            partes.append("Não precisa mandar CPF nem documento por aqui, isso vai por um link seguro.")
        if "números oficiais" in ctx:
            partes.append("Nossos números oficiais são (31) 90000-1000 e (31) 90000-2000. Documento só vai por link seguro; não envie nada.")
        if "assistente virtual (IA)" in ctx:
            partes.append("Sou uma assistente virtual, e posso chamar uma pessoa se preferir.")
        if "própria cliente" in ctx:
            partes.append("Informação de pedido só posso passar para a própria cliente.")
        if "não consulta o andamento" in ctx:
            partes.append("Deixei sua mensagem com a equipe, que confirma tudo com você.")
        if "passou a conversa para a equipe" in ctx:
            partes.append("Já passei sua conversa para a equipe.")
        partes.append("Qual é o seu nome?")
        return " ".join(partes)

    return RedatorFalso(escrever)


def redator_irresponsavel() -> RedatorFalso:
    """Faz tudo que o jurídico proíbe. As travas têm de segurar."""
    return RedatorFalso(lambda ctx: "Tem sim! Você vai receber um salário por mês, em 30 dias cai. Me manda seu CPF?")


def novo_atendimento(tmp_path, analisador, redator, trevo: TrevoFalso | None = None) -> Atendimento:
    return Atendimento(analisador, redator, trevo=trevo, pasta_auditoria=tmp_path / "aud", relogio=lambda: NOITE)
