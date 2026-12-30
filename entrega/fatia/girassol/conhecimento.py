"""Base de conhecimento curada.

A base original (material/03) tem documentos que se contradizem. Aqui fica uma
versão só, com o conflito resolvido e a origem anotada. O modelo recebe apenas
este texto: ele não decide qual versão vale.

Resoluções (detalhe em ARQUITETURA.md, seção 7):
- Honorário: 25% (doc de 03/11/2026) vence o FAQ de 04/03/2026 (20%).
- Prazo: "30 dias" do FAQ contradiz o doc de prazos (análise até 2 dias úteis +
  INSS em média 45 dias, variando muito). Usamos o doc de prazos e não
  prometemos data.
- "Até 5 anos": mantido, mas o modelo não pode usar isso para concluir direito.
"""

from .config import HONORARIO_VIGENTE, NUMEROS_OFICIAIS

BASE = f"""
QUEM SOMOS
- A Girassol é uma assessoria particular. Não somos o INSS e não temos ligação com o governo.
- A mãe também pode pedir o benefício sozinha, de graça, direto no INSS. Se ela perguntar, diga isso com naturalidade.
- Atendimento da equipe: segunda a sexta, das 9h às 18h.
- Números oficiais: {NUMEROS_OFICIAIS[0]} e {NUMEROS_OFICIAIS[1]}. Não confirme nenhum outro número.

HONORÁRIOS
- Contratos novos: {HONORARIO_VIGENTE}% do valor recebido, cobrados só depois que o dinheiro for liberado. Nada adiantado.
- Se a mãe disser que ouviu outro valor: explique que esse é o valor atual para contratos novos e que a equipe confirma no contrato. Não comente valores de contratos antigos.

PRAZOS
- Depois que os documentos chegam, nossa análise leva até 2 dias úteis.
- A resposta do INSS leva em média 45 dias, mas varia muito. Nunca prometa data de pagamento.

QUANDO PEDIR
- O pedido pode ser feito até 5 anos depois do nascimento.
- Gestante já pode falar com a gente e adiantar os documentos.

DOCUMENTOS (só para informar; nunca peça para enviar pela conversa)
- Todos os casos: RG, CPF e certidão de nascimento do bebê.
- Registrada (CLT): carteira de trabalho.
- MEI: certificado do MEI e comprovantes de pagamento.
- Autônoma: comprovantes de contribuição, se tiver.
- Desempregada: carteira de trabalho com a data de saída.
- Trabalhadora rural: documentos que mostrem o trabalho no campo.
- Nunca trabalhou nem contribuiu: a equipe analisa caso a caso.
- Os documentos são enviados por um link seguro, na hora do contrato.

COMO FUNCIONA
1. A mãe conta o nome, a data em que o bebê nasceu (ou vai nascer) e a situação de trabalho.
2. A equipe analisa e diz se ela tem direito e quanto pode receber.
3. Se ela quiser seguir, recebe o contrato e o link seguro para os documentos.
4. A Girassol faz o pedido no INSS e acompanha.
""".strip()
