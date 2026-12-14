# ADR 009 — O cliente edita um subconjunto, nunca o YAML

**Data:** 2026-12-14
**Estado:** aceite

## Contexto

A configuração de um tenant tem 83 campos. A maioria é técnica (mapeamento do CRM,
canal, regras de cálculo) e define-se uma vez com o responsável técnico. Uma dúzia
muda ao longo do ano, e é o cliente que sabe quando muda: horário de atendimento,
ritmo, nível de autonomia, tom, exemplos por momento.

Dar-lhe acesso ao YAML cru falha por dois motivos: ele não sabe o que é indentação,
e um erro silencioso numa cadência só aparece semanas depois, como cliente sem
contacto. Não dar acesso nenhum também falha: cada mudança de horário passa a ser
uma chamada de suporte.

## Decisão

Uma página servida pelo próprio agente, com lista fechada de campos
(`editable.py`), validação pelo mesmo `parse_config` e persistência num ficheiro
separado (`tenant.overrides.yaml`), que é lido por cima da base.

Três propriedades que se mantêm por construção:

- **O cliente não parte o sistema**: path fora da lista é recusado, valor inválido
  é recusado, e o pior que consegue é um horário dentro dos limites.
- **O técnico não perde a base**: a base nunca é reescrita, e apagar o ficheiro do
  cliente repõe o original.
- **Dá para ver o que foi o cliente**: o ficheiro mostra só o que ele mudou, e a
  página lista o antes e depois.

## Consequência

- O serviço fica vendável em dois níveis: configuração inicial (técnico) e
  autosserviço limitado (cliente). O que está fora da página é mudança paga.
- Sem login de utilizadores na v1: um token por instalação. Quando houver mais de
  uma pessoa, entra autenticação — não antes.
- Custo aceite: 17 campos, dois ficheiros por tenant e uma página para manter.
  É pouco para o que resolve, e o mecanismo (overrides validados) serve tanto para
  a página como para uma futura edição por linguagem natural.
