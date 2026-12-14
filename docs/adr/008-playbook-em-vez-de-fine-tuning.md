# ADR 008 — Playbook em vez de fine-tuning

**Data:** 2026-12-14
**Estado:** aceite

## Contexto

"Treinar o agente para a empresa" é o pedido natural de qualquer cliente. A
leitura literal é ajustar pesos de um modelo. A leitura útil é: o agente tem de
saber o que esta empresa vende, como fala, o que quer dizer em cada momento e o
que nunca deve dizer.

Fine-tuning traz problemas concretos: precisa de centenas de exemplos reais por
cliente, custa dinheiro e tempo, e mudar o tom obriga a treinar outro modelo. Um
serviço de automação vendido a pequenas empresas não sobrevive a esse ciclo.

## Decisão

Um `playbook` por tenant, em YAML, com:

- `company`, `products`, `faq` — o contexto do negócio;
- `dos` e `donts` — regras explícitas, legíveis pelo cliente;
- `milestones.<kind>.guide` — o que dizer em cada marco;
- `milestones.<kind>.examples` — mensagens reais já aprovadas pela empresa.

Estes blocos entram no prompt (`_blocos_da_empresa`) e os exemplos servem de
few-shot. O linter e o `voice` continuam a ser a verificação final.

## Consequência

- Onboarding de um cliente = escrever um YAML, não treinar um modelo.
- O cliente vê e edita o que o agente "sabe": o playbook é a documentação viva.
- Trocar de modelo (OpenAI → Groq → local) não perde o conhecimento da empresa.
- Custo aceite: exemplos de má qualidade produzem imitações de má qualidade. Por
  isso o playbook é matéria de onboarding, não um campo opcional.
- Fine-tuning fica em aberto para quando houver volume que o justifique — como
  camada adicional, nunca como substituto do playbook.
