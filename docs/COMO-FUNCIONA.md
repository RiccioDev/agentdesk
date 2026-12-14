# Como funciona, passo a passo

Documento para quem vai operar e defender o sistema. Cada etapa tem: o que acontece,
o ficheiro que o faz e a pergunta que é justo saber responder.

## Etapa 1 — Um cliente é configuração

**O que acontece.** Lê-se `tenants/<cliente>.yaml`, expandem-se as variáveis de
ambiente, validam-se os valores. Se uma regra não tiver origem de data, o programa
recusa arrancar.

**Onde.** `src/agentdesk/config.py` → `load_config`, `parse_config`.

**Porque importa.** É a diferença entre um produto e um projecto pessoal: o segundo
cliente não pede código novo. E falhar ao carregar é melhor do que falhar depois de
já ter enviado mensagens.

**Saber responder.** Porque é que os segredos vêm do ambiente e não do YAML? (Porque
o repositório é público e um ficheiro versionado com token é um incidente, não um
descuido.)

## Etapa 2 — Quem deve receber o quê, e quando

**O que acontece.** Para cada cliente, para cada compra, calculam-se os marcos. Um
marco só entra se a data dele está dentro de uma janela: nem cedo demais
(`lead_days`), nem tarde demais (`grace_days`).

**Onde.** `cadence.py` → `milestones_for`.

**Detalhe que vale ouro.** Nada é calculado a partir de "hoje". Ou a data vem de uma
compra, de um aniversário, ou o marco não existe. Isso elimina a categoria de erro
"datas inventadas".

**Saber responder.** Um cliente comprou em 29 de fevereiro de 2024. Quando é o marco
de 1 ano? (28 de fevereiro de 2025 — `add_years` trata do caso.)

## Etapa 3 — Pode sair agora?

**O que acontece.** A política recebe factos e devolve uma decisão com motivo. Se
não pode, devolve também a data em que pode.

**Onde.** `policy.py` → `Policy.check`.

**As cinco travas, por ordem:** opt-out → loja falou há pouco → limite mensal →
cadência de dias úteis → horário local do cliente.

**Saber responder.** O plano correu na terça e a mensagem não saiu por cadência.
Porque é que na sexta sai e no sábado não? (Porque sexta é o terceiro dia útil; sábado
está fora da janela e volta a segunda.)

## Etapa 4 — Escrever com a voz da empresa

**O que acontece.** O LLM recebe contexto (nome, loja, produto, marco, regras de voz)
**e o playbook do tenant** — empresa, produtos, o que fazer e não fazer, FAQ,
orientação do marco e exemplos de mensagens reais. Devolve bolhas. O linter
verifica-as. Violação → nova tentativa com o motivo. Segunda falha → rascunho
marcado para revisão.

**Onde.** `llm/openai_compat.py`, `llm/base.py` (`_blocos_da_empresa`, o prompt),
`style.py` (linter), `engine.py` → `draft`.

**Saber responder.** Porque é que a regra "sem travessão" está no código e não no
prompt? (Porque o prompt é uma sugestão e o linter é uma verificação. Só a segunda é
que se pode mostrar a um cliente.)

**E porque é que "treinar o bot" aqui é escrever YAML?** (Porque o que muda o
resultado é o contexto e os exemplos da empresa, não os pesos do modelo. Fine-tuning
obrigaria a um modelo por cliente e a semanas de espera para mudar o tom.)

## Etapa 5 — Um humano liberta, ou não

**O que acontece.** Depende de `autonomy.mode`:

- `approval`: o rascunho nasce `pending`, alguém aprova ou rejeita com motivo.
- `auto`: o rascunho nasce `approved` **se passou no linter** e é enviado na mesma
  volta. Falha de linter fica `pending` de qualquer forma.

**Onde.** `config.py` (`Autonomy`), `engine.approve`, `engine.draft` (aprovação
automática), `engine.run`.

**Saber responder.** O que impede o modo automático de fazer disparates? (Três
travões que não se configuram: linter, limite diário e palavra de escalada. O
cliente escolhe a autonomia, não os travões.)

## Etapa 6 — Enviar sem duplicar

**O que acontece.** Antes de enviar: verifica estado, verifica se a chave do marco já
foi enviada, volta a verificar a política, envia bolha a bolha. Depois: grava o envio,
marca o rascunho, deixa nota no CRM, regista o evento.

**Onde.** `engine.send`, `store.py`, `channels/whatsapp_cloud.py`.

**Saber responder.** O que acontece se o processo morrer entre a bolha 1 e a 2? (O
rascunho fica `failed` com a bolha que falhou registada; o cliente recebeu meia
mensagem e há um evento para alguém tratar. É feio, mas é visível.)

## Etapa 7 — Auditoria

**O que acontece.** Todos os factos relevantes ficam em `events`: rascunho, aprovação,
envio, falha, entrada do cliente, opt-out.

**Onde.** `store.py`, tabela `events`.

**Saber responder.** Como se responde a "o cliente X recebeu duas mensagens"? (Consulta
a `sends` e `events` por cliente; a chave do marco diz qual evento é qual.)

## O ciclo de operação diária

```bash
# de manhã: o que vence hoje e quem pode receber
python -m agentdesk plan --config tenants/cliente.yaml

# gerar rascunhos para os liberados (feito pelo processo/cron do cliente)
# aprovar o que está bom, rejeitar o que não está
curl -X POST localhost:8000/drafts/<id>/approve

# enviar
curl -X POST localhost:8000/drafts/<id>/send

# fim do dia: o que ficou bloqueado e porquê
curl localhost:8000/drafts?status=pending
```

## Dicionário

| Termo | Significado preciso neste projecto |
|---|---|
| **marco** | um evento da jornada do cliente, com data e tipo (`dois_anos`, `aniversario`) |
| **chave do marco** | `contacto:kind:data` — identidade que impede duplicação |
| **rascunho** | mensagem proposta, ainda não enviada, com estado próprio |
| **política** | função que decide se pode sair agora |
| **linter de voz** | verificações de estilo que rejeitam mensagens |
| **tenant** | um cliente do produto, definido por um YAML |
| **canal** | transporte de mensagens (Cloud API, comando legado, echo) |
