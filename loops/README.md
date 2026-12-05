# Loops — estado e diário de tudo que roda de novo sozinho

Um **loop** é qualquer trabalho que roda outra vez sem alguém digitar o pedido: comando em `/loop`,
agendamento do `launchd` ou do cron, hook, agente de lote. Esta pasta guarda a **memória** deles — o que cada
um é, onde parou, o que espera de um humano e o que fez em cada rodada.

A regra é [`../roles/07-engenharia-de-loop.md`](../roles/07-engenharia-de-loop.md); a parte dela
que não depende de lembrar é [`../scripts/loops.py`](../scripts/loops.py). O caminho desta pasta e do
registro vem de `fonte_loops` e `registro_loops` no `harness.config.json`.

| Arquivo | O que é |
| --- | --- |
| [`REGISTRO.json`](REGISTRO.json) | declaração legível por script de cada loop: objetivo, o que não faz, estágio, executor, **verificador**, orçamento, parada, para onde escala. O que vem no pacote é um **registro de exemplo** com dois loops neutros; o esquema de cada campo está no `_leia` do próprio arquivo |
| `<id>/ESTADO.md` | lido no início de toda rodada: aguardando humano · em andamento · observando · ruído descartado |
| `<id>/execucoes.jsonl` | diário, uma linha por rodada: resultado, plano, critério, evidência, veredito — só `loops.py --registrar` escreve |
| [`_modelo/ESTADO.md`](_modelo/ESTADO.md) | ponto de partida de loop novo |
| [`_modelo/REGRA.md`](_modelo/REGRA.md) | modelo da regra própria de um loop que precisa de autorização delimitada do dono |
| [`_modelo/checagem-cripto-linha-de-base.exemplo.json`](_modelo/checagem-cripto-linha-de-base.exemplo.json) | linha de base de exemplo para o loop `checagem-cripto` (hosts fictícios) |
| [`_avaliacao/`](_avaliacao/README.md) | casos descartáveis que testam se o agente segue regra, autorização e evidência; não é loop |
| `PAUSAR` | existe só quando a chave geral está ligada — todo loop para no portão |

## Loops do registro de exemplo

| Loop | Faz | Estágio | Verificado por |
| --- | --- | --- | --- |
| `vigia-doctor` | roda o `doctor.sh` toda segunda e avisa só com problema | 4 | — (só relata) |
| `checagem-cripto` | mede TLS/SSH pós-quântico e versões toda segunda; cobra a revisão trimestral (precisa da linha de base, ver acima) | 4 | — (só relata) |

Para registrar um loop seu, siga o checklist "Antes de registrar um loop novo" de
[`07-engenharia-de-loop.md`](../roles/07-engenharia-de-loop.md): crie `<id>/ESTADO.md` a partir do modelo, acrescente o
objeto ao `REGISTRO.json` e rode `python3 <scripts>/loops.py --validar`.

## Comandos

```bash
python3 <scripts>/loops.py --status                     # onde cada loop está
python3 <scripts>/loops.py --checar <id>                # portão: 0 pode rodar, 2 pare
python3 <scripts>/loops.py --rearmar <id> "decisão"     # fecha circuito aberto
python3 <scripts>/loops.py --pausar "motivo"            # chave geral
python3 <scripts>/loops.py --retomar
```

O `doctor.sh` (seção 4d) valida o registro e acusa loop atrasado, circuito aberto e combinação de
estágio proibida; o hook de sessão pode anunciar o que está aguardando humano (`loops.py --contexto`).

## Por que o estado mora no projeto

O diário e o estado viajam com o projeto (pasta sincronizada ou repositório) porque o loop pode rodar em
qualquer máquina — `/loop` no notebook, `launchd` num servidor doméstico. O agendamento é por máquina; a
memória, não. Cada linha do diário leva o nome da máquina que rodou.
