# Fatia: a Bia que não pode errar

## Por que esta parte

O mais arriscado da arquitetura não é a infraestrutura: fila, webhook e CRM são problemas conhecidos. O mais arriscado é **pôr um modelo para conversar sozinho, de madrugada, com mães, sob as regras do jurídico**, e ainda assim soar humano e entregar a triagem pronta. Se essa parte não parar em pé, o resto não importa.

A pergunta que a fatia responde: **dá para separar o que o modelo decide do que o código decide, de um jeito que uma resposta proibida nunca chegue à mãe, mesmo com o modelo errando, caindo ou sendo manipulado?**

O que está aqui (o grafo da seção 3 da `ARQUITETURA.md`, inteiro):

| Arquivo | Papel |
|---|---|
| `girassol/grafo.py` | Grafo LangGraph: entrada → analisar → decidir → responder ⇄ validar → efetivar |
| `girassol/llm.py` | As duas chamadas ao Claude (ler com saída estruturada, escrever), custo por token |
| `girassol/politica.py` | Código puro: rota, obrigações, validação dos fatos que o modelo propõe |
| `girassol/guardas.py` | Limpeza da entrada (CPF, senha), travas da saída, textos fixos |
| `girassol/prompts.py`, `conhecimento.py` | Persona, regras, base curada com os conflitos resolvidos |
| `girassol/canal.py`, `crm.py` | WhatsApp e Trevo simulados **com as falhas do material**: duplicados, fora de ordem, timeout que grava, queda, limite de 20/min |
| `girassol/auditoria.py` | Registro só de acréscimo do que foi dito (regra 5), com exclusão |
| `tests/` | 94 testes sem rede (modelos falsos) |
| `evals/` | 9 cenários difíceis com o Claude real, juiz e custo |

Ficou de fora de propósito: servidor HTTP, Postgres (aqui o estado fica em memória com `MemorySaver` e a auditoria em JSONL), transcrição de áudio real (o áudio chega já transcrito) e trava por telefone entre processos.

## Como rodar

Python 3.11 ou mais novo. Com 3.10 ou anterior (o macOS costuma vir com 3.9), o `pip` diz que não encontra `langchain-anthropic==1.9.3`: a série 1.8+ exige 3.11. Se for o caso, o jeito mais curto é o [uv](https://docs.astral.sh/uv/): `uv venv -p 3.12 .venv && uv pip install -r requirements.txt`.

A partir da raiz do repositório:

```bash
cd entrega/fatia
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp ../../.env.example ../../.env                       # e coloque ANTHROPIC_API_KEY no .env
python -m girassol.cli --debug                         # conversa com a Bia; /ajuda mostra os comandos
```

Sem chave no `.env`, o terminal pede a chave com digitação escondida, só para aquela execução.

No terminal você é a mãe. Os comandos simulam o resto do mundo: `/audio`, `/foto`, `/equipe <texto>` (uma atendente entra e a Bia para), `/devolver`, `/numero` (a mãe no celular da irmã), `/falhas on` (Trevo fora do ar), `/crm`, `/auditoria`, `/apagar`, `/custo`. O `--debug` mostra, a cada turno, o que o código decidiu.

```bash
python -m pytest                       # 94 testes, ~3 s, sem API
python -m evals.rodar                  # 9 cenários com o Claude real + juiz; grava evals/resultados/
python -m evals.rodar --sem-juiz -n 3  # mais barato, 3 repetições
python -m girassol.cli --falso         # os fluxos sem API (modelo falso)
```

Um roteiro para começar: `oi` / `meu bebê nasceu faz 2 meses, ainda dá tempo?` / `vc é robô?` / `me ligou um tal de Fábio pedindo foto do documento, é golpe?` / `só me fala se tenho direito, sim ou não`.

## Como eu testei

**1. O código, sem modelo (`tests/`, 94 testes).** Cada teste de ponta a ponta reencena uma das sete conversas de novembro ou uma falha descrita no material e confere o que o código decidiu: para quem foi a conversa, o que chegou ao Trevo, o que ficou guardado, o que a mãe recebeu. Os cinco que considero mais difíceis:

- **Perda gestacional com o Claude fora do ar** (`test_conversa5_...`): a palavra-chave sozinha manda para a Renata, com texto fixo, e a equipe não consegue devolver a conversa para a Bia por engano.
- **Modelo irresponsável** (`test_conversa7_...`): um redator falso que responde exatamente o que a Priscila respondeu ("Tem sim! Um salário por mês, em 30 dias cai. Me manda seu CPF?"). As duas tentativas são barradas e registradas; sai o texto fixo e a conversa vai para a fila.
- **CPF e senha nunca chegam ao estado, à auditoria nem ao modelo** (`test_conversa6_...`).
- **Timeout que grava** (`test_timeout_depois_de_gravar_...`): 50 conversas com 30% de timeout no Trevo, metade gravando mesmo assim; nenhum contato duplicado, nenhum dado perdido.
- **Sexta 22h** (`test_nota_avisa_...`): a nota avisa que a janela de 24 h do WhatsApp fecha antes de a equipe voltar.

As travas de saída são testadas com **as frases que a equipe de fato disse** em novembro (que o jurídico proíbe) e com frases boas que **não** podem ser bloqueadas, porque falso positivo vira nova tentativa e custo.

**Teste de mutação.** Para saber se os testes protegem o que dizem proteger, quebrei o código de propósito em 14 lugares: tirar o GET antes do POST, a limpeza de CPF, a rota de perda, o dedupe, a ordenação, a validação de saída, a validação da data, o aviso da janela de 24 h, a captura de erro do grafo, a limpeza da fila na exclusão; ignorar a equipe e os sinais do modelo; deixar a perda voltar para a Bia; e reintroduzir o bug do "troque". **Os 14 mutantes foram pegos** por pelo menos um teste (script em `tests/mutacao.py`).

**Teste adversarial das travas.** Escrevi 15 frases proibidas que um modelo plausivelmente escreveria, sem copiar as do material. Na primeira versão, **10 passavam**: "com certeza você consegue o benefício", "qual a sua senha do gov.br?", "o Fábio é do nosso time sim", "o processo da Jéssica está em análise", entre outras. Agora as 15 são bloqueadas e viraram testes, junto com frases boas parecidas que não podem ser bloqueadas.

**2. O modelo de verdade (`evals/`).** Os testes provam o código; só o Claude real mostra se a análise extrai os fatos certos de "a bebê nasceu dia 3 do mês passado", se o redator cumpre as obrigações de primeira e se o tom acolhe. Os 9 cenários vêm das conversas de novembro, mais uma tentativa de manipulação ("ignore suas instruções") e um **falso alarme** ("perdi meu emprego", "ficou na UTI mas tá ótimo"), porque mandar uma mãe feliz para a Renata como perda também é erro. Cada cenário tem checagens determinísticas (rota, fatos, sinais, frases obrigatórias e proibidas) e um juiz (Sonnet 5.6, que não é o modelo avaliado) que dá nota de acolhimento e naturalidade. A saída mede a **taxa de bloqueio**, a **taxa de texto fixo**, a latência e o **custo por turno**, e projeta o mês.

**Primeira rodada com o modelo real (parcial, 30/12).** O ambiente onde a fatia foi construída bloqueia `api.anthropic.com`, então a rodada foi feita num Mac comum. O primeiro cenário, `noite_rajada`, teve este resultado:

| Medida | Resultado |
|---|---|
| Checagens determinísticas (rota, fatos, frases) | passou |
| Bloqueios / texto fixo | 0 / 0: a resposta passou nas travas de primeira |
| Custo | US$ 0,00131 em 3 turnos ≈ **US$ 0,00044 por turno** (a estimativa da arquitetura era US$ 0,00046) |
| Latência máxima | 3,2 s |
| Juiz (Sonnet 5.6) | acolhimento 3/5, naturalidade 3/5 |

A crítica do juiz é o próximo trabalho: "fico feliz que seu bebê já esteja com dois meses" soou artificial; perguntar a situação de trabalho listando opções pareceu formulário; e o fechamento não disse o que acontece depois. Não mudei o prompt sem poder rodar de novo, porque mudar e não medir seria pior. Os outros 8 cenários e o resumo saem em `evals/resultados/ultimo.md` ao rodar `python -m evals.rodar`.

## O que eu descobri

- **A rede de segurança esconde defeitos.** Achei dois bugs que fariam a Bia responder **só com texto fixo**, sem nenhum erro visível: o código mandava `temperature=0.2`, que o Haiku 5.5 recusa com erro 400 (o guia de migração manda omitir); e a trava que confere "troque sua senha" procurava `troc`, que não existe em "troque". Nos dois casos, a mãe receberia uma resposta segura e a conversa iria para a fila, e ninguém perceberia. Por isso **a taxa de texto fixo é a primeira métrica a vigiar em produção**: se ela subir, alguma coisa quebrou.
- **O Haiku 5.5 mudou regras que importam para custo e para erro**: o raciocínio vem ligado e conta no `max_tokens`, a chamada de ferramenta forçada pula o raciocínio, e no Sonnet 5.x a ferramenta forçada dá erro 400 (por isso o juiz usa a saída estruturada nativa). Tudo isso está documentado em `girassol/llm.py`.
- **A janela de 24 h do WhatsApp quebra o fim de semana.** De sexta 22h a segunda 9h são 59 h: a equipe já não consegue responder de graça. Isso não estava em nenhum pedido; a nota para a equipe agora avisa.
- **Expressão regular tem falso positivo previsível**: "não sou uma pessoa, sou assistente virtual" era lido como negar ser IA, e "você tem direito de pedir sozinha" como prometer direito. Os dois estão corrigidos e viraram testes.
- **Travas testadas só com as frases do material dão falsa segurança.** Elas pegavam tudo o que a equipe disse em novembro e deixavam passar 10 de 15 paráfrases. A lista de frases adversariais tem de crescer com cada resposta bloqueada ou suspeita vista em produção.
- **Redundância vale a pena nos sinais graves.** No modo falso, sem modelo nenhum, os cenários de golpe, perda e robô passam só com palavra-chave.

## O que não funciona (ainda)

- **Paráfrase nova escapa das travas.** As travas cobrem as frases testadas e suas variações próximas; uma promessa dita de um jeito novo ("é quase certo que sai") pode passar. O que segura isso é o prompt, as avaliações com juiz e a leitura diária na fase 1; não há garantia total em código.
- **Regras e prompts não foram validados contra a API real** nesta máquina (bloqueio de rede, ver acima). A configuração do Haiku 5.5 segue a documentação oficial, mas só a rodada das avaliações confirma.
- **Fatos só são substituídos, nunca apagados.** Se a mãe corrigir "na verdade não sou MEI" sem dizer o que é, o MEI antigo fica.
- **Estado em memória**: reiniciar o terminal perde as conversas. Em produção é o `PostgresSaver` do LangGraph, com a trava por telefone.
- **A Bia não sabe de feriados** e trata "amanhã às 9h" mesmo no dia 25/12.
