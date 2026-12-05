#!/usr/bin/env python3
"""Converte um agente de <fonte_agentes>/<nome>.md no TOML que o Codex lê.

Por que existe: até 2026-09-21 o espelho `.codex/agents/*.toml` era mantido à mão.
Nenhum script o gerava e nenhum script o conferia, então ele derivou — o TOML ainda
citava `Assets/Código/Carrossel/SKILL.md`, caminho aposentado em 2026-09-06, enquanto
o `.md` já apontava para outro lugar. Dois runtimes, dois agentes diferentes com o
mesmo nome. Isso violava o Princípio 3 (`roles/00-principios-gerais.md`) justamente
onde custa mais: na instrução que o agente obedece.

A saída é DETERMINÍSTICA — sem data, sem caminho absoluto, sem ordem de dicionário.
É isso que permite ao `doctor.sh` comparar o disco com o esperado e acusar divergência.

Uso:
    python3 <scripts>/agente-para-toml.py ia/agents/revisor.md   # imprime
"""

import sys

sys.dont_write_bytecode = True  # roda de dentro do projeto; não sujar com __pycache__

import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import harness_config

CFG = harness_config.carregar()


def frontmatter_e_corpo(texto):
    """Separa o frontmatter YAML do corpo. Aceita `>-`, `|` e continuação indentada,
    que é como as descrições longas são escritas aqui."""
    linhas = texto.split("\n")
    if not linhas or linhas[0].strip() != "---":
        raise SystemExit("sem frontmatter: a primeira linha precisa ser ---")

    fim = None
    for i, linha in enumerate(linhas[1:], start=1):
        if linha.strip() == "---":
            fim = i
            break
    if fim is None:
        raise SystemExit("frontmatter não fechado")

    campos, chave, partes = {}, None, []

    def fechar():
        if chave is not None:
            campos[chave] = " ".join(p for p in partes if p).strip()

    for linha in linhas[1:fim]:
        if linha[:1] not in (" ", "\t") and ":" in linha:
            fechar()
            chave, _, valor = linha.partition(":")
            chave = chave.strip()
            valor = valor.strip()
            partes = [] if valor in (">", ">-", "|", "|-", "") else [valor]
        elif chave is not None:
            partes.append(linha.strip())
    fechar()

    for k, v in list(campos.items()):
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            campos[k] = v[1:-1]

    return campos, "\n".join(linhas[fim + 1:]).strip("\n")


def basico(s):
    """String TOML básica de uma linha."""
    s = s.replace("\\", "\\\\").replace('"', '\\"')
    s = s.replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")
    return '"' + s + '"'


def multilinha(s):
    """String TOML básica multilinha. O \\n logo após a abertura é descartado pelo
    TOML, então o corpo começa na linha seguinte — igual ao espelho antigo."""
    s = s.replace("\\", "\\\\")
    s = s.replace('"""', '\\"\\"\\"')
    if s.endswith('"'):
        s = s[:-1] + '\\"'
    return '"""\n' + s + '\n"""'


def converter(caminho_md):
    p = pathlib.Path(caminho_md)
    campos, corpo = frontmatter_e_corpo(p.read_text(encoding="utf-8"))

    for obrigatorio in ("name", "description"):
        if not campos.get(obrigatorio):
            raise SystemExit(f"{p.name}: frontmatter sem '{obrigatorio}'")

    # `tools` não é executável aqui — o Codex tem o modelo de permissão dele. Vai como
    # comentário para que quem lê o TOML saiba o privilégio que a fonte declarou, em vez
    # de supor que o agente pode tudo.
    tools = campos.get("tools", "").strip()
    modelo = campos.get("model", "").strip()

    cabecalho = [
        f"# GERADO a partir de {CFG.rel('fonte_agentes')}/{p.name} por {CFG.rel('scripts')}/install.sh.",
        "# Não edite aqui — a edição some na próxima execução. Em conflito, a fonte vence",
        f"# ({CFG.rel('fonte_de_verdade')}). O doctor.sh acusa divergência entre os dois.",
    ]
    if tools:
        cabecalho.append(f"# Privilégio declarado na fonte: tools = {tools}")
    if modelo:
        cabecalho.append(f"# Modelo declarado na fonte: {modelo}")

    return "\n".join(cabecalho) + "\n" + "\n".join([
        f"name = {basico(campos['name'])}",
        f"description = {basico(campos['description'])}",
        f"developer_instructions = {multilinha(corpo)}",
    ]) + "\n"


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("uso: agente-para-toml.py <ia/agents/nome.md>")
    sys.stdout.write(converter(sys.argv[1]))
