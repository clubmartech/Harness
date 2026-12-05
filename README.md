# Harness da camada de IA

> Autor: **Dionatha Rodrigues - Club Martech** · licença MIT

O harness é o conjunto de ferramentas que mantém a camada de IA de um projeto organizada e confiável:
instalador que replica skills e agentes para cada assistente, doctor que audita, catálogo que mede, motor de
loops com portão e diário, avaliação do próprio harness, agentes, comandos e regras. Não depende de empresa,
mercado ou nicho: todo caminho vem de um arquivo de configuração.

```
harness/
├── harness.config.json   # caminhos e opções (documentado em scripts/README.md)
├── scripts/              # instalador, doctor, catálogo, loops, hooks, cofre, testes
├── agents/  comandos/  roles/  loops/
├── AREAS.exemplo.json    # declarar áreas do projeto (renomeie para AREAS.json)
├── FONTE-DE-VERDADE.json # quem é canônico e quem é gerado
└── settings.hooks.json   # hooks para copiar em .claude/settings.json
```

## Instalação manual (sem o instalar.sh)

1. Copie esta pasta para `<projeto>/ia/`. O layout padrão é `ia/skills/proprias`, `ia/skills/externas`,
   `ia/agents`, `ia/comandos`, `ia/roles` e `ia/loops`.
2. Para outro layout, ajuste `harness.config.json` (ou aponte a variável `HARNESS_CONFIG`) e defina
   `PROJETO_RAIZ` com a raiz do projeto.
3. Copie os hooks de `settings.hooks.json` para `.claude/settings.json` do projeto.
4. Rode `bash ia/scripts/install.sh --dry-run` para ver o que será gerado e, sem `--dry-run`, para gerar.

O detalhamento (todas as chaves de configuração, variáveis de ambiente e cada script) está em
[`scripts/README.md`](scripts/README.md).

## Como usar no dia a dia

Todos os comandos rodam na raiz do projeto.

| Para quê | Comando |
| --- | --- |
| Replicar skills, agentes e comandos para cada assistente | `bash ia/scripts/install.sh` (use `--dry-run` para simular) |
| Gerar o catálogo medido das skills | `python3 ia/scripts/catalogo.py --gerar` |
| Conferir que todo caminho citado por uma skill existe | `python3 ia/scripts/catalogo.py --validar` |
| Auditar a camada inteira (estrutura, frontmatter, caminhos, divergências, loops, segredos) | `bash ia/scripts/doctor.sh` |
| Ver onde cada loop está | `python3 ia/scripts/loops.py --status` |
| Pedir licença antes de rodar um loop (portão) | `python3 ia/scripts/loops.py --checar <id>` |
| Registrar o que o loop fez (diário) | `python3 ia/scripts/loops.py --registrar <id> --resultado ok --resumo "..."` |
| Agendar o vigia semanal do doctor (por máquina) | `bash ia/scripts/agendar-vigia.sh` |

Regras que valem sempre:

- **Fonte e gerado.** Edite só as pastas-fonte (`ia/skills`, `ia/agents`, `ia/comandos`, `ia/roles`). O que o
  instalador gera nos assistentes não se edita; mudou na fonte, rode o instalador de novo.
- **Depois de mexer na camada**, rode nesta ordem: `install.sh`, `catalogo.py --gerar`, `doctor.sh`.
- **Apagar vai para a Lixeira**, nunca para o descarte definitivo (regra em `roles/01-guardrails.md`).
- **Loop sem registro não existe.** Tudo que roda de novo sem alguém digitar o pedido tem entrada em
  `loops/REGISTRO.json`, estado, diário e portão (regra em `roles/07-engenharia-de-loop.md`).
- **Segredos** ficam no cofre cifrado (`scripts/cofre.py`) ou no gerenciador de senhas; nunca em arquivo
  aberto do projeto.

## Exemplo prático: registrar e rodar um loop

O pacote já traz um loop de exemplo, `vigia-doctor`, que roda o doctor toda semana e avisa só quando há
problema. O ciclo completo de uma rodada:

```bash
# 1. Conferir que o registro está válido e ver o estado de cada loop
python3 ia/scripts/loops.py --validar
python3 ia/scripts/loops.py --status

# 2. Portão de entrada: sai 0 (pode rodar) ou 2 (pare)
python3 ia/scripts/loops.py --checar vigia-doctor

# 3. Executar o trabalho do loop
bash ia/scripts/vigia.sh

# 4. Registrar a rodada no diário, com critério e evidência
python3 ia/scripts/loops.py --registrar vigia-doctor --resultado ok \
  --resumo "doctor sem problemas" \
  --criterio "doctor termina sem linha de erro" \
  --evidencia "doctor.sh: 0 erros" --veredito aprovado
```

Resultado esperado no passo 2: `ok: vigia-doctor pode rodar (estágio 4, relata)`. Depois do passo 4,
`--status` mostra a data e o resultado da última rodada. Se o loop falhar três vezes seguidas, ou repetir o
mesmo erro duas vezes, o circuito abre e o portão passa a sair 2 até alguém ler o diário e rodar
`loops.py --rearmar <id> "decisão"`.

Para criar o seu próprio loop: copie `loops/_modelo/` para `loops/<id>/`, preencha `REGRA.md` e `ESTADO.md`,
acrescente o objeto correspondente ao `loops/REGISTRO.json` (campos explicados no próprio arquivo) e valide
com `python3 ia/scripts/loops.py --validar`.

## Sub-itens

| Pasta | Conteúdo |
| --- | --- |
| `agents/` | 12 arquivos |
| `comandos/` | 6 arquivos |
| `loops/` | 14 arquivos |
| `roles/` | 9 arquivos |
| `scripts/` | 33 arquivos |

`scripts/README.md` documenta cada script e cada chave do `harness.config.json`.

## Instalação rápida

```bash
gh repo clone clubmartech/Harness
cd Harness
./instalar.sh ~/meu-projeto        # copia para ~/meu-projeto/ia e cria ia/skills/{proprias,externas}
```

Depois:

1. Ponha suas skills em `ia/skills/proprias/` (as de terceiros em `ia/skills/externas/`). As da suíte
   [`Skills`](https://github.com/clubmartech/Skills) funcionam aqui.
2. Mescle `ia/settings.hooks.json` na chave `hooks` do `.claude/settings.json` do projeto. Cada hook testa se o
   script existe antes de rodar, então um script ausente não quebra a sessão.
3. Gere os runtimes e confira:

   ```bash
   bash ia/scripts/install.sh && python3 ia/scripts/catalogo.py --gerar && bash ia/scripts/doctor.sh
   ```
4. Agendamentos (opcional, macOS): leia e rode os `ia/scripts/agendar-*.sh` que quiser; cada um cria um LaunchAgent.

## Variáveis de ambiente

Todas opcionais; o padrão funciona no layout acima. Modelo em `.env.example`.

| Variável | Para que serve | Como preencher |
| --- | --- | --- |
| `PROJETO_RAIZ` | raiz do projeto; sem ela: CLAUDE_PROJECT_DIR, depois a pasta acima de <ia>/scripts, depois o diretório atual | export PROJETO_RAIZ=... Ex.: `/caminho/do/projeto`. |
| `HARNESS_CONFIG` | caminho de outro harness.config.json | export HARNESS_CONFIG=... Ex.: `/caminho/harness.config.json`. |
| `KEYCHAIN_PREFIXO` | prefixo do item de Keychain do cofre (item <prefixo>-cofre-chave) | padrão 'skills' Ex.: `meuprojeto`. |
| `COFRE_DIR` | pasta do cofre (sobrepõe cofre_dir do config) | opcional Ex.: `/caminho/cofre`. |
| `COFRE_CHAVE` | chave mestra onde não há Keychain (testes) | Nunca em arquivo nem no perfil do shell: o cofre lê do Keychain (`<KEYCHAIN_PREFIXO>-cofre-chave`) ou pede na hora. |
| `HARNESS_SYNC` | 1 liga / 0 desliga a guarda de nuvem (sobrepõe sincronizacao.ativa) | opcional Ex.: `1`. |
| `HARNESS_RCLONE` | remote do rclone da guarda de nuvem | só se a guarda estiver ligada Ex.: `meudrive:Projeto/`. |
| `HARNESS_TETO` | teto de tempo (s) por leitura na guarda de nuvem | opcional Ex.: `60`. |
| `HARNESS_VARRER_EXTRA` | pastas extras (separadas por ':') para doctor.sh --segredos-tudo | opcional Ex.: `/outra/pasta:/mais/uma`. |
| `UTM_REGISTRO` | CSV do registro de campanhas do utm.py | padrão <raiz>/utm-registro-de-campanhas.csv Ex.: `/caminho/utm-registro.csv`. |
| `UTM_BIBLIOTECA_FONTE` | arquivo-fonte da biblioteca de UTM (para utm.py sincronizar/verificar) | opcional Ex.: `/caminho/biblioteca-utm.json`. |
| `CHECAGEM_CRIPTO_BASE` | linha de base alternativa do checagem-cripto.py | opcional Ex.: `/caminho/linha-de-base.json`. |
| `SEM_GUARDA` | 1 faz o install.sh pular a guarda de nuvem | uso por hook de ressincronização Ex.: `1`. |

## O que fica de fora do repositório

Estado e diário de execução dos loops (`ESTADO.md`, `execucoes.jsonl`) e o conteúdo do cofre são dados de cada
instalação: o `.gitignore` já os exclui.

---

**Autor:** Dionatha Rodrigues - Club Martech · [clubmartech.com.br](https://clubmartech.com.br) · Licença [MIT](LICENSE): use, adapte e redistribua mantendo o aviso de copyright.
