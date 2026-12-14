# ADR 003 — Idempotência por chave de marco

**Data:** 2026-12-14
**Estado:** aceite

## Contexto

O erro mais caro da operação original foi enviar a mesma apresentação duas vezes ao
mesmo cliente, porque duas execuções do mesmo lote abriram conversas diferentes. Não
havia conceito de "este evento já aconteceu".

## Decisão

Cada marco tem uma identidade derivada dos seus próprios dados:

```
"{contact_id}:{kind}:{due_on}"   →  "42:dois_anos:2027-06-05"
```

O `store` guarda essa chave no envio. `plan()` descarta marcos com chave já enviada e
`send()` volta a verificar antes de falar com o canal. Se alguém criar um segundo
rascunho para a mesma chave, o envio é recusado.

## Consequência

- Correr o plano de hora a hora é seguro por construção.
- Reiniciar o processo a meio do dia não duplica nada.
- Um marco enviado nunca "volta" ao plano, o que também impede insistência.
- Limite conhecido: se o cliente comprar duas vezes no mesmo dia, o mesmo tipo de
  marco colide na chave. Aceitável na v1 (a granularidade é o dia); resolver com
  `purchase_id` na chave quando aparecer o caso real.
