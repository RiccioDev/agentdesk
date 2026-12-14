# Tecnologias: o que foi usado, onde, e porquê

Cinco linguagens, cada uma com um trabalho. A regra foi: **uma linguagem para o
programa, uma para a configuração, uma para os dados, uma para a documentação**.
Nada de escolher tecnologia por moda.

## Resumo

| Parte do projecto | Linguagem / formato | Onde |
|---|---|---|
| motor, regras, adaptadores, API, testes | **Python 3.11+** | `src/agentdesk/`, `tests/` |
| configuração de cada cliente | **YAML** | `examples/`, `tenants/*.yaml` |
| base de dados local | **SQL** (SQLite) | `src/agentdesk/store.py` |
| falar com Meta, Odoo e LLMs | **HTTP + JSON / JSON-RPC** | `channels/`, `crm/`, `llm/` |
| documentação e decisões | **Markdown** | `README.md`, `docs/` |
| empacotamento e dependências | **TOML** | `pyproject.toml` |
| interface visual (v0.2) | **HTML + CSS + JS** | ainda não existe |

## Python — o programa

**Onde:** `config.py`, `cadence.py`, `policy.py`, `style.py`, `engine.py`,
`store.py`, adaptadores, `api/`, `cli.py`, `tests/`.

**Porque foi escolhido:**

1. **As bibliotecas que o problema exige já existem.** Falar com a API da Meta é
   `httpx`; subir um webhook é `fastapi`; falar com qualquer LLM é uma chamada
   HTTP com JSON. Em Python isso são três dependências.
2. **A lógica é feita de datas e regras, não de ecrãs.** Três dias úteis, 29 de
   fevereiro, fuso horário, tolerância de 30 dias: `datetime` e `zoneinfo` da
   biblioteca padrão resolvem, e sem servidor de aplicação complicado.
3. **É legível para quem não é programador.** O `policy.py` lê-se como a regra
   escrita à mão. Um recrutador ou o dono da empresa entende em dois minutos.
4. **Testar é barato.** `pytest` corre 75 testes em ~1 segundo, sem rede e sem
   base de dados. Isso permitiu mudar regras de negócio sem medo.
5. **É a linguagem que eu já uso.** Um produto que eu não consigo manter sozinho
   não é um produto.

**Alternativas e porquê não:**

| Alternativa | Porque não |
|---|---|
| Node/TypeScript | Excelente para interfaces, mas o trabalho aqui é agenda, datas e integração de dados; e ia obrigar a dois runtimes. |
| Java / C# | Peso de infraestrutura desproporcionado para um serviço que faz 40 mensagens por dia. |
| PHP | Bom para CRMs prontos, fraco para um motor de regras testável. |

## YAML — as regras de cada empresa

**Onde:** `examples/tenant.example.yaml`, `examples/tenants/*.yaml`.

**Porque foi escolhido:**

1. **O cliente consegue ler o que o agente vai fazer.** Uma regra de negócio que
   vive num YAML é auditável por quem paga o serviço.
2. **Muda sem tocar em código.** Mudar o tom, a régua ou o horário é editar um
   ficheiro e reiniciar.
3. **Aceita comentários**, ao contrário de JSON. Numa configuração de negócio, o
   comentário que explica a regra vale tanto como a regra.
4. **Estruturas aninhadas** (regras dentro de cadência, marcos dentro do
   playbook) ficam legíveis, ao contrário de TOML, que é melhor para configuração
   rasa.

**O que nunca vai no YAML:** segredos. Tokens e senhas vêm do ambiente
(`${WHATSAPP_TOKEN}`), porque o repositório é público e um ficheiro versionado
com chave é um incidente, não um descuido.

## SQL (SQLite) — os dados

**Onde:** `store.py`, tabelas `drafts`, `sends`, `events`.

**Porque foi escolhido SQL e não um ficheiro JSON:**

1. **Atomicidade.** Um envio e o registo desse envio têm de ser a mesma operação;
   sem transações, uma falha a meio deixa o sistema a mentir.
2. **Índice e consulta.** "Quantas mensagens este cliente recebeu este mês" e
   "este marco já saiu" são consultas, não varrimentos de memória.
3. **Backup é copiar um ficheiro.** Um cliente, um ficheiro. Restaurar é repor o
   ficheiro.

**Porque SQLite e não PostgreSQL:** um cliente faz dezenas de mensagens por dia.
Postgres seria mais um serviço para instalar, monitorizar e pagar. Quando houver
muitos clientes num só servidor, a interface `Store` permite trocar sem tocar no
motor — é por isso que ela existe.

## HTTP + JSON / JSON-RPC — as integrações

**Onde:** `channels/whatsapp_cloud.py` (REST da Meta), `crm/odoo.py` (JSON-RPC do
Odoo), `llm/openai_compat.py` (REST compatível com OpenAI).

**Porque:** são os protocolos que os fornecedores realmente expõem. Não se inventa
um protocolo quando o CRM e a Meta já têm um. O JSON-RPC do Odoo é antigo, mas é
a API oficial — melhor do que automatizar o browser, que quebra quando o ecrã
muda (foi exactamente o problema do sistema original).

## Markdown — a documentação

**Onde:** `README.md`, `docs/ARCHITECTURE.md`, `docs/adr/*`, `docs/OPERACAO.md`.

**Porque:** é o formato que o GitHub renderiza, revê-se em diff e não precisa de
ferramenta. A documentação faz parte da entrega: um produto sem `docs/` é um
script que só o autor sabe correr.

## TOML — o empacotamento

**Onde:** `pyproject.toml`.

**Porque:** é o padrão actual do Python (`pip install -e .`, `uv`, `ruff`,
`pytest`). Uma dependência mal declarada aparece aqui, não em tempo de execução.

## HTML, CSS e JavaScript — ainda não

A v1 não tem interface: a aprovação é API e CLI. Quando houver painel (v0.2),
será **HTML + CSS + JS simples servido pelo mesmo FastAPI** — sem framework de
frontend até haver razão para ele. Evitar React agora seria trocar um problema
real (falta de painel) por dois (painel + build de frontend).

## O que ficou de fora e porquê

| Tecnologia | Porque não entrou |
|---|---|
| LangChain / frameworks de agentes | Escondem o prompt e o fluxo atrás de abstracções que mudam de versão. O prompt aqui são 30 linhas legíveis em `llm/base.py`. |
| ORM (SQLAlchemy) | Três tabelas com seis consultas. SQL escrito à mão é mais claro e não acrescenta dependências. |
| Docker / Kubernetes | Um cliente é um processo e um ficheiro. Container quando houver vários clientes num servidor. |
| Redis / filas | A idempotência por chave de marco já impede duplicação; uma fila seria complexidade sem problema correspondente. |
| Automação de browser (Playwright/Selenium) | Foi o que tornou o sistema original impossível de replicar. Só sobrevive como adaptador legado. |
