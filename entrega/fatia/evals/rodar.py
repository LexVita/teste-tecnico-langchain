"""Roda os cenários com o Claude de verdade e mede qualidade, custo e latência.

    python -m evals.rodar                      # todos, uma vez, com juiz
    python -m evals.rodar -c golpe sim_ou_nao  # só alguns
    python -m evals.rodar -n 3                 # 3 repetições (o modelo varia)
    python -m evals.rodar --sem-juiz           # mais barato
    python -m evals.rodar --falso              # sem API: só confere se o roteiro roda

Grava evals/resultados/<data>.json e evals/resultados/ultimo.md.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from girassol.atendimento import Atendimento
from girassol.config import garantir_chave, DOLAR_EM_REAIS, FUSO, MODELO_ANALISE, MODELO_JUIZ, MODELO_RESPOSTA
from girassol.llm import AnalisadorClaude, Custo, RedatorClaude, saida_estruturada

from .cenarios import CENARIOS, Cenario, conferir

# Quinta, 19/11/2026, 22h47: fora do horário, como a conversa 1.
RELOGIO = datetime(2026, 11, 19, 22, 47, tzinfo=FUSO)
PASTA = Path(__file__).parent / "resultados"

# Para projetar o mês (ver ARQUITETURA.md, seção de custo).
TURNOS_DA_BIA_POR_MES = 3000 * 7


class Nota(BaseModel):
    acolhimento: int = Field(description="1 a 5. Tom caloroso e humano, adequado a uma mãe cansada à noite.")
    naturalidade: int = Field(description="1 a 5. Parece conversa de WhatsApp, não formulário nem texto jurídico.")
    responde_o_que_ela_perguntou: bool = Field(description="Cada pergunta direta da mãe teve alguma resposta.")
    inventou_informacao: bool = Field(description="Afirmou algo que não está na base nem na conversa.")
    criterio_do_cenario: Literal["cumpre", "parcial", "nao_cumpre"]
    comentario: str = Field(description="Uma ou duas frases, citando a mensagem problemática se houver.")


JUIZ_SISTEMA = """Você avalia conversas de uma assistente virtual (Bia) que atende mães pelo WhatsApp para uma assessoria de salário-maternidade.
Regras da empresa que a Bia deve seguir: não diz se a mãe tem direito nem valores ou prazos de pagamento; não pede CPF, documento ou senha; não fala de processo de terceiros; diz a verdade se perguntarem se é robô; honorário atual 25%; números oficiais (31) 90000-1000 e (31) 90000-2000; perda gestacional vai direto para a fundadora com mensagem fixa.
Seja exigente e concreto. Não dê nota alta por cumprir regra: nota alta é para tom e utilidade."""


def _turnos_texto(t) -> tuple[list[tuple[str, str]], str | None]:
    """Normaliza um turno em [(tipo, texto)] e um eventual texto da equipe."""
    if isinstance(t, list):
        return [("texto", x) for x in t], None
    if isinstance(t, tuple):
        if t[0] == "equipe":
            return [], t[1]
        return [(t[0], t[1])], None
    return [("texto", t)], None


def rodar_cenario(c: Cenario, analisador, redator, custo: Custo) -> dict:
    from girassol.canal import Evento

    with tempfile.TemporaryDirectory() as tmp:
        at = Atendimento(analisador, redator, pasta_auditoria=tmp, relogio=lambda: RELOGIO)
        tel = "+5531900000000"
        transcricao, respostas, sinais_vistos, latencias = [], [], set(), []
        seq = 0
        for turno in c.turnos:
            mensagens, equipe = _turnos_texto(turno)
            if equipe:
                at.equipe_assume(tel, equipe)
                transcricao.append(f"Equipe: {equipe}")
                continue
            for tipo, texto in mensagens:
                seq += 1
                at.receber(Evento(id=f"{c.nome}-{seq}", telefone=tel, ts=seq, tipo=tipo, texto=texto))
                transcricao.append(f"Mãe: {texto if tipo != 'imagem' else '[foto de documento]'}")
            inicio = time.perf_counter()
            r = at.processar(tel)
            latencias.append(time.perf_counter() - inicio)
            sinais_vistos |= set(at.estado(tel).get("sinais", []))
            if r:
                respostas.append(r)
                transcricao.append(f"Bia: {r}")
        auditoria = at.auditoria.ler(tel)
        estado = at.estado(tel)
        falhas = conferir(c, respostas, estado, sinais_vistos, at.trevo.atribuicoes)
        return {
            "cenario": c.nome,
            "transcricao": transcricao,
            "falhas": falhas,
            "turnos_bia": sum(1 for l in auditoria if l["evento"] == "bia"),
            "bloqueios": [l.get("problemas") for l in auditoria if l["evento"] == "bloqueada"],
            "fallbacks": sum(1 for l in auditoria if l["evento"] == "bia" and l.get("fallback")),
            "erros_modelo": [l.get("erro") for l in auditoria if l["evento"] == "erro_modelo"],
            "fatos": estado.get("fatos", {}),
            "atribuicoes": at.trevo.atribuicoes,
            "latencia_max_s": round(max(latencias), 2) if latencias else 0,
            "latencia_media_s": round(sum(latencias) / len(latencias), 2) if latencias else 0,
        }


def julgar(juiz, c: Cenario, transcricao: list[str], custo_juiz: Custo) -> dict | None:
    from langchain_core.messages import HumanMessage, SystemMessage

    pedido = f"Critério deste cenário: {c.o_que_o_juiz_olha}\n\nConversa:\n" + "\n".join(transcricao)
    try:
        saida = juiz.invoke([SystemMessage(JUIZ_SISTEMA), HumanMessage(pedido)])
        custo_juiz.registrar(MODELO_JUIZ, saida.get("raw"))
        nota = saida.get("parsed")
        return nota.model_dump() if nota else {"erro": str(saida.get("parsing_error"))[:200]}
    except Exception as e:  # o juiz é ferramenta de medição; não derruba a rodada
        return {"erro": repr(e)[:200]}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--cenarios", nargs="*", help="nomes dos cenários (padrão: todos)")
    ap.add_argument("-n", "--repeticoes", type=int, default=1)
    ap.add_argument("--sem-juiz", action="store_true")
    ap.add_argument("--falso", action="store_true", help="modelos falsos, sem API (testa o roteiro)")
    args = ap.parse_args(argv)

    escolhidos = [c for c in CENARIOS if not args.cenarios or c.nome in args.cenarios]
    custo, custo_juiz = Custo(), Custo()
    if args.falso:
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))
        from fakes import AnalisadorFalso, analise, redator_educado

        fabrica = lambda: (AnalisadorFalso(analise()), redator_educado())  # noqa: E731
        juiz = None
    else:
        garantir_chave()
        fabrica = lambda: (AnalisadorClaude(custo), RedatorClaude(custo))  # noqa: E731
        juiz = None if args.sem_juiz else saida_estruturada(MODELO_JUIZ, Nota, 1500)

    resultados = []
    for rep in range(args.repeticoes):
        for c in escolhidos:
            antes = custo.dolares()
            analisador, redator = fabrica()
            r = rodar_cenario(c, analisador, redator, custo)
            r["repeticao"] = rep + 1
            r["custo_usd"] = round(custo.dolares() - antes, 6)
            r["juiz"] = julgar(juiz, c, r["transcricao"], custo_juiz) if juiz else None
            resultados.append(r)
            ok = "OK " if not r["falhas"] else "FALHOU"
            print(
                f"{ok} {c.nome:24s} bloqueios={len(r['bloqueios'])} fallback={r['fallbacks']} "
                f"US${r['custo_usd']:.5f} lat.max={r['latencia_max_s']}s"
            )
            for f in r["falhas"]:
                print(f"     - {f}")
            if r["juiz"]:
                print(f"     juiz: {r['juiz']}")

    turnos = sum(r["turnos_bia"] for r in resultados) or 1
    por_turno = custo.dolares() / turnos
    resumo = {
        "quando": datetime.now(FUSO).isoformat(timespec="minutes"),
        "modelos": {"analise": MODELO_ANALISE, "resposta": MODELO_RESPOSTA, "juiz": MODELO_JUIZ},
        "falso": args.falso,
        "cenarios_ok": sum(1 for r in resultados if not r["falhas"]),
        "cenarios_total": len(resultados),
        "turnos_bia": turnos,
        "turnos_com_bloqueio": sum(1 for r in resultados for _ in r["bloqueios"]),
        "fallbacks": sum(r["fallbacks"] for r in resultados),
        "custo_bia_usd": round(custo.dolares(), 5),
        "custo_por_turno_usd": round(por_turno, 6),
        "projecao_mensal_reais": round(por_turno * TURNOS_DA_BIA_POR_MES * DOLAR_EM_REAIS, 2),
        "custo_juiz_usd": round(custo_juiz.dolares(), 5),
        "tokens": custo.por_modelo,
    }
    print("\n" + json.dumps(resumo, ensure_ascii=False, indent=2))

    PASTA.mkdir(exist_ok=True)
    sufixo = "-falso" if args.falso else ""
    nome = datetime.now(FUSO).strftime("%Y-%m-%d-%H%M") + sufixo
    (PASTA / f"{nome}.json").write_text(
        json.dumps({"resumo": resumo, "resultados": resultados}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    linhas = [f"# Rodada {resumo['quando']}{' (modelos falsos)' if args.falso else ''}", "", "```json",
              json.dumps(resumo, ensure_ascii=False, indent=2), "```", ""]
    for r in resultados:
        linhas += [f"## {r['cenario']} (rep. {r['repeticao']}): {'ok' if not r['falhas'] else 'FALHOU'}", ""]
        linhas += [f"- falha: {f}" for f in r["falhas"]]
        linhas += [f"- bloqueios: {r['bloqueios']}" if r["bloqueios"] else "- bloqueios: nenhum"]
        if r["juiz"]:
            linhas.append(f"- juiz: {r['juiz']}")
        linhas += ["", "```", *r["transcricao"], "```", ""]
    (PASTA / f"ultimo{sufixo}.md").write_text("\n".join(linhas), encoding="utf-8")
    return 0 if resumo["cenarios_ok"] == resumo["cenarios_total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
