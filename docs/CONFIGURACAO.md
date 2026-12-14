# Configuração: YAML e TOML sem mistério

Dois formatos aparecem neste projecto e não são linguagens de programação:

| Ficheiro | Formato | Para que serve |
|---|---|---|
| `tenants/<cliente>.yaml`, `examples/*.yaml` | **YAML** | as regras de cada empresa |
| `pyproject.toml` | **TOML** | como o pacote Python é instalado e construído |

Ambos guardam **dados**, não instruções. Nenhum deles decide nada: são lidos pelo
programa, que os transforma em objectos. Um YAML não tem `if`, não tem ciclos, não
faz contas.

## YAML em oito conceitos

### 1. Chave e valor

```yaml
nome: Ana
idade: 34
cliente: true
```

Depois de lido, é isto:

```python
{"nome": "Ana", "idade": 34, "cliente": True}
```

Repara em três coisas: o separador é **dois pontos + espaço**, os números não levam
aspas, e `true`/`false` são booleanos (não texto).

### 2. Aninhamento = indentação

```yaml
tenant:
  id: colchoes
  nome: Loja Exemplo
```

`id` e `nome` pertencem a `tenant` porque estão **mais à direita**. Não há chavetas
nem fim de bloco: a indentação é a estrutura. Regra do projecto: **dois espaços por
nível**, nunca tabulação.

### 3. Listas

```yaml
produtos:
  - colchao
  - travesseiro
  - box
```

Ou na forma curta, para listas de valores simples:

```yaml
quiet_hours: [8, 18]
```

A forma curta é a que está no `business` deste projecto: início e fim do horário de
atendimento.

### 4. Lista de objectos

```yaml
cadence:
  rules:
    - kind: primeiro_giro
      after_days: 90
    - kind: aniversario
      birthday: true
```

Cada `-` abre um objecto novo. As chaves desse objecto alinham entre si (`kind` e
`after_days` com a mesma indentação). Um erro de um espaço aqui é a causa mais comum
de "o meu YAML não funciona".

### 5. Comentários

```yaml
# tudo o que vem depois da cardinal e ignorado
autonomy:
  mode: auto   # comentario no fim da linha tambem vale
```

É por isto que a configuração não está em JSON: aqui a regra explica-se a si mesma,
ao lado do valor.

### 6. Quando usar aspas

Aspas são necessárias quando o valor contém `:`, `#`, começa com `[`, `{`, `*`, `&`
ou parece um número mas é texto:

```yaml
nome: "Loja: Centro"          # sem aspas, os dois pontos rebentam a leitura
travessao: "-"                # sem aspas, seria o inicio de uma lista
cep: "40000-000"              # sem aspas, viraria numero/lista
```

Aspas simples e duplas funcionam; as duplas interpretam `\n` (quebra de linha), e é
assim que os exemplos do playbook têm duas bolhas numa só mensagem:

```yaml
examples:
  - "Oi, Ana! Faz dois anos do seu tratamento.\nQuer marcar a revisao?"
```

### 7. Valores vazios e ausentes

```yaml
self_name: null      # ausente de proposito
```

Se uma chave não aparece, o programa usa o valor por omissão documentado em baixo.
Se aparece com `null`, é como se não existisse.

### 8. Variáveis de ambiente

```yaml
token: ${WHATSAPP_TOKEN}
```

O `${...}` não é sintaxe de YAML: é este projecto que substitui pelo valor da
variável de ambiente antes de validar. É assim que os segredos ficam **fora** do
repositório.

## TOML em cinco conceitos

O `pyproject.toml` usa TOML. As diferenças em relação a YAML:

| | YAML | TOML |
|---|---|---|
| Separação | `chave: valor` | `chave = valor` |
| Estrutura | indentação | `[secção]` |
| Texto | aspas só quando precisa | aspas **sempre** |
| Listas | `- item` ou `[a, b]` | `["a", "b"]` (com aspas) |
| Comentário | `#` | `#` |

### 1. Secções

```toml
[project]
name = "agentdesk"
version = "0.1.0"
```

`[project]` abre uma tabela: tudo o que vem depois pertence a ela, até à próxima
secção. Não há indentação a valer — ao contrário do YAML.

### 2. Aspas são obrigatórias em texto

```toml
version = "0.1.0"     # correcto
version = 0.1.0       # erro: dois pontos = número com dois pontos decimais
```

O erro real, ao ler o segundo:

```
TOMLDecodeError: Expected newline or end of document after a statement (at line 3, column 14)
```

### 3. Listas

```toml
dependencies = ["httpx>=0.27", "PyYAML>=6.0", "tzdata>=2024.1"]
```

### 4. Subsecções

```toml
[project.optional-dependencies]
api = ["fastapi>=0.115", "uvicorn>=0.30"]
dev = ["pytest>=8.0", "ruff>=0.6"]
```

O ponto cria a hierarquia: `project → optional-dependencies → dev`. Instala-se com
`pip install -e ".[dev]"`.

### 5. Números e booleanos sem aspas

```toml
requires-python = ">=3.11"   # texto, porque tem símbolos
line-length = 100            # número
business-days-only = true    # booleano
```

## O mesmo dado nos dois formatos

```yaml
# YAML
tenant:
  id: aula
produtos: [colchao, travesseiro]
```

```toml
# TOML
[tenant]
id = "aula"
produtos = ["colchao", "travesseiro"]
```

O conteúdo é idêntico. Muda a forma de escrever.

## Referência completa do tenant

`agentdesk validate --config tenants/cliente.yaml` imprime o que o programa
entendeu. Se algo estiver errado, diz a linha e o motivo antes de qualquer envio.

### `tenant` — obrigatório

| Chave | Tipo | Efeito |
|---|---|---|
| `id` | texto | nome curto, usado no ficheiro de estado (`data/<id>.sqlite`) |
| `name` | texto | nome apresentável, usado quando não há nome de loja |
| `description` | texto | livre, documentação |

### `business` — quando e a que ritmo

| Chave | Tipo | Por omissão | Efeito |
|---|---|---|---|
| `timezone` | texto | `UTC` | fuso do cliente. `America/Bahia`, `America/Sao_Paulo`... |
| `quiet_hours` | `[início, fim]` | `[8, 18]` | janela de envio, hora local, fim exclusivo |
| `business_days_only` | booleano | `true` | sábado e domingo não contam para cadência nem envio |
| `min_business_days_between` | número | `3` | dias úteis mínimos entre dois contactos |
| `recent_store_contact_days` | número | `60` | se a loja falou há menos disto, não se envia |
| `max_messages_per_month` | número | `4` | tecto por cliente |
| `thread_active_hours` | número | `24` | se o cliente respondeu há menos disto, a cadência não trava |

### `autonomy` — quanta liberdade

| Chave | Tipo | Por omissão | Efeito |
|---|---|---|---|
| `mode` | `approval` ou `auto` | `approval` | quem liberta o envio |
| `max_messages_per_day` | número | `40` | tecto diário do tenant (só em `auto`) |
| `review_rate` | `0` a `1` | `0.0` | fracção dos envios automáticos que fica para revisão |
| `escalate_keywords` | lista | reclamação, reembolso, advogado... | palavra do cliente que pausa aquele cliente |

### `voice` — como a empresa escreve

| Chave | Tipo | Por omissão | Efeito |
|---|---|---|---|
| `language` | texto | `pt-BR` | idioma pedido ao modelo |
| `max_bubbles` | número | `3` | máximo de bolhas por mensagem |
| `max_chars_per_bubble` | número | `420` | bolha longa é rejeitada |
| `max_emojis_per_bubble` | número | `2` | |
| `forbidden_chars` | lista | vazio | ex. `["-", "—"]` |
| `forbidden_terms` | lista | vazio | ex. `["tu ", "preco"]` |
| `question_alone_last` | booleano | `true` | a pergunta fica sozinha na última bolha |
| `self_name` | texto | ausente | nome que nunca deve ser escrito |
| `forbid_product_mention_on_first_contact` | booleano | `false` | produto só depois do primeiro contacto |

### `playbook` — o manual da empresa

| Chave | Tipo | Efeito |
|---|---|---|
| `company` | texto | o que a empresa é, em uma frase |
| `products` | lista | o que vende |
| `dos` / `donts` | listas | regras explícitas, entram no prompt |
| `faq` | lista | pares pergunta/resposta |
| `milestones.<tipo>.guide` | texto | o que dizer naquele marco |
| `milestones.<tipo>.examples` | lista | mensagens reais já aprovadas; cada linha do exemplo é uma bolha |

### `cadence.rules` — os marcos

Cada regra tem de ter **exactamente uma** origem de data:

| Chave | Tipo | Efeito |
|---|---|---|
| `kind` | texto | identificador (entra na chave de idempotência) |
| `label` | texto | nome legível, usado no prompt |
| `after_days` | número | dias após a compra |
| `after_years` | número | anos após a compra (29/02 cai a 28) |
| `birthday` | booleano | aniversário do cliente |
| `on_month_day` | `[mês, dia]` | data fixa do calendário |
| `grace_days` | número | quantos dias atrasado ainda vale (por omissão 30) |
| `lead_days` | número | quantos dias antes aparece no plano |
| `requires_first_contact` | booleano | só dispara depois de já haver contacto |
| `missing_kind` | texto | marco alternativo quando falta a data (ex. pedir aniversário) |
| `missing_after_days` | número | quando pedir a data |
| `missing_grace_days` | número | tolerância para pedir a data |

### `channel` e `crm`

| Chave | Valores | Nota |
|---|---|---|
| `channel.type` | `whatsapp_cloud`, `legacy_command`, `echo` | `echo` não envia: serve para ensaiar |
| `crm.type` | `odoo`, `memory` | `memory` só existe para demo e testes |
| `crm.mapping` | dicionário | nome do campo no Odoo para cada conceito |

## Erros clássicos, com a mensagem que vais ver

| O que fizeste | O que o programa responde |
|---|---|
| indentaste com tab | `YAML invalido ... (linha 2, coluna 1): found character '\t' ... Indentacao com espacos, nunca com tab.` |
| `name: Loja: Centro` sem aspas | `YAML invalido ... (linha 3, coluna 13): mapping values are not allowed here. Valor com dois pontos tem de ir entre aspas.` |
| esqueceste o `channel` | `configuracao invalida: channel.type e obrigatorio` |
| duas regras com o mesmo `kind` | `configuracao invalida: regras duplicadas: ['giro']` |
| regra sem origem de data | `configuracao invalida: regra 'giro': indicar exatamente uma origem` |
| `mode: automatico` | `configuracao invalida: autonomy.mode invalido` |
| TOML com `version = 0.1.0` | `TOMLDecodeError: Expected newline ... after a statement` |

## Como praticar

1. Copia `examples/tenants/clinica-exemplo.yaml` para `tenants/treino.yaml`.
2. Muda: janela para `[9, 19]`, cadência para 2 dias úteis, autonomia para `auto`
   com 10 mensagens por dia, um marco novo `pos_venda_30_dias` com `after_days: 30`
   e dois `donts` no playbook.
3. Corre:

```bash
python -m agentdesk validate --config tenants/treino.yaml
```

4. Se aparecer `configuracao valida` com os números que escreveste, o YAML está
   certo. Se aparecer `configuracao invalida`, a mensagem diz a linha e o motivo.

No TOML, o exercício é o `pyproject.toml`: mudar `version` para `0.1.1`, reinstalar
com `uv pip install -e ".[dev]"` e confirmar com
`python -c "import agentdesk; print(agentdesk.__version__)"`. A versão do programa
vem desse ficheiro — mudar num sítio só, como deve ser.
