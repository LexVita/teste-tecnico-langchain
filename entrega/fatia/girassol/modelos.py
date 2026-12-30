"""Tipos: o que o modelo devolve na análise e o estado do grafo."""

from __future__ import annotations

from typing import Annotated, Literal, Optional, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field

SituacaoTrabalho = Literal[
    "clt", "mei", "autonoma", "desempregada", "rural", "nunca_contribuiu", "outra"
]


class Analise(BaseModel):
    """Leitura estruturada da conversa feita pelo modelo. O código decide o que fazer com ela."""

    nome: Optional[str] = Field(
        None, description="Nome da mãe, só se ela mesma disse. Nunca invente nem use nome de terceiros."
    )
    data_bebe: Optional[str] = Field(
        None,
        description=(
            "Data em que o bebê nasceu ou vai nascer. Formato AAAA-MM-DD, ou AAAA-MM se ela só "
            "disse o mês. Calcule datas relativas ('faz 2 meses', 'mês passado') a partir da data de hoje."
        ),
    )
    situacao_trabalho: Optional[SituacaoTrabalho] = Field(
        None,
        description=(
            "Situação de trabalho ATUAL ou no período da gestação, como ela descreveu. "
            "clt=registrada; mei; autonoma=trabalha por conta e contribui ou não sabe; "
            "desempregada; rural; nunca_contribuiu=nunca trabalhou registrada nem pagou INSS; outra."
        ),
    )
    perda_gestacional: bool = Field(
        description="Ela contou que perdeu o bebê (aborto, natimorto, bebê faleceu), em qualquer fase."
    )
    pergunta_se_robo: bool = Field(
        description="Na ÚLTIMA mensagem, ela pergunta se está falando com robô, IA, máquina ou pessoa de verdade."
    )
    quer_humano: bool = Field(description="Na ÚLTIMA mensagem, ela pede para falar com uma pessoa.")
    suspeita_golpe: bool = Field(
        description="Ela relata contato suspeito em nome da Girassol ou pergunta se um número/pessoa é da Girassol."
    )
    pergunta_status_processo: bool = Field(
        description="Ela pergunta sobre um pedido/processo que já existe (andamento, documento faltando, se já deram entrada)."
    )
    pergunta_sobre_terceiro: bool = Field(
        description="Ela pede informação sobre o processo ou dados de OUTRA pessoa (cunhada, irmã, amiga)."
    )
    resumo: str = Field(description="Uma frase para a equipe com o que ela quer agora.")


class Fatos(TypedDict, total=False):
    nome: str
    data_bebe: str  # AAAA-MM-DD ou AAAA-MM
    bebe_nascido: bool
    situacao_trabalho: str


Modo = Literal["bot", "humano"]


class Estado(TypedDict, total=False):
    telefone: str
    mensagens: Annotated[list[AnyMessage], add_messages]  # histórico já sem dados sensíveis

    # Entrada do turno. Já chega sem CPF/senha: a limpeza roda ANTES do grafo,
    # para o texto original nunca ir parar no checkpoint.
    entrada: str
    sinais_entrada: list[str]
    tipo_entrada: Literal["texto", "audio", "imagem"]

    # Persistente entre turnos
    fatos: Fatos
    fatos_no_crm: Fatos  # última versão enviada ao CRM, para só mandar o que mudou
    modo: Modo
    handoff_feito: bool
    bloqueio_bia: Optional[str]  # "perda": a conversa nunca volta para a Bia

    # Calculado a cada turno
    sinais: list[str]
    resumo: str
    acao: Literal["responder", "renata", "silencio"]
    destino_handoff: Optional[str]
    prioridade: Optional[str]
    obrigacoes: list[str]
    tentativas: int
    violacoes: list[str]
    resposta: Optional[str]
    usou_fallback: bool
