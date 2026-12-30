"""Chamadas ao Claude via LangChain. Duas funções pequenas, fáceis de trocar por falsas nos testes.

Notas sobre o Claude Haiku 5.5 (guia de migração oficial, consultado em 30/12/2026):
- `temperature`, `top_p` e `top_k` retornam erro 400: não enviamos nenhum deles.
- O raciocínio adaptativo vem ligado e conta no `max_tokens`. Na análise ele fica
  desligado (é extração, e a chamada de ferramenta forçada pularia o raciocínio de
  qualquer jeito). Na redação fica em esforço baixo, com folga de tokens.
- Mensagem final do assistente (prefill) dá 400: a conversa sempre termina na mãe.
- No Sonnet/Opus 5.x, `tool_choice` forçado dá 400. Por isso, para eles, a saída
  estruturada usa o modo json_schema (saída estruturada nativa).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Protocol

from langchain_anthropic import ChatAnthropic
from langchain_core.messages import AIMessage, AnyMessage, BaseMessage, HumanMessage, SystemMessage

from .config import MODELO_ANALISE, MODELO_RESPOSTA, PRECOS
from .modelos import Analise
from .prompts import ANALISE_SISTEMA, RESPOSTA_SISTEMA

ESFORCO_RESPOSTA = os.getenv("ESFORCO_RESPOSTA", "low")  # low | medium | high | desligado


# --------------------------------------------------------------------------- custo

@dataclass
class Custo:
    """Soma tokens e dólares de todas as chamadas reais."""

    chamadas: int = 0
    por_modelo: dict = field(default_factory=dict)

    def registrar(self, modelo: str, msg: AIMessage | None) -> None:
        if msg is None or not getattr(msg, "usage_metadata", None):
            return
        u = msg.usage_metadata
        det = u.get("input_token_details", {}) or {}
        lido = det.get("cache_read", 0) or 0
        escrito = det.get("cache_creation", 0) or 0
        normal = u["input_tokens"] - lido - escrito  # input_tokens do LangChain já inclui o cache
        m = self.por_modelo.setdefault(modelo, {"entrada": 0, "saida": 0, "cache_lido": 0, "cache_escrito": 0})
        m["entrada"] += normal
        m["saida"] += u["output_tokens"]  # inclui tokens de raciocínio
        m["cache_lido"] += lido
        m["cache_escrito"] += escrito
        self.chamadas += 1

    def dolares(self) -> float:
        total = 0.0
        for modelo, m in self.por_modelo.items():
            p_in, p_out, p_lido, p_escrito = PRECOS.get(modelo, PRECOS["claude-sonnet-5-6"])
            total += (
                m["entrada"] * p_in + m["saida"] * p_out + m["cache_lido"] * p_lido + m["cache_escrito"] * p_escrito
            ) / 1_000_000
        return total


# --------------------------------------------------------------------------- interfaces

class Analisador(Protocol):
    def analisar(self, historico: list[AnyMessage], fatos: dict, hoje: str) -> Analise: ...


class Redator(Protocol):
    def redigir(self, historico: list[AnyMessage], contexto: str) -> str: ...


def _eh_haiku(nome: str) -> bool:
    return "haiku" in nome


def modelo_chat(nome: str, max_tokens: int, esforco: str | None) -> ChatAnthropic:
    """esforco=None ou 'desligado' desliga o raciocínio; senão, adaptativo com esse esforço."""
    extras: dict = {}
    if esforco in (None, "desligado"):
        extras["thinking"] = {"type": "disabled"}
    else:
        extras["thinking"] = {"type": "adaptive"}
        extras["output_config"] = {"effort": esforco}
    # timeout curto: a mãe está esperando; falha vira resposta de segurança, não silêncio.
    return ChatAnthropic(model=nome, max_tokens=max_tokens, timeout=25, max_retries=2, **extras)


def saida_estruturada(nome: str, esquema, max_tokens: int):
    """Haiku: ferramenta forçada, sem raciocínio. Sonnet/Opus 5.x: json_schema nativo."""
    if _eh_haiku(nome):
        return modelo_chat(nome, max_tokens, None).with_structured_output(esquema, include_raw=True)
    return modelo_chat(nome, max_tokens, "low").with_structured_output(
        esquema, method="json_schema", include_raw=True
    )


def texto_da_resposta(msg: BaseMessage) -> str:
    """Junta só os blocos de texto (ignora blocos de raciocínio)."""
    if isinstance(msg.content, str):
        return msg.content.strip()
    return "".join(
        b.get("text", "") for b in msg.content if isinstance(b, dict) and b.get("type") == "text"
    ).strip()


def _transcrever(historico: list[AnyMessage]) -> str:
    linhas = []
    for m in historico:
        if isinstance(m, HumanMessage):
            quem = "Mãe"
        elif getattr(m, "name", None) == "equipe":
            quem = "Equipe"
        else:
            quem = "Bia"
        linhas.append(f"{quem}: {m.content}")
    return "\n".join(linhas)


def alternar_papeis(historico: list[AnyMessage]) -> list[AnyMessage]:
    """Converte o histórico para a API: papéis alternados, começa e termina na mãe.

    - Mensagens seguidas do mesmo lado viram uma só (a mãe manda rajadas; a equipe
      pode falar e depois a Bia).
    - Mensagens da equipe entram como do assistente, marcadas.
    - Se o histórico começar pelo assistente, entra uma marca do sistema antes.
    """
    saida: list[AnyMessage] = []
    for m in historico:
        if isinstance(m, HumanMessage):
            texto, classe = str(m.content), HumanMessage
        else:
            prefixo = "[mensagem da equipe] " if getattr(m, "name", None) == "equipe" else ""
            texto, classe = prefixo + str(m.content), AIMessage
        if saida and isinstance(saida[-1], classe):
            saida[-1] = classe(f"{saida[-1].content}\n{texto}")
        else:
            saida.append(classe(texto))
    if saida and isinstance(saida[0], AIMessage):
        saida.insert(0, HumanMessage("[início da conversa]"))
    return saida


class AnalisadorClaude:
    def __init__(self, custo: Custo, modelo: str = MODELO_ANALISE):
        self.nome = modelo
        self.custo = custo
        self.cadeia = saida_estruturada(modelo, Analise, 1024)

    def analisar(self, historico: list[AnyMessage], fatos: dict, hoje: str) -> Analise:
        pedido = (
            f"Hoje é {hoje}.\nFatos já registrados: {fatos or 'nenhum'}.\n\n"
            f"Conversa até agora:\n{_transcrever(historico)}"
        )
        # cache_control no sistema guarda também a definição da ferramenta (vem antes no prefixo).
        sistema = SystemMessage(
            content=[{"type": "text", "text": ANALISE_SISTEMA, "cache_control": {"type": "ephemeral"}}]
        )
        saida = self.cadeia.invoke([sistema, HumanMessage(pedido)])
        self.custo.registrar(self.nome, saida.get("raw"))
        if saida.get("parsing_error") or saida.get("parsed") is None:
            raise ValueError(f"análise inválida: {saida.get('parsing_error')}")
        return saida["parsed"]


class RedatorClaude:
    def __init__(self, custo: Custo, modelo: str = MODELO_RESPOSTA, esforco: str = ESFORCO_RESPOSTA):
        self.nome = modelo
        self.custo = custo
        # Folga de tokens: o raciocínio conta no max_tokens. O tamanho da resposta é
        # limitado pelo prompt e conferido na validação, não aqui.
        self.llm = modelo_chat(modelo, 2000, esforco)

    def redigir(self, historico: list[AnyMessage], contexto: str) -> str:
        # Bloco fixo com cache_control: persona + regras + base são iguais em toda chamada.
        sistema = SystemMessage(
            content=[
                {"type": "text", "text": RESPOSTA_SISTEMA, "cache_control": {"type": "ephemeral"}},
                {"type": "text", "text": contexto},
            ]
        )
        saida = self.llm.invoke([sistema, *alternar_papeis(historico)])
        self.custo.registrar(self.nome, saida)
        if getattr(saida, "response_metadata", {}).get("stop_reason") in ("refusal", "max_tokens"):
            raise ValueError(f"resposta interrompida: {saida.response_metadata.get('stop_reason')}")
        return texto_da_resposta(saida)
