# ADR 001 — O núcleo não conhece fornecedores

**Data:** 2026-12-14
**Estado:** aceite

## Contexto

O sistema que originou este repositório cresceu colado a dois fornecedores: um CRM
Odoo automatizado pelo browser e uma plataforma de WhatsApp sem API de envio. Cada
script importava o cliente HTTP, o nome do campo, o id da caixa de entrada. Trocar
de CRM era reescrever tudo; mudar o ecrã do fornecedor era corrigir dezenas de
ficheiros.

## Decisão

`config`, `models`, `cadence`, `policy`, `style` e `engine` não importam `httpx`,
não sabem o que é um `jsonrpc` e não conhecem nomes de modelos do CRM. Falam com
quatro protocolos:

- `CRM` — clientes, compras, notas, opt-out
- `Channel` — enviar texto
- `LLMProvider` — compor bolhas
- `Store` — rascunhos, envios, eventos

`factory.py` é o único sítio que escolhe implementações, e escolhe-as pelo YAML.

## Consequência

- Um cliente novo é um YAML novo, não um fork.
- Testar o núcleo não precisa de rede nem de credenciais.
- Cada adaptador novo é trabalho isolado e localizado.
- Custo aceite: uma camada de indireção e mais tipos. Compensa na segunda
  integração, não na primeira.
