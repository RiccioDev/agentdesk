# Onboarding de um cliente

Do questionário à primeira mensagem enviada. Tempo realista: **3 a 4 horas de
trabalho teu**, mais o tempo que o cliente demorar a dar os acessos.

## Passo 0 — O questionário (30 min com o cliente)

Enviar [`questionario-onboarding.md`](questionario-onboarding.md). As respostas
alimentam diretamente o YAML: secção 1 e 2 → `tenant` e `crm`; 3 → `business`;
4 → `autonomy`; 5 → `voice`; 6 → `cadence.rules`; 7 → `playbook.milestones`;
8 → `channel`; 9 → chave de LLM.

Se o cliente não devolver a secção 7 (exemplos reais), não se avança: sem exemplos o
agente escreve genérico e a primeira semana é só revisão.

## Passo 1 — Criar o tenant

```bash
python -m agentdesk new-tenant --id clinica-sorriso --nome "Clinica Sorriso" --fuso America/Sao_Paulo
```

Cria `tenants/clinica-sorriso.yaml` a partir do modelo vazio, com comentários, e
**já validado**. Recusa id inválido e recusa substituir ficheiro existente sem
`--forcar`.

## Passo 2 — Preencher o YAML

Ordem que funciona:

1. `business` (horário, fuso, intervalo mínimo, limite mensal);
2. `cadence.rules` (os momentos da secção 6 do questionário — um por linha, com
   `after_days`, `after_years`, `birthday` ou `on_month_day`);
3. `voice` (o que nunca dizer, nome a evitar, bolhas, emojis);
4. `playbook` (empresa, produtos, `dos`, `donts`, FAQ e **exemplos por momento**);
5. `autonomy` (começar em `approval` — sempre);
6. `crm` (mapeamento de campos) e `channel` (tipo de envio).

Validar a cada alteração:

```bash
python -m agentdesk validate --config tenants/clinica-sorriso.yaml
```

## Passo 3 — Variáveis de ambiente

```bash
export WHATSAPP_PHONE_NUMBER_ID=...
export WHATSAPP_TOKEN=...
export WHATSAPP_VERIFY_TOKEN=...
export WHATSAPP_APP_SECRET=...
export ODOO_URL=... ODOO_DB=... ODOO_LOGIN=... ODOO_PASSWORD=...
export AGENTDESK_LLM_API_KEY=...        # opcional; sem ela usa o FakeProvider
```

Segredos **nunca** no YAML nem no repositório. Uma chave por instalação.

## Passo 4 — Relatório de prontidão

```bash
python -m agentdesk onboard --config tenants/clinica-sorriso.yaml
```

Saída de um tenant já ligado (contactos e canal de ensaio):

```
Prontidao do tenant: tenants/clinica-treino.yaml

  [ok   ] configuracao           3 marcos, 2 produtos, 1 exemplo no playbook
  [info ] alteracoes do cliente  cliente.overrides.yaml
  [ok   ] crm                    memory: 0 contactos ligados (0 legiveis)
  [ok   ] canal                  echo
  [aviso] llm                    sem chave propria: usa o FakeProvider (mensagens genericas)
  [ok   ] estado                 data/clinica-treino.sqlite gravavel
  [aviso] plano (amostra)        0 marcos em janela: 0 liberados, 0 bloqueados (nenhum)

Pronto para ligar.
```

E de um tenant criado agora, ainda sem credenciais:

```
  [falta] crm     odoo: odoo precisa de url, db, login e password (definir ODOO_URL, ...)
  [falta] canal   whatsapp_cloud precisa de phone_number_id e token (definir WHATSAPP_..., ...)
  [info ] plano   nao verificado: CRM em falta

NAO esta pronto: 2 item(ns) em falta.
```

O que cada linha significa:

| Linha | Se estiver `[falta]` |
|---|---|
| `configuracao` | o YAML tem erro: a mensagem diz linha e motivo |
| `crm` | credenciais erradas, url errada ou o utilizador do Odoo não tem acesso |
| `canal` | token em falta, ou (em WhatsApp) `WHATSAPP_VERIFY_TOKEN`/`APP_SECRET` sem definir — webhook fica sem proteção |
| `estado` | não consegue escrever em `data/` (permissões) |
| `plano` | o CRM responde mas o plano falha (mapeamento de campos errado) |

`[aviso]` não impede ligar: diz o que vai sair pior enquanto não for resolvido.

## Passo 5 — Ensaio a seco

```bash
python -m agentdesk plan --config tenants/clinica-sorriso.yaml     # o que vence hoje
python -m agentdesk run  --config tenants/clinica-sorriso.yaml --limite 3
```

Em `approval`, `run` para nos rascunhos — não envia nada. É aqui que se lê o texto
com os olhos do cliente e se ajustam exemplos.

## Passo 6 — Teste real com o telefone do responsável

1. Criar um contacto no CRM com o número do responsável e uma compra com data que
   faça um marco vencer.
2. `plan` → `run` → aprovar → `send` (por API ou pela fila).
3. Confirmar **três coisas**: mensagem no telefone, nota no CRM, linha na tabela
   `sends` (`sqlite3 data/<tenant>.sqlite "select * from sends"`).

Se uma das três faltar, não está pronto para clientes reais.

## Passo 7 — Subir o serviço

```bash
AGENTDESK_EDITOR_TOKEN=uma-frase-longa python -m agentdesk serve --config tenants/clinica-sorriso.yaml --port 8000
```

- Webhook da Meta: `https://<dominio>/webhook/whatsapp` (token de verificação e
  `messages` subscrito).
- Editor do cliente: `https://<dominio>/api/` (entregar o token ao responsável).
- Ciclo diário: agendar `agentdesk run --config ...` (cron/Tarefa Agendada) uma vez
  por dia dentro da janela de atendimento.

## Passo 8 — Primeira semana

- **Dias 1 a 7:** modo `approval`, com o cliente a aprovar. Serve para calibrar
  exemplos e apanhar surpresas de cadência.
- **Fim da semana 1:** revisão conjunta — o que soou estranho, o que o cliente mudou.
- **Depois:** mudar para `auto` (palavra no YAML ou no editor) com `review_rate`
  0.1, e combinar o relatório diário.

## Critério de pronto

- `onboard` sem itens `[falta]`;
- envio de teste com mensagem + nota no CRM + linha em `sends`;
- playbook com exemplos reais por momento (não placeholders);
- cliente tem o token do editor e sabe o que pode mudar sozinho;
- cliente sabe o que é mudança paga.

## O que fica combinado por escrito

- **Setup:** configuração inicial (YAML, playbook, ligações, teste) — valor fixo.
- **Mensalidade:** alojamento e acompanhamento, com N alterações por mês.
- **Fora da mensalidade:** novos marcos, nova integração, mudança de canal.
- **Do lado do cliente:** acessos ao CRM, conta WhatsApp Business e chave de LLM
  (ou autorização para usar a nossa).
