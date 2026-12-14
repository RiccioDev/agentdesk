# O editor do cliente

Uma página, servida pelo próprio agente, onde o cliente muda **o que é dele** sem
tocar em YAML. O resto continua a ser trabalho do responsável técnico (tu).

## Como se abre

```bash
# a mesma config que já usas; o editor aparece por cima dela
AGENTDESK_EDITOR_TOKEN=uma-frase-longa agentdesk serve --config tenants/cliente.yaml
```

Depois: `http://localhost:8000/api/`

O token é pedido na página no primeiro acesso e fica guardado na sessão do browser.
Sem `AGENTDESK_EDITOR_TOKEN`, o editor funciona em modo aberto — só aceitável em
`localhost`. Em produção: token obrigatório **e** o serviço atrás do proxy/VPN do
cliente, nunca exposto à internet sem TLS.

## As três travas

1. **Lista fechada de campos.** `editable.py` define o que existe no formulário.
   Um pedido para alterar `crm.url` ou `channel.token` é recusado com
   `campo nao editavel`, mesmo que alguém chame a API à mão.
2. **O mesmo validador do programador.** O que o cliente grava passa por
   `parse_config`, exactamente como o YAML escrito à mão. Horário invertido,
   número fora dos limites, modo inválido: recusado com motivo.
3. **Ficheiro separado.** As alterações vão para `tenant.overrides.yaml`, ao lado
   da configuração base, que **nunca é reescrita**. O programa lê base + overrides,
   com o cliente a ganhar. Apagar o ficheiro repõe tudo (botão "Desfazer").

```
tenants/cliente.yaml             <- a tua configuração, com comentários, intocada
tenants/cliente.overrides.yaml   <- o que o cliente mudou (gerado pelo editor)
data/cliente.sqlite              <- histórico de rascunhos, envios e eventos
```

## O que o cliente pode mudar

| Secção | Campo | Limites |
|---|---|---|
| Horário | hora de início e fim do envio | 0 a 24, início antes do fim |
| Ritmo | dias úteis entre contactos | 0 a 15 |
| Ritmo | máximo de mensagens por mês, por cliente | 1 a 15 |
| Autonomia | quem liberta (aprovar ou automático) | `approval` / `auto` |
| Autonomia | limite de mensagens por dia | 1 a 200 |
| Tom | máximo de bolhas por mensagem | 1 a 5 |
| Tom | máximo de emojis por bolha | 0 a 3 |
| Tom | nome que nunca deve ser escrito | texto |
| Manual da empresa | a empresa em uma frase | texto |
| Manual da empresa | sempre fazer / nunca fazer | lista, uma por linha |
| Exemplos por momento | o que dizer em cada marco | texto |
| Exemplos por momento | mensagens já usadas naquele marco | lista; duas bolhas = `\n` |

## O que continua contigo

- integração com o CRM (endereço, mapeamento de campos);
- canal de envio e segredos;
- criar, apagar ou mudar **estrutura** de marcos da cadência (novos marcos, datas);
- `grace_days`, `lead_days`, `requires_first_contact` e outras regras de cálculo;
- qualquer alteração fora da lista acima.

É esta fronteira que sustenta o modelo comercial: o cliente paga a configuração
inicial, e o que ele pode mudar sozinho é exactamente o que não parte o sistema.
Mudança estrutural é trabalho pago — e agora é fácil de justificar, porque a página
mostra que já tem controlo sobre o resto.

## Pré-visualizar

O botão "Pré-visualizar efeito" corre o plano contra os dados reais, **sem enviar
nada**, e responde:

```
23 mensagens seriam escritas hoje, se nada mudasse. Por momento: pos_consulta: 14 ·
retorno_semestral: 6 · aniversario: 3.
```

É o que permite dizer ao cliente "esta alteração muda o volume de mensagens" antes
de gravar — e o que evita sustos.

## Ficheiro gerado, na prática

```yaml
# Alteracoes feitas no editor por editor em 2026-12-14.
# A configuracao base nao foi tocada. Apagar este ficheiro repoe tudo.
business:
  quiet_hours:
  - 10
  - 20
autonomy:
  mode: auto
```

Só o que mudou. A base continua com `quiet_hours: [9, 19]` e com os comentários que
explicam cada regra.

## API (para integrar ou testar)

| Rota | O que faz |
|---|---|
| `GET /api/` | a página |
| `GET /api/config` | campos, valores actuais, resumo e o que o cliente já mudou |
| `PUT /api/config` | `{"edits": {"campo": valor}}`; valida, grava e devolve o diff |
| `POST /api/config/reset` | apaga o ficheiro do cliente |
| `POST /api/preview` | plano de hoje, sem enviar |

## Limites da v1

- Um tenant por processo: o editor edita a configuração daquele processo.
- Sem histórico de alterações na página (o ficheiro e o `git` do lado técnico são o
  histórico).
- Sem autenticação de utilizadores: um token por instalação. Quando houver mais de
  uma pessoa a editar, entra login — não antes.
