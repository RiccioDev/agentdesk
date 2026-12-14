# ADR 005 — A voz é um linter, não um prompt

**Data:** 2026-12-14
**Estado:** aceite

## Contexto

As regras de tom estavam escritas em instruções para o modelo: "sem travessões", "não
escrevas o teu nome", "a pergunta fica sozinha na última bolha". O modelo cumpria
quase sempre. "Quase sempre" significa, com centenas de mensagens, dezenas de falhas,
todas visíveis ao cliente.

## Decisão

As regras de voz são verificações de código (`style.lint`) sobre as bolhas geradas.
Cada violação tem um código estável (`forbidden_char`, `question_not_last`,
`self_name`, ...). O motor trata uma violação como falha: pede nova versão ao LLM com
a lista de violações como feedback; se voltar a falhar, o rascunho fica marcado para
revisão humana.

A configuração da voz (`voice`) vive no YAML do tenant: cada empresa tem o seu tom.

## Consequência

- O que é "escrever bem para esta empresa" passa a ser testável e demonstrável.
- O mesmo linter serve para revisão manual: `agentdesk lint` valida um texto escrito
  por uma pessoa.
- Custo aceite: regras de estilo são aproximações. `question_not_isolated` não sabe
  distinguir uma pergunta retórica; por isso a saída é "revisão humana", nunca
  "bloqueio definitivo".
