# agentdesk

[![CI](https://github.com/RiccioDev/agentdesk/actions/workflows/ci.yml/badge.svg)](https://github.com/RiccioDev/agentdesk/actions/workflows/ci.yml)
[![Licença: MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)

Agente de pós-venda replicável: cadência, aprovação humana e entrega por WhatsApp.
Um cliente novo entra com um ficheiro YAML, não com código novo.

> Nasceu de uma operação real de pós-venda (CRM Odoo, centenas de clientes, WhatsApp)
> que estava escrita como centenas de scripts de uso único. Este repositório é a
> reescrita: o que era procedimento dentro da cabeça de uma pessoa passou a ser
> código testável.

![Editor de configuração do cliente](docs/assets/editor.png)

*O editor que o cliente usa: lista fechada de campos, validada pelo mesmo código do
programador, com pré-visualização do efeito antes de gravar.*

## Experimentar em um minuto

Sem chaves, sem rede, sem enviar nada:

```bash
uv venv && uv pip install -e ".[api,dev]"
python -m agentdesk demo
```

No Windows, duplo clique em `testar.cmd` (ensaio completo com 6 clientes falsos) e em
`abrir-editor.cmd` (abre o editor no browser).

## O problema

Pós-venda em empresas pequenas vive numa folha de cálculo e na memória de quem atende:

- o cliente comprou há 90 dias e devia receber a mensagem de acompanhamento;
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
5. **Tudo o que é da empresa vive na configuração.** A régua, o tom, o manual e o
   nível de autonomia são YAML. O código é o mesmo para um cliente que aprova cada
   mensagem e para um que quer o agente solto.

## Duas coisas que ninguém espera num agente de mensagens

**O manual da empresa (`playbook`).** Não se treina o bot ajustando pesos de um
modelo: entrega-se-lhe o contexto certo — o que a empresa vende, o que quer dizer em
cada marco, o que nunca deve dizer e **exemplos de mensagens que ela já aprovou**. O
modelo imita exemplos reais muito melhor do que segue adjectivos. Mudar o tom do
cliente é editar um ficheiro, não treinar outro modelo.

**Autonomia é opção do cliente (`autonomy.mode`).**

```yaml
autonomy:
  mode: auto            # ou approval
  max_messages_per_day: 25
  review_rate: 0.1      # 10% vai para revisão, como amostragem
```

`approval` põe cada mensagem na fila de um humano. `auto` deixa o agente trabalhar
sozinho, com travões que **não** se desligam: mensagem que falha no linter nunca sai,
há limite diário, e uma reclamação do cliente (palavra de escalada) pausa aquele
cliente até um humano resolver. O mesmo binário serve os dois casos.

## O cliente muda o que é dele, sem tocar em YAML

O agente serve uma página de configuração (`/api/`) com **lista fechada** de campos:

- horário de envio, ritmo, limite mensal;
- modo de autonomia e limite diário;
- tom (bolhas, emojis, nome a evitar);
- manual da empresa e exemplos por momento.

Tudo passa pelo mesmo validador do programador, e as alterações vão para
`tenant.overrides.yaml` — a configuração base nunca é reescrita, e apagar o ficheiro
repõe tudo. Path fora da lista é recusado, valor inválido é recusado. Antes de gravar,
dá para pré-visualizar quantas mensagens o plano mudaria. Detalhe:
[`docs/EDITOR.md`](docs/EDITOR.md).

## Dois clientes, um código

O repositório traz dois tenants completos, de sectores diferentes, sem uma linha de
código a mudar entre eles:

| | `colchoes-exemplo.yaml` | `clinica-exemplo.yaml` |
|---|---|---|
| Régua | 90 dias, aniversário, 1/2/3/5 anos, giro de verão | pós-consulta 7 dias, revisão semestral e anual |
| Tom | duas bolhas, sem travessão, pergunta no fim | até três bolhas, sem falar de preço |
| Autonomia | `approval` | `auto` (25/dia, 10% amostrado) |
| Canal | legado (plataforma sem API) | WhatsApp Cloud API |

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
cadência a segurar a segunda mensagem do mesmo dia) e o **modo autónomo** a enviar
sem aprovação, travado pelo limite diário.

Para um tenant real, há dois comandos:

```bash
python -m agentdesk plan --config tenants/cliente.yaml          # só mostra o plano
python -m agentdesk run  --config tenants/cliente.yaml --limite 10  # uma volta completa
```

`run` em `approval` para nos rascunhos; em `auto` planeia, escreve e envia.

## Um cliente novo em cinco minutos

0. Criar o esqueleto do tenant, já validado, a partir do modelo vazio:

```bash
python -m agentdesk new-tenant --id clinica-sorriso --nome "Clinica Sorriso" --fuso America/Sao_Paulo
```

1. Preencher `tenants/<cliente>.yaml`:
2. Preencher `business` (fuso, horário, cadência), `voice` (o tom), `cadence.rules`
   (os marcos que interessam ao negócio), `playbook` (o manual da empresa, com
   exemplos reais) e `autonomy` (aprovar ou automático). Referência de todas as
   chaves, com tipos e valores por omissão: [`docs/CONFIGURACAO.md`](docs/CONFIGURACAO.md).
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

5. Subir a API (webhook + fila de aprovação + editor):

```bash
AGENTDESK_EDITOR_TOKEN=uma-frase-longa python -m agentdesk serve --config tenants/cliente.yaml --port 8000
```

O webhook fica em `/webhook/whatsapp`; o editor do cliente, em `/api/`.

6. Antes de ligar, o relatório de prontidão diz o que falta:

```bash
python -m agentdesk onboard --config tenants/cliente.yaml
```

Processo completo, com questionário para o cliente:
[`docs/ONBOARDING.md`](docs/ONBOARDING.md).

## Testar

No Windows, duplo clique em **`testar.cmd`** (ensaio completo, sem enviar nada) e em
**`abrir-editor.cmd`** (abre o editor do cliente no browser). Guia completo, com os
três níveis de teste: [`docs/TESTE.md`](docs/TESTE.md).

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
  editable.py   campos que o cliente pode mudar (lista fechada + validação)
  llm/          fake, OpenAI-compatível (serve OpenAI, Groq, Ollama...)
  channels/     WhatsApp Cloud API, comando legado, echo
  crm/          Odoo (JSON-RPC), memória
  api/          FastAPI: webhook assinado, fila de aprovação e editor (editor.html)
  cli.py        demo, validate, plan, run, lint, serve
examples/       YAML de referência
docs/           arquitectura, decisões e limites
docs/LER-O-CODIGO.md   guia de leitura: 5 passagens, do fluxo para dentro
```

## Limites conhecidos (v1)

- Sem interface web: a aprovação é API/CLI. Só faz falta a quem escolhe `approval`;
  um cliente em modo `auto` não precisa dela.
- Sem multi-tenant num só processo: um processo por cliente (simples e isolado).
- Sem templates aprovados pela Meta: a v1 envia texto livre dentro da janela de 24h.
  Fora dela, é preciso submeter templates na Cloud API.
- O adaptador Odoo cobre `res.partner` + `sale.order` por mapeamento; instalações com
  modelos próprios precisam de mapeamento novo no YAML.
- O canal legado (`legacy_command`) existe para clientes antigos sem API de envio.
- O playbook não substitui avaliação humana no onboarding: exemplos maus produzem
  imitações más.

Licença MIT.
