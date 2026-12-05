#!/bin/bash
# PreToolUse (Bash e terminal do app): impede que o agente tire segredo do cofre para o chat.
#
# O agente USA o segredo por `cofre.py run` (valor só no ambiente do comando, saída com o valor e suas
# formas codificadas trocados por ***). O que imprime o valor em claro é do USUÁRIO:
#   cofre.py get · chave-exportar · chave-importar · rotacionar-chave · run --sem-redacao ·
#   leitura da chave no Keychain · definir COFRE_CHAVE.
#
# Camadas (uma auditoria de segurança mostrou 5 variações passando pela versão ingênua):
#   1. este hook — trava de conduta, para o erro honesto e o comando induzido por texto malicioso;
#   2. o próprio cofre.py — get/chave-*/rotacionar/--sem-redacao exigem clique em "Permitir" numa
#      janela do macOS, que o agente não responde pela linha de comando;
#   3. a cifra — a proteção do que está na pasta do projeto.
#
# Como decide: o comando é NORMALIZADO (aspas, contrabarras e espaços extras removidos) e procurado
# por inteiro, em qualquer posição — `bash -c '...'`, `python3 -I`, `/usr/bin/env`, `import cofre` e
# `prefixo-"cofre"-chave` caem igual. Arquivos .py/.sh/.zsh citados no comando também são lidos
# (script escrito antes e executado depois). Para DOCUMENTAR esses comandos, use a ferramenta Write,
# não heredoc/echo no shell. Falha de leitura sai com 0 (hook que quebra a sessão é pior).
EVENTO="$(cat)"
printf '%s' "$EVENTO" | python3 -I -c '
import json, os, re, sys
try:
    ev = json.load(sys.stdin)
except Exception:
    sys.exit(0)
ti = ev.get("tool_input") or {}
cmd = ti.get("command") or ""
if not isinstance(cmd, str) or not cmd.strip():
    sys.exit(0)
cwd = ev.get("cwd") or os.getcwd()

def normaliza(t):
    t = re.sub(r"\\\\\n", " ", t)            # continuação de linha do shell
    t = re.sub(r"[\"\x27`\\\\]", "", t)       # aspas e contrabarras não mudam o comando executado
    return re.sub(r"[ \t]+", " ", t)

# Cada regra vale dentro de UMA linha lógica (o arquivo inteiro como uma linha só gerava falso
# positivo: "cofre" num comentário + ".get(" em outro ponto). O subcomando tem de ser argumento
# (precedido de espaço) e vir pouco depois de "cofre", no mesmo comando.
REGRAS = [
    (r"cofre(\.py)?\b[^;&|\n]{0,160}?\s(get|chave-exportar|chave-importar|rotacionar-chave|--sem-redacao)(\s|$)",
     "cofre.py get/chave-*/rotacionar-chave/--sem-redacao imprimem ou trocam segredo e são do usuário"),
    (r"\b(import|from) cofre\b|chave_mestra|_keychain_ler",
     "importar o módulo do cofre ou chamar chave_mestra() lê a chave mestra"),
    (r"(find|dump)-(generic-password|keychain)\b.*cofre|security dump-keychain",
     "a chave mestra do cofre não se lê pelo agente"),
    (r"(^|[\s;&|(])(export )?COFRE_CHAVE=",
     "a chave mestra do cofre não se define pelo agente"),
]

def bate(texto):
    for linha in normaliza(texto).split("\n"):
        for rx, motivo in REGRAS:
            if re.search(rx, linha, re.I):
                return motivo
    return None

motivo = bate(cmd)
if not motivo:
    for tok in re.findall(r"[^\s;&|()<>\"\x27`]+\.(?:py|sh|zsh|bash)\b", cmd):
        p = tok if os.path.isabs(tok) else os.path.join(cwd, tok)
        if os.path.basename(p) == "cofre.py":
            continue
        try:
            if os.path.isfile(p) and os.path.getsize(p) < 2_000_000:
                m = bate(open(p, encoding="utf-8", errors="ignore").read())
                if m:
                    motivo = m + " (no arquivo " + tok + ")"
                    break
        except OSError:
            pass
if motivo:
    sys.stderr.write("BLOQUEADO: " + motivo + ". Para USAR um segredo: python3 <scripts>/cofre.py run <nome>=<VAR> -- <comando> "
                     "(o valor vai só para o ambiente do comando e a saída sai com ***). Para documentar o comando, use a ferramenta Write.\n")
    sys.exit(2)
sys.exit(0)
'
