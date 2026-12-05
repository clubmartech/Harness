# Agents — agentes de execução automática

Um **agente** é um executor: recebe um objetivo, tem um conjunto restrito de ferramentas e roda um ciclo até entregar. Diferente de uma skill, que só ensina.

## Skill ou agente?

| Situação | Use |
| --- | --- |
| "Faça X do jeito do projeto" — conhecimento, formato, regra | **Skill** |
| "Vá lá, execute e me traga o resultado" — trabalho isolado e repetitivo | **Agente** |
| Tarefa longa que sujaria a conversa principal (varredura, auditoria em lote) | **Agente** |
| Precisa de ferramenta perigosa (publicar, apagar, gastar) | **Nenhum dos dois sem passar por [`../roles/01-guardrails.md`](../roles/01-guardrails.md)** |

Na dúvida: comece skill. Vire agente quando a tarefa for chata de supervisionar.

## Catálogo

| Agente | O que faz | Ferramentas | Status |
| --- | --- | --- | --- |
| [`revisor-editorial`](revisor-editorial.md) | Audita um texto contra o padrão editorial do projeto e devolve lista de correções | leitura + busca (somente leitura) | ativo |
| [`verificador`](verificador.md) | O lado *checker* do maker/checker: recebe critério de pronto e resultado, roda a checagem ele mesmo e devolve APROVA / REPROVA / ESCALA com evidência — passo 6 de todo loop ([`../roles/07-engenharia-de-loop.md`](../roles/07-engenharia-de-loop.md)) | leitura + Bash só para checar (teste, `--dry-run`, `--validar`) | ativo |
| [`auditor-de-acervo`](auditor-de-acervo.md) | Roda `conferir-sync` (se ligado), `doctor.sh` e `catalogo.py --validar`, confirma cada alerta e devolve só quebras, atrasos e telemetria — sem sujar a conversa principal | Bash (só os três scripts) + leitura | ativo |
| [`pesquisador-de-mercado`](pesquisador-de-mercado.md) | Executa o roteiro de `pesquisa-de-mercado` (5 fases ou modo rápido) com fonte e data em cada número | leitura + busca na web | ativo |
| [`publicador-de-noticias`](publicador-de-noticias.md) | Roda o runbook `noticias-automacao` (CMS do projeto) até o **rascunho conferido** (pauta, duplicidade, texto, imagem, `dry_run`, `draft`) e devolve a lista para o humano publicar — a cadeia mais longa, fora do contexto principal | leitura + web + Bash restrito aos scripts do runbook; nunca `publish` | ativo |
| `geo-ai-visibility` · `geo-platform-analysis` · `geo-technical` · `geo-content` · `geo-schema` | Os 5 analistas paralelos que `geo-audit` dispara (citabilidade, plataformas de IA, técnico, E-E-A-T, schema) — escritos em português, só leitura do site analisado | leitura + WebFetch + escrita do relatório | ativos |

## Formato

Um agente é um `.md` com frontmatter, no mesmo padrão que o Claude Code lê em `.claude/agents/`:

```markdown
---
name: nome-kebab-case
description: Quando este agente deve ser acionado. Específico — é o que decide o roteamento.
tools: Read, Grep, Glob        # omitir = herda todas (evite)
model: sonnet                  # opcional
---

Instruções do agente, na segunda pessoa ("você é...", "seu trabalho é...").
Escopo, passos, critério de parada e formato exato da entrega.
```

Modelo pronto em [`_template/agente.md`](_template/agente.md).

O mesmo `.md` é a fonte dos dois runtimes: `install.sh` copia para `.claude/agents/` e
**converte** para `.codex/agents/*.toml` (o Codex lê TOML). Um espelho mantido à mão deriva e
passa a citar caminho aposentado — dois agentes com o mesmo nome. O `doctor.sh` compara os dois
byte a byte.

Fonte de agente **só vale se resolve em toda máquina**: cite caminho relativo à raiz do projeto.
Caminho que existe só no computador de uma pessoa (SSD externo, pasta pessoal) faz a leitura
obrigatória do agente falhar calada.

Arquivo que não é agente instalável vai para `_arquivo/` (crie a pasta se precisar), nunca para a
raiz: o `install.sh` e o `doctor.sh` varrem só `*.md` em `-maxdepth 1`, e o que sobra na raiz
some entre as rotinas sem ninguém notar.

## Regras não negociáveis

1. **Menor privilégio.** Declare `tools` explicitamente. Agente de leitura não recebe `Write`, `Edit` ou `Bash`.
2. **Critério de parada.** Todo agente precisa saber quando terminou — sem isso, ele inventa trabalho.
3. **Formato de saída fixo.** Diga exatamente o que devolver; o resultado do agente costuma alimentar outro passo.
4. **Ação externa passa por aprovação humana.** Publicar, enviar, apagar ou gastar nunca é automático. Ver [`../roles/03-execucao-e-automacao.md`](../roles/03-execucao-e-automacao.md).

## Agentes externos — confira antes de contar com eles

Agente de plugin ou de suíte externa (por exemplo os agentes `seo-*` de um plugin de SEO) só existe quando está **instalado e ativo** na
máquina. Plugin declarado em `settings.json` é intenção; instalado é outra coisa, e um plugin de
escopo *project* aparece como *disabled* quando a sessão está fora da pasta do projeto.

**Antes de contar com um agente externo, confira que ele responde.** `bash <scripts>/install.sh`
imprime o estado dos plugins desta máquina na seção "plugins externos". Registre a procedência de
cada suíte externa numa ficha `*-ORIGEM.md` ao lado das skills externas (licença, versão, data).

O clone de um marketplace continua útil como **leitura**: seus `.md` são bons exemplos de
frontmatter e de escopo de agente, mesmo sem estarem ativos.
