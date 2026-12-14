# agentdesk

Agente de pós-venda replicável: cadência, aprovação humana e entrega por WhatsApp.
Um cliente novo entra com um ficheiro YAML, não com código novo.

> Nasceu de uma operação real de pós-venda (CRM Odoo, centenas de clientes, WhatsApp)
> que estava escrita como centenas de scripts de uso único. Este repositório é a
> reescrita: o que era procedimento dentro da cabeça de uma pessoa passou a ser
> código testável.

## O problema

Pós-venda em empresas pequenas vive numa folha de cálculo e na memória de quem atende:

- o cliente comprou há 90 dias e devia receber o primeiro giro;
- a loja já falou com ele há duas semanas, insistir agora é atropelar o colega;
- a cliente faz anos amanhã e o parabéns só se dá no dia;
- a mensagem sai com travessão, com o nome do vendedor e com três perguntas;
- ninguém sabe quem já recebeu o quê, e a mesma pessoa recebe duas vezes.

O `agentdesk` transforma cada uma dessas frases em regra executável: **cadência**,
**política**, **voz**, **idempotência** e **auditoria**.

## Como funciona

```
        ┌──────────────┐
        │  CRM (Odoo)  │  clientes, compras, "a loja já falou?"
        └──────┬───────┘
               │
        ┌──────▼───────┐     ┌──────────────┐
        │   cadence    │────▶│    policy    │  horário, cadência, opt-out, limites
        └──────┬───────┘     └──────┬───────┘
               │                    │
               ▼                    ▼
        ┌──────────────┐     ┌──────────────┐
        │  llm.compose │────▶│ style.lint   │  voz da empresa como teste
        └──────┬───────┘     └──────┬───────┘
               │                    │
               ▼                    ▼
        ┌──────────────┐     ┌──────────────┐
        │   aprovação  │────▶│   channel    │  WhatsApp Cloud API
        │   humana     │     └──────┬───────┘
        └──────────────┘            │
                                    ▼
                             ┌──────────────┐
                             │    store     │  envios, eventos, idempotência
                             └──────────────┘
```

Cinco decisões de arquitectura que valem por todo o projecto:

1. **O núcleo não conhece fornecedores.** `config`, `cadence`, `policy`, `style` e
   `engine` não importam `httpx`, Odoo ou Meta. Trocam-se os adaptadores e o núcleo
   fica igual.
2. **A data de venda manda.** Nenhum marco é calculado a partir de "hoje": ou veio de
   uma compra, ou não existe.
3. **A política é uma função pura.** Recebe factos, devolve `Decision(allowed, reason,
   deferred_until)`. Não envia, não escreve, não tem efeitos.
4. **Idempotência por chave de marco.** `contact:kind:due_date` é a chave. O mesmo
   marco nunca sai duas vezes, mesmo que o plano corra de hora a hora.
5. **Aprovação humana por omissão.** `require_approval: true` no YAML. O modelo
   escreve, o linter controla a voz, a pessoa liberta.

## Instalação

```bash
uv venv
uv pip install -e ".[api,dev]"
```

## Demo (sem rede, sem chave, sem enviar nada)

```bash
python -m agentdesk demo
```

Corre o pipeline inteiro em memória: plano → rascunhos → lint → aprovação → envio,
e no fim mostra as travas a funcionar (reenvio bloqueado, opt-out respeitado,
cadência a segurar a segunda mensagem do mesmo dia).

## Um cliente novo em cinco minutos

1. Copiar `examples/tenant.example.yaml` para `tenants/<cliente>.yaml`.
2. Preencher `business` (fuso, horário, cadência), `voice` (o tom da empresa) e
   `cadence.rules` (os marcos que interessam ao negócio).
3. Exportar os segredos no ambiente — nunca no ficheiro:

```bash
export WHATSAPP_PHONE_NUMBER_ID=...
export WHATSAPP_TOKEN=...
export WHATSAPP_VERIFY_TOKEN=...
export WHATSAPP_APP_SECRET=...
export ODOO_URL=... ODOO_DB=... ODOO_LOGIN=... ODOO_PASSWORD=...
```

4. Ver o plano antes de qualquer envio:

```bash
python -m agentdesk plan --config tenants/cliente.yaml
```

5. Subir a API (webhook + fila de aprovação):

```bash
python -m agentdesk serve --config tenants/cliente.yaml --port 8000
```

## Testar

```bash
python -m pytest
```

Os testes cobrem o que dá prejuízo quando falha: datas de marco (incluindo 29 de
fevereiro), dias úteis, fuso horário, opt-out, idempotência, assinatura do webhook e
as regras de voz.

## Estrutura

```
src/agentdesk/
  config.py     YAML do tenant -> objectos validados
  models.py     Contact, Purchase, Milestone, Draft, Decision
  cadence.py    quando cada marco vence
  policy.py     se pode sair agora (e se não, até quando)
  style.py      linter da voz da empresa
  engine.py     plan -> draft -> approve -> send
  store.py      SQLite / memória: envios, eventos, idempotência
  llm/          fake, OpenAI-compatível (serve OpenAI, Groq, Ollama...)
  channels/     WhatsApp Cloud API, comando legado, echo
  crm/          Odoo (JSON-RPC), memória
  api/          FastAPI: webhook assinado e fila de aprovação
  cli.py        demo, plan, lint, serve
examples/       YAML de referência
docs/           arquitectura, decisões e limites
```

## Limites conhecidos (v1)

- Sem interface web: a aprovação é API/CLI. UI é o próximo passo.
- Sem multi-tenant num só processo: um processo por cliente (simples e isolado).
- O adaptador Odoo cobre `res.partner` + `sale.order` por mapeamento; instalações com
  modelos próprios precisam de mapeamento novo no YAML.
- Sem templates aprovados pela Meta: a v1 envia texto livre dentro da janela de 24h.
  Fora dela, é preciso submeter templates na Cloud API.
- O canal legado (`legacy_command`) existe para clientes antigos sem API de envio.

Licença MIT.
