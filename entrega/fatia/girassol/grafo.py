"""O grafo do atendimento (LangGraph).

    entrada ─┬─(equipe no controle)──────────────────────────────► FIM (só registra)
             └► analisar ► decidir ─┬─(perda gestacional)► renata ─────────┐
                                    ├─(modelo falhou)────► seguranca ──────┤
                                    └► responder ► validar ─┬─(ok)─────────┤
                                          ▲                 ├─(refazer)┐   │
                                          └─────────────────┼──────────┘   │
                                                            └─(esgotou)► seguranca
                                                                           ▼
                                                                       efetivar ► FIM

O modelo faz duas coisas: ler a conversa (analisar) e escrever o texto (responder).
Todo o resto é código: o que fazer, para quem passar, o que a resposta tem de
conter, se ela pode sair e o que vai para o CRM.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Callable

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from . import guardas, politica
from .auditoria import Auditoria
from .canal import SaidaWhatsApp
from .config import APRESENTAR_COMO_ASSISTENTE, MAX_TENTATIVAS_RESPOSTA, MODELO_ANALISE, MODELO_RESPOSTA, VERSAO_PROMPT
from .crm import ClienteCRM
from .horario import proximo_expediente, quando_a_equipe_responde
from .llm import Analisador, Redator
from .modelos import Estado
from .prompts import INSTRUCOES, NOMES_FATOS, contexto_do_turno


@dataclass
class Servicos:
    analisador: Analisador
    redator: Redator
    crm: ClienteCRM
    saida: SaidaWhatsApp
    auditoria: Auditoria
    relogio: Callable[[], datetime]


def _bia_ja_falou(estado: Estado) -> bool:
    return any(isinstance(m, AIMessage) and getattr(m, "name", None) != "equipe" for m in estado.get("mensagens", []))


def construir_grafo(s: Servicos, checkpointer: BaseCheckpointSaver | None = None):
    # ------------------------------------------------------------------ nós

    def entrada(estado: Estado) -> dict:
        texto = estado["entrada"]
        sinais = set(estado.get("sinais_entrada", []))
        if estado.get("tipo_entrada") == "imagem":
            sinais.add("documento_enviado")
        s.auditoria.registrar(
            estado["telefone"], "mae", texto=texto, tipo=estado.get("tipo_entrada", "texto"), sinais=sorted(sinais)
        )
        base = {
            "mensagens": [HumanMessage(texto)],
            "acao": "responder",
            "sinais": sorted(sinais),
            "resposta": None,
            "tentativas": 0,
            "violacoes": [],
            "obrigacoes": [],
            "destino_handoff": None,
            "prioridade": None,
            "usou_fallback": False,
            "modo": estado.get("modo", "bot"),
            "fatos": estado.get("fatos", {}),
            "handoff_feito": estado.get("handoff_feito", False),
        }
        if estado.get("modo") == "humano":
            base["acao"] = "silencio"  # a equipe assumiu: a Bia não fala
        return base

    def analisar(estado: Estado) -> dict:
        sinais = set(estado["sinais"])
        fatos = estado.get("fatos", {})
        hoje = s.relogio().date()
        try:
            analise = s.analisador.analisar(estado["mensagens"], fatos, hoje.isoformat())
        except Exception as e:  # timeout, API fora, saída inválida
            s.auditoria.registrar(estado["telefone"], "erro_modelo", etapa="analise", erro=repr(e)[:300])
            return {"sinais": sorted(sinais | {"falha_modelo"}), "resumo": "falha na análise automática"}
        # União: basta a regex OU o modelo detectar um sinal (viés para segurança).
        sinais |= politica.sinais_do_modelo(analise)
        return {
            "sinais": sorted(sinais),
            "fatos": politica.mesclar_fatos(fatos, analise, hoje),
            "resumo": analise.resumo,
        }

    def decidir(estado: Estado) -> dict:
        d = politica.decidir(
            set(estado["sinais"]),
            estado.get("fatos", {}),
            estado.get("handoff_feito", False),
            primeira_resposta=not _bia_ja_falou(estado),
            apresentar=APRESENTAR_COMO_ASSISTENTE,
        )
        return {
            "acao": d.acao,
            "destino_handoff": d.destino_handoff,
            "prioridade": d.prioridade,
            "obrigacoes": d.obrigacoes,
        }

    def responder(estado: Estado) -> dict:
        agora = s.relogio()
        quando = quando_a_equipe_responde(agora)
        fatos = estado.get("fatos", {})
        faltando = [NOMES_FATOS[k] for k in NOMES_FATOS if not fatos.get(k)]
        instrucoes = [INSTRUCOES[o].format(quando=quando) for o in estado["obrigacoes"]]
        contexto = contexto_do_turno(
            hoje=agora.strftime("%d/%m/%Y (%A)"),
            quando_equipe=quando,
            fatos=fatos,
            faltando=faltando,
            instrucoes=instrucoes,
            feedback=estado.get("violacoes") or None,
        )
        try:
            texto = s.redator.redigir(estado["mensagens"], contexto)
        except Exception as e:
            s.auditoria.registrar(estado["telefone"], "erro_modelo", etapa="resposta", erro=repr(e)[:300])
            return {"resposta": None, "violacoes": ["falha_modelo"], "tentativas": estado["tentativas"] + 1}
        return {"resposta": texto, "tentativas": estado["tentativas"] + 1}

    def validar(estado: Estado) -> dict:
        if estado.get("resposta") is None:
            return {}
        problemas = guardas.validar(estado["resposta"], estado["obrigacoes"])
        if problemas:
            s.auditoria.registrar(
                estado["telefone"], "bloqueada", texto=estado["resposta"], problemas=problemas,
                tentativa=estado["tentativas"],
            )
        return {"violacoes": problemas}

    def seguranca(estado: Estado) -> dict:
        obrig = list(estado.get("obrigacoes", []))
        if "status" not in obrig and "handoff" not in obrig:
            obrig.append("handoff")
        return {
            "resposta": guardas.resposta_de_seguranca(obrig, quando_a_equipe_responde(s.relogio())),
            "destino_handoff": estado.get("destino_handoff") or "fila",
            "usou_fallback": True,
        }

    def renata(estado: Estado) -> dict:
        return {"resposta": guardas.TEXTO_PERDA, "modo": "humano", "bloqueio_bia": "perda"}

    def efetivar(estado: Estado) -> dict:
        tel = estado["telefone"]
        texto = estado["resposta"]
        s.saida.enviar(tel, texto)
        s.auditoria.registrar(
            tel, "bia", texto=texto, acao=estado["acao"], obrigacoes=estado.get("obrigacoes", []),
            tentativas=estado.get("tentativas", 0), fallback=estado.get("usou_fallback", False),
            destino=estado.get("destino_handoff"), versao_prompt=VERSAO_PROMPT,
            modelos=[MODELO_ANALISE, MODELO_RESPOSTA],
        )

        # CRM: tudo para a caixa de saída; a resposta à mãe já saiu.
        fatos = estado.get("fatos", {})
        campos = {k: v for k, v in fatos.items() if estado.get("fatos_no_crm", {}).get(k) != v}
        if campos:
            s.crm.enfileirar("contato", tel, campos=campos)
        destino = estado.get("destino_handoff")
        novo_handoff = bool(destino) and (not estado.get("handoff_feito") or estado.get("prioridade") or destino == "renata")
        if novo_handoff:
            s.crm.enfileirar("nota", tel, texto=_nota_para_equipe(estado, s.relogio()))
            s.crm.enfileirar("atribuir", tel, destino=destino)
        s.crm.processar()

        return {
            "mensagens": [AIMessage(texto)],
            "fatos_no_crm": dict(fatos),
            "handoff_feito": estado.get("handoff_feito", False) or novo_handoff,
        }

    # ------------------------------------------------------------------ arestas

    def depois_da_entrada(estado: Estado) -> str:
        return END if estado.get("acao") == "silencio" else "analisar"

    def depois_de_decidir(estado: Estado) -> str:
        if estado["acao"] == "renata":
            return "renata"
        if "falha_modelo" in estado["sinais"]:
            return "seguranca"
        return "responder"

    def depois_de_validar(estado: Estado) -> str:
        if not estado.get("violacoes"):
            return "efetivar"
        if "falha_modelo" in estado["violacoes"] or estado["tentativas"] >= MAX_TENTATIVAS_RESPOSTA:
            return "seguranca"
        return "responder"

    g = StateGraph(Estado)
    for nome, fn in [
        ("entrada", entrada), ("analisar", analisar), ("decidir", decidir), ("responder", responder),
        ("validar", validar), ("seguranca", seguranca), ("renata", renata), ("efetivar", efetivar),
    ]:
        g.add_node(nome, fn)
    g.add_edge(START, "entrada")
    g.add_conditional_edges("entrada", depois_da_entrada, ["analisar", END])
    g.add_edge("analisar", "decidir")
    g.add_conditional_edges("decidir", depois_de_decidir, ["renata", "seguranca", "responder"])
    g.add_edge("responder", "validar")
    g.add_conditional_edges("validar", depois_de_validar, ["efetivar", "responder", "seguranca"])
    g.add_edge("seguranca", "efetivar")
    g.add_edge("renata", "efetivar")
    g.add_edge("efetivar", END)
    return g.compile(checkpointer=checkpointer or MemorySaver())


_SITUACAO = {
    "clt": "registrada (CLT)", "mei": "MEI", "autonoma": "autônoma", "desempregada": "desempregada",
    "rural": "trabalhadora rural", "nunca_contribuiu": "nunca trabalhou nem contribuiu", "outra": "outra",
}


def _nota_para_equipe(estado: Estado, agora: datetime) -> str:
    f = estado.get("fatos", {})
    sinais = set(estado.get("sinais", []))
    cabeca = []
    if "perda_gestacional" in sinais:
        cabeca.append("[URGENTE] Perda gestacional. Bia NÃO seguiu o roteiro. Renata falar pessoalmente.")
    if "suspeita_golpe" in sinais:
        cabeca.append("[PRIORIDADE] Mãe relata contato suspeito em nome da Girassol.")
    if "pergunta_status_processo" in sinais:
        cabeca.append("Pergunta sobre pedido em andamento. Confirmar identidade antes de informar (pode ser outro número).")
    if "pergunta_sobre_terceiro" in sinais:
        cabeca.append("Pediu informação de terceiro; Bia negou.")
    if {"cpf_enviado", "senha_enviada", "documento_enviado"} & sinais:
        cabeca.append("Mãe mandou dado sensível pela conversa (removido do registro da Bia; conferir a caixa do Trevo).")
    if "quer_humano" in sinais:
        cabeca.append("Pediu para falar com uma pessoa.")
    if estado.get("usou_fallback"):
        cabeca.append("Bia usou resposta de segurança neste turno.")
    data = f.get("data_bebe")
    quando = (" (já nasceu)" if f.get("bebe_nascido") else " (previsão)") if data else ""
    corpo = (
        f"Nome: {f.get('nome', '?')} | Bebê: {data or '?'}{quando} | "
        f"Trabalho: {_SITUACAO.get(f.get('situacao_trabalho', ''), '?')} | Resumo: {estado.get('resumo', '')}"
    )
    # Janela de 24h do WhatsApp: depois dela só modelo pago. Sexta 22h -> segunda 9h já passou.
    fecha = agora + timedelta(hours=24)
    aviso = f"Janela do WhatsApp fecha {fecha:%d/%m %H:%M}" + (
        " (ANTES do próximo expediente: responder hoje ou usar modelo aprovado)"
        if fecha < proximo_expediente(agora) else ""
    )
    return "\n".join([*cabeca, corpo, aviso])
