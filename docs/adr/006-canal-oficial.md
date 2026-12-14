# ADR 006 — Canal oficial em vez de automação de browser

**Data:** 2026-12-14
**Estado:** aceite

## Contexto

O sistema original enviava mensagens comandando um browser: abrir a conversa, escrever
no campo `contenteditable`, clicar em "Enviar", confirmar que a última bolha era a
nossa. Funcionava e não tinha API. Também quebrava a cada alteração de interface, não
tinha confirmação real de entrega e obrigava a manter sessões autenticadas abertas em
máquinas pessoais.

## Decisão

Para clientes novos, o canal é a **WhatsApp Cloud API** (Meta): endpoint documentado,
webhook assinado, identificador de mensagem devolvido pela própria API.

Automação de browser não entra no produto. Para clientes antigos que não têm API de
envio, existe `LegacyCommandChannel`, que delega num comando externo com um contrato
de JSON. É uma ponte declarada, com aviso no README, não uma fundação.

## Consequência

- Envio com identificador de fornecedor: dá para provar o que saiu.
- Entrega e leitura chegam por webhook, não por leitura de ecrã.
- Deixa de ser preciso manter um browser aberto com sessão de terceiros.
- Custo aceite: fora da janela de 24 horas, a Cloud API exige templates aprovados
  pela Meta. A v1 envia texto livre; templates são trabalho da v2.
