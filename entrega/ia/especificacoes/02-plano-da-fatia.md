# Plano da fatia (como foi passado para a IA)

## Objetivo

Provar que a Bia conversa sozinha, à noite, sem nunca mandar à mãe algo que o jurídico proíbe, e que entrega a triagem pronta para a equipe, mesmo com o modelo errando, caindo ou sendo manipulado e com o CRM falhando.

## Grafo (LangGraph)

```
entrada ─┬─(equipe no controle)─► FIM
         └► analisar ► decidir ─┬─(perda)────► renata ──────┐
                                ├─(falha)────► seguranca ───┤
                                └► responder ► validar ─┬ok─┤
                                      ▲                 │   ▼
                                      └──(refazer, 1x)──┘ efetivar ► FIM
                                         (esgotou) ► seguranca
```

- `entrada`: registra na auditoria; se modo humano, encerra sem responder.
- `analisar`: Claude com saída estruturada (`Analise`). Falha vira sinal `falha_modelo`.
- `decidir`: código puro (`politica.decidir`). Devolve ação, destino, prioridade e obrigações.
- `responder`: Claude escreve com persona + base (em cache) + contexto do turno montado pelo código.
- `validar`: `guardas.validar`. Até 2 tentativas.
- `seguranca` / `renata`: textos fixos.
- `efetivar`: envia, audita, enfileira CRM (contato só com o que mudou, nota + atribuição só em passagem nova).

## Estado por telefone

Histórico (já limpo), fatos (nome, data do bebê, nascido, situação), o que já foi ao CRM, modo (bot/humano), se já houve passagem, bloqueio permanente (perda).

## Critérios de aceite

1. As 7 conversas de novembro reencenadas com o resultado certo (ver `tests/test_atendimento.py`).
2. Um redator que responde exatamente o que a equipe respondeu na conversa 7 nunca chega à mãe.
3. CPF e senha não aparecem no estado, na auditoria nem no que o modelo recebe.
4. Trevo fora do ar: a mãe recebe resposta e o CRM sincroniza depois, sem duplicar.
5. Equipe entra: a Bia para. Perda gestacional: a Bia nunca volta.
6. Dá para conversar pelo terminal e ver o que o código decidiu (`--debug`).
7. Custo por turno medido e projetado para 3.000 conversas/mês.

## Fora do escopo

Servidor HTTP, Postgres, transcrição real, trava entre processos, painel.
