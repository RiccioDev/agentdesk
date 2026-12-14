# Operação de um cliente

## 1. Preparar

```bash
uv venv
uv pip install -e ".[api,dev]"
cp .env.example .env        # preencher; .env nunca entra no git
cp examples/tenant.example.yaml tenants/<cliente>.yaml
```

## 2. Verificar a configuração antes de ligar qualquer coisa

```bash
python -m agentdesk plan --config tenants/<cliente>.yaml
```

Isto lê o CRM e mostra: cliente, marco, data e decisão. Não envia nada. Se as datas
estiverem erradas, é aqui que se vê — não no telefone do cliente.

## 3. Webhook do WhatsApp

A Meta precisa de uma URL pública com HTTPS. Em desenvolvimento, um túnel
(`cloudflared tunnel`, `ngrok http 8000`) serve.

1. No painel da Meta: App → WhatsApp → Configuration → Webhook.
2. URL: `https://<dominio>/webhook/whatsapp`
3. Verify token: o mesmo valor de `WHATSAPP_VERIFY_TOKEN`.
4. Subcrever o campo `messages`.

Subir o serviço:

```bash
python -m agentdesk serve --config tenants/<cliente>.yaml --port 8000
```

A assinatura `X-Hub-Signature-256` é verificada com `WHATSAPP_APP_SECRET`. Sem esse
valor definido, o webhook aceita qualquer pedido — em produção é obrigatório.

## 4. Ciclo diário

| Hora | O que corre | Comando |
|---|---|---|
| manhã | plano do dia | `agentdesk plan` |
| manhã | gerar rascunhos (processo do cliente) | `engine.plan()` + `engine.draft()` |
| ao longo do dia | aprovar / rejeitar | `POST /drafts/{id}/approve` |
| ao longo do dia | enviar aprovados | `POST /drafts/{id}/send` |
| fim do dia | relatório de bloqueios | `GET /drafts?status=pending` |

O `send` volta a verificar horário e cadência. Um rascunho aprovado às 19h fica
bloqueado até à manhã seguinte — por desenho.

## 5. Um envio de teste, com segurança

1. Criar um contacto com o telefone do responsável da empresa.
2. Registar uma compra com data que faça o marco vencer.
3. Correr `plan`, gerar rascunho, aprovar, enviar.
4. Confirmar três coisas: mensagem no telefone, nota no CRM, linha na tabela `sends`.

Se qualquer uma faltar, não está pronto para clientes reais.

## 6. Backup e recuperação

O estado vive num ficheiro SQLite (`data/<tenant>.sqlite`). Copiar o ficheiro é o
backup completo: rascunhos, envios, eventos.

```bash
cp data/<cliente>.sqlite backups/<cliente>-$(date +%Y%m%d-%H%M).sqlite
```

Restaurar: parar o serviço, repor o ficheiro, subir. Nenhum envio é repetido, porque
a chave do marco está no ficheiro.

## 7. Quando algo falha

| Sintoma | Causa provável | Verificar |
|---|---|---|
| webhook devolve 401 | `WHATSAPP_APP_SECRET` errado | assinatura e segredo |
| envio devolve 401/403 | token expirado | `WHATSAPP_TOKEN` |
| envio devolve 400 | número fora do formato E.164 | telefone do contacto |
| nada no plano | regras, datas ou fuso | `plan` com `--config` e dados de teste |
| plano vazio para todos | `grace_days` demasiado curto | datas dos marcos no CRM |
| CRM sem nota | `add_note` a falhar (permissões) | log do processo |

## 9. Mapear um CRM Odoo desconhecido

Cada instalação nomeia as coisas à sua maneira. Antes de escrever o YAML, fazer três
leituras (todas sem escrever nada):

1. **O servidor responde?**

```bash
curl -s -X POST https://<crm>/jsonrpc -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","method":"call","params":{"service":"common","method":"version","args":[]}}'
```

2. **Que modelos existem e quantos registos?** Com a sessão autenticada:
   `search_count` em `res.partner`, `crm.lead`, `sale.order`, `mail.activity`.
   Se `sale.order` não existir, a venda está noutro modelo.

3. **Que campos tem o modelo certo?** `search_read` com `limit: 1` e sem `fields`
   devolve todos os campos do registo — é a forma mais rápida de descobrir se há
   aniversário, telefone, produto e data de venda.

Dois formatos aparecem na prática:

| Formato | Contactos | Compras | Ligação |
|---|---|---|---|
| Clássico | `res.partner` | `sale.order` | `partner_id` |
| Cartão-é-cliente | `crm.lead` | `crm.lead` | o próprio `id` |

No segundo (o caso mais comum em PME), o cartão tem nome, telefone, produto e `sale_date`, e
não há parceiro ligado: o YAML fica `contact_model: crm.lead`, `purchase_model:
crm.lead` e `mapping.partner: id`.

Antes de ligar um cliente com base grande, correr `agentdesk plan --limite-clientes
50` — evita ler 90 mil registos para testar.

## 10. Segredos

- Só no ambiente ou no `.env` da máquina, com permissões restritas.
- Nunca no YAML do tenant, nunca no repositório, nunca no chat.
- Uma chave por instalação de cliente: revogar uma não parte as outras.
