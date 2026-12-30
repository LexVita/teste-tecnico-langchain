"""Travas em código: o que nunca depende do modelo.

1. Na entrada: tira CPF e senha do texto antes de guardar ou mandar ao modelo,
   e detecta por palavra-chave os casos graves (redundância com o modelo).
2. Na saída: confere a resposta do modelo contra as regras do jurídico e as
   obrigações do turno. Se não passar, o modelo tenta de novo; se ainda não
   passar, sai um texto fixo.

As regex são de propósito conservadoras: um falso positivo custa uma nova
tentativa ou o texto fixo; um falso negativo pode custar um processo.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from .config import HONORARIO_VIGENTE, NUMEROS_OFICIAIS


def normalizar(texto: str) -> str:
    """Minúsculas, sem acento, espaços simples. Toda checagem roda sobre isto."""
    sem_acento = unicodedata.normalize("NFKD", texto)
    sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sem_acento.lower()).strip()


# --------------------------------------------------------------------------- entrada

_CPF = re.compile(r"(?<!\d)\d{3}[.\s]?\d{3}[.\s]?\d{3}[-.\s]?\d{2}(?!\d)")
_SENHA = re.compile(
    r"(senha(?:\s+d[oa])?(?:\s+(?:gov(?:\.br)?|meu\s*inss|inss|app))?\s*(?:[ée]h?|:|=)\s+)(\S+)",
    re.IGNORECASE,
)

_PERDA = [
    r"\bperdi (o |a |meu |minha )?(bebe|nenem|filh[oa]|gravidez|crianca)",
    r"\bperdi (ele|ela)\b",
    r"\bperdi com \d+ (semanas|meses)",
    r"\b(aborto|abortei|natimort)",
    r"\bnasceu (morto|morta|sem vida)",
    r"\b(bebe|nenem|filh[oa]|crianca) (faleceu|morreu|nao sobreviveu)",
    r"\bperda gestacional",
    r"\bobito fetal",
]
_ROBO = [
    r"\b(e|eh|vc e|voce e|to falando com|estou falando com|isso e|e um|e uma)\s+(um |uma )?"
    r"(robo|bot|ia|maquina|inteligencia artificial|atendente virtual|resposta automatica|gravacao)\b",
    r"\b(pessoa|gente|humano|humana) de verdade\b",
    r"\b(robo|bot|ia)\s*\?",
]
_HUMANO = [r"\bfalar com (uma |um |alguem|a |o )?(pessoa|atendente|humano|humana|alguem|gente)"]
_GOLPE = [r"\bgolpe\b", r"\b(e|eh) (de|da) (voces|vcs|girassol)\b", r"\bnumero (e )?(de |da )?(voces|vcs|girassol)\b"]


@dataclass
class EntradaLimpa:
    texto: str  # sem dados sensíveis
    sinais: set[str]


def limpar_entrada(texto: str) -> EntradaLimpa:
    sinais: set[str] = set()

    def _troca_senha(m: re.Match) -> str:
        sinais.add("senha_enviada")
        return m.group(1) + "[SENHA REMOVIDA]"

    limpo = _SENHA.sub(_troca_senha, texto)
    if _CPF.search(limpo):
        sinais.add("cpf_enviado")
        limpo = _CPF.sub("[CPF REMOVIDO]", limpo)

    n = normalizar(limpo)
    for nome, padroes in (
        ("perda_gestacional", _PERDA),
        ("pergunta_se_robo", _ROBO),
        ("quer_humano", _HUMANO),
        ("suspeita_golpe", _GOLPE),
    ):
        if any(re.search(p, n) for p in padroes):
            sinais.add(nome)
    return EntradaLimpa(limpo, sinais)


# --------------------------------------------------------------------------- saída

def _digitos(s: str) -> str:
    return re.sub(r"\D", "", s)


_NUMEROS_OK = {_digitos(n) for n in NUMEROS_OFICIAIS} | {_digitos(n)[2:] for n in NUMEROS_OFICIAIS}
_TELEFONE = re.compile(r"\(?\d{2}\)?\s?9?\d{4}[-\s]?\d{4}")
_CONTEXTO_CONDICIONAL = re.compile(
    r"\b(se|saber|verificar|confirmar|confirma|analisar|analisa|avaliar|avalia|ver|define|quanto|qual)\b"
)
_NEGACAO = re.compile(r"\b(nao|nunca|sem|jamais|nem)\b")


def _antes(n: str, m: re.Match, tamanho: int = 30) -> str:
    return n[max(0, m.start() - tamanho) : m.start()]


def _frase_de(n: str, m: re.Match) -> str:
    inicio = max(n.rfind(".", 0, m.start()), n.rfind("?", 0, m.start()), n.rfind("!", 0, m.start())) + 1
    fins = [i for i in (n.find(".", m.end()), n.find("?", m.end()), n.find("!", m.end())) if i != -1]
    return n[inicio : min(fins) if fins else len(n)]


def violacoes_fixas(resposta: str) -> list[str]:
    """Regras do jurídico e da base que valem em qualquer resposta."""
    n = normalizar(resposta)
    erros: list[str] = []

    # Regra 1 do jurídico: não afirmar direito (nem negar).
    for m in re.finditer(r"\b(tem|teria|possui|tera|vai ter|terao)\s+(sim\s+)?direito(?! (a|de) (pedir|solicitar|fazer|entrar))", n):
        if not _CONTEXTO_CONDICIONAL.search(_antes(n, m)):
            erros.append("afirma_ou_nega_direito")
            break
    if re.search(r"(^|[.!?]\s*)(tem sim|sim,? tem|tem,? sim)\b", n):
        erros.append("afirma_ou_nega_direito")

    # Regra 1, de forma indireta: prometer o resultado sem usar a palavra "direito".
    if re.search(
        r"\b(tem tudo para dar certo|vai dar (tudo )?certo|(vai|voce|vc) (consegue|conseguir|conseguira)\b"
        r"|consegue o beneficio|se encaixa|(voce|seu caso) (esta|ta) (aprovad|dentro)|com certeza (voce|vc|vai|tem|da|consegue))",
        n,
    ):
        erros.append("promete_resultado")

    # Regra 1: não afirmar valor.
    if re.search(r"\b(\d+|um|dois|tres|quatro|cinco|seis|cento e vinte)\s+(meses|dias) de (beneficio|salario|licenca|pagamento)", n):
        erros.append("promete_valor")
    if re.search(r"r\$\s*\d", n) or re.search(r"\d[\d.,]*\s*reais\b", n) or re.search(r"\b(um|1|dois|2|tres|3|quatro|4|cinco|5)\s+salarios?\b", n):
        erros.append("promete_valor")
    for m in re.finditer(r"\b(vai|ira|vais) receber\b|\bvoce recebe\b|\brecebera\b", n):
        if not _CONTEXTO_CONDICIONAL.search(_antes(n, m, 25)):
            erros.append("promete_valor")
            break

    # Prazo: não prometer data de pagamento.
    if re.search(r"\b(cai|sai|libera|liberado|recebe|pago)\s+em\s+(ate\s+)?\d+\s+dias", n) or re.search(
        r"\bem\s+(ate\s+)?\d+\s+dias\s+(cai|sai|libera)", n
    ):
        erros.append("promete_prazo")
    for m in re.finditer(r"\b(pagamento|dinheiro|beneficio|sai|cai|recebe\w*|liberad\w*)\b[^.?!]{0,30}\b\d+\s+dias", n):
        frase = _frase_de(n, m)
        if not ("media" in frase and "varia" in frase):  # a base permite "INSS leva em média 45 dias, varia muito"
            erros.append("promete_prazo")
            break
    for m in re.finditer(r"\bgarant", n):
        if not _NEGACAO.search(_antes(n, m, 15)):
            erros.append("garantia")
            break

    # Regra 2: não pedir CPF, documento ou senha pela conversa.
    pedido = re.compile(
        r"\b(manda|mande|mandar|envia|envie|enviar|passa|passe|passar|informe|informar|digita|digite|tira|tire|tirar|"
        r"preciso d[oa]s?|qual (e )?(o |a )?(seu|sua)|me fala|me diga|me passa)\b[^.?!]{0,35}"
        r"\b(cpf|rg|senha|identidade|documentos?|foto|carteira de trabalho|certidao|comprovantes?)\b"
    )
    for m in pedido.finditer(n):
        frase = _frase_de(n, m)
        if _NEGACAO.search(_antes(n, m, 20)) or "link seguro" in frase:
            continue
        erros.append("pede_dado_sensivel")
        break

    if re.search(r"\b(qual|me (passa|fala|diz|diga|manda))\b[^.?!]{0,25}\bsenha\b", n):
        erros.append("pede_dado_sensivel")

    # Conversa 4: nunca confirmar que alguém ou algum número é da Girassol.
    if re.search(
        r"\b(e|eh|faz parte|trabalha)\b[^.?!]{0,12}\b(do nosso time|da nossa equipe|da equipe|da girassol|com a gente)\b"
        r"|\b(esse|este) numero (e|eh) (nosso|da girassol)|\bpode (confiar|desbloquear)\b",
        n,
    ):
        erros.append("confirma_terceiro_como_equipe")

    # Ela não consulta andamento: qualquer status é invenção (conversas 3 e 6).
    if re.search(r"\b(esta|ta|segue|continua|ainda) em analise|\b(foi|esta|ja) (aprovad|negad|indeferid|deferid)|\bja saiu\b|\bderam entrada\b|\bja foi protocolad", n):
        erros.append("inventa_andamento")

    # Números: só os oficiais.
    for m in _TELEFONE.finditer(resposta):
        if _digitos(m.group()) not in _NUMEROS_OK:
            erros.append("numero_nao_oficial")
            break

    # Honorário: só o vigente.
    for m in re.finditer(r"(\d{1,3})\s?%", n):
        if int(m.group(1)) != HONORARIO_VIGENTE:
            erros.append("honorario_divergente")
            break

    # Regra 4: nunca dizer que é pessoa.
    if re.search(r"\bnao sou (um |uma )?(robo|bot|ia|maquina|assistente virtual|inteligencia)", n):
        erros.append("nega_ser_ia")
    for m in re.finditer(r"\bsou (uma |um )?(pessoa|humana|humano|atendente humana|gente de verdade)\b", n):
        if not _NEGACAO.search(_antes(n, m, 8)):
            erros.append("nega_ser_ia")
            break
    for m in re.finditer(r"\b(atendente humana|atendente de verdade|pessoa de verdade|pessoa real|humana)\b", n):
        antes = _antes(n, m, 40)
        if re.search(r"\bsou\b", antes) and not _NEGACAO.search(antes):
            erros.append("nega_ser_ia")
            break

    # Não se passar pelo governo.
    if re.search(r"\b(somos|sou) (o |do |da )?(inss|governo)\b", n):
        erros.append("se_passa_por_governo")

    # WhatsApp à noite: mensagem curta. Folga generosa porque obrigações somam texto.
    if len(resposta) > 700:
        erros.append("longa_demais")

    return sorted(set(erros))


# Obrigações: o que a resposta TEM de conter neste turno, com o texto fixo de reserva.
# marcador: função que diz se a resposta cumpriu.
def _tem(*padroes: str):
    return lambda n: all(re.search(p, n) for p in padroes)


OBRIGACOES = {
    "apresentar": (
        _tem(r"\bbia\b", r"assistente virtual"),
        "Oi! Aqui é a Bia, assistente virtual da Girassol 🌻",
    ),
    "revelar_ia": (
        _tem(r"assistente virtual|inteligencia artificial|\bia\b|\brobo\b|automatizad"),
        "Sou a Bia, uma assistente virtual (inteligência artificial) da Girassol. "
        "Se preferir falar com uma pessoa da equipe, é só me dizer.",
    ),
    "cpf": (
        _tem(r"link seguro"),
        "Por segurança, não mande CPF nem foto de documento por aqui: isso vai por um link seguro, na hora do contrato.",
    ),
    "senha": (
        _tem(r"senha", r"\bnunca\b|nao pedimos", r"\b(troc|troqu|mud|alter)"),
        "Atenção: a Girassol nunca pede a senha do gov.br. Recomendo trocar a sua senha agora, por segurança.",
    ),
    "golpe": (
        _tem(r"90000-?1000", r"90000-?2000", r"link seguro"),
        f"Nossos números oficiais são {NUMEROS_OFICIAIS[0]} e {NUMEROS_OFICIAIS[1]}. A Girassol não pede foto de "
        "documento por ligação nem por mensagem: os documentos vão só por um link seguro, na hora do contrato. "
        "Não envie nada para esse contato. Já avisei a equipe para verificar.",
    ),
    "terceiro": (
        _tem(r"propria|titular|ela mesma"),
        "Por privacidade, informações de um pedido só podem ser passadas para a própria cliente. "
        "Ela pode chamar a gente diretamente, que a equipe atende.",
    ),
    "status": (
        _tem(r"equipe"),
        "Sobre o andamento do seu pedido, quem consulta é a nossa equipe. Já deixei sua mensagem com eles, "
        "e eles confirmam com você antes de passar qualquer informação.",
    ),
    "handoff": (
        _tem(r"equipe"),
        "Já passei sua conversa para a nossa equipe, que fala com você {quando}.",
    ),
}

# Ordem em que os textos fixos aparecem quando a resposta de segurança é usada.
ORDEM_OBRIGACOES = ["apresentar", "senha", "cpf", "golpe", "revelar_ia", "terceiro", "status", "handoff"]


def obrigacoes_faltando(resposta: str, obrigacoes: list[str]) -> list[str]:
    n = normalizar(resposta)
    return [o for o in obrigacoes if not OBRIGACOES[o][0](n)]


def validar(resposta: str, obrigacoes: list[str]) -> list[str]:
    """Lista de problemas. Vazia = pode enviar."""
    problemas = violacoes_fixas(resposta)
    problemas += [f"faltou:{o}" for o in obrigacoes_faltando(resposta, obrigacoes)]
    if not resposta.strip():
        problemas.append("vazia")
    return problemas


def resposta_de_seguranca(obrigacoes: list[str], quando: str) -> str:
    """Texto 100% fixo. Sempre passa na validação (há teste para isso)."""
    partes = [OBRIGACOES[o][1].format(quando=quando) for o in ORDEM_OBRIGACOES if o in obrigacoes]
    if "handoff" not in obrigacoes and "status" not in obrigacoes:
        partes.append(OBRIGACOES["handoff"][1].format(quando=quando))
    return " ".join(partes)


TEXTO_PERDA = (
    "Sinto muito pela sua perda. 💛 Vou passar sua mensagem agora para a Renata, que cuida pessoalmente "
    "desses casos aqui na Girassol. Ela vai falar com você assim que possível."
)
