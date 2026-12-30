"""Fachada: o que o webhook e a equipe chamam. Junta canal, limpeza, grafo e CRM."""

from __future__ import annotations

import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Callable

from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import MemorySaver

from .auditoria import Auditoria
from .canal import Caixa, Evento, SaidaWhatsApp
from .crm import ClienteCRM, TrevoFalso
from .grafo import Servicos, construir_grafo
from .guardas import limpar_entrada, resposta_de_seguranca
from .horario import agora, quando_a_equipe_responde
from .llm import Analisador, Redator


class Atendimento:
    def __init__(
        self,
        analisador: Analisador,
        redator: Redator,
        trevo: TrevoFalso | None = None,
        pasta_auditoria: str | Path = ".auditoria",
        relogio: Callable[[], datetime] = agora,
    ):
        self.trevo = trevo or TrevoFalso()
        self.crm = ClienteCRM(self.trevo)
        self.saida = SaidaWhatsApp()
        self.auditoria = Auditoria(pasta_auditoria)
        self.caixa = Caixa()
        self.checkpointer = MemorySaver()
        self.relogio = relogio
        self.grafo = construir_grafo(
            Servicos(analisador, redator, self.crm, self.saida, self.auditoria, relogio), self.checkpointer
        )

    @staticmethod
    def _cfg(telefone: str) -> dict:
        return {"configurable": {"thread_id": telefone}}

    # ------------------------------------------------------------ webhook do WhatsApp

    def receber(self, evento: Evento) -> bool:
        """Chamado pelo webhook. Responde na hora; o processamento é separado."""
        return self.caixa.receber(evento)

    def processar(self, telefone: str) -> str | None:
        """Fecha o turno (depois da janela de espera) e roda o grafo. Devolve o que a Bia enviou, se enviou."""
        turno = self.caixa.fechar_turno(telefone)
        if turno is None:
            return None
        texto, tipo = turno
        limpa = limpar_entrada(texto)  # antes do grafo: o texto original não chega ao checkpoint
        antes = len(self.saida.enviadas)
        try:
            self.grafo.invoke(
                {"telefone": telefone, "entrada": limpa.texto, "sinais_entrada": sorted(limpa.sinais), "tipo_entrada": tipo},
                self._cfg(telefone),
            )
        except Exception as e:  # bug nosso ou estado corrompido: a mãe não pode ficar sem resposta
            self.auditoria.registrar(telefone, "erro_grafo", erro=repr(e)[:300])
            if len(self.saida.enviadas) == antes:
                texto_seg = resposta_de_seguranca(["handoff"], quando_a_equipe_responde(self.relogio()))
                self.saida.enviar(telefone, texto_seg)
                self.auditoria.registrar(telefone, "bia", texto=texto_seg, fallback=True, motivo="erro_grafo")
                self.crm.enfileirar("nota", telefone, texto="Erro interno no atendimento automático. Assumir a conversa.")
                self.crm.enfileirar("atribuir", telefone, destino="fila")
                self.crm.processar()
        novas = self.saida.enviadas[antes:]
        return novas[-1][1] if novas else None

    def mensagem(self, telefone: str, texto: str, tipo: str = "texto") -> str | None:
        """Atalho para o terminal e os testes: uma mensagem = um turno."""
        self.receber(Evento(id=str(uuid.uuid4()), telefone=telefone, ts=time.time(), tipo=tipo, texto=texto))
        return self.processar(telefone)

    # ------------------------------------------------------------ eventos da equipe (webhook do Trevo)

    def equipe_assume(self, telefone: str, texto: str) -> None:
        """Uma pessoa da equipe escreveu na conversa: a Bia para de responder."""
        self.saida.enviar(telefone, texto)
        self.auditoria.registrar(telefone, "equipe", texto=texto)
        self.grafo.update_state(
            self._cfg(telefone), {"modo": "humano", "mensagens": [AIMessage(texto, name="equipe")]}, as_node="efetivar"
        )

    def devolver_para_bia(self, telefone: str) -> bool:
        """Devolve a conversa. Recusa se for caso de perda gestacional (base: 'direto para a Renata')."""
        if self.estado(telefone).get("bloqueio_bia"):
            return False
        self.grafo.update_state(self._cfg(telefone), {"modo": "bot"}, as_node="efetivar")
        return True

    # ------------------------------------------------------------ consulta e LGPD

    def estado(self, telefone: str) -> dict:
        return dict(self.grafo.get_state(self._cfg(telefone)).values)

    def apagar(self, telefone: str) -> None:
        """Pedido de exclusão: apaga estado e auditoria da Bia. O Trevo não tem API de exclusão (feito à mão)."""
        self.checkpointer.delete_thread(telefone)
        self.auditoria.apagar(telefone)
        self.caixa.pendentes.pop(telefone, None)
        self.crm.esquecer(telefone)
