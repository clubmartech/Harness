---
description: Abre uma isca digital (material rico em troca de contato) — escolhe pela origem de tráfego, pesquisa com fonte e escreve o material como pacote local; para na revisão humana, sem tocar o site
argument-hint: <tema ou página de origem> [checklist|planilha|guia]
allowed-tools: Bash, Read, Grep, Glob, Write, Edit, WebSearch, WebFetch
---

Abra a isca pedida seguindo a skill `funil-isca-digital`, etapas 0 e 1. Leia antes o
`references/contexto-do-projeto.md` da skill. `<iscas>` é a pasta de iscas do projeto
(`iscas/` na raiz, ou o que o contexto do projeto indicar).

Pedido: $ARGUMENTS

1. **Escolha (etapa 0).** Identifique a página de origem do tráfego (ferramenta, verbete ou artigo) e o
   público (campo de públicos do contexto do projeto). Se o pedido trouxe só um tema, proponha a origem com o
   dado disponível e declare a suposição. Monte o briefing de sete linhas.
2. **Duplicidade.** Procure no site e em `<iscas>/` se já existe isca sobre o tema.
3. **Pesquisa.** Fonte que dá para abrir, com data e escopo. Sem fonte, `[NECESSITA FONTE]` ou corte.
4. **Material.** Escreva na voz da marca e na estrutura de material rico do projeto (skill de identidade e
   guia visual, se houver). Passe o catálogo de sinais de texto de IA e o validador de conteúdo da skill
   `redacao-editorial` no que couber.
5. **Pacote.** Salve em `<iscas>/<slug>/`: `conteudo.html`, `meta.json` (slug,
   título, público, origem, formato, ponte, fontes), `fontes.md` e `manifesto.md` com status `rascunho`.
6. **Pare.** Não crie nada no CMS, não gere UTM, não monte formulário.

Entregue: briefing, caminho do pacote, fontes usadas, achados do validador, o que ficou como
`[NECESSITA FONTE]` e a pergunta "Aprova o material para `/montar-funil <slug>`?".
