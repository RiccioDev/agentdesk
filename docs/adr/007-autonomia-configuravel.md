# ADR 007 — Autonomia é configuração, não código

**Data:** 2026-12-14
**Estado:** aceite

## Contexto

A primeira versão obrigava a aprovação humana antes de cada envio. É o modo
seguro e é o que uma empresa quer no primeiro mês. Mas há clientes que querem o
agente a trabalhar sozinho: pós-venda de baixo risco, volume alto, equipa
pequena. Se a autonomia fosse uma alteração de código, o produto precisaria de
duas versões e cada correcção teria de ser feita duas vezes.

## Decisão

`autonomy.mode` no YAML do tenant, com dois valores: `approval` e `auto`.

As duas usam o mesmo motor e o mesmo fluxo (`plan → draft → send`). A única
diferença é quem escreve o estado `approved`: uma pessoa (`engine.approve`) ou o
próprio `draft()` quando a mensagem passou no linter.

Travões do modo `auto`, sempre activos e não configuráveis:

- rascunho com violação de voz **não** é aprovado automaticamente;
- limite diário (`max_messages_per_day`) verificado no envio;
- palavra de escalada do cliente grava evento e bloqueia aquele cliente;
- opt-out continua a vencer tudo, como em qualquer modo.

## Consequência

- Um cliente pode começar em `approval`, ver a qualidade durante duas semanas e
  mudar para `auto` como quem muda uma palavra no ficheiro.
- `review_rate` permite amostragem: 10% dos envios automáticos ficam pendentes
  para controlo de qualidade, sem parar o resto.
- Risco aceite: em `auto`, uma mensagem tecnicamente correcta mas fora de tom
  pode sair. Mitigação: playbook com exemplos reais, linter e amostragem.
