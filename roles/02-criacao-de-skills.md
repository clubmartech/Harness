# Criação de skills e agentes

## Quando vale criar

Crie quando a resposta for sim para as três:

1. A tarefa vai se repetir?
2. Existe um jeito *certo* de fazer que o assistente não adivinha sozinho (caminho de arquivo, formato, regra da marca, bug conhecido)?
3. Explicar isso de novo na conversa custaria mais do que escrever uma vez?

Se for pedido único, não crie skill — resolva e siga.

## Onde criar

| Tipo | Caminho (padrão do `harness.config.json`) |
| --- | --- |
| Skill própria | `ia/skills/proprias/<nome>/SKILL.md` |
| Skill de terceiro | `ia/skills/externas/<origem>-<nome>/` + ficha `<origem>-<nome>-ORIGEM.md` (procedência, licença, versão, data) |
| Agente | `ia/agents/<nome>.md` |

Nome em `kebab-case`, sem acento, **sem nome de marca**: a skill descreve uma habilidade, não um cliente. O `SKILL.md` é agnóstico — sem caminho de acervo, sem nome de projeto, sem referência de origem ou crédito; tudo que só vale para este projeto (caminhos, números medidos, decisões, bugs conhecidos) vive em `references/contexto-do-projeto.md`. Sub-skill é `references/`, nunca pasta aninhada com `SKILL.md` próprio.

## A `description` é o roteador

É por ela que o assistente decide carregar (ou não) a skill. Regras:

- Diga **o que faz** e **quando usar**, na mesma frase.
- Inclua os **gatilhos**: as palavras que o usuário provavelmente vai dizer. "esses posts estão sem capa", "faz uma peça sobre X".
- Inclua o **antigatilho** quando houver skill vizinha: "NÃO use para X — isso é a skill `outra-skill`".
- Escreva na terceira pessoa, descrevendo a skill.
- Limite: `teto_description` do `harness.config.json` (padrão 700 caracteres); a spec Agent Skills admite 1024.

Descrição genérica = skill que nunca dispara. É o erro mais comum.

## Estrutura do corpo

```
ia/skills/proprias/<nome>/
├── SKILL.md          # o essencial — cabe na cabeça de quem lê uma vez
├── references/       # documentação longa, carregada sob demanda
├── scripts/          # código executável, com exemplo de chamada
└── assets/           # templates, fontes, imagens de apoio
```

`SKILL.md` é o resumo operável. Tudo que for longo vira arquivo em `references/` **linkado** do SKILL.md — o assistente abre só quando precisar.

### Dividir em `references/`, não em sub-skills

A conta que decide isso:

| O que carrega | Quando | Custo |
| --- | --- | --- |
| A `description` de **cada** skill instalada | **toda sessão**, sempre | cresce a cada skill nova |
| O corpo do `SKILL.md` | só quando a skill dispara | um por vez |
| Um arquivo de `references/` | só quando o corpo manda abrir | sob demanda |

O número da primeira linha é **medido**, não estimado: `python3 <scripts>/catalogo.py --gerar` recalcula e escreve no catálogo gerado (`catalogo_gerado` no config). É o custo que sobe a cada skill nova.

Então **criar sub-skill para reduzir contexto piora o contexto**: multiplica descrição e faz o modelo escolher entre mais opções parecidas. Dividir o corpo em `references/` mantém uma descrição só e carrega apenas o caso em uso.

**Quando dividir:** corpo acima de ~8KB **e** três ou mais casos independentes e mutuamente exclusivos — não por número de linhas. Quem divide coloca no corpo um **índice de referências**: uma tabela "se a pergunta é X, abra Y".

**Quando criar skill nova:** quando o **gatilho** é distinto — palavras diferentes, momento diferente do trabalho. Nunca porque o documento ficou longo.

Skill que é índice por natureza (o roteador `roteador-de-skills`) **não se divide**: índice se lê inteiro.

### Skill de produção × habilidade transferível

Se o projeto usa um sistema próprio de produção por canal (e-mail, post, artigo, verbete, relatório) com formato e roteamento seus, as skills de **canal ou de peça** nascem nele; as **transferíveis** (SEO, CMS, dados, infraestrutura, pensamento crítico, organização do acervo) nascem em `ia/skills/proprias/`, agnósticas, com `references/contexto-do-projeto.md`. A skill de produção **não duplica** a transferível: cita-a pelo id em crase na seção de processo. Agente de produção (redator, editor, analista) fica com o sistema de produção; agente executor com ferramentas (publicador, verificador) fica em `ia/agents/`. Sem sistema de produção separado, tudo nasce em `ia/skills/proprias/`.

## O que faz uma skill boa

- **Começa pelo porquê.** Uma ou duas frases de contexto que o modelo não tem.
- **Aponta o caminho exato dos arquivos.** Nada de "procure na pasta de assets".
- **Documenta o bug conhecido.** As regras que só existem porque alguém já errou são as mais valiosas.
- **Usa tabela para decisão.** "Se o formato é X, o tamanho é Y, a referência é Z."
- **Manda usar o script base, não escrever do zero.** Se existe código pronto, o assistente precisa saber antes de reinventar.
- **Linka a regra de guard-rail** que a restringe.
- **Termina com um bloco "Conecta com"** — tabela de "quando o trabalho for X, vá para a skill Y". É o que faz o conjunto funcionar como sistema em vez de lista solta, e é complementado pelos contratos gerados das skills próprias.

## O que estraga uma skill

- Descrever de novo o que o modelo já sabe fazer (markdown, HTML, boas práticas genéricas).
- Instrução vaga: "mantenha a qualidade", "siga o tom da marca" sem dizer qual é.
- Duplicar conteúdo que já vive em outro arquivo — linke.
- Crescer sem fim. Passou de ~8KB com três casos separáveis, quebre em `references/` com índice — e **não** em sub-skills (ver acima).

## Publicar e verificar

```bash
bash <scripts>/install.sh                  # replica para .claude/, .agents/, .antigravity/
python3 <scripts>/catalogo.py --gerar      # regenera o inventário medido
bash <scripts>/doctor.sh                   # frontmatter, caminhos citados, divergência
```

Os contratos de entrada, saída, referências e relações (opcionais) ficam em `interfaces.json` (`contratos_skills` no config). `python3 <scripts>/interfaces.py --validar --gerar` confere cobertura, gera o índice e as referências das próprias; o instalador aplica adaptações aos runtimes preservando fornecedores.

Depois, atualize o catálogo em `ia/skills/README.md` ou `ia/agents/README.md`. Skill fora do catálogo é skill invisível.

**Todo caminho citado tem que existir** — o doctor confere na seção 3c. Em prosa, caminho entre crases é relativo à raiz do projeto; link markdown é relativo ao próprio arquivo. Skill que manda abrir caminho errado não faz o assistente parar; faz ele improvisar.

**Skill nova nasce citada.** Se nenhuma outra skill, regra ou cadeia de trabalho a menciona pelo id, ela aparece como órfã no inventário: cobra `description` em toda sessão e nada leva a ela. Ou entra numa cadeia, ou não deveria existir.

## Manutenção

Quando uma regra muda no mundo real (o site mudou de tema, o modelo de imagem mudou de nome), a skill que a documenta muda no mesmo dia. Skill desatualizada é pior que skill inexistente — ela é seguida com confiança.
