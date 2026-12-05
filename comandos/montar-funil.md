---
description: Monta o funil de uma isca já aprovada — entrega, página de captura, formulário com consentimento, obrigado, e-mail e UTMs — tudo como rascunho no site, sem publicar nem ativar automação
argument-hint: <slug da isca aprovada>
allowed-tools: Bash, Read, Grep, Glob, Write, Edit
---

Monte o funil da isca seguindo a skill `funil-isca-digital`, etapa 2. Leia antes o
`references/contexto-do-projeto.md` da skill. `<iscas>` é a pasta de iscas do projeto.

Isca: $ARGUMENTS

1. **Portão.** Confirme no `manifesto.md` de `<iscas>/<slug>/` e nesta conversa
   que o material foi aprovado por humano. Sem aprovação, pare e diga o que falta.
2. **Base legal.** Confira se a base legal de e-mail, a retenção e o consentimento estão escritos
   conforme a lei de privacidade da jurisdição do projeto (skill `governanca-e-privacidade`). Se não estiverem,
   monte a isca **aberta** (sem formulário) e registre a pendência; não monte formulário que grava e-mail.
3. **Entrega.** Gere o arquivo final no estilo de materiais ricos do projeto e crie o registro de download
   no CMS em **rascunho** (`dry_run` antes).
4. **Página de captura.** Copy pela skill `redator-lp`; página em **rascunho** com os componentes nativos do
   construtor de páginas do projeto. Formulário com nome, e-mail e consentimento em caixa não marcada.
5. **Obrigado.** Página em rascunho com a entrega e a ponte para a oferta.
6. **E-mail.** Copy pela skill `redator-email`. Fluxo na ferramenta de automação **desativado**, webhook com
   segredo, sem execução real.
7. **UTMs.** Gere pelo `utm.py` do harness para cada gatilho (popup, CTA da ferramenta, caixa do verbete) e
   registre.
8. **Confira.** Print da página renderizada em desktop e celular. Atualize o `manifesto.md` com IDs,
   URLs de prévia e pendências.

Não publique, não ative o fluxo, não ligue o popup. Entregue a lista do que está em rascunho, os IDs,
as prévias, as pendências e a pergunta "Publico e ativo?". Esses dois passos são do humano.
