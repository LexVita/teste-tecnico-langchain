"""Registro do que foi dito a cada mãe (regra 5 do jurídico): só acrescenta, nunca edita.

Cada linha guarda o texto já sem CPF/senha, a decisão tomada, a versão do prompt
e os modelos usados. Em produção é uma tabela no Postgres; aqui, um arquivo
JSONL por telefone.
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path


class Auditoria:
    def __init__(self, pasta: str | Path):
        self.pasta = Path(pasta)
        self.pasta.mkdir(parents=True, exist_ok=True)

    def _arquivo(self, telefone: str) -> Path:
        # Nome do arquivo não expõe o telefone.
        return self.pasta / (hashlib.sha256(telefone.encode()).hexdigest()[:16] + ".jsonl")

    def registrar(self, telefone: str, evento: str, **dados) -> None:
        linha = {"ts": time.time(), "evento": evento, **dados}
        with self._arquivo(telefone).open("a", encoding="utf-8") as f:
            f.write(json.dumps(linha, ensure_ascii=False) + "\n")

    def ler(self, telefone: str) -> list[dict]:
        arq = self._arquivo(telefone)
        if not arq.exists():
            return []
        return [json.loads(l) for l in arq.read_text(encoding="utf-8").splitlines() if l.strip()]

    def apagar(self, telefone: str) -> bool:
        arq = self._arquivo(telefone)
        existia = arq.exists()
        arq.unlink(missing_ok=True)
        return existia
