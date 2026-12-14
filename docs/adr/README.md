# Decisões de arquitectura (ADRs)

Uma decisão por ficheiro, com o contexto e a consequência. O objectivo não é
documentar tudo: é explicar as escolhas que alguém vai questionar.

| # | Decisão | Em uma frase |
|---|---|---|
| 1 | Núcleo sem fornecedores | Trocar de CRM ou de canal não toca na lógica de negócio |
| 2 | Política como função pura | Decidir não tem efeitos; por isso é testável e auditável |
| 3 | Idempotência por chave de marco | O mesmo evento nunca acontece duas vezes, mesmo com o plano a correr de hora a hora |
| 4 | Aprovação humana por omissão | Um agente que fala com clientes reais não envia sozinho na primeira versão |
| 5 | Voz como linter, não como prompt | "Escreve bem" não se verifica; "sem travessão, uma pergunta no fim" verifica-se |
| 6 | Canal oficial em vez de automação de browser | Uma API documentada não parte quando o ecrã muda |
| 7 | Autonomia é configuração | O cliente escolhe aprovar ou deixar o agente solto, no mesmo binário |
| 8 | Playbook em vez de fine-tuning | Treinar a empresa é escrever um YAML, não ajustar pesos de um modelo |
| 9 | Cliente edita um subconjunto, nunca o YAML | Lista fechada, mesmo validador e ficheiro separado: ele muda o que é dele sem partir nada |
