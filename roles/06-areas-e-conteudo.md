# Áreas e tipos de conteúdo — o que mora onde

A declaração legível por script está em [`../AREAS.exemplo.json`](../AREAS.exemplo.json) (`areas` no `harness.config.json`). Este documento é a mesma coisa em prosa, com o porquê. Quando os dois discordarem, **o JSON vence** — é ele que as rotinas leem. As áreas abaixo são um **exemplo** de projeto de conteúdo: troque pelas do seu.

## Por que este documento existe

O índice do projeto (`INDICE.md`) costuma descrever as áreas em prosa. Mas quem decide o que é área, na prática, é uma rotina — e rotina não lê prosa. Quando a lista de áreas vive só em código ou só em texto, uma pasta real (por exemplo, a trilha de auditoria de reorganizações) fica fora de toda checagem sem ninguém notar, e ponteiros válidos aparecem como quebrados porque o resolvedor desconhece o endereço atual de uma área.

É a mesma lição de [`../FONTE-DE-VERDADE.json`](../FONTE-DE-VERDADE.json): **nenhuma rotina lê prosa.** O que precisa ser conferido por máquina mora em JSON; a prosa explica.

## A regra da raiz

A raiz do projeto contém **apenas**: as áreas declaradas, o `INDICE.md`, os arquivos de instrução de IA que os runtimes só leem na raiz (`CLAUDE.md`, `AGENTS.md`) e os diretórios gerados (`.claude/`, `.agents/`, `.antigravity/`, `.codex/`). Pasta ou arquivo solto na raiz é defeito — o `doctor.sh` §4c acusa, nos dois sentidos: área declarada que sumiu do disco, e pasta no disco que ninguém declarou.

## As áreas (exemplo)

| Área | Guarda | Nunca entra |
| --- | --- | --- |
| `ia/` | A camada que opera sobre o acervo: skills, agentes, comandos, regras, contexto de negócio, fichas de conexão, scripts | Segredo. Código de produto. Acervo editorial |
| `ativos/` | Marca, design e mídia: logos, fontes, fotos, vídeos, apresentações | Código. Texto editorial |
| `conteudo/` | Produção editorial e pesquisa: canais, assuntos, palavras-chave, referências, materiais ricos | Código. Asset de marca |
| `gestao/` | Administrativo: CRM, domínio, ferramentas, documentos de operação | Dado pessoal de terceiro sem base legal. Código |
| `_manifestos/` | O registro datado de cada reorganização: uma pasta por data, CSV de movimentação | Qualquer coisa que não seja registro de movimentação |

**Sobre `_manifestos/`:** é a área mais barata e a que mais paga. Quando áreas inteiras somem numa operação feita no gerenciador de arquivos, sem manifesto não há como reconstituir o que foi para onde. **Reorganização sem manifesto é perda esperando acontecer.**

## Código de produto fora do projeto

Se o código de produto (apps, plugins, ferramentas) vive fora desta pasta — num repositório próprio ou em outro disco —, declare isso em `AREAS.json` e não o resolva por caminho relativo à raiz: um ponteiro para fora da raiz só funciona na máquina que tem o disco. Registre a cadeia de resolução (variável de ambiente → endereço local) onde as rotinas possam lê-la.

## Onde nasce cada tipo de conteúdo (exemplo)

| Chegou… | Vai para |
| --- | --- |
| Artigo, verbete, notícia, post de canal | `conteudo/canais/<canal>/` |
| Pesquisa, palavra-chave, material de referência | `conteudo/referencias/` |
| Imagem de capa, carrossel, infográfico publicado | `conteudo/imagens/` |
| Logo, fonte, design system, ícone, template de marca | `ativos/marca/` |
| Foto, vídeo, imagem gerada por IA | `ativos/midia/` |
| Contrato, comprovante, relatório de fornecedor, CRM | `gestao/` |
| Skill, agente, comando, regra, contexto de negócio | `ia/` |
| Script de manutenção da própria camada de IA | `ia/scripts/` |
| CSV de uma reorganização que você acabou de fazer | `_manifestos/<AAAA-MM-DD>/` |
| Chave, token, senha, service account | **Gerenciador de senhas ou cofre cifrado.** Nunca em arquivo daqui em claro — ver [`01-guardrails.md`](01-guardrails.md) |

Na dúvida entre duas áreas, pergunte **quem vai procurar isso e por quê**. Material que existe para virar publicação é conteúdo; material que existe para ser reusado como peça é ativo; material que existe para ensinar é do curso.

## Como mudar uma área

1. Edite `AREAS.json` (na primeira vez, copie de [`../AREAS.exemplo.json`](../AREAS.exemplo.json)) — é a fonte.
2. Atualize a prosa aqui e a tabela do `INDICE.md`.
3. `bash <scripts>/doctor.sh` — a seção 4c confere a declaração contra o disco.
4. Se a mudança moveu arquivo, **escreva o manifesto** em `_manifestos/<data>/`.

## Conecta com

| Quando o trabalho for… | Vá para |
| --- | --- |
| Achar ou guardar um arquivo específico | a skill `organizacao-do-acervo` |
| Saber quem é original e quem é cópia gerada | [`../FONTE-DE-VERDADE.json`](../FONTE-DE-VERDADE.json) |
| Segredo, acesso ou dado pessoal encontrado no acervo | [`01-guardrails.md`](01-guardrails.md) |
| Mapa navegável do projeto, com histórico | `INDICE.md`, na raiz |
