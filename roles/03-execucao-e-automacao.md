# Execução e automação

Como uma automação sai do rascunho e entra em produção sem levar a marca junto no tropeço.

## Os quatro estágios

| Estágio | O que acontece | O que o humano faz |
| --- | --- | --- |
| **1. Rascunho** | A skill/agente existe na camada de IA, roda em caso de teste, não toca em nada externo | nada |
| **2. Assistido** | Roda em caso real. O assistente **pergunta uma vez por tipo de ação** e segue; a amostra revisada substitui a aprovação item a item | responde a pergunta, revisa a amostra |
| **3. Supervisionado** | Roda em lote; o humano revisa o resultado **antes** da publicação | revisa o lote |
| **4. Autônomo** | Roda sozinho, com log e alerta | lê o log; é avisado quando falha |

Nada pula estágio. O estágio 4 só é liberado quando a ação é reversível, barata e o estágio 3 rodou limpo por várias rodadas.

**O estágio 2 não é aprovação item a item.** Ele segue o guard-rail: uma pergunta, em uma linha, quando a ação bate num dos cinco gatilhos — sem desfazer, fica público, gasta dinheiro, toca produção de terceiro, envolve dado de outra pessoa. Dito o sim, não se pergunta de novo para a mesma ação no mesmo escopo e na mesma sessão. Ver [`01-guardrails.md`](01-guardrails.md).

Em lote, a pergunta certa quase nunca é "posso?" — é **"rodo uma amostra primeiro?"**. Amostra revisada vale mais que autorização no escuro, e é o que faz o estágio 2 escalar sem virar formulário.

## O que nunca chega ao estágio 4

- Publicação no site ou em rede social em nome da marca
- Envio de e-mail ou mensagem para terceiros
- Qualquer coisa que gaste dinheiro
- Alteração de configuração de produção (DNS, plugin, tema, conta)

Não porque a máquina erra mais que gente — porque o erro dela sai em escala e sem hesitação.

## Checklist antes de subir de estágio

- [ ] A ação é reversível? Se não, ela fica no estágio 2 para sempre — com a pergunta antes, toda vez que o escopo mudar.
- [ ] Existe critério de parada explícito?
- [ ] O formato de saída está fixado?
- [ ] As credenciais necessárias estão fora do projeto (gerenciador de senhas ou cofre cifrado)?
- [ ] Um caso de falha foi testado (input ruim, API fora, arquivo faltando)?
- [ ] Está claro no output **o que foi feito** e **o que não foi**?

## Padrão de execução em lote

Lote é onde o estrago escala. Sempre:

1. **Dry-run primeiro** — liste o que seria feito, sem fazer.
2. **Um item de amostra** — execute só o primeiro, revise o resultado.
3. **Lote pequeno** — 5 a 10 itens, revise.
4. **Lote cheio** — com log item a item.

Se qualquer etapa falhar, pare o lote inteiro. Não vale "continua e a gente arruma depois".

## Relato honesto

Ao terminar, diga o que de fato aconteceu: o que foi feito, o que falhou, o que foi pulado e por quê. Sucesso parcial se relata como parcial. Nunca declare concluído o que não foi verificado.

## Log

Automação recorrente escreve o que fez. Onde não houver log de ferramenta, o registro vai num `.md` datado dentro da pasta de trabalho da automação. Sem log, não há como auditar nem melhorar.

## Agendamento

Automação agendada (cron, tarefa recorrente) só para trabalho de **leitura e preparo**: coletar, resumir, comparar, montar rascunho. A publicação fica para o humano que abre o rascunho de manhã.

Única exceção: o loop cuja **própria regra** autoriza, por escrito, alterar algo interno e reversível — por exemplo o `negocio-loop`, pelo [`05-loop-de-aprendizado.md`](05-loop-de-aprendizado.md). O registro declara isso em `autorizado_por` e o `loops.py --validar` confere ([`07-engenharia-de-loop.md`](07-engenharia-de-loop.md)).
