# Arquitectura

O sistema tem **duas metades** e uma regra: a metade de dentro não sabe com quem
fala; a metade de fora sabe tudo e não decide nada.

```
┌──────────────────────────── núcleo (puro) ────────────────────────────┐
│  config.py     YAML do tenant → objectos validados                    │
│  models.py     Contact, Purchase, Milestone, Draft, Decision          │
│  cadence.py    (compras, regras, hoje) → marcos que vencem            │
│  policy.py     (contacto, agora, histórico) → Decision                │
│  style.py      (bolhas, voz) → lista de violações                     │
│  engine.py     orquestra os cinco anteriores                          │
└───────────────────────────────────────────────────────────────────────┘
                    │                          ▲
                    │ protocolos               │ implementações
                    ▼                          │
┌──────────────────────────── adaptadores ──────────────────────────────┐
│  crm/       Odoo por JSON-RPC  |  memória                             │
│  channels/  WhatsApp Cloud API |  comando legado  |  echo             │
│  llm/       OpenAI-compatível  |  fake                                │
│  store/     SQLite             |  memória                             │
└───────────────────────────────────────────────────────────────────────┘
```

## 1. Configuração (`config.py`)

Um cliente é um ficheiro YAML. O código não tem nomes de empresas, nem datas de
marcos, nem regras de voz. Se amanhã a regra muda, muda o YAML e o motor obedece.

Três grupos de decisão, todos no YAML:

| Grupo | Pergunta que responde | Exemplo |
|---|---|---|
| `business` | quando e a que ritmo se fala com o cliente | `quiet_hours: [8, 18]`, cadência de 3 dias úteis |
| `voice` | como é que a empresa escreve | sem travessão, pergunta sozinha na última bolha |
| `cadence.rules` | que marcos interessam ao negócio | 90 dias, aniversário, 2, 3 e 5 anos |

`${VAR}` no YAML é substituído pelo ambiente. Segredo nunca entra em ficheiro
versionado — é a diferença entre um repositório público e um incidente.

A validação acontece **ao carregar**: regra sem origem de data, regras duplicadas,
horário invertido (`[18, 8]`) falham antes de qualquer mensagem existir.

## 2. Domínio (`models.py`)

Cinco tipos e nada mais. O importante é o que **não** têm: nenhum campo de
fornecedor, nenhum `dict` genérico, nenhuma dependência externa.

`Milestone.key` é a peça central do sistema:

```python
f"{contact_id}:{kind}:{due_on.isoformat()}"   # "42:dois_anos:2027-06-05"
```

É esta string que garante que o mesmo marco não sai duas vezes. Não é um contador,
não é um estado na base de dados: é a identidade do evento.

## 3. Cadência (`cadence.py`)

Função pura: `(contacto, compras, regras, hoje) → lista de marcos`.

- `after_days` — conta a partir da venda (o giro de 90 dias).
- `after_years` — aniversário da compra; 29 de fevereiro cai a 28 nos anos comuns.
- `birthday` — próximo aniversário do cliente; se a data não existe, gera o marco
  `pedir_aniversario` (o contacto seguinte serve para perguntar).
- `on_month_day` — data fixa do calendário (campanha de verão, Natal).

Duas travas por regra:

- `grace_days` — quanto tempo depois o marco ainda vale. Passou, perdeu-se. Não se
  inventa um marco retroativo: um cliente que comprou há três anos não recebe
  "parabéns pelo primeiro ano".
- `lead_days` — quantos dias antes passa a aparecer no plano.

`requires_first_contact` distingue "primeiro contacto" (pode acontecer sem histórico)
de "giro/2 anos" (só faz sentido depois de já haver conversa).

## 4. Política (`policy.py`)

Recebe factos, devolve uma decisão:

```python
Decision(allowed=False, reason="cadencia de 3 dias uteis", deferred_until=date(2026,3,13))
```

Cinco travas, por esta ordem:

1. **opt-out** — o cliente pediu para sair. Vence tudo.
2. **loja falou há pouco** — pós-venda feito pela loja nos últimos N dias. Não se
   atropela o trabalho de um colega.
3. **limite mensal** — ninguém recebe cinco mensagens num mês.
4. **cadência** — mínimo de dias úteis entre contactos. Sábado e domingo não contam.
5. **janela de atendimento** — horário comercial no fuso do cliente, não no do
   servidor.

`deferred_until` é o que transforma "não pode" em "não pode ainda". Um plano que corre
de hora a hora sabe exactamente quando voltar a olhar, sem tentar outra vez em vão.

Não ter efeitos colaterais é o que a torna testável: todas essas regras são testadas
com datas escritas à mão, sem rede e sem base de dados.

## 5. Voz (`style.py`)

O linter é a parte menos comum e a mais valiosa. Uma mensagem pode estar
perfeitamente escrita e mesmo assim estar errada para aquele negócio.

| Regra | O que evita |
|---|---|
| `forbidden_chars` | o travessão que faz o texto parecer escrito por uma máquina |
| `max_bubbles` | o bloco de texto que ninguém lê no WhatsApp |
| `question_alone_last` | a pergunta enterrada a meio, que o cliente não responde |
| `question_crowded` | três perguntas juntas, nenhuma respondida |
| `self_name` | o vendedor a assinar o que devia ser a empresa |
| `product_on_first_contact` | o primeiro contacto a parecer catálogo |
| `max_emojis_per_bubble` | a mensagem que parece infantil |

O linter não corrige: **rejeita e devolve o motivo**. O motor dá esse motivo ao LLM
como feedback e pede outra versão. Se à segunda não passar, o rascunho fica com as
violações anotadas para revisão humana — nunca sai por ser "quase".

## 6. Motor (`engine.py`)

Quatro operações, sempre pela mesma ordem:

```python
plano = engine.plan()                 # o que vence e quem pode
draft = engine.draft(plano[0])        # LLM escreve, linter decide
engine.approve(draft.id)              # humano liberta
engine.send(draft.id)                 # canal entrega, store grava, CRM nota
```

Três detalhes que parecem pequenos e não são:

- **`send` volta a verificar a política.** O mundo mudou entre o rascunho e o envio
  (o cliente respondeu, a loja falou, passou da hora). A decisão do plano não é
  eterna.
- **`send` é idempotente.** Antes de enviar, verifica a chave do marco no `store`.
  Correr o plano duas vezes não duplica mensagens.
- **Falha a meio do envio é registada, não escondida.** Se a bolha 2 falha, o
  rascunho fica `failed` com a bolha que falhou. O cliente recebeu meia mensagem e
  alguém tem de saber.

## 7. Persistência (`store.py`)

Três tabelas e um índice:

| Tabela | Guarda | Porquê |
|---|---|---|
| `drafts` | texto, estado, notas | histórico do que foi escrito e aprovado |
| `sends` | chave do marco, data, id do fornecedor | idempotência e cadência |
| `events` | tudo o que aconteceu | auditoria: quem pediu, quem aprovou, o que falhou |

A auditoria não é enfeite: quando um cliente diz "recebi duas mensagens", a resposta
tem de ser uma consulta, não uma memória.

## 8. Adaptadores

Todos os protocolos estão em `crm/base.py`, `channels/base.py`, `llm/base.py`,
`store.py`. Os adaptadores são a única parte que conhece HTTP, JSON-RPC ou um
processo externo.

- **Odoo** (`crm/odoo.py`) — `/jsonrpc`, `execute_kw`. Autentica uma vez, reaproveita
  o `uid`, reautentica se a sessão expirar. O mapeamento de campos é configuração,
  porque cada instalação de Odoo nomeia os campos à sua maneira.
- **WhatsApp Cloud API** (`channels/whatsapp_cloud.py`) — envio de texto e
  verificação da assinatura `X-Hub-Signature-256` do webhook (HMAC SHA-256). Sem
  essa verificação, qualquer pessoa forja uma mensagem de cliente.
- **Canal legado** (`channels/legacy_command.py`) — para clientes sem API de envio.
  Delega num comando externo com um contrato de duas linhas (JSON entra, JSON sai).
  Existe para não deixar ninguém pendurado; não é o caminho recomendado.
- **LLM** (`llm/openai_compat.py`) — um só cliente serve OpenAI, Groq, DeepSeek,
  OpenRouter, Ollama ou vLLM. Muda a `base_url`.

## 9. API (`api/app.py`)

Quatro rotas:

| Rota | Para quê |
|---|---|
| `GET /webhook/whatsapp` | verificação do webhook pela Meta |
| `POST /webhook/whatsapp` | mensagens do cliente, com assinatura verificada |
| `GET /drafts?status=pending` | fila de aprovação |
| `POST /drafts/{id}/approve` e `/send` | libertar e enviar |

A API não tem lógica de negócio: traduz HTTP para chamadas ao motor. É isso que
permite ter amanhã uma interface web sem reescrever nada.

## 10. O manual da empresa (`playbook`)

O que diferencia este produto de um gerador de mensagens genérico. Cada tenant
traz o seu manual, em YAML:

```yaml
playbook:
  company: "Clinica Sorriso, odontologia, foco em prevencao"
  products: ["limpeza", "clareamento", "implante"]
  dos: ["tratar por voce", "oferecer horario, nao preco"]
  donts: ["falar de valores na mensagem", "dar conselho medico por WhatsApp"]
  faq: ["P: aceita convenio? R: sim, com lista propria"]
  milestones:
    retorno_semestral:
      guide: "lembrar a revisao, oferecer dia e horario"
      examples:
        - "Oi, Ana! Ja faz seis meses desde a ultima limpeza.\nQuer que eu veja um horario esta semana?"
```

Três coisas acontecem com isto:

1. **Entra no prompt** (`llm/base.py` → `_blocos_da_empresa`): empresa, produtos,
   o que fazer e não fazer, FAQ e a orientação do marco certo.
2. **Os exemplos funcionam como few-shot**: são mensagens que a própria empresa
   aprovou, no tom dela. Um modelo pequeno imita exemplos muito melhor do que
   segue adjectivos ("seja simpático").
3. **Serve de regra**: o `forbidden_terms` da voz e o linter continuam a mandar,
   mesmo que o exemplo seja bom.

**Porque não fine-tuning:** ajustar pesos exige dados, dinheiro e um ciclo de
semanas; e para mudar o tom de um cliente era preciso treinar outro modelo. Com
playbook, mudar a empresa é editar um ficheiro. Fine-tuning só se justifica com
volume e um tom muito específico — e mesmo aí o playbook continua a ser a camada
que explica o que o modelo faz.

## 11. Autonomia (`autonomy`)

A mesma máquina, dois modos. O cliente escolhe:

```yaml
autonomy:
  mode: auto          # ou approval
  max_messages_per_day: 25
  review_rate: 0.1    # 10% dos envios vão para revisão, como amostragem
  escalate_keywords: ["reclamacao", "reembolso", "advogado"]
```

| | `approval` | `auto` |
|---|---|---|
| Quem liberta | uma pessoa | o motor |
| Rascunho nasce | `pending` | `approved` (se passou no linter) |
| Falha de linter | vai para revisão | **nunca sai** |
| Limite diário | opcional | aplicado |
| Reclamação do cliente | humano decide | pausa aquele cliente até um humano resolver |
| `run()` | planeia e escreve | planeia, escreve e envia |

Os travões do modo automático não são opcionais: **um rascunho com violação de
voz nunca é aprovado automaticamente**, o limite diário é sempre verificado e uma
palavra de escalada (`reclamacao`, `reembolso`, `advogado`) grava um evento que
bloqueia aquele cliente. Autonomia sem travões não é autonomia, é um incidente à
espera de data.

O modo escolhe-se por configuração, nunca por código: o mesmo binário serve o
cliente que quer aprovar tudo e o que quer o agente solto.

## Por onde ler o código

Se estiveres a avaliar o projecto em cinco minutos, esta é a ordem:

1. `models.py` — o vocabulário.
2. `cadence.py` — 90 linhas, a regra do negócio.
3. `policy.py` — as travas, cada uma com o seu teste.
4. `engine.py` — o fluxo completo num ficheiro.
5. `tests/` — o que se considera comportamento correcto.
