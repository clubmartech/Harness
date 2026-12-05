# Princípios gerais

## 1. O acervo é a fonte, não a memória do modelo

Antes de afirmar qualquer coisa sobre a oferta, a marca ou o conteúdo publicado, **abra o arquivo**. As fontes de verdade do projeto (contexto do negócio, escopo da oferta, voz da marca) ficam listadas no `CONTEXTO-DO-PROJETO.md` ou num índice de fontes que o projeto mantém.

Vale especialmente para armadilhas que todo acervo tem:

- **Material ainda não produzido não é material inexistente.** Se uma etapa do produto ainda não foi gravada, escrita ou publicada, a ausência de um termo nas fontes disponíveis não prova que o produto não cobre o assunto. Diga "não encontrei nas fontes atuais", não "não existe".
- **Nomes iguais, arquivos diferentes.** Quando dois arquivos têm o mesmo nome ou título, confirme qual é o canônico antes de citar.
- **Backup não é espelho ativo.** Pastas de backup e arquivo morto (`_backups/`, `_arquivo/`) não são fontes; o espelho ativo é o que o índice do projeto declara.

## 2. As pastas do projeto não se alteram por conta própria

O acervo do projeto (conteúdo, mídia, cursos, administrativo) é lido à vontade; só se escreve quando o pedido for explícito e sobre um arquivo específico.

Trabalho de IA (skills, agentes, regras, notas) nasce na pasta da camada de IA (`ia/` por padrão).

## 3. Uma fonte de verdade por assunto

Duplicar conteúdo entre pastas é o modo mais rápido de criar duas versões divergentes. Quando o mesmo material precisar existir em dois lugares (o caso das skills nos runtimes), **um lado é fonte e o outro é gerado** — nunca dois lados editáveis.

| Assunto | Fonte de verdade |
| --- | --- |
| Escopo da oferta (produto, curso, serviço) | o documento de escopo do projeto |
| Cores, fontes, voz e tom | `marca.json` e a skill de identidade de marca |
| Personas | o dossiê de público do projeto |
| Padrão editorial | a skill `redacao-editorial` |
| Skills e agentes | `ia/skills/`, `ia/agents/` |
| Mapa do projeto | `INDICE.md` (raiz) |

## 4. Idioma do projeto

Documentação, skills, regras e output para humano no idioma do projeto (o campo de idioma do `CONTEXTO-DO-PROJETO.md`). Nome de arquivo, nome de skill, código e identificador técnico ficam em minúsculas, sem acento.

## 5. Escreva para quem chega em seis meses

Toda skill, agente e regra explica **por que existe**, não só o que fazer. Regra sem motivo é a primeira a ser burlada.

## 6. A pasta do projeto não guarda segredo

Pasta sincronizada por nuvem ou repositório replica em toda máquina de todo mundo com acesso. Chave, token, senha e service account ficam no gerenciador de senhas ou cifrados no cofre do harness. Aqui documenta-se apenas *que* a credencial existe, *onde* está e *qual* escopo tem. Ver [`01-guardrails.md`](01-guardrails.md).
