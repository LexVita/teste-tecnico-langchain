"""CRM Trevo simulado, com as falhas descritas em material/04, e o cliente que convive com elas.

Trevo real: ~800 ms, ~3% de timeout (às vezes o registro foi criado mesmo assim),
20 chamadas/min, cai ~1x por semana por 10-20 min.

A conversa nunca espera o CRM: as operações vão para uma caixa de saída e são
tentadas de novo depois. Para não duplicar contato quando um POST estoura o
tempo mas foi gravado, o cliente sempre faz GET pelo telefone antes de criar.
"""

from __future__ import annotations

import random
import time
from collections import deque
from dataclasses import dataclass, field
from itertools import count


class CRMTimeout(Exception):
    pass


class CRMForaDoAr(Exception):
    pass


class CRMLimite(Exception):
    pass


class TrevoFalso:
    """Imita só as 5 chamadas que a API do Trevo tem."""

    def __init__(self, taxa_timeout: float = 0.0, fora_do_ar: bool = False, semente: int = 7, limite_por_min: int = 20):
        self.contatos: dict[int, dict] = {}
        self.notas: list[tuple[int, str]] = []
        self.atribuicoes: list[tuple[int, str]] = []
        self.taxa_timeout = taxa_timeout
        self.fora_do_ar = fora_do_ar
        self.limite_por_min = limite_por_min
        self._chamadas: deque[float] = deque()
        self._ids = count(1)
        self._rng = random.Random(semente)

    def _entrada(self) -> None:
        if self.fora_do_ar:
            raise CRMForaDoAr()
        agora = time.monotonic()
        while self._chamadas and agora - self._chamadas[0] > 60:
            self._chamadas.popleft()
        if len(self._chamadas) >= self.limite_por_min:
            raise CRMLimite()
        self._chamadas.append(agora)

    def _talvez_timeout(self, depois_de_gravar: bool) -> None:
        if self._rng.random() < self.taxa_timeout:
            # Metade das vezes o Trevo gravou mesmo assim (o pior caso).
            if depois_de_gravar or self._rng.random() < 0.5:
                raise CRMTimeout()

    # GET /contatos?telefone=
    def buscar_contato(self, telefone: str) -> dict | None:
        self._entrada()
        self._talvez_timeout(False)
        for cid, c in self.contatos.items():
            if c["telefone"] == telefone:
                return {"id": cid, "conversa_id": cid, **c}
        return None

    # POST /contatos
    def criar_contato(self, telefone: str) -> dict:
        self._entrada()
        cid = next(self._ids)
        self.contatos[cid] = {"telefone": telefone}
        self._talvez_timeout(True)
        return {"id": cid, "conversa_id": cid}

    # PATCH /contatos/{id}
    def atualizar_contato(self, cid: int, campos: dict) -> None:
        self._entrada()
        self.contatos[cid].update(campos)
        self._talvez_timeout(True)  # PATCH é idempotente: repetir não faz mal

    # POST /conversas/{id}/notas
    def escrever_nota(self, conversa_id: int, texto: str) -> None:
        self._entrada()
        self.notas.append((conversa_id, texto))
        self._talvez_timeout(True)

    # POST /conversas/{id}/atribuir
    def atribuir(self, conversa_id: int, destino: str) -> None:
        self._entrada()
        self.atribuicoes.append((conversa_id, destino))
        self._talvez_timeout(True)


@dataclass
class Operacao:
    tipo: str  # "contato" | "nota" | "atribuir"
    telefone: str
    dados: dict
    tentativas: int = 0


@dataclass
class ClienteCRM:
    """Caixa de saída com novas tentativas. Em produção é uma tabela no Postgres lida por um worker."""

    trevo: TrevoFalso
    pendentes: list[Operacao] = field(default_factory=list)
    concluidas: list[Operacao] = field(default_factory=list)
    erros: list[str] = field(default_factory=list)
    max_tentativas: int = 8
    ids: dict[str, dict] = field(default_factory=dict)  # telefone -> {"id", "conversa_id"}, evita GET repetido

    def enfileirar(self, tipo: str, telefone: str, **dados) -> None:
        self.pendentes.append(Operacao(tipo, telefone, dados))

    def esquecer(self, telefone: str) -> None:
        """Pedido de exclusão: descarta o que ainda não foi enviado ao Trevo."""
        self.pendentes = [o for o in self.pendentes if o.telefone != telefone]
        self.ids.pop(telefone, None)

    def _garantir_contato(self, telefone: str) -> dict:
        # Sempre GET antes de POST: se um POST anterior estourou o tempo mas gravou,
        # o GET acha o contato e não duplicamos. Só guardamos o id depois de confirmado.
        if telefone in self.ids:
            return self.ids[telefone]
        achado = self.trevo.buscar_contato(telefone) or self.trevo.criar_contato(telefone)
        self.ids[telefone] = {"id": achado["id"], "conversa_id": achado["conversa_id"]}
        return self.ids[telefone]

    def _executar(self, op: Operacao) -> None:
        contato = self._garantir_contato(op.telefone)
        if op.tipo == "contato":
            self.trevo.atualizar_contato(contato["id"], op.dados["campos"])
        elif op.tipo == "nota":
            # Sem chave de idempotência no Trevo: um timeout pós-gravação pode duplicar a nota.
            # Aceitamos (nota repetida não faz mal), ver ARQUITETURA.md.
            self.trevo.escrever_nota(contato["conversa_id"], op.dados["texto"])
        elif op.tipo == "atribuir":
            self.trevo.atribuir(contato["conversa_id"], op.dados["destino"])

    def processar(self) -> int:
        """Tenta tudo que está pendente, em ordem, por telefone. Devolve quantas ficaram pendentes."""
        restantes: list[Operacao] = []
        travados: set[str] = set()  # se uma op de um telefone falhou, as seguintes dele esperam (mantém a ordem)
        for op in self.pendentes:
            if op.telefone in travados:
                restantes.append(op)
                continue
            try:
                self._executar(op)
                self.concluidas.append(op)
            except (CRMTimeout, CRMForaDoAr, CRMLimite) as e:
                op.tentativas += 1
                self.erros.append(f"{op.tipo}:{type(e).__name__}")
                if op.tentativas < self.max_tentativas:
                    restantes.append(op)
                    travados.add(op.telefone)
                else:
                    self.erros.append(f"DESISTIU:{op.tipo}:{op.telefone}")  # vira alerta em produção
        self.pendentes = restantes
        return len(restantes)
