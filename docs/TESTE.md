# Testar antes de vender

Três níveis, do mais barato ao mais caro. O nível 1 não precisa de credencial
nenhuma e demora cinco minutos.

## Modo mais simples (Windows): duplo clique

Na raiz do projecto:

| Ficheiro | O que faz |
|---|---|
| **`testar.cmd`** | cria um cliente de ensaio e corre validação, prontidão, plano e rascunhos. Não envia nada. Pára no fim para leres. |
| **`abrir-editor.cmd`** | sobe o servidor e abre o editor do cliente no browser, com o token `teste123`. |

Não é preciso abrir terminal nem saber comandos. O resto deste documento é o
equivalente em linha de comando, para Linux/macOS ou para quem preferir.

## Nível 1 — Ensaio offline (sem credenciais, sem enviar nada)

```bash
# 1. criar um cliente de ensaio com 6 clientes e compras em datas reais
python -m agentdesk sandbox --dir sandbox

# 2. a configuração está válida?
python -m agentdesk validate --config sandbox/tenant.yaml

# 3. o que falta para ligar?
python -m agentdesk onboard --config sandbox/tenant.yaml

# 4. quem deveria receber o quê, hoje?
python -m agentdesk plan --config sandbox/tenant.yaml

# 5. escrever os rascunhos (em approval, não envia)
python -m agentdesk run --config sandbox/tenant.yaml --limite 5
```

Saída esperada do passo 4 (os 6 casos foram escolhidos para exercitar cada trava):

```
[OK  ] Ana Souza      primeiro_contato liberado
[OK  ] Ana Souza      aniversario      liberado
[OK  ] Bruno Lima     primeiro_contato liberado
[BLOQ] Diego Alves    primeiro_contato bloqueado: cliente pediu para sair (opt-out)
[BLOQ] Elisa Rocha    primeiro_contato bloqueado: pos-venda feito pela loja ha 5 dias (janela de 60)
[OK  ] Fabio Nunes    primeiro_contato liberado
```

Saída esperada do passo 5:

```
0 enviados, 3 aguardam aprovacao, 2 bloqueados
```

Se os números forem estes, o motor está a fazer o que promete: cadência calculada a
partir da compra, opt-out respeitado, loja não atropelada, e nada enviado sem
aprovação.

**Ver o que ficou guardado:**

```bash
python -c "import sqlite3; c=sqlite3.connect('data/sandbox.sqlite'); print('rascunhos', c.execute('select count(*) from drafts').fetchone()[0], '| envios', c.execute('select count(*) from sends').fetchone()[0], '| eventos', c.execute('select count(*) from events').fetchone()[0])"
```

## Nível 2 — Editor e envio, no mesmo ensaio

```bash
AGENTDESK_EDITOR_TOKEN=teste123 python -m agentdesk serve --config sandbox/tenant.yaml --port 8000
```

1. Abrir `http://localhost:8000/api/` e usar o token `teste123`.
2. Mudar o horário e o modo para `auto`; gravar. Aparece `sandbox.overrides.yaml` ao
   lado do `tenant.yaml`, e a configuração base fica igual.
3. "Pré-visualizar efeito" → quantas mensagens mudariam.
4. "Desfazer alterações do cliente" → volta ao original.
5. Aprovar e enviar um rascunho pela API:

```bash
curl -s localhost:8000/drafts?status=pending
curl -s -X POST localhost:8000/drafts/<id>/approve
curl -s -X POST localhost:8000/drafts/<id>/send
```

Depois de enviar, `sandbox/clientes.notas.md` tem a nota que iria para o CRM, e a
tabela `sends` tem uma linha. O canal é `echo`: nada saiu para nenhum telefone.

## Nível 3 — Ao vivo (precisa das credenciais do cliente)

Isto é o que o sandbox **não** prova. Três testes, por esta ordem:

| # | Teste | Comando | Prova |
|---|---|---|---|
| 1 | Ler o CRM a sério | `agentdesk onboard --config tenants/cliente.yaml` com `ODOO_*` definidos | mapeamento de campos e permissões |
| 2 | Enviar uma mensagem para o teu telefone | `agentdesk run` com `channel: whatsapp_cloud` e o teu número como cliente de teste | token, template permitido, entrega |
| 3 | Webhook assinado | enviar "oi" do teu telefone para o número do agente e ver o evento `inbound` na tabela `events` | `WHATSAPP_APP_SECRET` e URL pública |

Critério de cada um:

1. `onboard` sem `[falta]` e a contagem de contactos igual à do CRM.
2. Mensagem no telefone **e** nota em `clientes.notas.md`/CRM **e** linha em `sends`.
3. Evento `inbound` gravado com o texto; e um pedido sem assinatura devolve `401`.

## O que o sandbox não prova

- A API real da Meta (janela de 24h, templates, número verificado).
- A qualidade do texto de um LLM real (o sandbox usa o `FakeProvider`).
- Um Odoo concreto (campos e permissões mudam de instalação para instalação).
- Correr durante dias seguidos (cadência, idempotência em produção).

Estes quatro só se provam com um cliente real e uma semana de `approval`.

## Definição de pronto para chamar v1

- Nível 1 e nível 2 completos, com esta saída;
- Nível 3 feito uma vez, com um número de teste e um CRM real (pode ser o de um cliente);
- `agentdesk onboard` sem `[falta]` no tenant real;
- uma semana em `approval` sem mensagem estranha;
- só então: `auto`, com `review_rate: 0.1`.
