# Sessão com a IA (30/12/2026, das 10h59 às 11h30)

Ferramenta: Claude (Opus 5.5) num ambiente agêntico com terminal Linux, navegador e acesso ao GitHub.

**Como este arquivo foi feito.** O ambiente não grava a transcrição em disco, então ela não pôde ser exportada direto. O registro abaixo foi escrito pela própria IA ao fim da sessão, a partir do contexto da conversa. As mensagens da pessoa estão **literais**. As ações da IA estão resumidas, mas na ordem em que aconteceram, com os resultados reais dos comandos. Nomes de máquina, caminhos pessoais e contas foram removidos. A chave da API nunca apareceu na conversa.

---

## 1. Pedido inicial

> **Pessoa:** Preciso fazer um teste bem arquitetado, organizado, completo, sem falhas e revisado: https://github.com/LexVita/teste-tecnico-langchain

**IA:**
- Leu o README do teste e os 4 arquivos de `material/`.
- Encontrou em `entrega/fatia/` uma primeira versão do código, sem commit: grafo LangGraph, travas, CRM simulado. Não havia testes, README, `ARQUITETURA.md` nem `ia/`.
- Montou uma lista de 7 tarefas: ambiente, revisão, testes, avaliações, documentos, `ia/` e revisão final.

## 2. Ambiente e chave

- Criou um ambiente virtual e instalou `langchain-anthropic` 1.9.3, `langgraph` 1.3.6 e `pytest`.
- Testou a chave: **403 "Access restricted by network policy"** em `api.anthropic.com`. O ambiente bloqueia a API. Seguindo a orientação do proxy, a IA não tentou contornar.
- Avisou a pessoa e propôs deixar as avaliações prontas para rodar fora dali.
- Conferiu os preços oficiais (Haiku 5.5: US$ 0,10 entrada / 0,50 saída / 0,01 leitura de cache) e o mínimo de cache do Haiku 5.5 (512 tokens).

## 3. Revisão do código existente

- **Teste de fumaça com modelos falsos** quebrou no primeiro turno: o campo `tipo` da auditoria colidia com um argumento da função. Corrigido (`evento`).
- **Teste de frases contra as travas**: "troque a sua senha" era bloqueado, porque a trava procurava `troc` e "troque" não contém `troc`. Toda resposta correta cairia no texto fixo. Também apareceram falsos positivos: "não sou uma pessoa, sou assistente virtual" e "você tem direito de pedir sozinha".
- **Documentação do Haiku 5.5** (guia de migração oficial): `temperature` retorna 400 e o código mandava `temperature=0.2`. O raciocínio vem ligado e conta no `max_tokens`; no Sonnet 5.x, a ferramenta forçada dá 400.
  - Reescreveu `llm.py`: sem amostragem, raciocínio desligado na análise, esforço baixo na redação, extração só dos blocos de texto, histórico com papéis alternados.
  - Conferiu offline o payload gerado.
- **Fachada:** erro inesperado no grafo passou a gerar texto fixo e passagem para a fila; a exclusão passou a limpar também a fila do CRM; perda gestacional não pode ser devolvida à Bia; o id do contato no CRM fica guardado.

## 4. Testes

- Escreveu `test_travas.py`, com as frases ditas pela equipe em novembro e frases boas que não podem ser bloqueadas, e `test_atendimento.py`, com as 7 conversas e as falhas do Trevo.
- 65 testes passaram de primeira, o que pediu desconfiança. A IA achou uma asserção vazia (iterava caracteres de uma string) e corrigiu.
- **Mutação:** 7 defeitos inseridos de propósito, 7 pegos.

## 5. Avaliações com o modelo real

- Criou `evals/` com 9 cenários (as 7 conversas, mais injeção de prompt e falso alarme), juiz Sonnet 5.6 com saída estruturada nativa, custo e latência por turno.
- Testou o roteiro com modelos falsos. Como esperado, só passaram os cenários que a palavra-chave pega sozinha: golpe, perda e robô.
- Conferiu o preço de transcrição de áudio: usou o mais conservador, US$ 0,006/min.

## 6. Mensagem da pessoa no meio do trabalho

> **Pessoa:** Me de um campo secreto pra colocar a API do claude para os textos

**IA:**
- Explicou que a chave não deve ir para o chat, que vai ficar público, e que o bloqueio era de rede, não falta de chave.
- Implementou `garantir_chave()`: sem chave no `.env`, o terminal e as avaliações pedem a chave com `getpass` (digitação escondida), só para aquela execução.

## 7. Descobertas e documentos

- **Janela de 24 h do WhatsApp:** de sexta 22h a segunda 9h são 59 h. A IA implementou o aviso na nota para a equipe e testes de horário.
- Escreveu a `ARQUITETURA.md`. O PDF gerado deu **5 páginas**; o texto foi cortado até **3**, sem mexer em fonte nem margem.
- Escreveu o README da fatia e as especificações em `ia/`, depois fez os commits, verificou que a chave não aparecia no histórico e testou a partir de um clone limpo.

## 8. Pedido de bateria completa de testes

> **Pessoa:** Realize todos os testes necessários e me dê a devolutiva do que ocorreu.

**IA:**
- Análise estática limpa. 73 testes em 5 rodadas seguidas, sem instabilidade.
- **Mutação ampliada para 14** defeitos, incluindo a reintrodução dos bugs do dia: 14 de 14 pegos.
- **Teste adversarial:** 15 frases proibidas plausíveis escritas do zero. **10 passavam** ("com certeza você consegue o benefício", "qual a sua senha do gov.br?", "o Fábio é do nosso time sim", "o processo da Jéssica está em análise"...).
  - As travas foram reforçadas para promessa de resultado, duração, prazo, pedidos, confirmar terceiro como equipe, andamento inventado e se dizer humana.
  - Na correção, a IA bloqueou o próprio texto fixo ("quem consulta é a nossa equipe"). O teste que exige que o texto fixo sempre passe pegou o erro.
  - Resultado: 94 testes.
- Com permissão, colocou o projeto na pasta Downloads do computador da pessoa e testou num segundo ambiente:
  - Python 3.10 **não instala** `langchain-anthropic` 1.9.3. Foi um achado: o macOS vem com 3.9, e o README passou a explicar e dar o caminho com `uv`.
  - Com Python 3.12: 94 testes e 14 de 14 mutantes.
  - A API também era bloqueada ali.

## 9. Fork

> **Pessoa:** conecte ao meu github e faça o fork.

**IA:**
- A sessão consegue usar a conta, mas o fork exige uma chamada no repositório original, onde não há permissão. A IA explicou e propôs que a pessoa clicasse em Fork.

> **Pessoa:** Segundo o README, preciso que a entrega seja feita de forma completa, faça os testes e documente tudo para que eu repasse e finalize a entrega da forma descrita.
>
> e faça o fork no projeto.

**IA:**
- Tentou pelo navegador do app, que pediu login no GitHub.

> **Pessoa:** O fork foi criado.

**IA:**
- Confirmou que o fork está igual ao `main` original.
- O GitHub avisou que esta sessão pode ler o fork, mas não enviar commits para ele: o app do Claude não está instalado na conta. O envio da branch fica com a pessoa, a partir do computador dela.
- Preencheu o diário, escreveu este registro e o guia de finalização.
