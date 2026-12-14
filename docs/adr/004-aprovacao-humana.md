# ADR 004 — Aprovação humana por omissão

**Data:** 2026-12-14
**Estado:** aceite

## Contexto

Um LLM a escrever para clientes reais, sem ninguém a ler, é uma máquina de criar
problemas com boa redacção. No projecto original, mesmo com regras escritas, houve
mensagens com o nome do vendedor, com produto no primeiro contacto e com duas
perguntas na mesma bolha.

## Decisão

`business.require_approval: true` é o valor por omissão. O rascunho nasce `pending`,
só passa a `approved` por acção explícita (CLI, API ou, no futuro, interface web) e
só `approved` pode ser enviado. Rejeitar é uma operação de primeira classe, com
motivo registado.

O linter corre antes: um rascunho com violações vai para revisão com a lista do que
está mal, não é enviado "porque está quase".

## Consequência

- Nada sai sem uma pessoa. Isso torna o produto vendável a uma empresa séria.
- O caminho para automatizar existe (desligar a flag), mas é uma decisão consciente e
  registada na configuração do cliente, não um acidente.
- Custo aceite: alguém tem de olhar para a fila. É por isso que `GET /drafts` e um
  relatório diário existem.
