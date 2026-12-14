# Ler o código: guia na ordem certa

Para quem vai explicar este projecto a alguém (ou a si mesmo, antes de publicar).
Cinco passagens, do fluxo para dentro. Nenhum ficheiro do núcleo passa 450 linhas,
e cada passagem tem um trecho que se corre para ver a coisa a funcionar.

## Como ler (três regras)

1. **Primeiro a assinatura e a docstring.** O que entra, o que sai, para que serve.
   Só depois o corpo.
2. **Na primeira passagem, ignorar detalhes.** `if`, `try`, validações de limites:
   isso é o que impede erros, não o que explica o comportamento. Fica para a segunda.
3. **Correr o trecho.** Ler sem executar dá a sensação de entender; executar dá a
   certeza.

O núcleo tem 5 ficheiros e responde a 5 perguntas:

| Ficheiro | Linhas | Pergunta que responde |
|---|---|---|
| `models.py` | 112 | que vocabulário existe neste mundo? |
| `cadence.py` | 102 | o que vence, e quando? |
| `policy.py` | 114 | pode sair agora? |
| `style.py` | 122 | a mensagem está no tom do cliente? |
| `engine.py` | 411 | em que ordem tudo isto acontece |
| `store.py` | 327 | o que ficou registado, e como não duplicar |
| `config.py` | 383 | o que é de cada empresa |
| `editable.py` | 279 | o que o cliente pode mudar sozinho |

---

## Passagem 1 — o fluxo (`engine.py`)

**Ler, por esta ordem, quatro métodos:**

| Método | Linha | O que faz |
|---|---|---|
| `plan` | 106 | percorre os clientes, calcula marcos, pergunta à política, devolve `PlanItem` |
| `draft` | 174 | pede ao LLM, passa pelo linter, grava o rascunho (e em `auto` aprova) |
| `approve` | 247 | muda o estado de `pending` para `approved` |
| `send` | 272 | verifica de novo, envia bolha a bolha, grava no store, deixa nota no CRM |

**Ver a funcionar** (dentro da pasta do projecto, depois de `agentdesk sandbox --dir sandbox`):

```python
from agentdesk.config import load_tenant
from agentdesk.factory import build_engine

m = build_engine(load_tenant("sandbox/tenant.yaml"))
for item in m.plan(limit=3):
    print(item.contact.name, "|", item.milestone.kind, "|", item.decision)
```

Sai:

```
Ana Souza | primeiro_contato | liberado
Ana Souza | aniversario | liberado
Bruno Lima | primeiro_contato | liberado
```

**Pergunta de controlo:** porque é que `send` volta a chamar `decide()` se o plano já
tinha dito "liberado"? *(Porque o mundo mudou entre o rascunho e o envio: o cliente
pode ter respondido, o horário pode ter fechado.)*

---

## Passagem 2 — as regras (`cadence.py`, `policy.py`)

**`cadence.py`** tem uma função que importa: `milestones_for(contact, purchases, rules, today)`.
Entra contacto + compras + regras + data; sai lista de `Milestone`. Nada é calculado a
partir de "hoje": a data de venda manda.

**`policy.py`** tem `Policy.check(...)`. Lê as cinco travas por ordem, cada uma com o
seu `return`: opt-out → loja falou há pouco → limite mensal → cadência → horário.
Quando bloqueia, devolve `deferred_until` (o dia em que pode voltar a tentar).

**Ver a funcionar:**

```python
from datetime import date, datetime
from zoneinfo import ZoneInfo
from agentdesk.config import Business
from agentdesk.models import Contact
from agentdesk.policy import Policy, add_business_days

print("terca + 3 dias uteis =", add_business_days(date(2026, 3, 10), 3))

p = Policy(Business(timezone="America/Bahia"))
ana = Contact(id="1", name="Ana", phone="+55")
print(p.check(contact=ana, now=datetime(2026, 3, 10, 21, 0, tzinfo=ZoneInfo("America/Bahia"))))
```

Sai:

```
terca + 3 dias uteis = 2026-03-13
bloqueado: fora do horario de atendimento ate 2026-03-11
```

**Pergunta de controlo:** porque é que estas duas funções não enviam nada e não leem
base de dados? *(Porque assim são testáveis com datas escritas à mão, e o motor
decide quando as chamar.)*

---

## Passagem 3 — a voz (`style.py`)

Um linter: recebe bolhas e a configuração de voz, devolve lista de `Violation`. Cada
violação tem um `code` estável (`forbidden_char`, `question_not_last`, `self_name`,
`too_many_bubbles`...).

**Ver a funcionar:**

```python
from agentdesk.config import Voice
from agentdesk.style import lint

v = Voice(max_bubbles=2, forbidden_chars=("-", "\u2014"), question_alone_last=True, self_name="Joao")
for p in lint(["Oi, Ana \u2014 tudo bem? Sou o Joao.", "Tudo certo?"], v, is_first_contact=True, product="colchao"):
    print(p)
```

Sai:

```
forbidden_char (bolha 1): caractere proibido '—'
self_name (bolha 1): o nome 'Joao' nao se escreve
```

**Pergunta de controlo:** porque é que o linter rejeita em vez de corrigir o texto?
*(Porque uma regra de estilo não se corrige com jeitinho: ou passa, ou vai para revisão
humana. Corrigir automático esconde o problema.)*

---

## Passagem 4 — a memória (`store.py`, `models.py`)

Três tabelas no SQLite: `drafts` (texto e estado), `sends` (o que já saiu),
`events` (tudo o que aconteceu, para auditoria).

**O `models.py` primeiro** (112 linhas): `Contact`, `Purchase`, `Milestone`, `Draft`,
`Decision`. Repara em `Milestone.key`:

```python
f"{self.contact_id}:{self.kind}:{self.due_on.isoformat()}"
```

Essa string é a identidade do evento — é o que impede o mesmo marco de sair duas vezes.

**Ver a funcionar** (depois de `agentdesk run`):

```python
import sqlite3

c = sqlite3.connect("data/sandbox.sqlite")
print("rascunhos:", c.execute("select count(*) from drafts").fetchone()[0])
print("envios   :", c.execute("select count(*) from sends").fetchone()[0])
print("eventos  :", c.execute("select count(*) from events").fetchone()[0])
print("chaves de envio:", c.execute("select milestone_key from sends").fetchall())
```

**Pergunta de controlo:** o que acontece se o plano correr duas vezes na mesma hora?
*(Nada: a chave do marco já está em `sends` e o `plan` salta-a.)*

---

## Passagem 5 — a configuração (`config.py`, `editable.py`)

`config.py` lê o YAML, expande `${VAR}`, e constrói dataclasses (`Business`, `Voice`,
`Rule`, `Autonomy`, `Playbook`). Valida tudo ao carregar — linha, coluna e dica.

`editable.py` é a lista fechada do que o cliente pode mudar, com limites por campo, e
as funções que juntam a configuração base com o ficheiro de alterações do cliente.

**Ver a funcionar:**

```bash
python -m agentdesk validate --config sandbox/tenant.yaml
```

E para ver a lista fechada a funcionar (o que passa e o que é recusado):

```python
from agentdesk.editable import EditError, edits_to_nested

try:
    edits_to_nested({"cadence.rules": []}, {})
except EditError as e:
    print("recusado:", e)

print("este passa:", edits_to_nested({"business.quiet_hours": [10, 20]}, {}))
```

Sai:

```
recusado: campo nao editavel: cadence.rules
este passa: {'business': {'quiet_hours': [10, 20]}}
```

**Pergunta de controlo:** porque é que o cliente não pode editar `cadence.rules`?
*(Porque criar ou apagar marcos muda o significado do negócio; isso é trabalho de quem
configura. Ele muda horário, ritmo, autonomia, tom e exemplos.)*

---

## Depois do núcleo: os adaptadores

Só depois de tudo acima fazer sentido. Cada adaptador tem uma responsabilidade:

| Ficheiro | Fala com | Nota |
|---|---|---|
| `crm/odoo.py` | Odoo por JSON-RPC | mapeamento de campos no YAML |
| `crm/json_crm.py` | ficheiro JSON | ensaio e listas pequenas |
| `channels/whatsapp_cloud.py` | API da Meta | envio + verificação de assinatura |
| `channels/legacy_command.py` | comando externo | clientes sem API |
| `llm/openai_compat.py` | qualquer API de LLM | muda a `base_url` |

E `factory.py` (88 linhas) é quem escolhe qual usar, a partir do YAML.

---

## O processo de produção em uma linha

```
plan  →  draft  →  lint  →  approve  →  send  →  store  →  CRM
```

Cada seta é um método do `engine.py`. É isso o projecto inteiro.

## Roteiro sugerido (3 sessões de 20 minutos)

| Sessão | Ler | Correr |
|---|---|---|
| 1 | `models.py` + `engine.py` (os 4 métodos) | trecho da passagem 1 |
| 2 | `cadence.py` + `policy.py` + `style.py` | trechos das passagens 2 e 3 |
| 3 | `store.py` + `config.py` + `editable.py` | trechos das passagens 4 e 5 |

## Para conseguir responder numa entrevista

1. O que impede o mesmo marco de ser enviado duas vezes?
2. Porque é que as regras de negócio estão em YAML e não no Python?
3. O que acontece quando o linter rejeita uma mensagem?
4. Qual é a diferença entre `approval` e `auto`, e o que continua travado em `auto`?
5. Onde é que o cliente pode mudar configurações, e o que não pode?
6. Porque é que a política recebe fatos em vez de ler a base de dados?
