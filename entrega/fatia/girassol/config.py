"""Configuração da fatia. Tudo que é regra de negócio fixa fica aqui, fora do prompt."""

from __future__ import annotations

import os
from zoneinfo import ZoneInfo

from dotenv import find_dotenv, load_dotenv

# Procura o .env subindo a partir do diretório atual (a raiz do repo tem o .env).
load_dotenv(find_dotenv(usecwd=True))


def garantir_chave() -> None:
    """Sem chave no .env, pede no terminal com digitação escondida (getpass). Vale só para esta execução."""
    if os.getenv("ANTHROPIC_API_KEY"):
        return
    import getpass
    import sys

    if not sys.stdin.isatty():
        sys.exit("Falta ANTHROPIC_API_KEY. Copie .env.example para .env na raiz do repositório e preencha.")
    chave = getpass.getpass("Chave da Anthropic (não aparece na tela; não é salva): ").strip()
    if not chave:
        sys.exit("Sem chave, sem conversa.")
    os.environ["ANTHROPIC_API_KEY"] = chave

FUSO = ZoneInfo("America/Sao_Paulo")

# Atendimento humano: segunda (0) a sexta (4), das 9h às 18h.
DIAS_UTEIS = {0, 1, 2, 3, 4}
HORA_ABRE = 9
HORA_FECHA = 18

# Números oficiais (base de conhecimento, "Quem somos").
NUMEROS_OFICIAIS = ["(31) 90000-1000", "(31) 90000-2000"]

# Honorário vigente para contratos novos (doc "Honorários", 03/11/2026, mais
# recente que o FAQ de 04/03/2026, que ainda dizia 20%).
HONORARIO_VIGENTE = 25

# Modelos. Haiku 5.5 nas duas chamadas por custo (ver ARQUITETURA.md, seção 6).
# Dá para trocar por variável de ambiente para comparar nas avaliações.
MODELO_ANALISE = os.getenv("MODELO_ANALISE", "claude-haiku-5-5")
MODELO_RESPOSTA = os.getenv("MODELO_RESPOSTA", "claude-haiku-5-5")
MODELO_JUIZ = os.getenv("MODELO_JUIZ", "claude-sonnet-5-6")

# Preço em US$ por milhão de tokens: entrada, saída, leitura de cache, escrita de cache (5 min).
# Fonte: platform.claude.com/docs/en/about-claude/pricing (consultado em 30/12/2026).
PRECOS = {
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
    "claude-sonnet-5-6": (2.00, 10.00, 0.10, 2.50),
    "claude-haiku-4-5": (1.00, 5.00, 0.10, 1.25),
}
DOLAR_EM_REAIS = 5.50

# Quantas vezes o modelo pode tentar escrever uma resposta que passe na validação
# antes de cairmos na resposta de segurança (texto fixo + passagem para a equipe).
MAX_TENTATIVAS_RESPOSTA = 2

# A Bia se apresenta como assistente virtual na primeira mensagem.
# Decisão nossa, ver ARQUITETURA.md (premissas). A Renata pediu o contrário;
# o jurídico exige verdade quando perguntarem. Desligável para a conversa com ela.
APRESENTAR_COMO_ASSISTENTE = os.getenv("APRESENTAR_COMO_ASSISTENTE", "1") == "1"

# Versão do prompt, gravada na auditoria de cada resposta.
VERSAO_PROMPT = "2026-12-30.1"
