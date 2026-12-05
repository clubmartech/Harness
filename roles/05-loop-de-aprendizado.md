# Loop de aprendizado

As regras que o loop de negócio segue **à risca**. Ele pode sugerir qualquer coisa; ele não pode alterar nada além do que está autorizado aqui.

## As duas memórias, separadas de propósito

| Memória | Guarda | Onde | Escopo |
| --- | --- | --- | --- |
| **Negócio** | o que a empresa é, vende, cobra, mede e decidiu | a pasta de contexto do projeto (`ia/contexto/` ou os campos de `CONTEXTO-DO-PROJETO.md`) e a fila de propostas (`propostas` no config: sinais e propostas) | equipe — viaja com o projeto |
| **Usuário** | como a pessoa pensa, prefere e dirige o trabalho | memória pessoal da ferramenta (por exemplo `~/.claude/`) | pessoa — por máquina |

Fato que serve aos dois vai para o **negócio**, porque negócio é da equipe e memória pessoal é de uma pessoa. Preferência de trabalho ("prefiro que você me mostre antes") é memória pessoal, não negócio.

O loop de negócio **nunca escreve na memória pessoal**. Quando um sinal for claramente do usuário, ele diz isso e para.

## Os três testes

Todo candidato passa pelos três, na ordem. Falhou em um, é descartado sem dó.

1. **Durável** — vale no mês que vem, ou só nesta tarefa?
2. **Não-derivável** — não está no escopo da oferta, no `INDICE.md`, no site, no relatório de analytics, no acervo nem no git?
3. **Acionável** — muda o que alguma skill faria por padrão, ou muda uma decisão de negócio?

O teste 2 é o que mais elimina. Quase todo "aprendizado" sobre um negócio já está escrito em algum lugar do acervo — o valor está no **ponteiro**, não na cópia.

## Ciclo de vida de um fato

```
sinal → candidato (_sinais.jsonl) → fato (arquivo da pasta de contexto)
                                       ↓
        contradito por evidência nova → corrigido, com a versão antiga anotada
        sem confirmação em 90 dias     → marcado como "a confirmar"
candidato sem 2ª ocorrência em 30 dias → descartado
```

**Promoção de candidato a fato exige uma das duas:** segunda ocorrência independente, ou pedido explícito do usuário. Nada entra por ser interessante.

Isto é o antilixo. Sem ele, em três meses a pasta de contexto vira log e ninguém lê.

## O que o loop pode fazer sozinho

| Ação | Autorizado |
| --- | --- |
| Ler qualquer coisa do acervo e da sessão | sim |
| Escrever candidato em `_sinais.jsonl` | sim |
| Promover candidato a fato num arquivo da pasta de contexto (estado atual, metas e métricas, produtos, públicos, integrações) | sim, se passou nos três testes e tem 2ª ocorrência — **respeitando o frontmatter do arquivo**: atualiza a data de validação e acrescenta a linha no `## Histórico`, quando o projeto usa esse padrão |
| Corrigir fato que a evidência contradisse, preservando a versão antiga | sim |
| Marcar fato velho como "a confirmar" | sim |
| Escrever proposta na fila de propostas | sim |
| Preencher `[a confirmar]` ou `[PENDENTE: …]` com o que descobriu, **citando a fonte** | sim |
| Registrar que uma skill **em prova** foi (ou não foi) usada em trabalho real | sim, como sinal, e como proposta quando a revisão vence |
| Ler e escrever o próprio estado (`loops/negocio-loop/ESTADO.md`) e registrar a rodada no diário (`loops.py --registrar negocio-loop`) | sim — portão antes, registro depois, como todo loop ([`07-engenharia-de-loop.md`](07-engenharia-de-loop.md)) |

## O que o loop nunca faz sozinho

| Ação | Por quê |
| --- | --- |
| Editar `SKILL.md`, agente ou regra | skill errada é seguida com confiança. Vira **proposta** |
| Firmar ou aposentar skill (editar `_estado.tsv`) | aposentar skill apaga trabalho e muda o que o assistente sabe fazer. O loop traz a evidência; quem decide é o usuário |
| Editar identidade visual ou guia de marca | identidade é decisão de marca, não ajuste de loop |
| Editar `roles/` | a regra que o restringe não se altera por dentro |
| Escrever no registro de decisões do projeto | decisão é do usuário. O loop propõe a entrada |
| Apagar fato | fato substituído fica com a versão antiga anotada |
| Publicar, enviar, gastar, alterar produção | ver [`01-guardrails.md`](01-guardrails.md) |
| Preencher `[a confirmar]` com suposição | lacuna honesta vale mais que preenchimento inventado |
| Inventar aprendizado para justificar a rodada | é a falha mais provável de um loop. Rodada vazia é resultado válido |

## A revisão das skills em prova

Base de skill só cresce: cada skill nova cobra `description` em **toda** sessão, e nada nunca sai. Por isso as skills que nasceram por cobertura de tema — sem operação que as exija — ficam marcadas `prova` em `_estado.tsv` (`estado_skills` no config; opcional), com data de revisão.

O papel do loop é **trazer a evidência de uso**, que é a única coisa que a data sozinha não sabe:

| O que o loop viu | O que ele faz |
| --- | --- |
| Uma skill em prova foi usada em trabalho real | sinal em `_sinais.jsonl` — é a evidência que a firma |
| A data de revisão venceu (`catalogo.py --validar` avisa) | **proposta**: firmar com a evidência, ou aposentar |
| Uma skill em prova continua sem nenhum uso, e a data ainda não venceu | nada. Ainda não é hora |

Aposentar não é apagar por apagar: skill viva que ninguém aciona ainda custa contexto em cada sessão, e skill em prova que o trabalho passou a exigir merece virar firme com a evidência escrita. As duas direções são resultado.

## Critério de parada

Obrigatório, por rodada:

- **Nada passou nos três testes** → responda "nada novo consolidado" e pare. Não force.
- **No máximo 3 propostas** por rodada. Mais que isso não é aprendizado, é reescrita.
- **No máximo 5 fatos** promovidos por rodada.
- **Uma passada só.** O loop não se reexecuta para "achar mais".

## Cadência

| Uso | Como |
| --- | --- |
| Ao fim de uma sessão de trabalho real | `/rodar-negocio-loop` na mão |
| Recorrente, durante o dia de trabalho | `/loop 4h /rodar-negocio-loop` — roda na máquina, para quando ela desliga |
| Recorrente com estado local | agendador do sistema (`launchd`, cron), conforme a política do projeto; depende da máquina disponível |

Agendamento em nuvem só atende um fluxo que tenha suas fontes e seu estado acessíveis no ambiente remoto; não presumir acesso a arquivos locais.

**Não rode em intervalo curto.** O aprendizado de negócio não acontece em 5 minutos, e loop frequente sobre nada gasta contexto e treina a ignorar o resultado. Intervalo de horas, não de minutos.

## Como a proposta chega ao usuário

Arquivo na fila de propostas, `AAAA-MM-DD-<slug>.md`, com quatro campos e nada mais:

```markdown
# <o que muda, em uma linha>

**Onde:** <arquivo exato>
**Por que agora:** <a evidência, com data e fonte>
**O que muda na prática:** <o comportamento que passa a ser diferente>
**Se não fizer:** <o custo de deixar como está>
```

Sem esses quatro campos, não é proposta — é opinião. E o relato ao usuário tem no máximo 5 linhas: o que entrou, o que mudou, o que foi descartado, o que está proposto.

## Patch: a proposta que se aplica com um comando

Quando a mudança é um trecho conhecido de um arquivo (skill, agente, comando, regra, contexto), a proposta vira **patch** pela fila de `propostas.py` (pasta de scripts), não por arquivo escrito à mão. São os mesmos quatro campos, mais as trocas exatas: o trecho antigo, que precisa aparecer **uma única vez** no alvo, e o trecho novo.

| Quem | Faz |
| --- | --- |
| Loop ou sessão | `propostas.py propor --alvo <arquivo> --titulo .. --por-que .. --muda .. --se-nao .. --antigo .. --novo ..` (ou `--spec -` com JSON, para várias trocas ou `criar`). Vai para `<propostas>/patches/` e **não toca o alvo** |
| Usuário | `/revisar-propostas`, ou `propostas.py listar` · `diff <id>` · `aprovar <id> --decisao ".."` · `rejeitar <id> --motivo ".."` · `reverter <id> --motivo ".."` |

- **Quando propor patch numa sessão comum, não só no loop:** o usuário corrigiu o **método** ("não faça assim", "sempre confira X", um erro contornado que a skill não avisa). A memória da máquina guarda a preferência pessoal; a regra de método vai para a skill, por patch, para valer em outros ambientes e para outras pessoas. Na dúvida entre preferência e método, pergunte.
- **Aprovar é do usuário.** Nenhum loop roda `aprovar`; a sessão só roda com a decisão dita no chat, que entra em `--decisao` com as palavras do usuário.
- **O script recusa** alvo gerado, arquivado ou de cofre, trecho antigo que não casa exatamente uma vez, trecho novo com cara de segredo e proposta duplicada.
- **Conflito não se força:** se o alvo mudou e o trecho antigo não casa mais, o patch fica marcado `!` (o doctor conta, seção 4d2) e precisa ser refeito sobre o arquivo atual.
- Rejeitada vai para `patches/rejeitadas/` com o motivo — é o que afina a próxima triagem. Aplicada vai para `patches/aplicadas/` e pode ser revertida.
- O limite de **3 propostas por rodada** vale para patch também.

## Evolução das próprias regras

Se o loop concluir que **uma regra desta pasta** está errada, ele não a altera: escreve a proposta e para. A regra que restringe o loop só muda por decisão do usuário, registrada no registro de decisões do projeto.
