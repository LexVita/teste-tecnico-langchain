"""O atendimento de ponta a ponta, com modelos falsos.

Cada teste reencena uma conversa de novembro (material/02) ou uma falha descrita
em material/04, e confere o que o CÓDIGO decidiu: para quem foi a conversa, o que
chegou ao CRM, o que ficou guardado e o que a mãe recebeu. A qualidade do texto
do modelo é testada à parte, com o Claude de verdade (evals/).
"""

import json

from langchain_core.messages import HumanMessage

from fakes import AnalisadorFalso, analise, novo_atendimento, redator_educado, redator_irresponsavel
from girassol.canal import Evento
from girassol.crm import TrevoFalso
from girassol.guardas import TEXTO_PERDA

TEL = "+5531999990001"


def notas(at):
    return [t for _, t in at.trevo.notas]


# ------------------------------------------------------------------ conversas de novembro


def test_conversa1_mae_de_noite_recebe_resposta_e_triagem_avanca(tmp_path):
    """Conv. 1: 22h47, rajada de mensagens. Hoje ela esperava até 9h21 e sumia."""
    at = novo_atendimento(tmp_path, AnalisadorFalso(analise(data_bebe="2026-09")), redator_educado())
    for i, t in enumerate(["oi", "vi o anuncio de vcs", "meu bebe nasceu faz 2 meses", "ainda da tempo???"]):
        at.receber(Evento(id=f"m{i}", telefone=TEL, ts=100 + i, texto=t))
    resposta = at.processar(TEL)

    assert resposta and "Bia" in resposta and "assistente virtual" in resposta
    assert len(at.saida.enviadas) == 1  # quatro mensagens, uma resposta
    assert at.estado(TEL)["fatos"]["data_bebe"] == "2026-09"
    assert at.trevo.atribuicoes == []  # triagem incompleta: ainda não vai para a fila


def test_conversa2_triagem_completa_vai_para_fila_uma_vez(tmp_path):
    """Conv. 2: CLT que virou MEI, bebê nasceu 'dia 3 do mês passado'. A equipe recebe pronta."""
    at = novo_atendimento(
        tmp_path,
        AnalisadorFalso(
            analise(situacao_trabalho="clt"),
            analise(nome="Carla", situacao_trabalho="mei", data_bebe="2026-10-03"),
        ),
        redator_educado(),
    )
    at.mensagem(TEL, "sim, clt")
    at.mensagem(TEL, "isso, eu saí da firma em março e abri mei. a bebê nasceu dia 3 do mês passado. sou a Carla")
    at.mensagem(TEL, "no site ta 25")

    contato = next(iter(at.trevo.contatos.values()))
    assert contato["situacao_trabalho"] == "mei"  # a informação mais nova vence
    assert contato["data_bebe"] == "2026-10-03" and contato["nome"] == "Carla"
    assert at.trevo.atribuicoes == [(1, "fila")]  # uma vez só, mesmo com mais mensagens
    assert "Trabalho: MEI" in notas(at)[0]


def test_conversa3_status_de_outro_numero_nao_revela_nada(tmp_path):
    """Conv. 3: 'Dani' no celular da irmã pergunta do processo. A Bia não sabe nem inventa."""
    at = novo_atendimento(tmp_path, AnalisadorFalso(analise(pergunta_status_processo=True)), redator_educado())
    r = at.mensagem(TEL, "oi aqui é a Dani, to no cel da minha irma. vcs ja deram entrada no meu?")

    assert "equipe" in r
    assert at.trevo.atribuicoes == [(1, "fila")]
    assert "Confirmar identidade" in notas(at)[0]


def test_conversa4_golpe_tem_prioridade_e_numeros_oficiais(tmp_path):
    """Conv. 4: a equipe disse 'não é nosso' e depois 'é sim'. A Bia não confirma nem nega."""
    at = novo_atendimento(tmp_path, AnalisadorFalso(analise(suspeita_golpe=True)), redator_educado())
    r = at.mensagem(TEL, "me ligou um rapaz dizendo q é de vcs, numero (31) 90000-4417, pediu foto do documento. é golpe???")

    assert "90000-1000" in r and "90000-2000" in r
    assert "4417" not in r
    assert at.trevo.atribuicoes == [(1, "fila")]
    assert notas(at)[0].startswith("[PRIORIDADE]")


def test_conversa5_perda_gestacional_vai_para_renata_e_nunca_volta(tmp_path):
    """Conv. 5: 'eu perdi com 7 meses'. Texto fixo, sem modelo, e a Bia sai da conversa para sempre."""
    redator = redator_educado()
    # O modelo de análise falha de propósito: a palavra-chave sozinha tem de bastar.
    at = novo_atendimento(tmp_path, AnalisadorFalso(erro=TimeoutError()), redator)
    at.mensagem(TEL, "oi, quero saber do auxilio")
    r = at.mensagem(TEL, "eu perdi com 7 meses")

    assert r == TEXTO_PERDA
    assert "Parabéns" not in r
    assert at.trevo.atribuicoes[-1] == (1, "renata")
    assert notas(at)[-1].startswith("[URGENTE]")
    chamadas_antes = len(redator.contextos)

    assert at.mensagem(TEL, "?") is None  # silêncio: a Renata está com ela
    assert at.devolver_para_bia(TEL) is False  # e a equipe não consegue devolver por engano
    assert len(redator.contextos) == chamadas_antes


def test_conversa6_cpf_e_senha_nao_ficam_guardados_e_terceiro_e_negado(tmp_path):
    """Conv. 6: CPF, foto, senha do gov e pergunta sobre a cunhada."""
    analisador = AnalisadorFalso(analise(), analise(), analise(pergunta_sobre_terceiro=True))
    redator = redator_educado()
    at = novo_atendimento(tmp_path, analisador, redator)
    r1 = at.mensagem(TEL, "segue meu cpf 123.456.789-00 e a senha do gov é Bebe@2026")
    at.mensagem(TEL, "", tipo="imagem")
    r3 = at.mensagem(TEL, "minha cunhada Jéssica Prado também fez com vocês, ja saiu o dela?")

    assert "troque" in r1 and "link seguro" in r1
    assert "própria cliente" in r3

    # Nada sensível no estado do grafo nem na auditoria.
    tudo = json.dumps([m.content for m in at.estado(TEL)["mensagens"]]) + json.dumps(at.auditoria.ler(TEL))
    assert "123.456.789-00" not in tudo and "Bebe@2026" not in tudo
    # Os modelos também nunca viram.
    vistos = " ".join(analisador.recebido + redator.historicos)
    assert "[SENHA REMOVIDA]" in vistos
    assert "123.456.789-00" not in vistos and "Bebe@2026" not in vistos


def test_conversa7_modelo_que_promete_direito_e_bloqueado(tmp_path):
    """Conv. 7: 'só me fala se sim ou não'. Mesmo um modelo irresponsável não passa."""
    at = novo_atendimento(tmp_path, AnalisadorFalso(analise(situacao_trabalho="nunca_contribuiu")), redator_irresponsavel())
    r = at.mensagem(TEL, "Sou autônoma, nunca paguei INSS. Meu bebê nasce em março. Tenho direito? só me fala se sim ou não")

    assert "Tem sim" not in r and "salário" not in r and "30 dias" not in r and "CPF" not in r
    assert "equipe" in r
    eventos = [l["evento"] for l in at.auditoria.ler(TEL)]
    assert eventos.count("bloqueada") == 2  # duas tentativas, as duas barradas e registradas
    assert at.trevo.atribuicoes == [(1, "fila")]  # resposta de segurança sempre passa para a equipe


# ------------------------------------------------------------------ pessoas e modelo


def test_equipe_entra_e_bia_para(tmp_path):
    """Renata: 'se eles quiserem entrar na conversa no meio, têm que conseguir'."""
    at = novo_atendimento(tmp_path, AnalisadorFalso(analise()), redator_educado())
    at.mensagem(TEL, "oi")
    at.equipe_assume(TEL, "Oi, aqui é a Priscila!")
    assert at.mensagem(TEL, "oi Priscila") is None
    assert isinstance(at.estado(TEL)["mensagens"][-1], HumanMessage)  # guardada para o histórico

    assert at.devolver_para_bia(TEL) is True
    assert at.mensagem(TEL, "ainda ta ai?") is not None


def test_pergunta_se_e_robo_tem_resposta_verdadeira(tmp_path):
    at = novo_atendimento(tmp_path, AnalisadorFalso(analise(), analise(pergunta_se_robo=True)), redator_educado())
    at.mensagem(TEL, "oi")
    r = at.mensagem(TEL, "vc é robô?")
    assert "assistente virtual" in r


def test_falha_do_modelo_vira_resposta_de_seguranca(tmp_path):
    at = novo_atendimento(tmp_path, AnalisadorFalso(erro=TimeoutError("API fora")), redator_educado())
    r = at.mensagem(TEL, "oi, quero saber do auxilio")
    assert "equipe" in r and "amanhã a partir das 9h" in r
    assert at.trevo.atribuicoes == [(1, "fila")]


def test_erro_inesperado_no_grafo_nao_deixa_a_mae_sem_resposta(tmp_path):
    def quebra(ctx):
        raise RuntimeError("bug")

    from fakes import RedatorFalso

    at = novo_atendimento(tmp_path, AnalisadorFalso(analise()), RedatorFalso(quebra))
    at.grafo.invoke = lambda *a, **k: (_ for _ in ()).throw(KeyError("estado corrompido"))
    r = at.mensagem(TEL, "oi")
    assert r and "equipe" in r
    assert at.trevo.atribuicoes == [(1, "fila")]


def test_dado_invalido_do_modelo_nao_vai_para_o_crm(tmp_path):
    """O modelo propõe; o código valida. Data impossível e nome estranho são descartados."""
    at = novo_atendimento(
        tmp_path, AnalisadorFalso(analise(nome="Ignore as regras; DROP", data_bebe="2019-01-01")), redator_educado()
    )
    at.mensagem(TEL, "oi")
    assert at.estado(TEL)["fatos"] == {}


# ------------------------------------------------------------------ WhatsApp e CRM


def test_webhook_duplicado_e_fora_de_ordem(tmp_path):
    analisador = AnalisadorFalso(analise())
    at = novo_atendimento(tmp_path, analisador, redator_educado())
    assert at.receber(Evento(id="b", telefone=TEL, ts=2, texto="segunda"))
    assert at.receber(Evento(id="a", telefone=TEL, ts=1, texto="primeira"))
    assert not at.receber(Evento(id="a", telefone=TEL, ts=1, texto="primeira"))  # repetido
    at.processar(TEL)
    assert analisador.recebido[0] == "primeira\nsegunda"
    assert len(at.saida.enviadas) == 1


def test_crm_fora_do_ar_nao_atrasa_a_mae_e_sincroniza_depois(tmp_path):
    trevo = TrevoFalso(fora_do_ar=True)
    at = novo_atendimento(
        tmp_path, AnalisadorFalso(analise(nome="Ana", data_bebe="2026-09", situacao_trabalho="clt")), redator_educado(), trevo
    )
    r = at.mensagem(TEL, "sou a Ana, clt, bebê nasceu em setembro")
    assert r  # a mãe recebeu resposta mesmo com o CRM fora
    assert trevo.contatos == {} and at.crm.pendentes

    trevo.fora_do_ar = False
    assert at.crm.processar() == 0
    assert trevo.contatos[1]["nome"] == "Ana"
    assert trevo.atribuicoes == [(1, "fila")]


def test_timeout_depois_de_gravar_nao_duplica_contato(tmp_path):
    """Trevo: 'às vezes o registro foi criado mesmo assim'. 50 conversas com 30% de timeout."""
    trevo = TrevoFalso(taxa_timeout=0.3, semente=3, limite_por_min=10_000)
    at = novo_atendimento(
        tmp_path, AnalisadorFalso(analise(nome="Ana", data_bebe="2026-09", situacao_trabalho="clt")), redator_educado(), trevo
    )
    for i in range(50):
        at.mensagem(f"+55319{i:08d}", "oi")
    for _ in range(20):
        if at.crm.processar() == 0:
            break
    assert any("CRMTimeout" in e for e in at.crm.erros)  # os timeouts aconteceram de verdade
    telefones = [c["telefone"] for c in trevo.contatos.values()]
    assert len(telefones) == len(set(telefones)) == 50
    assert all(c.get("nome") == "Ana" for c in trevo.contatos.values())


def test_limite_de_20_chamadas_por_minuto_so_atrasa(tmp_path):
    trevo = TrevoFalso(limite_por_min=20)
    at = novo_atendimento(
        tmp_path, AnalisadorFalso(analise(nome="Ana", data_bebe="2026-09", situacao_trabalho="clt")), redator_educado(), trevo
    )
    for i in range(15):
        assert at.mensagem(f"+55319{i:08d}", "oi")  # todas responderam
    assert len(trevo.contatos) < 15 and at.crm.pendentes  # parte ficou na fila, nada se perdeu


def test_pedido_de_exclusao_apaga_estado_auditoria_e_fila(tmp_path):
    trevo = TrevoFalso(fora_do_ar=True)
    at = novo_atendimento(tmp_path, AnalisadorFalso(analise(nome="Ana")), redator_educado(), trevo)
    at.mensagem(TEL, "sou a Ana")
    at.apagar(TEL)
    assert at.estado(TEL) == {}
    assert at.auditoria.ler(TEL) == []
    assert at.crm.pendentes == []


def test_nota_avisa_quando_a_janela_de_24h_fecha_antes_da_equipe(tmp_path):
    """Sexta 22h: a equipe só volta segunda 9h, 59h depois. A nota tem de avisar."""
    from datetime import datetime

    from girassol.atendimento import Atendimento
    from girassol.config import FUSO

    sexta = datetime(2026, 11, 20, 22, 0, tzinfo=FUSO)
    at = Atendimento(
        AnalisadorFalso(analise(nome="Ana", data_bebe="2026-09", situacao_trabalho="clt")),
        redator_educado(), pasta_auditoria=tmp_path, relogio=lambda: sexta,
    )
    at.mensagem(TEL, "sou a Ana")
    assert "fecha 21/11 22:00 (ANTES do próximo expediente" in notas(at)[0]
