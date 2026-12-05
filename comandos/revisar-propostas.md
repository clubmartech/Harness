---
description: Mostra a fila de patches propostos para skills, agentes, comandos, regras e contexto, com o diff de cada um, e aplica, rejeita ou reverte só com a decisão do usuário
argument-hint: [id] [aprovar|rejeitar|reverter]
allowed-tools: Bash, Read
---

Revise a fila de patches seguindo `roles/05-loop-de-aprendizado.md`, seção "Patch: a proposta que se aplica". `<scripts>` é a pasta de scripts do harness (`scripts` no `harness.config.json`).

Pedido: $ARGUMENTS

1. Rode `python3 <scripts>/propostas.py listar`. Fila vazia: responda "nenhum patch pendente" e pare.
2. Para cada pendente (ou só o `id` pedido), rode `python3 <scripts>/propostas.py diff <id>` e mostre ao
   usuário, em no máximo 4 linhas por proposta: o quê, onde, por que agora e o diff resumido.
   Proposta marcada `!` está em conflito: diga o motivo e sugira refazer sobre o arquivo atual.
3. **Não aprove por conta própria.** Pergunte a decisão de cada uma, a menos que o pedido já traga a
   decisão explícita do usuário (por exemplo "aprova a 2", "rejeita todas").
4. Com a decisão do usuário:
   - aprovar: `python3 <scripts>/propostas.py aprovar <id> --decisao "<palavras do usuário>"`;
   - rejeitar: `python3 <scripts>/propostas.py rejeitar <id> --motivo "<motivo do usuário>"`;
   - reverter uma aplicada: `python3 <scripts>/propostas.py reverter <id> --motivo "<motivo>"`.
5. Depois de aplicar, rode o passo que o script indicar (`install.sh` → `catalogo.py --gerar` →
   `doctor.sh`), conferindo antes `bash <scripts>/conferir-sync.sh` (se a guarda estiver ligada).

Relato: uma linha por proposta (aplicada, rejeitada, revertida ou aguardando), mais o resultado do doctor.
Nunca rode este comando em `/loop`: aprovação é decisão de gente, não de rodada.
