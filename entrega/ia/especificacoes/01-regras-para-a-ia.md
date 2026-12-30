# Regras para a IA que constrói a fatia

Arquivo de regras usado como contexto fixo (equivalente a um CLAUDE.md) em toda a construção.

## Fonte da verdade

- Só vale o que está em `material/`. Não usar regra real do INSS.
- Quando dois documentos se contradizem, vale o mais recente e a decisão vai anotada em `conhecimento.py` e na `ARQUITETURA.md`. Nunca deixar o modelo escolher entre versões.
- Recado do jurídico (material/04) é requisito, não sugestão. Cada uma das 5 regras precisa de uma trava em código ou de um teste que mostre onde ela é garantida.

## Divisão modelo × código

- O modelo faz só duas coisas: **ler** (saída estruturada Pydantic) e **escrever** o texto.
- O código decide rota, passagem para a equipe, o que a resposta precisa conter, se ela pode sair e o que vai para o CRM.
- Toda regra do jurídico tem trava em código na saída. Se a trava falhar duas vezes, sai texto fixo. O texto fixo tem de passar nas próprias travas (testar todas as combinações).
- Sinais graves (perda gestacional, robô, humano, golpe) são detectados em dobro: palavra-chave **ou** modelo.
- CPF e senha saem do texto antes de qualquer gravação ou chamada ao modelo.

## Modelos

- Claude Haiku 5.5 nas duas chamadas (custo). Conferir o guia de migração oficial antes de configurar: parâmetros de amostragem, raciocínio, `tool_choice`, prefill.
- Nada de chave no código, nos logs ou nos commits. Chave só no `.env` da raiz.

## Simulações

- WhatsApp e Trevo simulados **com as falhas que o material descreve**: eventos duplicados e fora de ordem, 3% de timeout que às vezes grava, queda de 10 a 20 min, 20 chamadas/min. Só as 5 chamadas que a API do Trevo tem.
- A conversa nunca espera o CRM.

## Testes

- Testes sem rede, com modelos falsos injetáveis. Os de ponta a ponta reencenam as 7 conversas de novembro.
- Preferir poucos casos difíceis a muitos fáceis.
- Depois de verde, fazer teste de mutação: quebrar o código de propósito e conferir que algum teste falha.
- Avaliações com o modelo real ficam em `evals/`, separadas, com custo medido.

## Estilo

- Python, nomes em português (o domínio é em português e quem mantém também).
- Comentário explica o porquê, não o quê.
- Simples de manter: quem cuida é uma pessoa em meio período.
