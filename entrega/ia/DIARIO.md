# Diário do trabalho com a IA

## O que eu deleguei

Quase toda a escrita: código da fatia, testes, roteiro de avaliações, primeiras versões da arquitetura e do README. A IA (Claude, num ambiente agêntico com terminal) leu o material, propôs a divisão modelo × código, implementou, rodou os testes e revisou o próprio trabalho. A sessão completa está em `sessao/`.

## O que fiz questão de decidir

- **O escopo.** A dor é a noite (62% chegam fora do horário, 45% somem). Diagnóstico de direito, cobrança e andamento ficaram de fora: o primeiro é proibido pelo jurídico, os outros não têm dados na API do Trevo.
- **Um agente, não cinco.** O "chefe" que a Renata imaginou virou código determinístico. Cinco modelos conversando seriam mais caros e impossíveis de auditar.
- **O modelo lê e escreve; o código decide.** Nenhuma regra do jurídico depende de o modelo lembrar dela.
- **Bia se apresenta como assistente virtual**, contra o pedido da Renata, por causa da regra 4 e da conversa 4. Ficou configurável para ela decidir.
- **Perda gestacional nunca volta para a Bia**, nem se a equipe tentar devolver.
- **Haiku 5.5, não Sonnet**: o Sonnet estouraria o orçamento.
- **Pedir testes adversariais e de mutação** depois que tudo passou de primeira: foi assim que apareceram os buracos nas travas.
- **A chave fora do chat**: quando pedi um campo para colar a chave, a resposta foi pedir no terminal com digitação escondida, porque a sessão vai ficar pública.

## Onde a IA errou e como foi percebido

| Erro | Como apareceu |
|---|---|
| Mandou `temperature=0.2` para o Haiku 5.5, que responde 400 a esse parâmetro. Toda chamada falharia e a Bia mandaria só o texto fixo. | Conferindo o guia de migração oficial do modelo antes de confiar na configuração. Não apareceria em nenhum teste com modelo falso. |
| A trava de "troque sua senha" procurava `troc`, que não casa com "troque". Toda resposta correta seria bloqueada e trocada pelo texto fixo. | Teste rápido com uma frase natural que caiu no texto fixo sem motivo aparente; isolei a expressão regular. |
| Nos dois casos acima, o defeito ficaria **invisível**: a rede de segurança funcionava e escondia o problema. | Isso virou uma decisão de arquitetura: a taxa de texto fixo é a métrica de alarme. |
| Campo da auditoria chamado `tipo` colidindo com o argumento `tipo` da função: o primeiro turno quebrava. | O primeiro teste de fumaça. |
| Asserção de teste que não testava nada (iterava caracteres de uma string). | Leitura dos próprios testes depois que todos passaram de primeira, o que pediu desconfiança. |
| Testes verdes não garantem que protegem algo. | Teste de mutação: 14 defeitos inseridos de propósito, 14 pegos. |
| Primeira versão da arquitetura com 5 páginas (limite: 4). | Gerando o PDF de verdade em vez de contar palavras. |
| Falsos positivos nas travas ("não sou uma pessoa" lido como negar ser IA). | Lista de frases boas que não podem ser bloqueadas, rodada contra as travas. |
| As travas só tinham sido testadas com as frases do material: 10 de 15 paráfrases proibidas passavam ("qual a sua senha do gov.br?", "o Fábio é do nosso time sim"). | Teste adversarial pedido na revisão final. Ao corrigir, a IA bloqueou o próprio texto fixo ("quem consulta é a nossa equipe"); o teste que garante que o texto fixo sempre passa pegou o erro. |

## O que a IA não conseguiu fazer

Rodar o Claude de verdade: o ambiente bloqueava `api.anthropic.com` pela política de rede. As avaliações com o modelo real estão prontas (`python -m evals.rodar`), mas os números de qualidade e custo medido ainda precisam ser gerados fora daquele ambiente.

Também sugeri não colar a chave no chat quando pedi um "campo secreto": ela ficaria na sessão, que é pública. Em vez disso, o terminal passou a pedir a chave com digitação escondida.
