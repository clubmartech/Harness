# Comandos — slash commands do projeto

Comandos que o usuário chama com `/nome`. Fonte de verdade aqui (`fonte_comandos` no `harness.config.json`); o `install.sh` do harness replica para `.claude/commands/`, que é gerado.

| Comando | O que faz | Skill que segue |
| --- | --- | --- |
| [`produzir-video.md`](produzir-video.md) — `/produzir-video` | Produz um vídeo de ponta a ponta (roteiro, mídia, som, composição, render e autoverificação) | `producao-de-video` |
| [`rodar-negocio-loop.md`](rodar-negocio-loop.md) — `/rodar-negocio-loop` | Destila a sessão para o contexto do negócio e propõe o que não pode aplicar sozinho | `negocio-loop` |
| [`revisar-propostas.md`](revisar-propostas.md) — `/revisar-propostas` | Mostra a fila de patches propostos com o diff e aplica, rejeita ou reverte com a decisão do usuário | `negocio-loop` · regra em [`../roles/05`](../roles/05-loop-de-aprendizado.md) |
| [`nova-isca.md`](nova-isca.md) — `/nova-isca` | Abre uma isca digital (material rico em troca de contato): escolhe pela origem de tráfego, pesquisa e escreve o material; para na revisão humana | `funil-isca-digital` |
| [`montar-funil.md`](montar-funil.md) — `/montar-funil` | Monta o funil da isca aprovada (entrega, captura, obrigado, e-mail, UTMs), tudo em rascunho | `funil-isca-digital` |

As skills moram em `<fonte_skills>/<nome>/SKILL.md` (ou em `<fonte_externas>`). Comando cujo
skill não existe no seu projeto é exemplo: apague ou adapte.

## Comando ou skill?

| Situação | O quê |
| --- | --- |
| O usuário quer **disparar** um procedimento pelo nome, ou rodar em `/loop` | **comando** — curto, imperativo, numerado |
| O assistente precisa **saber como** fazer quando o assunto aparece | **skill** — carregada pelo gatilho da `description` |

O par funciona junto: o comando é o gatilho de poucos passos; a skill é o protocolo completo que ele manda seguir.

## Formato

```markdown
---
description: uma linha dizendo o que faz e, se for para loop, dizendo isso
allowed-tools: Bash, Read, Grep, Glob, Write, Edit
---

Passos numerados, no imperativo. Aponte a skill e a regra que ele segue.
Termine com o formato do relato e o critério de parada.
```

Dois cuidados que fazem diferença em comando de loop:

1. **`allowed-tools` no menor privilégio.** Comando de leitura não recebe `Write`.
2. **Critério de parada explícito**, incluindo o que dizer quando não há nada a fazer. Sem isso, o loop inventa trabalho para justificar a rodada — a falha mais comum.

## Comandos pessoais, fora daqui

Comandos do protocolo de memória **de uma pessoa** vivem em `~/.claude/commands/`, por máquina. Não entram no projeto: memória pessoal não é ativo de equipe.

**Nome de comando nunca repete nome de skill.** No Claude Code, quando os dois existem, a skill vence e o comando não roda (e o portão de um loop pode ser pulado em silêncio). O `doctor.sh` acusa a colisão.
