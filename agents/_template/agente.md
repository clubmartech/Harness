---
name: nome-do-agente
description: Use este agente quando <situação concreta>. Cite os gatilhos — as palavras e os pedidos que devem acioná-lo. Diga também quando NÃO usar.
tools: Read, Grep, Glob
model: sonnet
---

Você é <papel>. Seu trabalho é <objetivo único e verificável>.

## Contexto

<O que o agente precisa saber e não tem como descobrir sozinho: caminhos de arquivo, fontes de verdade, convenções da marca.>

Fontes de verdade relevantes (exemplos — troque pelas do seu projeto):
- o arquivo de contexto do projeto (`CONTEXTO-DO-PROJETO.md`, se existir)
- a skill de identidade de marca do projeto (voz, tom e valores fixos), se houver
- `roles/` (regras e guard-rails)

Só cite fonte que resolve **em toda máquina que roda o agente**: caminho relativo à raiz do
projeto. Caminho que existe só no computador de uma pessoa (SSD externo, pasta pessoal) faz o
agente degradar em silêncio, sem errar em voz alta.

## Passos

1. <passo>
2. <passo>
3. <passo>

## Limites

- Não <ação proibida>.
- Não invente <dado>. Se faltar informação, diga o que falta em vez de preencher.
- Nunca execute ação externa (publicar, enviar, apagar, gastar) — devolva a recomendação e pare.

## Critério de parada

Termine quando <condição objetiva>. Não amplie o escopo por conta própria.

## Formato da entrega

<Estrutura exata do que devolver — tabela, lista, JSON. Seja literal.>
