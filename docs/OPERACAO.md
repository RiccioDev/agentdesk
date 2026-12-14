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

## 8. Segredos

- Só no ambiente ou no `.env` da máquina, com permissões restritas.
- Nunca no YAML do tenant, nunca no repositório, nunca no chat.
- Uma chave por instalação de cliente: revogar uma não parte as outras.
