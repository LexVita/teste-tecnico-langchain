# Prompts principais do produto

Os prompts que a Bia usa em execução estão no código, versionados (a versão vai para a auditoria de cada resposta):

- `entrega/fatia/girassol/prompts.py`
  - `ANALISE_SISTEMA`: extração de fatos e sinais, sem responder à mãe.
  - `RESPOSTA_SISTEMA`: persona, objetivo da triagem, regras do jurídico, jeito de escrever e a base curada.
  - `contexto_do_turno` + `INSTRUCOES`: o que o código manda a resposta conter neste turno.
- `entrega/fatia/girassol/conhecimento.py`: base de conhecimento curada, com cada conflito resolvido e a origem anotada.
- `entrega/fatia/evals/rodar.py` → `JUIZ_SISTEMA`: o juiz das avaliações.

Princípio: o prompt **pede**, o código **garante**. Tudo que está em "regras que não podem ser quebradas" no prompt tem uma trava correspondente em `guardas.py` ou uma obrigação em `politica.py`. O prompt existe para a resposta passar de primeira (menos custo, menos texto fixo), não para ser a linha de defesa.
