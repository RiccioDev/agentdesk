# ADR 002 — A política é uma função pura

**Data:** 2026-12-14
**Estado:** aceite

## Contexto

As travas do pós-venda real estavam espalhadas por condicionais dentro de scripts
que também enviavam mensagens. O resultado previsível: uma regra vivia em três
sítios com três versões, e testar significava enviar mensagens a clientes reais.

## Decisão

`Policy.check(...)` recebe factos (cliente, marco, agora, último contacto, se a loja
falou, quantas mensagens no mês) e devolve:

```python
Decision(allowed: bool, reason: str, deferred_until: date | None)
```

Não tem I/O, não lê o relógio, não guarda estado. A hora entra por parâmetro.

## Consequência

- As sete travas são testadas com datas escritas à mão, em milissegundos.
- `deferred_until` permite dizer "não agora, a 13 de março" em vez de perder o
  marco para sempre.
- O motor pode chamar a política duas vezes (ao planear e ao enviar) sem custo, o
  que resolve o problema de a decisão envelhecer entre o rascunho e o envio.
- Custo aceite: quem chama tem de recolher os factos. Essa recolha é explícita em
  `Engine.decide`, num só sítio.
