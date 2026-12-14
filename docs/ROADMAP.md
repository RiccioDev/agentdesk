# Roadmap e âmbito

## O que a v0.1 é

Um produto que já pode ser instalado num cliente novo:

- cadência configurável por YAML, com tolerância e antecedência por marco
- política de envio com cinco travas e adiamento explícito
- linter de voz da empresa
- **playbook por tenant**: contexto do negócio, orientação por marco e exemplos reais
- geração por LLM com feedback do linter
- **dois níveis de autonomia**: aprovação humana ou agente solto com travões
- envio pela WhatsApp Cloud API com assinatura de webhook verificada
- CRM Odoo por JSON-RPC com mapeamento configurável
- persistência SQLite com auditoria e idempotência
- 75 testes a correr sem rede
- dois tenants completos, de sectores diferentes, sem mudar código

## O que a v0.1 não é (de propósito)

| Fora do âmbito | Porquê |
|---|---|
| Interface web | Um cliente em `auto` não precisa dela. Só faz falta a quem escolhe `approval`, e mesmo aí a API resolve. Próximo passo, com âmbito próprio. |
| Multi-tenant num processo | Um processo por cliente é mais simples, mais seguro e mais fácil de facturar. |
| Templates aprovados pela Meta | Texto livre cobre a janela de 24h. Templates exigem processo de aprovação e outra modelação. |
| Envio automático sem linter | `auto` existe, mas mensagem com violação de voz nunca sai sozinha. |
| Fine-tuning por cliente | O playbook resolve o tom com um YAML; pesos só com volume que o justifique. |
| Campanhas em massa, listas de importação | Outro produto. Aqui o cliente é conhecido e tem histórico. |
| Faturação, multi-utilizador, permissões | Necessário para vender, não para provar o produto. |
| Envio de imagens e documentos | Só texto na v1. |

## Próximos passos, por ordem de valor

1. **Interface de aprovação** (uma página: fila, texto, aprovar/rejeitar, motivo) —
   para clientes em `approval`, que hoje dependem da API.
2. **Relatório diário** para o gestor: o que venceu, o que saiu, o que ficou bloqueado
   e porquê. Sai do `events` que já existe — e é o que um cliente em `auto` precisa
   para confiar no agente.
3. **Onboarding do playbook assistido**: importar 20 mensagens reais da empresa e
   transformá-las em `examples` por marco.
4. **Templates da Meta** para contacto fora da janela de 24h.
5. **Adaptador genérico de CRM** para uma segunda integração real (HubSpot ou um CRM
   próprio por REST), que é a prova de que o núcleo é mesmo independente.
6. **Métricas de conversa**: tempo até resposta, taxa de resposta por tipo de marco.
   Sem isto não se prova o retorno do serviço.
7. **Importação de clientes** por CSV, para clientes sem CRM.

## Critério de pronto para um cliente novo

- `agentdesk plan` devolve os marcos certos para os dados reais.
- O playbook tem exemplos reais por marco (não placeholders).
- O linter rejeita três mensagens más que a empresa reconhece como más.
- Um envio de teste chega ao telefone do responsável, com nota no CRM.
- Um cliente com opt-out não volta a aparecer no plano; uma reclamação pausa o cliente.
- O ficheiro SQLite pode ser copiado e restaurado noutra máquina.
