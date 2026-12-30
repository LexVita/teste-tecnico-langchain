"""Converse com a Bia pelo terminal: python -m girassol.cli

Você faz o papel da mãe. Comandos começam com /. Digite /ajuda.
"""

from __future__ import annotations

import argparse
import sys

from .atendimento import Atendimento
from .config import MODELO_ANALISE, MODELO_RESPOSTA, garantir_chave
from .llm import AnalisadorClaude, Custo, RedatorClaude

AJUDA = """
Você é a mãe. Escreva normalmente. Comandos:
  /audio <texto>    manda um áudio (já transcrito)
  /foto             manda uma foto de documento
  /equipe <texto>   uma atendente entra na conversa (a Bia para de responder)
  /devolver         a equipe devolve a conversa para a Bia
  /numero <tel>     troca de número (como a mãe no celular da irmã)
  /estado           o que a Bia já sabe e o modo da conversa
  /crm              o que chegou no CRM (contatos, notas, atribuições)
  /falhas on|off    liga ou desliga timeouts e queda do CRM
  /auditoria        o registro do que foi dito a este número
  /apagar           apaga os dados deste número (pedido de exclusão)
  /custo            tokens e custo da sessão
  /sair
"""


def main() -> None:
    ap = argparse.ArgumentParser(description="Converse com a Bia (Girassol)")
    ap.add_argument("--debug", action="store_true", help="mostra a decisão do código a cada turno")
    ap.add_argument("--falso", action="store_true", help="modelos falsos, sem API: só para ver os fluxos do código")
    args = ap.parse_args()

    custo = Custo()
    if args.falso:
        from pathlib import Path

        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))
        from fakes import AnalisadorFalso, analise, redator_educado

        at = Atendimento(AnalisadorFalso(analise()), redator_educado())
    else:
        garantir_chave()
        at = Atendimento(AnalisadorClaude(custo), RedatorClaude(custo))
    tel = "+5531999990001"
    print(f"Bia (análise: {MODELO_ANALISE}, resposta: {MODELO_RESPOSTA}). /ajuda para comandos.\n")

    while True:
        try:
            linha = input("Mãe> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not linha:
            continue
        cmd, _, resto = linha.partition(" ")
        if cmd == "/sair":
            break
        if cmd == "/ajuda":
            print(AJUDA)
            continue
        if cmd == "/equipe":
            at.equipe_assume(tel, resto or "Oi, aqui é a Priscila, da equipe!")
            print(f"Equipe> {resto or 'Oi, aqui é a Priscila, da equipe!'}  (a Bia pausou)")
            continue
        if cmd == "/devolver":
            if at.devolver_para_bia(tel):
                print("(conversa devolvida para a Bia)")
            else:
                print("(recusado: caso de perda gestacional fica com a Renata)")
            continue
        if cmd == "/numero":
            tel = resto or "+5531988880002"
            print(f"(agora falando do número {tel}, sem histórico)")
            continue
        if cmd == "/estado":
            e = at.estado(tel)
            print({k: e.get(k) for k in ("modo", "fatos", "handoff_feito", "sinais", "obrigacoes", "destino_handoff")})
            continue
        if cmd == "/crm":
            print("contatos:", at.trevo.contatos)
            print("notas:", *at.trevo.notas, sep="\n  ")
            print("atribuições:", at.trevo.atribuicoes)
            print("pendentes:", [(o.tipo, o.tentativas) for o in at.crm.pendentes], "| erros:", at.crm.erros[-5:])
            continue
        if cmd == "/falhas":
            liga = resto.strip() == "on"
            at.trevo.taxa_timeout = 0.3 if liga else 0.0
            at.trevo.fora_do_ar = liga
            if not liga:
                at.crm.processar()
            print(f"(CRM {'fora do ar' if liga else 'normal'}; pendentes: {len(at.crm.pendentes)})")
            continue
        if cmd == "/auditoria":
            for l in at.auditoria.ler(tel):
                print(" ", l["evento"], "|", l.get("texto", l.get("problemas", "")))
            continue
        if cmd == "/apagar":
            at.apagar(tel)
            print("(dados deste número apagados da Bia; no Trevo, exclusão manual)")
            continue
        if cmd == "/custo":
            print(f"{custo.chamadas} chamadas | US$ {custo.dolares():.4f} | {custo.por_modelo}")
            continue

        if cmd == "/audio":
            resposta = at.mensagem(tel, resto, tipo="audio")
        elif cmd == "/foto":
            resposta = at.mensagem(tel, resto, tipo="imagem")
        else:
            resposta = at.mensagem(tel, linha)

        if args.debug:
            e = at.estado(tel)
            print(
                f"  [acao={e.get('acao')} sinais={e.get('sinais')} obrig={e.get('obrigacoes')} "
                f"tentativas={e.get('tentativas')} fallback={e.get('usou_fallback')} destino={e.get('destino_handoff')}]"
            )
        print(f"Bia> {resposta}" if resposta else "  (a Bia não respondeu: a equipe está com a conversa)")


if __name__ == "__main__":
    main()
