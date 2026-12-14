# Roadmap e âmbito

## O que a v0.1 é

Um produto que já pode ser instalado num cliente novo:

- cadência configurável por YAML, com tolerância e antecedência por marco
- política de envio com cinco travas e adiamento explícito
- linter de voz da empresa
- geração por LLM com feedback do linter
- aprovação humana por API e CLI
- envio pela WhatsApp Cloud API com assinatura de webhook verificada
- CRM Odoo por JSON-RPC com mapeamento configurável
- persistência SQLite com auditoria e idempotência
- 60 testes a correr sem rede

## O que a v0.1 não é (de propósito)

| Fora do âmbito | Porquê |
|---|---|
| Interface web | Sem ela o produto funciona; com ela a lista de features cresce sem controlo. Próximo passo, com âmbito próprio. |
| Multi-tenant num processo | Um processo por cliente é mais simples, mais seguro e mais fácil de facturar. |
| Templates aprovados pela Meta | Texto livre cobre a janela de 24h. Templates exigem processo de aprovação e outra modelação. |
| Envio automático sem aprovação | `require_approval: false` existe, mas não é o caminho recomendado. |
| Campanhas em massa, listas de importação | Outro produto. Aqui o cliente é conhecido e tem histórico. |
| Faturação, multi-utilizador, permissões | Necessário para vender, não para provar o produto. |
| Envio de imagens e documentos | Só texto na v1. |

## Próximos passos, por ordem de valor

1. **Interface de aprovação** (uma página: fila, texto, aprovar/rejeitar, motivo).
   É o que falta para uma pessoa não técnica operar o sistema.
2. **Relatório diário** para o gestor: o que venceu, o que saiu, o que ficou bloqueado
   e porquê. Sai do `events` que já existe.
3. **Templates da Meta** para contacto fora da janela de 24h.
4. **Adaptador genérico de CRM** para uma segunda integração real (HubSpot ou um CRM
   próprio por REST), que é a prova de que o núcleo é mesmo independente.
5. **Métricas de conversa**: tempo até resposta, taxa de resposta por tipo de marco.
   Sem isto não se prova o retorno do serviço.
6. **Importação de clientes** por CSV, para clientes sem CRM.

## Critério de pronto para um cliente novo

- `agentdesk plan` devolve os marcos certos para os dados reais.
- O linter rejeita três mensagens más que a empresa reconhece como más.
- Um envio de teste chega ao telefone do responsável, com nota no CRM.
- Um cliente com opt-out não volta a aparecer no plano.
- O ficheiro SQLite pode ser copiado e restaurado noutra máquina.
