# Roles — regras de consumo, criação, execução e guard-rails

As regras que valem para qualquer assistente, skill ou agente operando neste projeto. Quando uma skill e uma regra daqui discordarem, **a regra daqui vence**.

Esta pasta é o ponto de partida: leia, corte o que não serve e acrescente o que é só do seu projeto. Os caminhos citados seguem o layout padrão do harness (`ia/`); se você mudou os caminhos em `harness.config.json`, ajuste o texto.

| Documento | Responde a pergunta |
| --- | --- |
| [`00-principios-gerais.md`](00-principios-gerais.md) | Como se lê e se usa o acervo do projeto? |
| [`01-guardrails.md`](01-guardrails.md) | O que nunca pode ser feito sem humano? |
| [`02-criacao-de-skills.md`](02-criacao-de-skills.md) | Como se escreve uma skill ou agente que funciona? |
| [`03-execucao-e-automacao.md`](03-execucao-e-automacao.md) | Como uma automação sai do rascunho para a produção? |
| [`04-marca-e-editorial.md`](04-marca-e-editorial.md) | O que é inegociável na marca e no conteúdo? |
| [`05-loop-de-aprendizado.md`](05-loop-de-aprendizado.md) | Como o trabalho de uma sessão vira contexto durável? |
| [`06-areas-e-conteudo.md`](06-areas-e-conteudo.md) | Que áreas existem, onde cada uma resolve e o que mora em cada uma? |
| [`07-engenharia-de-loop.md`](07-engenharia-de-loop.md) | Como cada rodada de um loop acontece — portão, estado, plano com critério, verificação por outro, diário, disjuntor? |

## Como referenciar

Toda skill ou agente novo deve linkar a regra que o restringe. Exemplo, no corpo do `SKILL.md` (a profundidade do `../` depende de onde a skill mora):

> Antes de publicar, aplique [`roles/01-guardrails.md`](01-guardrails.md).

Regra sem link vira regra esquecida.
