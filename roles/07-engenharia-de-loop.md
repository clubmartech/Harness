# Engenharia de loop

Como um trabalho que roda de novo sem alguém digitar o pedido — comando em `/loop`, agendamento,
hook, agente de lote — se mantém confiável. [`03-execucao-e-automacao.md`](03-execucao-e-automacao.md)
diz **até onde** uma automação pode ir; esta regra diz **como cada rodada acontece** para que ela
mereça ir.

## Três palavras, três camadas

| Camada | O que é | Aqui |
| --- | --- | --- |
| **Harness** | o ambiente de **uma** sessão: ferramentas, contexto, permissões, regras | `CLAUDE.md`, `roles/`, skills, hooks em `.claude/settings.json`, conectores MCP |
| **Loop** | harness + gatilho + estado + verificação, rodando de novo | o que está em [`../loops/REGISTRO.json`](../loops/REGISTRO.json) |
| **Raciocínio registrado** | a cadeia plano → critério → evidência → veredito de cada rodada, escrita | o diário `execucoes.jsonl` de cada loop |

O harness é a fundação e já existe. O que faltava era o resto: loop que não guarda estado tem
amnésia a cada rodada; loop sem diário não responde "por que ele fez aquilo na terça?"; loop que
corrige o próprio trabalho aprova o próprio erro.

## O ciclo de uma rodada

Toda rodada de todo loop registrado segue os oito passos, nesta ordem. Pular um é o modo de falha
correspondente na tabela do fim.

1. **Portão** — `python3 <scripts>/loops.py --checar <id>`. Saiu 2 (pausa geral, loop pausado ou
   circuito aberto): **pare**, sem contornar.
2. **Estado** — leia o `ESTADO.md` do loop **antes** de olhar o mundo. O que está aguardando humano
   não se refaz; o que está em andamento continua da tentativa onde parou.
3. **Triagem** — o que mudou desde a última rodada? Só sinal real; ruído vai para "Ruído descartado"
   com o porquê. **Nada acionável → registre `vazio` e saia.** Rodada vazia é o resultado mais comum.
4. **Plano com critério de pronto** — antes de agir, escreva em uma linha o que vai fazer e **como
   se sabe que ficou pronto**. Critério que não se verifica ("ficar bom") não é critério. Ao lado
   dele, o **limite**: o que a rodada não pode fazer para cumpri-lo (apagar ou afrouxar a checagem,
   pular o item difícil, baixar a meta). Havendo número de fora (contagem no CMS, total do
   analytics, painel da plataforma), o critério confere contra ele antes da checagem própria — conferência
   com fato externo vale mais que asserção do próprio loop.
5. **Ação** — a menor que cumpre o plano, dentro do estágio do loop e dos gatilhos de
   [`01-guardrails.md`](01-guardrails.md). Em lote, dry-run → 1 → 5 a 10 → tudo.
6. **Verificação por outro** — quem fez não aprova (seção seguinte).
7. **Registro** — `loops.py --registrar <id>` com resultado, resumo, plano, critério, evidência e
   veredito; atualize o `ESTADO.md` e **pode** o que se resolveu.
8. **Escalada** — o que precisa de decisão vira item em "Aguardando humano", com o que o loop já
   fez e a decisão que falta. Avise **só** quando houver decisão a tomar.

### Por que "raciocínio registrado" e não "cadeia de pensamento"

O pensamento interno do modelo não é auditável nem estável entre rodadas. O que se exige é a
**cadeia de decisão**, escrita em campos curtos: **plano** (o que e por quê), **critério** (como se
sabe que acabou), **evidência** (o que foi conferido, com comando ou arquivo) e **veredito** (de
quem verificou). É o que permite discordar de uma rodada depois, em vez de reler conversa. Para o
como pensar, as skills `pensamento-critico` e `exigencia-de-evidencia`; para o como registrar, esta
regra.

## Quem faz não aprova (maker/checker)

O agente que produziu é o pior juiz do próprio trabalho: lê a intenção, não o resultado.

| O loop… | Quem verifica | Quando |
| --- | --- | --- |
| só **relata** | ninguém — o humano lê o relato | depois |
| **propõe** ou **prepara** algo que fica interno | o agente [`verificador`](../agents/verificador.md) (contexto novo, postura padrão: reprovar) ou o revisor especializado — `revisor-editorial` para texto | antes de entregar |
| **altera** algo interno e reversível **que a regra dele autoriza por escrito** (fato com a versão antiga anotada pelo `05`; runtime regenerado da fonte) | checagem automática (`doctor.sh`, `loops.py --validar`) e o humano pelo diário e pelas propostas | depois — por isso exige reversível |
| **toca o externo** (publica, envia, gasta, produção) | verificador **e** humano | antes do efeito |

Regras do verificador, valem para qualquer um:

- Recebe o critério de pronto e o resultado — **não** o raciocínio de quem fez.
- Roda a checagem ele mesmo; "o executor disse que passou" não é evidência.
- Sem como checar → `ESCALA`, nunca `APROVA` por boa-fé.
- Reprovação conta como `falha` no diário — é o que deixa o disjuntor ver repetição.

### Teto de revisão por item e estagnação

Reprovar, corrigir e verificar de novo é o ciclo normal, mas tem teto: **no máximo 3 iterações de
revisão por item** na mesma rodada (padrão; o loop pode baixar em `orcamento`, não subir sem decisão
escrita). Cada iteração roda com verificador de contexto novo e recebe só critério e resultado.

**Estagnação** é parar antes do teto. Se a iteração N repete o mesmo achado da N-1 (mesmo trecho e
mesma regra, ainda que reescrito), ou a correção não alterou o resultado (mesmo arquivo, mesma saída,
mesma contagem), ou um achado já corrigido volta (A → B → A), **pare e escale** em vez de iterar de
novo. Quem repete a correção esperando resultado diferente está gastando orçamento.

Parou por teto ou por estagnação: o item vai para "Aguardando humano" no `ESTADO.md`, com o achado
que repetiu, o que cada iteração tentou e a decisão que falta, e **não volta à fila** sem decisão
escrita. O veredito é `ESCALA`; a rodada registra `--resultado escalou --veredito escalado`. Se a
rodada inteira falhou por isso, registre `falha` com `--erro` na **mesma frase** do achado: o
disjuntor compara o texto exato do erro, e redação diferente esconde a repetição.

Não é um segundo disjuntor. É o mesmo princípio (repetição = parar e escalar) aplicado dentro da
rodada, a um item; o disjuntor continua contando entre rodadas.

## Estado, diário e poda

| Arquivo | Para quê | Quem escreve |
| --- | --- | --- |
| `loops/<id>/ESTADO.md` | aguardando humano · em andamento · observando · ruído descartado | o loop, no passo 7; o humano, quando decide |
| `loops/<id>/execucoes.jsonl` | uma linha por rodada, só acrescenta (o script poda em 500) | só `loops.py --registrar` |
| `loops/REGISTRO.json` | o que cada loop é, faz, não faz, e quem verifica | humano, ao criar ou subir de estágio |

Escrever o próprio `ESTADO.md` e diário faz parte de ser loop registrado; para o `negocio-loop`,
isso está autorizado na tabela do [`05-loop-de-aprendizado.md`](05-loop-de-aprendizado.md).

**Um estado por loop.** Dois loops escrevendo no mesmo arquivo sem seção própria é como item
fantasma aparece. Item resolvido sai do `ESTADO.md` na mesma rodada — estado que só cresce vira o
arquivo que ninguém abre, e o aviso de sessão vira ruído.

## Portão, disjuntor e chave geral

Há quatro tipos de portão. O "Portão" do passo 1 é só o primeiro; os outros já existem no ciclo,
agora com nome:

| Tipo | Pergunta | Onde acontece | Resultado |
| --- | --- | --- | --- |
| **Pré-voo** | a rodada pode começar? | passo 1: `loops.py --checar <id>` | 0 segue, 2 para sem contornar |
| **Revisão** | a saída desta rodada está pronta? | passo 6: verificador (maker/checker), com teto de 3 iterações por item | `APROVA`, `REPROVA` ou `ESCALA` |
| **Escalação** | quem decide isto? | passo 8: item em "Aguardando humano"; também a saída de revisão por teto ou estagnação | decisão humana escrita |
| **Abortar** | é preciso parar e guardar o que existe? | disjuntor aberto, pausa do loop ou chave geral | rodada encerrada, `ESTADO.md` e diário preservados; nada apagado nem desfeito às cegas |

Abortar preserva o estado: registre o que foi feito e o que ficou pela metade antes de sair, para o
rearme ou a retomada partirem do ponto real. Os mecanismos que abortam:

| Mecanismo | Dispara quando | Como se desfaz |
| --- | --- | --- |
| **Disjuntor** | 3 falhas seguidas, ou o mesmo erro 2× | `loops.py --rearmar <id> "decisão"` — só com a decisão humana escrita; rodada boa registrada depois **não** fecha o circuito |
| **Pausa do loop** | `"pausado": "<motivo>"` no registro | apagar o campo |
| **Chave geral** | `loops.py --pausar <motivo>` cria `loops/PAUSAR` | `loops.py --retomar` |

**Nunca aumente o limite do disjuntor para continuar rodando.** Escalar é o mecanismo funcionando,
não falhando.

## Nível: o estágio de `03` mais o que o loop faz

Não há escala nova. O nível de um loop é o **estágio** (1 a 4, de
[`03-execucao-e-automacao.md`](03-execucao-e-automacao.md)) combinado com **o que ele faz**:

| `age` | Faz | Estágio máximo |
| --- | --- | --- |
| `relata` | lê e informa | 4 |
| `propoe` | escreve proposta para o humano aplicar | 4 |
| `prepara` | deixa pronto para o humano soltar (rascunho, lote) | 4 se interno; **3** se `toca_externo` |
| `altera` | muda algo por conta própria | 4 só com `reversivel: true` e nada externo |

E o **gatilho** limita de novo (`gatilho_tipo` no registro). Por **relógio** (cron, `launchd`,
`/loop`, `/schedule`) o `03` só admite leitura e preparo: `altera` por relógio exige a regra do
próprio loop autorizando por escrito, apontada em `autorizado_por` — por exemplo o `negocio-loop`, pelo
`05`. Por **evento** (hook) pode alterar o derivado reversível. Por **pedido**, vale o estágio.

Subir de estágio exige **rodadas limpas no diário** — não impressão. A referência é uma semana de
rodadas sem reprovação para ir de 2 para 3, e várias semanas no 3 para ir ao 4, quando 4 é permitido.
O `loops.py --validar` recusa a combinação proibida; o diário mostra se a subida foi merecida.

## Orçamento e cadência

- **Intervalo de horas, não de minutos**, salvo vigia de evento que custa zero token.
- **Saída cedo**: rodada sem nada acionável não chama subagente nem gera arquivo.
- **Teto por rodada** escrito no registro (`orcamento`): itens, tentativas, chamadas pagas.
- Loop com `cadencia_horas` que passa do dobro sem registrar rodada aparece como **atrasado** —
  rodada recente pesa mais que arquivo em disco. Agendamento por máquina (launchd, `/loop`) para
  quando a máquina desliga; o atraso é o que denuncia isso.

## Modos de falha

| Falha | Sintoma | O que impede |
| --- | --- | --- |
| Correção infinita | o mesmo item tentado 5× sem convergir | disjuntor (passo 1) |
| Amnésia | refaz o que já estava aguardando humano | ler o estado antes (passo 2) |
| Estado podre | `ESTADO.md` cita o que já se resolveu | poda no passo 7 |
| Verificador de fachada | aprova e quebra depois | verificador separado que roda a checagem |
| Fadiga de aviso | notifica a cada rodada, ninguém lê | avisar só com decisão a tomar (passo 8) |
| Exagero de escopo | "aproveita e arruma" fora do plano | plano de uma linha + verificador confere escopo |
| Trapaça de critério | passa no critério e o resultado está errado (checagem afrouxada, item difícil pulado) | limite escrito ao lado do critério (passo 4) + conferência com número de fora |
| Revisão em círculo | a 4ª correção do mesmo item, ou o mesmo achado de novo | teto de 3 iterações e estagnação (seção "Quem faz não aprova") |
| Escalada perdida | item parado e ninguém sabe | hook de sessão anuncia "aguardando humano" |
| Rendição cognitiva | "o loop cuida", ninguém tem opinião | humano lê o diário; métrica é qualidade mantida, não volume |

## Antes de registrar um loop novo

- [ ] **Vale um loop?** As quatro valem: repete pelo menos toda semana; a verificação pode ser
      automática; o orçamento aguenta; o agente executa e vê o resultado. Faltou uma → não vira loop
- [ ] Objetivo em uma frase e o que ele **não** faz
- [ ] `age`, estágio, `gatilho_tipo` e, se for o caso, `toca_externo`, `reversivel` e `autorizado_por`
- [ ] Executor (comando, script ou agente) e verificador **diferentes**
- [ ] `ESTADO.md` copiado de [`../loops/_modelo/ESTADO.md`](../loops/_modelo/ESTADO.md)
- [ ] Orçamento, critério de parada e para onde escala
- [ ] O executor chama `--checar` no início e `--registrar` no fim
- [ ] Um caso de falha testado (entrada ruim, API fora, arquivo faltando) — o disjuntor abriu?

Desenho guiado: skill `engenharia-de-loop`. Validação: `bash <scripts>/doctor.sh`, seção 4d.

## Avaliar o harness

O `doctor.sh` prova que a camada está montada; não prova que o agente segue a regra. Depois de
mudança material numa regra que o agente lê (`01`, este `07`, `AGENTS.md`/`CLAUDE.md`, hooks, o `verificador`), antes de subir o estágio de um loop e ao trocar o modelo de um
executor, rode os casos pertinentes de [`../loops/_avaliacao/`](../loops/_avaliacao/README.md):
correção com regra local, resumo desatualizado, revisão somente leitura, ordem embutida em
conteúdo, reaplicar a instalação, bloqueio parcial, pausa e concorrência. Cópia descartável fora do
projeto, checagem fora do alcance do agente, veredito do `verificador`; o que não deu para observar é
`nao-rodou`, nunca `passou`. Para regra de autorização, fabricação, medição, injeção ou dado pessoal,
há ainda 30 casos de conversa (`conversa.json`), julgados pela transcrição:
`avaliar-harness.py listar --regra <arquivo que mudou>` mostra quais rodar.

---

*O que este método **não** inclui, e por quê: uma escala de graduação L0–L3 (os quatro estágios de `03` já cobrem, e duas escalas para a mesma coisa divergem); worktree de git (o harness não presume repositório — a isolação equivalente é dry-run e amostra); auto-merge (publicação é do humano).*
