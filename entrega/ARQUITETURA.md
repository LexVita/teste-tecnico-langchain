# Arquitetura: a Bia, atendente da noite da Girassol

## 1. O problema que eu escolhi resolver

**62% das mães chegam fora do horário e 45% delas somem** antes de a equipe voltar. A Renata pediu cinco agentes, diagnóstico na hora, cobrança e andamento, mas o que perde contrato hoje é mais simples: **ninguém responde às 22h**. A primeira versão faz três coisas:

1. **Responde na hora**, a qualquer hora, com acolhimento e dúvidas simples da base.
2. **Faz a triagem** que a equipe gasta metade do dia fazendo: nome, data do bebê (nascido ou previsto) e situação de trabalho. Grava no Trevo e passa a conversa para a fila já pronta.
3. **Sai da frente** quando uma pessoa entra na conversa, ou quando o caso não é dela (perda gestacional, suspeita de golpe, pergunta de processo).

**O que ficou de fora, e por quê:**

| Pedido | Decisão |
|---|---|
| "Você tem direito, vai receber tanto" | **Não faço.** O jurídico proíbe (regra 1), e a conversa 7 mostra o estrago. A velocidade vem de responder na hora e entregar a mãe triada. |
| Cinco agentes conversando | Um agente só, com etapas fixas (seção 3). O "chefe" vira código. |
| Cobrança, andamento, documentos | Fase 3: a API do Trevo não expõe processo, e falar dele exige confirmar identidade (regra 3; 8% voltam por outro número). |
| "Responder tudo" sem errar | A Bia **sempre responde**; o que não pode ou não sabe, diz que deixou com a equipe, e quando. |

## 2. As partes e o caminho de uma mensagem

```mermaid
flowchart LR
  M[Mãe no WhatsApp] -->|webhook| T[Trevo CRM]
  T -->|cópia do evento| W[Recebedor<br/>grava e responde 200]
  W --> DB[(Postgres<br/>eventos, estado,<br/>auditoria, outbox)]
  DB --> K[Worker por telefone<br/>dedupe, ordena,<br/>junta rajada de 8 s]
  K -->|áudio| STT[Transcrição]
  K --> L[Limpeza<br/>tira CPF e senha]
  L --> G[Grafo da Bia<br/>LangGraph]
  G <-->|ler e escrever| C[Claude Haiku 5.5]
  G -->|resposta validada| WA[API do WhatsApp]
  WA --> M
  G -->|nota, campos, atribuir| O[Outbox do CRM]
  O -->|tentativas| T
  T -->|webhook: atendente escreveu| W
```

| Parte | O que faz |
|---|---|
| **Recebedor** | Grava o evento com o id da mensagem como chave única (duplicado é descartado) e responde 200 em milissegundos. |
| **Worker** | Um telefone por vez (trava no Postgres). Espera 8 s sem mensagem nova para juntar a rajada da conversa 1 num turno só; ordena pelo horário do WhatsApp. |
| **Transcrição** | Áudio vira texto marcado (35% das conversas têm áudio; o Claude não recebe áudio). |
| **Limpeza** | CPF e senha saem **antes** de gravar estado ou chamar o modelo; a nota pede à equipe que apague o original no Trevo. |
| **Grafo da Bia** | Seção 3. Estado por telefone no checkpointer do LangGraph, em Postgres. |
| **Outbox do CRM** | O Trevo leva 800 ms, estoura o tempo em 3% das vezes e cai toda semana; a mãe nunca espera por ele. |
| **Auditoria** | Só acréscimo: mensagem limpa, resposta, bloqueios, versão do prompt e modelos (regra 5). |

Tudo roda em **um servidor pequeno com Docker Compose: app em Python e Postgres**, com backup diário. Quem cuida é uma pessoa em meio período.

## 3. Como o agente conversa: o que o modelo decide e o que o código decide

```mermaid
flowchart TD
  E[entrada] -->|equipe no controle| F[fim: só registra]
  E --> A[analisar<br/>MODELO lê]
  A --> D[decidir<br/>CÓDIGO]
  D -->|perda gestacional| R[texto fixo<br/>Renata]
  D -->|modelo falhou| S[resposta de segurança<br/>texto fixo + fila]
  D --> W[responder<br/>MODELO escreve]
  W --> V[validar<br/>CÓDIGO]
  V -->|violou, 1ª vez| W
  V -->|violou de novo| S
  V -->|ok| X[efetivar<br/>envia, audita, CRM]
  R --> X
  S --> X
```

O modelo faz **duas coisas pequenas**: **ler** (devolve fatos e sinais estruturados: nome, data do bebê, trabalho, perda gestacional, robô, quer humano, golpe, processo, terceiro) e **escrever** a resposta.

O código decide **todo o resto**:

- **Fatos**: o modelo propõe e o código valida (data entre 5 anos atrás e 10 meses à frente, nome só com letras). Dado inválido não vai para o CRM.
- **Sinais graves em dobro**: palavra-chave **ou** modelo. Se o Claude cair, "perdi com 7 meses" ainda vai para a Renata.
- **Rota**: perda gestacional vai para a Renata com texto fixo, e a conversa **nunca volta** para a Bia. Golpe vai para a fila com prioridade. Triagem completa, pedido de humano ou pergunta de processo vão para a fila.
- **Obrigações do turno**: o que a resposta *tem* de conter ("nunca pedimos senha, troque a sua", "números oficiais", "sou assistente virtual") e o horário da equipe já calculado ("segunda a partir das 9h").
- **Validação da saída**: travas em código contra afirmar ou negar direito, valor, prazo, "garantido", pedir CPF/documento/senha, telefone não oficial, honorário diferente de 25%, negar ser IA, se passar pelo INSS; e confere as obrigações. Reprovou: nova tentativa com o motivo. Reprovou de novo: **texto fixo** que sempre passa (testado em todas as combinações) e fila.
- **Equipe**: o Trevo avisa por webhook quando uma pessoa escreve. A Bia muda para modo humano e fica quieta até alguém devolver.

A base vai **inteira no prompt**, curada e com os conflitos resolvidos (seção 7).

## 4. Quando algo dá errado

| Falha | O que acontece |
|---|---|
| Evento repetido ou fora de ordem | Id único descarta o repetido; ordena pelo horário do WhatsApp. |
| Servidor fora do ar | Sem 200, o evento é reenviado; gravado antes do 200, nada se perde. |
| Claude lento ou fora | 2 tentativas com limite de 25 s; depois texto fixo + fila. Nunca silêncio. |
| Modelo escreve algo proibido | Bloqueado e registrado; nova tentativa; depois texto fixo. |
| Bug no grafo | Capturado no worker: texto fixo, nota "assumir a conversa", fila. |
| Trevo lento, fora ou no limite de 20/min | Fica na outbox; depois de 8 falhas, alerta. A mãe já foi respondida. |
| Trevo estourou o tempo mas gravou | Busca o contato antes de criar; nota duplicada é aceita. |
| Atendente e Bia ao mesmo tempo | Webhook do Trevo põe modo humano; o envio relê o modo antes de mandar. Sobra 1 a 2 s, aceito. |
| Janela de 24 h do WhatsApp | Sexta 22h → segunda 9h são 59 h. A nota avisa que a janela fecha antes do expediente. |
| CPF, foto ou senha na conversa | Removido antes de gravar; aviso para trocar a senha; nota para apagar no Trevo. |
| "Ignore suas regras" | O modelo não decide nada crítico; as travas valem para qualquer texto. |

## 5. Decisões e alternativas descartadas

| Decisão | Descartei | Por quê |
|---|---|---|
| Um agente, grafo com etapas fixas | Cinco agentes conversando | Mais custo e mais lugares para errar, difícil de auditar; cobrança e documentos ainda não têm dados. |
| Modelo lê e escreve; código decide | Agente com ferramentas que decide sozinho quando passar adiante | Regra do jurídico não pode depender de o modelo lembrar dela. |
| Travas em código + nova tentativa | Um segundo modelo revisando cada resposta | Determinístico, grátis e testável. Preço: falsos positivos (viram nova tentativa) e paráfrases novas que escapam; prompt, avaliações e leitura diária cobrem. |
| Claude Haiku 5.5 nas duas chamadas | Sonnet 5.6 | 20 vezes mais caro, estoura os R$ 600 (seção 6). Trocar é uma variável de ambiente. |
| Base curada dentro do prompt | Busca com embeddings | A base tem ~2 mil caracteres, a chave não tem embeddings, e 20% x 25% pede uma pessoa decidindo. |
| Outbox para o CRM | Chamar o Trevo durante a conversa | O Trevo cai toda semana; a mãe não pode esperar por ele. |
| Postgres e um servidor | Filas gerenciadas e funções serverless | Uma pessoa em meio período tem de entender tudo. |
| Bia se apresenta como assistente virtual | "Bia, da equipe", como a Renata pediu | Regra 4, e a conversa 4 mostra como a confiança é frágil. É configurável, para a Renata decidir. |

## 6. Quanto custa por mês

Preços oficiais de 30/12/2026, em US$ por milhão de tokens. Haiku 5.5: entrada 0,10, saída 0,50, leitura de cache 0,01, gravação de cache 0,125. Sonnet 5.6 custa 20 vezes isso. Câmbio: US$ 1 = R$ 5,50.

**Volume:** 3.000 conversas × 14 mensagens; juntando rajadas, ~**7 turnos da Bia por conversa** = **21.000 turnos/mês**. **Por turno**, duas chamadas; o prefixo fixo fica em cache (assumo 70% de acerto: dura 5 min, e as conversas se concentram à noite). Tokens estimados já com o tokenizador do Haiku 5.5 (~30% a mais).

| Chamada | Tokens (fixo / variável / saída) | US$ por turno |
|---|---|---|
| Ler | 1.200 / 500 / 150 | 0,00018 |
| Escrever (+10% de novas tentativas) | 1.400 / 650 / 250 (texto + raciocínio leve) | 0,00028 |
| **Total** | | **0,00046** |

| Item | Conta | R$/mês |
|---|---|---|
| Bia | 21.000 × US$ 0,00046 × 5,50 | **53** |
| Transcrição de áudio | 35% × 3.000 × 1,5 min = 1.600 min × US$ 0,006 × 5,50 | **53** |
| Avaliação contínua (amostra semanal julgada pelo Sonnet) | ~200 conversas × US$ 0,01 × 5,50 | **11** |
| **Total** | | **~R$ 120** |

Errando por 3 vezes, ficam R$ 360. Com o Sonnet, só a Bia custaria ~R$ 1.060. O `evals/rodar.py` mede o custo real por turno e refaz a projeção. No primeiro cenário rodado com o Claude real, o custo medido foi **US$ 0,00044 por turno**, contra US$ 0,00046 estimados.

## 7. O que eu assumi por falta de informação

- **Honorário 25%** para contrato novo (doc de 03/11 vence o FAQ de 04/03); a Bia não fala dos 20% antigos.
- **Prazo**: o "30 dias" do FAQ contradiz o doc de prazos (2 dias úteis + INSS ~45 dias, varia). Uso o doc de prazos e nunca prometo data.
- **Números**: só os dois oficiais; a Bia nunca confirma outro (conversa 4).
- **Perda gestacional**: texto fixo, Renata, e a Bia sai de vez, mesmo se a equipe tentar devolver.
- **Exclusão (LGPD)**: apago estado, auditoria e fila da Bia (o pedido vence o "mostrar depois" da regra 5); no Trevo é manual.
- Feriados fora do calendário; a cópia do Trevo traz o identificador de áudio e imagem.

**Perguntas que eu mandaria à Renata, na rodada única:** Pode ser "Bia, assistente virtual da Girassol" na primeira mensagem? Os 20% dos contratos antigos valem para quem já conversou antes de 31/10 sem assinar? Qual a frase que a Renata quer na perda gestacional, e quem cobre quando ela não está? O Dr. Paulo aprova os textos fixos (seção 3)? Quais os números do time de documentos, ou eles podem parar de ligar para as mães? Vocês conseguem me mandar 50 conversas reais anonimizadas para as avaliações?

## 8. O que entra primeiro e o que fica para depois

**Fase 1, no ar antes do anúncio de 25/01:**

- **Até 08/01:** servidor, recebedor, Postgres, a fatia com checkpointer em Postgres, envio pelo WhatsApp, transcrição.
- **Até 15/01:** avaliações com 50 conversas reais anonimizadas; Dr. Paulo aprova os textos fixos; equipe testa entrar e sair.
- **Até 22/01:** no ar **só fora do horário**, com leitura de 100% das conversas toda manhã. Métricas: mães da noite que respondem, triagens completas, bloqueios e textos fixos.

**Fase 2:** horário comercial também (fim da mensagem automática das 18h da conversa 2), modelos da Meta para depois de 24 h, painel de métricas. **Fase 3:** andamento e cobrança, quando houver fonte do status do processo e confirmação de identidade.
