"""WhatsApp simulado: o que importa do webhook real.

- O mesmo evento pode chegar mais de uma vez -> dedupe pelo id da mensagem.
- A ordem não é garantida -> ordena pelo horário da mensagem.
- Mães mandam rajadas ("oi" / "vi o anuncio" / "ainda da tempo???") -> juntamos
  as mensagens de uma janela curta num turno só (em produção, ~8 s sem mensagem nova).
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Evento:
    id: str
    telefone: str
    ts: float  # horário da mensagem segundo o WhatsApp
    tipo: str = "texto"  # "texto" | "audio" | "imagem"
    texto: str = ""  # para áudio: transcrição já feita


@dataclass
class Caixa:
    vistos: set[str] = field(default_factory=set)
    pendentes: dict[str, list[Evento]] = field(default_factory=dict)

    def receber(self, evento: Evento) -> bool:
        """Responde ao webhook na hora. False = duplicado, ignorado."""
        if evento.id in self.vistos:
            return False
        self.vistos.add(evento.id)
        self.pendentes.setdefault(evento.telefone, []).append(evento)
        return True

    def fechar_turno(self, telefone: str) -> tuple[str, str] | None:
        """Junta o que chegou desse telefone, em ordem. Devolve (texto, tipo predominante)."""
        eventos = sorted(self.pendentes.pop(telefone, []), key=lambda e: e.ts)
        if not eventos:
            return None
        partes = []
        for e in eventos:
            if e.tipo == "audio":
                partes.append(f"[áudio transcrito] {e.texto}")
            elif e.tipo == "imagem":
                partes.append("[a mãe enviou uma imagem; não foi aberta nem guardada]")
            else:
                partes.append(e.texto)
        tipos = {e.tipo for e in eventos}
        tipo = "imagem" if "imagem" in tipos else ("audio" if "audio" in tipos else "texto")
        return "\n".join(partes), tipo


@dataclass
class SaidaWhatsApp:
    enviadas: list[tuple[str, str]] = field(default_factory=list)

    def enviar(self, telefone: str, texto: str) -> None:
        self.enviadas.append((telefone, texto))
