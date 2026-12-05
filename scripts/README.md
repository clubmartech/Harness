# scripts — o harness da camada de IA

Hooks do Claude Code, instalador que replica skills e agentes para vários runtimes, doctor e catálogo,
motor de loops (portão, estado, diário, disjuntor), avaliação do harness e cofre de segredos. Nada aqui
é específico de uma empresa: todo caminho vem de `harness.config.json`.

## Configuração

O harness lê **`harness.config.json`** (na pasta acima de `scripts/`, ou no caminho da variável
`HARNESS_CONFIG`). Chave omitida volta ao padrão; chave começada por `_` é comentário. Todo caminho é
relativo à raiz do projeto. Código compartilhado: [`harness_config.py`](harness_config.py)
(`--get <chave>`, `--json`, `--raiz`, `--sh` para o shell).

**Raiz do projeto**, em ordem: `PROJETO_RAIZ` → `CLAUDE_PROJECT_DIR` → a pasta acima da pasta `ia/` onde os scripts estão (layout padrão `<raiz>/ia/scripts/`) → o diretório atual.

| Chave | Padrão | O que é |
| --- | --- | --- |
| `ai_dir` | `ia` | pasta da camada de IA (varrida pelo catálogo e pelo doctor) |
| `scripts` | `ia/scripts` | onde estes scripts moram |
| `skills` | `ia/skills` | pasta-mãe das skills (README, catálogo gerado, contratos) |
| `fonte_skills` | `ia/skills/proprias` | skills próprias (canônico, editável) |
| `fonte_externas` | `ia/skills/externas` | skills de terceiros (canônico, não se edita) |
| `fonte_agentes` | `ia/agents` | agentes `.md` (fonte dos runtimes Claude e Codex) |
| `fonte_comandos` | `ia/comandos` | comandos de barra |
| `fonte_roles` | `ia/roles` | regras e guard-rails |
| `fonte_loops` | `ia/loops` | estado e diário dos loops, `_avaliacao/` |
| `registro_loops` | `ia/loops/REGISTRO.json` | registro dos loops |
| `fonte_de_verdade` | `ia/FONTE-DE-VERDADE.json` | quem é canônico e quem é gerado |
| `areas` | `ia/AREAS.json` | áreas da raiz (opcional) |
| `contratos_skills` | `ia/skills/interfaces.json` | contratos entre skills (opcional) |
| `estado_skills` | `ia/skills/_estado.tsv` | firme × prova por skill, com data de revisão (opcional) |
| `disparos` | `ia/skills/_disparos.jsonl` | telemetria de disparo (escrita pelo hook `registrar-disparo.sh`) |
| `catalogo_gerado` / `interfaces_md` | `ia/skills/CATALOGO-GERADO.md` / `ia/skills/INTERFACES.md` | arquivos gerados |
| `propostas` | `ia/propostas` | fila de propostas e patches (`propostas.py`) |
| `cofre_dir` | `ia/cofre` | cofre de segredos cifrados (`cofre.py`) |
| `indice`, `contexto_projeto` | `INDICE.md`, `CONTEXTO-DO-PROJETO.md` | arquivos de raiz |
| `prefixo_proprias` | `""` | prefixo obrigatório de nome das skills próprias (vazio desliga) |
| `teto_description` | `700` | teto de caracteres da `description` |
| `runtimes.skills` | `.claude/skills`, `.agents/skills`, `.antigravity/skills` | alvos das skills |
| `runtimes.agentes_md` / `agentes_toml` / `comandos` | `.claude/agents` / `.codex/agents` / `.claude/commands` | alvos de agentes e comandos |
| `sincronizacao.ativa` | `false` | liga a guarda opcional de nuvem (`conferir-sync.sh`); também `HARNESS_SYNC=1` |
| `sincronizacao.remote` / `metodo` / `teto_s` | `""` / `rclone` / `60` | remote do rclone (ou `HARNESS_RCLONE`), método e teto de tempo |
| `agendamento.prefixo` | `harness` | prefixo de rótulos, apps, logs e cache dos agendamentos |

### Variáveis de ambiente

| Variável | Para quê |
| --- | --- |
| `PROJETO_RAIZ` | raiz do projeto (substitui a busca por layout) |
| `HARNESS_CONFIG` | caminho de outro `harness.config.json` |
| `KEYCHAIN_PREFIXO` | prefixo do item no Keychain do macOS usado pelo cofre; padrão `skills` (item `skills-cofre-chave`) |
| `COFRE_DIR`, `COFRE_CHAVE` | pasta do cofre (sobrepõe `cofre_dir`); chave mestra onde não há Keychain (testes) |
| `HARNESS_SYNC`, `HARNESS_RCLONE`, `HARNESS_TETO` | guarda de nuvem: liga/desliga, remote e teto de tempo |
| `HARNESS_VARRER_EXTRA` | pastas extras (separadas por `:`) para `doctor.sh --segredos-tudo` |
| `UTM_REGISTRO`, `UTM_BIBLIOTECA_FONTE` | registro de campanhas (CSV) e arquivo-fonte da biblioteca de UTM, para `utm.py` |
| `CHECAGEM_CRIPTO_BASE` | linha de base alternativa para `checagem-cripto.py` |
| `SEM_GUARDA=1` | `install.sh` pula a guarda de nuvem (uso por hook de ressincronização) |

## Os scripts

| Script | O que faz |
| --- | --- |
| [`harness_config.py`](harness_config.py) | lê o `harness.config.json`; usado por todos os outros |
| [`install.sh`](install.sh) | replica skills, agentes (Markdown e TOML) e comandos para os runtimes; marca cada alvo como gerado; manda órfãos para a Lixeira; `--dry-run`, `--rehidratar` |
| [`doctor.sh`](doctor.sh) | audita estrutura, frontmatter, agentes, comandos, caminhos citados, catálogo, divergência fonte × runtimes, fonte de verdade, áreas, loops, propostas, hooks, cofre, UTM e segredos esquecidos (`--segredos`, `--segredos-tudo`) |
| [`catalogo.py`](catalogo.py) | `--validar` confere todo caminho citado, o estado das skills e a telemetria; `--gerar` escreve o inventário com peso, tokens e grafo de citação |
| [`sonda_caminhos.py`](sonda_caminhos.py) | consulta metadados em processo isolado com limite de tempo (volume sincronizado lento é inconclusivo, não ausência) |
| [`conferir-sync.sh`](conferir-sync.sh) | **opcional, desligada por padrão.** Em pasta sincronizada por nuvem, compara o inventário do disco com o do remote (rclone) antes de instalar ou auditar |
| [`interfaces.py`](interfaces.py) | contratos entre skills (opcional): valida cobertura, gera `INTERFACES.md` e `references/interface.md`, aplica adaptações aos runtimes |
| [`sincronizar-skill.py`](sincronizar-skill.py) | regenera uma skill própria isoladamente e verifica paridade |
| [`agente-para-toml.py`](agente-para-toml.py) | converte um agente `.md` no TOML que o Codex lê |
| [`registrar-disparo.sh`](registrar-disparo.sh) | hook `PreToolUse` (matcher `Skill`): grava cada skill invocada |
| [`sugerir-rota.py`](sugerir-rota.py) | hook `UserPromptSubmit`: sugere a skill provável a partir das frases da `description` das próprias |
| [`guard-gerado.sh`](guard-gerado.sh) | hook `PreToolUse` (`Write\|Edit`): recusa escrita em pasta com `_GERADO-NAO-EDITAR.txt` |
| [`guard-rm.sh`](guard-rm.sh) | hook `PreToolUse` (`Bash`): recusa `rm` dentro do projeto; o descarte vai para `~/.Trash` |
| [`guard-cofre.sh`](guard-cofre.sh) | hook `PreToolUse` (`Bash`): impede o agente de imprimir segredo do cofre |
| [`hooks.py`](hooks.py) | inventário e validação dos hooks (órfão, script frio, aspas, evento, duplicado, guard sem registro) |
| [`loops.py`](loops.py) | motor dos loops: `--validar`, `--status`, `--contexto`, `--checar`, `--registrar`, `--rearmar`, `--pausar`, `--retomar` |
| [`propostas.py`](propostas.py) | fila de patches com aprovação humana: `propor`, `listar`, `diff`, `aprovar`, `rejeitar`, `reverter`, `--validar`, `--contexto` |
| [`avaliar-harness.py`](avaliar-harness.py) | avaliação do harness (`../loops/_avaliacao/`): `baseline`, `listar`, `validar`, `preparar`, `checar`, `registrar` |
| [`cofre.py`](cofre.py) | cofre de segredos cifrados (AES-256 + HMAC, chave mestra no Keychain): `init`, `set`, `run`, `list`, `verificar`; os subcomandos que imprimem segredo são do usuário |
| [`vigia.sh`](vigia.sh) · [`agendar-vigia.sh`](agendar-vigia.sh) | roda o doctor sem ninguém pedir e avisa só com problema; agenda no `launchd` (macOS) |
| [`checagem-cripto.py`](checagem-cripto.py) · [`agendar-checagem-cripto.sh`](agendar-checagem-cripto.sh) | mede troca de chaves pós-quântica (TLS, SSH) e versões contra uma linha de base; modelo em `../loops/_modelo/` |
| [`utm.py`](utm.py) | padrão de UTM (skill `padrao-de-utm`): `gerar`, `validar`, `canal`, `sincronizar`, `verificar` |
| [`caminhos-ausentes.txt`](caminhos-ausentes.txt) | caminhos citados de propósito sem existir, cada um com o motivo |
| `test-*.py` | regressões (`python3 test-<nome>.py`) |

Compatíveis com o `bash 3.2` do macOS; dependem só de `find`, `rsync`, `awk` e `python3` (biblioteca padrão).

```bash
bash <scripts>/install.sh --dry-run   # simula, não escreve nada
bash <scripts>/install.sh             # instala
bash <scripts>/doctor.sh              # audita a camada inteira
python3 <scripts>/catalogo.py --gerar # regenera o inventário
```

## Instalação em um projeto

1. Copie a pasta do harness para `<projeto>/ia/` (o `harness.config.json` fica em `<projeto>/ia/`).
2. Crie `ia/skills/proprias/` e `ia/skills/externas/` com as suas skills; ajuste `harness.config.json` se quiser outros caminhos.
3. Copie os hooks de `ia/settings.hooks.json` para `.claude/settings.json` (e, se usar o Codex, `.codex/hooks.json`).
4. `bash ia/scripts/install.sh && python3 ia/scripts/catalogo.py --gerar && bash ia/scripts/doctor.sh`.

## Por que existe uma etapa de instalação

Cada assistente lê skills do seu próprio diretório: Claude Code em `.claude/skills/`, outros em `.agents/skills/` e `.antigravity/skills/`. Sem o script, a mesma skill precisaria ser escrita e mantida várias vezes. A pasta da camada de IA é a fonte; os diretórios dos runtimes são cópias geradas. `install.sh` roda `rsync --delete` **por skill**: sincroniza cada uma da fonte, sem tocar no que não veio dela. O marcador `_GERADO-NAO-EDITAR.txt` fica na **raiz** do alvo, não dentro de cada skill — o `rsync --delete` apagaria um marcador posto lá dentro.

## Por que existe um marcador de fonte de verdade

Uma rotina de deduplicação que decide por semelhança de conteúdo pode manter uma réplica e descartar o canônico — e só se percebe dias depois, como entradas órfãs. O README já dizia em texto qual era a fonte; **nenhuma rotina lê texto.** Daí as três peças:

| Peça | Onde | Para quem |
| --- | --- | --- |
| A declaração | `FONTE-DE-VERDADE.json` | quem quer a lista de canônicos e gerados e a regra |
| A autoidentificação | `_GERADO-NAO-EDITAR.txt` na raiz de cada gerado | a rotina que comparou duas cópias — acha o marcador dentro da própria cópia |
| A checagem | seção `4b` do `doctor.sh` | quem passa o pente depois |

Regra: **em conflito, deduplicação ou merge, o canônico vence.** O JSON decide — não a data de modificação, não o tamanho.

## O que o doctor checa

| Seção | Procura |
| --- | --- |
| 0. Disco × nuvem | a guarda opcional (`conferir-sync.sh`) |
| 1. Estrutura | as pastas da camada e seus `README.md` |
| 2. Skills | `SKILL.md`, `name` batendo com a pasta, `description` com corpo e teto, catálogo, **nenhum caminho `/Users/...` fixo** |
| 3. Agentes e comandos | `name`, `description`, `tools` declarado (menor privilégio), catálogo, espelho TOML, colisão comando × skill |
| 3c. Caminhos e catálogo | todo caminho citado existe; o catálogo gerado não está atrasado |
| 4. Divergência | cada skill instalada bate byte a byte com a fonte; skill no runtime sem fonte |
| 4b / 4c | fonte de verdade e áreas declaradas × disco |
| 4d / 4d2 / 4e | loops, patches propostos, hooks |
| 5. Segredos | `.env`, service account e recovery codes em caminho sincronizado (`--segredos`) |
| 7 / 8 | cofre de segredos; padrão de UTM (se a skill existir) |

## Por que checar caminho citado

Skill errada é seguida com confiança: se o corpo manda abrir um arquivo que não existe, o assistente não para — ele improvisa. O defeito é invisível de outra forma. Entre crases, o caminho é relativo à raiz do projeto e só é conferido se começar por uma área declarada (ou pela pasta da camada de IA); em link markdown, é relativo ao próprio arquivo. Nome de arquivo solto em prosa (`INDICE.md`) é *nome*, não caminho. Linha de citação (`> `) é exemplo do padrão e não se confere. Exceções deliberadas ficam em `caminhos-ausentes.txt`, cada uma com o motivo.

## Por que existe data de revisão

Cada skill nova cobra `description` em **toda** sessão. Sem data, nada nunca sai — a base só cresce. O `_estado.tsv` (opcional) separa as que o trabalho real exige (`firme`) das que nasceram por cobertura de tema (`prova`). Na data marcada, a skill em prova tem duas saídas: **firmar**, se foi usada em trabalho real, ou **aposentar**. Adiar sem decidir é o que o arquivo existe para impedir — o `doctor.sh` acusa a linha quando a data vence. Quem traz a evidência de uso é o `negocio-loop`; quem decide é o usuário (`../roles/05-loop-de-aprendizado.md`).

## Por que existe um vigia

Uma checagem que só roda quando alguém a chama não protege nada. O `agendar-vigia.sh` instala o `vigia.sh` no `launchd` (toda segunda, 9h; `--status`, `--remover`). **`launchd`, não `/schedule`:** agendamento que lê arquivo desta máquina tem de rodar nesta máquina. O `plist` fica em `~/Library/LaunchAgents/`, fora do projeto, porque contém caminho absoluto. O vigia **só notifica quando há problema** — silêncio é o estado normal.

## Por que o catálogo é gerado, e não escrito

O `CATALOGO-GERADO.md` mede o que ninguém estima de cabeça: quanto cada skill custa e **quem leva a ela**. Skill de domínio com **zero** citações é órfã: cobra `description` em toda sessão e nenhuma cadeia de trabalho a alcança. O grafo é **derivado do texto** (a convenção "Conecta com" nomeia as skills pelo id), não declarado em frontmatter: campo declarado envelhece e passa a mentir; grafo derivado não consegue. Regenere ao criar, remover ou renomear skill.

### Varredura de segredos em duas passadas

Em pasta sincronizada por nuvem, árvores não materializadas fazem o `find` ficar parado em I/O; o índice do Spotlight (`mdfind`) responde rápido e alcança até o que o `find` não atravessa, mas não indexa dotfile. Daí o desenho: **índice para o que é visível** (chave, service account, recovery code, `.pem`, `.p12`) e **`find` para dotfile**, área por área, com teto de tempo; quando uma área estoura, o script desce um nível e o que sobra sai nomeado como `NÃO COBERTO`. Duas armadilhas: `mdfind -name` casa pedaço do nome (cada termo vem com o glob real ao lado), e nome com acento vem em NFD no macOS. `--segredos` é rápido e escopado (raiz + pasta da camada de IA) e **não prova ausência**; `--segredos-tudo` é a única que pode dizer "não há outros", e diz o que não cobriu.

⚠️ **Não edite um script enquanto ele está rodando.** O bash lê o arquivo em pedaços: uma edição no meio da execução quebra o processo com erro de sintaxe numa linha que já está correta em disco.

## Se editou direto no runtime

`doctor.sh` avisa na seção 4. Traga a mudança de volta para a fonte **antes** de rodar `install.sh`, senão ela se perde.

Para recuperar réplicas "dataless" de uma pasta sincronizada: `bash <scripts>/install.sh --dry-run --rehidratar` e depois a mesma chamada sem simulação. O gerador monta apenas as skills afetadas em pasta nova, preserva a réplica anterior e faz a troca por rename, sem ler o stub retido.
