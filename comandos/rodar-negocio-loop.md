---
description: Destila o trabalho da sessão para o contexto do negócio (pasta de contexto do projeto; sinais e propostas na fila de propostas) e propõe o que não pode aplicar sozinho (feito para rodar com /loop)
allowed-tools: Bash, Read, Grep, Glob, Write, Edit
---

Destile esta sessão para o contexto de negócio. Siga a skill `negocio-loop` e a regra `roles/05-loop-de-aprendizado.md` — a regra vence a skill. Este comando é um loop registrado (`roles/07-engenharia-de-loop.md`): portão antes, diário depois. `<scripts>` é a pasta de scripts do harness; `<contexto>` é a pasta de contexto do negócio do projeto (`ia/contexto/` por padrão, ou os campos de `CONTEXTO-DO-PROJETO.md`); `<propostas>` é a fila de propostas (`propostas` no `harness.config.json`).

0. **Portão**: `python3 <scripts>/loops.py --checar negocio-loop`. Saiu 2 → diga o motivo em uma linha e pare. Saiu 0 → leia `loops/negocio-loop/ESTADO.md` antes de qualquer outra coisa.

1. Releia o que **aconteceu** desde a última rodada (arquivo alterado, número medido, decisão tomada, erro encontrado, pedido explícito), não o que foi apenas discutido. Confira `<propostas>/_sinais.jsonl` e `<propostas>/` antes de começar, e rode **sempre**:

   ```bash
   python3 <scripts>/catalogo.py --validar    # caminho quebrado, skill sem estado, revisão de skill em prova vencida
   ```

   Isto não é opcional nem condicional: é a única parte da rodada que não depende de você lembrar. Revisão vencida entra como proposta no passo 5.

2. Separe em quatro baldes: **fato de negócio** · **decisão** · **contradição** ao que está escrito em `<contexto>` · **é do usuário, não do negócio**. O último balde não se registra aqui — é memória pessoal; diga isso e siga.

3. Aplique os três testes em cada candidato: **durável** (vale no mês que vem?), **não-derivável** (não está no escopo da oferta, no índice, no site, no relatório de analytics, no acervo?), **acionável** (muda o que uma skill faria ou uma decisão?). Descarte o resto sem dó. Quando o fato já existe no acervo, o que entra é o **ponteiro**, não a cópia.

4. Escreva:
   - **Fato** que passou nos três e tem 2ª ocorrência (ou foi pedido) → no arquivo certo de `<contexto>` (estado atual, metas e métricas, produtos, públicos, integrações), com **data e fonte**, atualizando a data de validação e a linha do histórico do arquivo. Máximo 5 por rodada.
   - **1ª ocorrência** → uma linha em `<propostas>/_sinais.jsonl` e pare nela.
   - **Contradição** → corrija o fato e deixe a versão antiga anotada em uma linha.
   - **`[a confirmar]` e `[PENDENTE: …]`** → preencha só com fonte citada. Sem fonte, deixe a lacuna.

5. **Proponha** o que não pode aplicar — skill desatualizada, regra que atrapalha, documentação velha, decisão a registrar — em `<propostas>/AAAA-MM-DD-<slug>.md`, com os quatro campos: o quê · onde · por que agora (com evidência) · o que muda na prática · se não fizer. Máximo 3 por rodada. Se a mudança for um trecho conhecido de skill, agente, comando, regra ou contexto, proponha como **patch** com `python3 <scripts>/propostas.py propor --origem negocio-loop ...` (diff pronto para o usuário aprovar em `/revisar-propostas`; você nunca roda `aprovar`). **Não edite skill, agente, `roles/`, a identidade visual nem o registro de decisões do projeto. Não escreva no registro de decisões.**

6. Responda em no máximo 5 linhas: fatos, corrigidos, candidatos, propostas, descartados.
   **Se nada passou nos testes, diga apenas "nada novo consolidado" e pare** — não invente aprendizado para justificar a rodada. Rodada vazia é o resultado mais comum e é válido.

7. **Registre a rodada** — sempre, inclusive a vazia:

   ```bash
   python3 <scripts>/loops.py --registrar negocio-loop --resultado ok|vazio|falha \
     [--erro "<mensagem exata — obrigatório quando falha>"] \
     --resumo "<n fatos, n propostas, n descartados>" --plano "<o que foi relido>" \
     --criterio "três testes + 2ª ocorrência" --evidencia "<arquivos e fontes citados>" \
     --veredito escalado --acoes <fatos+propostas> --escalacoes <propostas>
   ```

   Proposta nova vira item em "Aguardando humano" no `ESTADO.md`; proposta decidida sai de lá.
