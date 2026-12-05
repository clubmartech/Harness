#!/usr/bin/env python3
"""cofre.py — cofre de segredos CIFRADOS para a pasta do projeto (servidor, chave, SSH, token).

O que vai para a pasta do projeto é só texto cifrado. A chave mestra NÃO fica nela: fica no
Keychain do macOS (serviço `<KEYCHAIN_PREFIXO>-cofre-chave`; padrão do prefixo: `skills`) ou, onde
não há Keychain, na variável de ambiente COFRE_CHAVE. Quem tem a pasta e não tem a chave vê nome e
descrição da entrada (`uso`), nunca o valor. Pasta do cofre: `cofre_dir` em harness.config.json ou
a variável COFRE_DIR.

Uso (o agente usa `run`; `get` e `chave-exportar` são do usuário, no terminal dele):

  cofre.py init                                   cria o cofre, a chave no Keychain e a entrada _canario
  cofre.py set <nome> [--uso "texto"] [--substituir]   valor pelo stdin (ou digitado, sem eco)
  cofre.py run <nome=VAR> [<nome=@VAR>] [--sem-redacao] -- <comando...>
                                                  injeta o valor SÓ no ambiente do comando; @VAR entrega
                                                  um ARQUIVO temporário 0600 (chave SSH) e o apaga ao fim;
                                                  a saída do comando sai com o valor trocado por ***
  cofre.py list                                   nomes, uso e data (nunca valores)
  cofre.py get <nome> --stdout                    imprime o valor (do usuário, não do agente)
  cofre.py rm <nome> --sim
  cofre.py verificar                              checagem para o doctor (linhas "  ✓", "  -", "  !")
  cofre.py chave-exportar                         imprime a chave p/ o gerenciador de senhas (backup)
  cofre.py chave-importar                         grava a chave neste computador (digitada, sem eco)
  cofre.py rotacionar-chave                       gera chave nova e recifra tudo

Confirmação humana (2026-11-17, auditoria de segurança): get, chave-exportar, chave-importar,
rotacionar-chave e run --sem-redacao só seguem depois de um clique em "Permitir" numa janela nativa do
macOS (osascript), que o agente não responde pela linha de comando. Sem interface gráfica, pede para
digitar o nome da ação em /dev/tty. Com COFRE_CHAVE definida (testes com cofre fictício), get e
--sem-redacao dispensam a janela; as operações sobre a chave mestra nunca dispensam.
A máscara do `run` também troca formas comuns codificadas do valor (base64, hex, URL, invertido),
mas continua sendo redução de vazamento acidental: o comando escolhido recebe o valor em claro.

Cifra: AES-256-CBC (openssl, PBKDF2 200 mil iterações) + HMAC-SHA256 por entrada, verificado ANTES de
decifrar (encrypt-then-MAC); o nome da entrada entra no MAC, então trocar arquivos de lugar é detectado.
Só biblioteca padrão do Python + o `openssl` do sistema (OpenSSL ou LibreSSL).
"""
import sys
sys.dont_write_bytecode = True  # a pasta do projeto não deve receber __pycache__

import argparse
import base64
import getpass
import hashlib
import hmac
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness_config

_CFG = harness_config.carregar()
RAIZ = _CFG.raiz
COFRE = Path(os.environ.get("COFRE_DIR") or _CFG.p("cofre_dir"))
KEYCHAIN_PREFIXO = os.environ.get("KEYCHAIN_PREFIXO") or "skills"
SERVICO = KEYCHAIN_PREFIXO + "-cofre-chave"
try:
    SCRIPT_REL = str(Path(__file__).resolve().relative_to(RAIZ))
except ValueError:
    SCRIPT_REL = str(Path(__file__).resolve())
EXT = ".cofre"
FORMATO = "cofre/1"
NOME_OK = re.compile(r"^[a-z0-9][a-z0-9._-]{0,62}$")
MAX_BYTES = 1_000_000


class Erro(Exception):
    pass


def confirmar_humano(acao: str, dispensavel=False):
    """Exige um clique humano antes de expor segredo ou mexer na chave mestra.

    No macOS abre uma janela nativa (osascript) com "Negar" como padrão e prazo de 60 s; o agente
    não tem como responder a ela pela linha de comando. Sem janela disponível, pede para digitar a
    ação no terminal (/dev/tty). Qualquer falha ou silêncio conta como recusa.
    """
    if dispensavel and os.environ.get("COFRE_CHAVE"):
        return
    texto = "O cofre de segredos vai: %s.\n\nSe não foi você quem pediu agora, clique em Negar." % acao
    if shutil.which("osascript"):
        script = ('display dialog %s with title "Cofre de segredos" buttons {"Negar", "Permitir"} '
                  'default button "Negar" cancel button "Negar" with icon caution giving up after %d')
        try:  # só encurta (testes); nunca passa de 60 s
            prazo = max(1, min(60, int(os.environ.get("COFRE_PRAZO_JANELA", "60"))))
        except ValueError:
            prazo = 60
        aspas = '"' + texto.replace("\\", "\\\\").replace('"', '\\"') + '"'
        r = subprocess.run(["osascript", "-e", script % (aspas, prazo)], capture_output=True, text=True)
        if r.returncode == 0 and "button returned:Permitir" in r.stdout and "gave up:true" not in r.stdout:
            return
        raise Erro("negado: a ação '%s' precisa de um clique em Permitir na janela do macOS" % acao)
    try:
        with open("/dev/tty", "r+") as tty:
            tty.write("%s\nPara permitir, digite exatamente: permitir\n> " % texto)
            tty.flush()
            if tty.readline().strip() == "permitir":
                return
    except OSError:
        pass
    raise Erro("negado: a ação '%s' precisa de confirmação humana" % acao)


# ------------------------------------------------------------------ chave mestra

def _b64e(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii")


def _b64d(s: str) -> bytes:
    return base64.b64decode(s.encode("ascii"), validate=True)


def _keychain_ler():
    if sys.platform != "darwin" or not shutil.which("security"):
        return None
    r = subprocess.run(["security", "find-generic-password", "-s", SERVICO, "-w"],
                       capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else None


def _keychain_gravar(chave_b64: str):
    """Grava pelo modo interativo do `security`: o valor entra pelo stdin, não pelo argv (ps não vê)."""
    if sys.platform != "darwin" or not shutil.which("security"):
        raise Erro("sem Keychain neste computador: defina a variável de ambiente COFRE_CHAVE")
    conta = os.environ.get("USER") or "cofre"
    cmd = "add-generic-password -a %s -s %s -w %s -U\n" % (conta, SERVICO, chave_b64)
    r = subprocess.run(["security", "-i"], input=cmd, capture_output=True, text=True)
    if _keychain_ler() != chave_b64:
        raise Erro("não consegui gravar a chave no Keychain: %s" % (r.stderr.strip() or r.stdout.strip()[:200]))


def chave_mestra(criar=False):
    env = os.environ.get("COFRE_CHAVE")
    if env:
        try:
            k = _b64d(env.strip())
        except Exception:
            raise Erro("COFRE_CHAVE não é base64 válido")
    else:
        v = _keychain_ler()
        k = _b64d(v) if v else None
    if k:
        if len(k) != 32:
            raise Erro("a chave mestra deve ter 32 bytes")
        return k
    if not criar:
        raise Erro("chave mestra ausente neste computador (Keychain `%s` ou COFRE_CHAVE). "
                   "Em máquina nova: cofre.py chave-importar" % SERVICO)
    k = secrets.token_bytes(32)
    _keychain_gravar(_b64e(k))
    return k


def _kdf(master: bytes, tag: bytes, salt: bytes) -> bytes:
    return hmac.new(master, tag + salt, hashlib.sha256).digest()


# ------------------------------------------------------------------ cifra

def _openssl_bin():
    return os.environ.get("COFRE_OPENSSL") or shutil.which("openssl") or "/usr/bin/openssl"


def _openssl_enc(decifrar: bool, passfrase: str, dados: bytes) -> bytes:
    args = [_openssl_bin(), "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-md", "sha256"]
    args += ["-d"] if decifrar else ["-salt"]
    r_fd, w_fd = os.pipe()
    try:
        os.write(w_fd, passfrase.encode("ascii"))
        os.close(w_fd)
        p = subprocess.run(args + ["-pass", "fd:%d" % r_fd], input=dados, capture_output=True, pass_fds=(r_fd,))
    finally:
        os.close(r_fd)
    if p.returncode != 0:
        raise Erro("openssl falhou: %s" % p.stderr.decode("utf-8", "replace").strip()[:200])
    return p.stdout


def _cabecalho(nome: str, criado: str, uso: str) -> bytes:
    return ("%s\n%s\n%s\n%s\n" % (FORMATO, nome, criado, uso)).encode("utf-8")


def cifrar(master: bytes, nome: str, valor: bytes, uso: str, criado=None) -> str:
    criado = criado or time.strftime("%Y-%m-%d")
    uso = " ".join(uso.split())
    salt = os.urandom(16)
    ct = _openssl_enc(False, _kdf(master, b"cofre1-enc", salt).hex(), valor)
    mac = hmac.new(_kdf(master, b"cofre1-mac", salt), _cabecalho(nome, criado, uso) + salt + ct, hashlib.sha256).digest()
    corpo = _b64e(ct)
    corpo = "\n".join(corpo[i:i + 76] for i in range(0, len(corpo), 76))
    return "%s\nnome: %s\ncriado: %s\nuso: %s\nsalt: %s\nmac: %s\n---\n%s\n" % (
        FORMATO, nome, criado, uso, _b64e(salt), _b64e(mac), corpo)


def _parse(texto: str) -> dict:
    cab, sep, corpo = texto.partition("\n---\n")
    linhas = cab.split("\n")
    if not sep or not linhas or linhas[0].strip() != FORMATO:
        raise Erro("formato desconhecido")
    d = {}
    for ln in linhas[1:]:
        k, _, v = ln.partition(": ")
        d[k.strip()] = v.strip()
    for k in ("nome", "criado", "salt", "mac"):
        if k not in d:
            raise Erro("campo ausente: %s" % k)
    d.setdefault("uso", "")
    d["ct"] = _b64d("".join(corpo.split()))
    return d


def decifrar(master: bytes, nome: str, texto: str) -> bytes:
    d = _parse(texto)
    if d["nome"] != nome:
        raise Erro("o arquivo diz ser `%s`, não `%s` (trocado de lugar?)" % (d["nome"], nome))
    salt, mac = _b64d(d["salt"]), _b64d(d["mac"])
    esperado = hmac.new(_kdf(master, b"cofre1-mac", salt), _cabecalho(d["nome"], d["criado"], d["uso"]) + salt + d["ct"],
                        hashlib.sha256).digest()
    if not hmac.compare_digest(mac, esperado):
        raise Erro("assinatura inválida em `%s`: chave errada ou arquivo alterado" % nome)
    return _openssl_enc(True, _kdf(master, b"cofre1-enc", salt).hex(), d["ct"])


# ------------------------------------------------------------------ arquivos

def _caminho(nome: str) -> Path:
    if not NOME_OK.match(nome):
        raise Erro("nome inválido `%s`: use minúsculas, números, ponto, hífen ou _ (ex.: hostinger-ssh-chave)" % nome)
    return COFRE / (nome + EXT)


def _gravar(caminho: Path, texto: str):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_suffix(caminho.suffix + ".novo")
    tmp.write_text(texto, encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, caminho)  # pasta sincronizada vê um arquivo completo ou nenhum, nunca meio escrito


def _entradas():
    return sorted(COFRE.glob("*" + EXT)) if COFRE.is_dir() else []


def _ler_valor() -> bytes:
    if sys.stdin.isatty():
        v = getpass.getpass("valor (não aparece na tela): ").encode("utf-8")
    else:
        v = sys.stdin.buffer.read()
        if v.endswith(b"\n") and v.count(b"\n") == 1:  # `echo valor | cofre.py set` não leva o \n de brinde
            v = v[:-1]
    if not v:
        raise Erro("valor vazio")
    if len(v) > MAX_BYTES:
        raise Erro("valor maior que 1 MB")
    return v


# ------------------------------------------------------------------ comandos

def cmd_init(_a):
    COFRE.mkdir(parents=True, exist_ok=True)
    existia = bool(os.environ.get("COFRE_CHAVE") or _keychain_ler())
    master = chave_mestra(criar=True)
    c = COFRE / ("_canario" + EXT)
    if not c.exists():
        _gravar(c, cifrar(master, "_canario", b"cofre-ok", "teste de chave; não é segredo"))
    print("cofre em %s" % COFRE)
    print("chave mestra: %s" % ("já existia neste computador" if existia else "CRIADA agora no Keychain (%s)" % SERVICO))
    if not existia:
        print("\nFAÇA O BACKUP DA CHAVE AGORA: sem ela, o que está cifrado não volta.")
        print("  no SEU terminal:  python3 %s chave-exportar" % SCRIPT_REL)
        print("  guarde no gerenciador de senhas. Nunca cole a chave em chat, e-mail ou arquivo do projeto.")


def cmd_set(a):
    master = chave_mestra()
    c = _caminho(a.nome)
    if c.exists() and not a.substituir:
        raise Erro("`%s` já existe (use --substituir)" % a.nome)
    _gravar(c, cifrar(master, a.nome, _ler_valor(), a.uso or ""))
    print("ok: %s cifrado em %s" % (a.nome, c.name))


def cmd_get(a):
    if not a.stdout:
        raise Erro("get imprime o valor em claro: confirme com --stdout (e use no seu terminal, não no do agente)")
    c = _caminho(a.nome)
    if not c.exists():
        raise Erro("não existe: %s" % a.nome)
    confirmar_humano("mostrar em claro o valor de '%s'" % a.nome, dispensavel=True)
    sys.stdout.buffer.write(decifrar(chave_mestra(), a.nome, c.read_text(encoding="utf-8")))
    sys.stdout.buffer.flush()


def _variantes(valor: bytes):
    """Formas comuns em que um comando reimprime o valor: base64 (padrão e URL, com e sem '='),
    hex, codificação de URL e texto invertido. Trechos de base64 estáveis cobrem o valor dentro de
    um texto maior (os três alinhamentos possíveis)."""
    from urllib.parse import quote
    v = {valor, valor[::-1], valor.hex().encode(), valor.hex().upper().encode(), quote(valor, safe="").encode()}
    for pre in (b"", b"\0", b"\0\0"):
        for enc in (base64.b64encode, base64.urlsafe_b64encode):
            b = enc(pre + valor)
            if not pre:
                v.update({b, b.rstrip(b"=")})
            meio = b[(len(pre) * 4 + 2) // 3 + 1: len(b) - 4]
            if len(meio) >= 8:
                v.add(meio)
    return {x for x in v if len(x) >= 4}


def _redigir(dado: bytes, segredos) -> bytes:
    for s in segredos:
        dado = dado.replace(s, b"***")
    return dado


def cmd_run(a):
    if not a.especs or not a.comando:
        raise Erro("uso: cofre.py run nome=VAR [nome=@VAR] -- comando args")
    master = chave_mestra()
    env, segredos, tmpdir = dict(os.environ), [], None
    try:
        for espec in a.especs:
            nome, _, var = espec.partition("=")
            arquivo = var.startswith("@")
            var = var.lstrip("@")
            if not nome or not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", var):
                raise Erro("especificação inválida `%s` (use nome=VAR ou nome=@VAR)" % espec)
            c = _caminho(nome)
            if not c.exists():
                raise Erro("não existe no cofre: %s" % nome)
            valor = decifrar(master, nome, c.read_text(encoding="utf-8"))
            if arquivo:
                if tmpdir is None:
                    tmpdir = tempfile.mkdtemp(prefix="cofre-")
                    os.chmod(tmpdir, 0o700)
                caminho = os.path.join(tmpdir, nome)
                fd = os.open(caminho, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "wb") as f:
                    f.write(valor)
                env[var] = caminho
            else:
                env[var] = valor.decode("utf-8")
            if len(valor) >= 4:
                segredos += list(_variantes(valor))
                for ln in valor.split(b"\n"):
                    if len(ln.strip()) >= 8:
                        segredos += list(_variantes(ln))
        segredos = sorted(set(segredos), key=len, reverse=True)
        if a.sem_redacao:
            confirmar_humano("rodar '%s' com o segredo SEM máscara na saída" % " ".join(a.comando)[:120], dispensavel=True)
            return subprocess.call(a.comando, env=env)
        p = subprocess.Popen(a.comando, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        for linha in iter(p.stdout.readline, b""):
            sys.stdout.buffer.write(_redigir(linha, segredos))
            sys.stdout.buffer.flush()
        return p.wait()
    finally:
        if tmpdir:
            shutil.rmtree(tmpdir, ignore_errors=True)


def cmd_list(_a):
    es = _entradas()
    if not es:
        print("(cofre vazio — rode: cofre.py init)")
    for c in es:
        try:
            d = _parse(c.read_text(encoding="utf-8"))
            print("%-34s %s  %s" % (d["nome"], d["criado"], d["uso"]))
        except Exception as e:
            print("%-34s ILEGÍVEL (%s)" % (c.stem, e))


def cmd_rm(a):
    if not a.sim:
        raise Erro("apagar é sem volta: confirme com --sim")
    c = _caminho(a.nome)
    if not c.exists():
        raise Erro("não existe: %s" % a.nome)
    c.unlink()
    print("ok: %s removido" % a.nome)


def cmd_verificar(_a):
    problemas = 0
    if not COFRE.is_dir():
        print("  - cofre ainda não criado (cofre.py init)")
        return 0
    soltos = [p.name for p in COFRE.iterdir() if p.is_file() and not p.name.endswith(EXT) and p.name not in ("README.md", ".DS_Store")]
    for s in soltos:
        print("  ! arquivo fora do formato dentro do cofre: %s (texto em claro? mova para fora ou cifre com `set`)" % s)
        problemas += 1
    es = _entradas()
    try:
        master = chave_mestra()
    except Erro as e:
        master = None
        print("  - chave ausente neste computador: %d entrada(s) só conferidas no formato (%s)" % (len(es), str(e).split(" (")[0]))
    ok = 0
    for c in es:
        try:
            d = _parse(c.read_text(encoding="utf-8"))
            if d["nome"] != c.stem:
                raise Erro("nome interno diferente do arquivo")
            if master is not None:
                decifrar(master, c.stem, c.read_text(encoding="utf-8"))
            ok += 1
        except Exception as e:
            print("  ! %s — %s" % (c.name, e))
            problemas += 1
    if master is not None and not (COFRE / ("_canario" + EXT)).exists():
        print("  ! falta a entrada _canario (rode: cofre.py init)")
        problemas += 1
    if problemas == 0:
        print("  ✓ cofre: %d entrada(s) íntegra(s)%s" % (ok, " e decifráveis com a chave deste computador" if master is not None else ""))
    return 1 if problemas else 0


def cmd_chave_exportar(_a):
    confirmar_humano("mostrar em claro a CHAVE MESTRA do cofre")
    sys.stderr.write("CHAVE MESTRA DO COFRE — guarde no gerenciador de senhas; nunca em chat, e-mail ou na pasta do projeto.\n")
    print(_b64e(chave_mestra()))


def cmd_chave_importar(_a):
    confirmar_humano("trocar a chave mestra gravada neste computador")
    v = getpass.getpass("chave mestra (base64, não aparece na tela): ").strip()
    try:
        if len(_b64d(v)) != 32:
            raise ValueError
    except Exception:
        raise Erro("chave inválida: deve ser a de 32 bytes em base64 gerada pelo init")
    _keychain_gravar(v)
    erros = []
    for c in _entradas():
        try:
            decifrar(_b64d(v), c.stem, c.read_text(encoding="utf-8"))
        except Exception as e:
            erros.append("%s: %s" % (c.name, e))
    print("chave gravada no Keychain." + (" ATENÇÃO, não decifra: " + "; ".join(erros) if erros else " Todas as entradas decifram."))


def cmd_rotacionar(_a):
    confirmar_humano("gerar chave mestra nova e recifrar todas as entradas")
    antiga = chave_mestra()
    novas = {}
    for c in _entradas():  # decifra TUDO antes de gravar qualquer coisa: se falhar, nada mudou
        d = _parse(c.read_text(encoding="utf-8"))
        novas[c] = (d, decifrar(antiga, c.stem, c.read_text(encoding="utf-8")))
    nova = secrets.token_bytes(32)
    textos = {c: cifrar(nova, d["nome"], v, d["uso"], d["criado"]) for c, (d, v) in novas.items()}
    for c, t in textos.items():
        _gravar(c.with_suffix(".novo-pendente"), t)
    _keychain_gravar(_b64e(nova))
    for c in textos:
        os.replace(c.with_suffix(".novo-pendente"), c)
    print("ok: %d entrada(s) recifrada(s). Chave nova no Keychain." % len(textos))
    print("ATUALIZE O BACKUP: python3 %s chave-exportar  (a chave antiga não decifra mais nada)" % SCRIPT_REL)


def main():
    ap = argparse.ArgumentParser(prog="cofre.py", description=__doc__.split("\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("init").set_defaults(f=cmd_init)
    s = sp.add_parser("set"); s.add_argument("nome"); s.add_argument("--uso"); s.add_argument("--substituir", action="store_true"); s.set_defaults(f=cmd_set)
    s = sp.add_parser("get"); s.add_argument("nome"); s.add_argument("--stdout", action="store_true"); s.set_defaults(f=cmd_get)
    s = sp.add_parser("run"); s.add_argument("--sem-redacao", action="store_true"); s.add_argument("especs", nargs="*"); s.set_defaults(f=cmd_run)
    sp.add_parser("list").set_defaults(f=cmd_list)
    s = sp.add_parser("rm"); s.add_argument("nome"); s.add_argument("--sim", action="store_true"); s.set_defaults(f=cmd_rm)
    sp.add_parser("verificar").set_defaults(f=cmd_verificar)
    sp.add_parser("chave-exportar").set_defaults(f=cmd_chave_exportar)
    sp.add_parser("chave-importar").set_defaults(f=cmd_chave_importar)
    sp.add_parser("rotacionar-chave").set_defaults(f=cmd_rotacionar)
    argv = sys.argv[1:]
    comando = []
    if "--" in argv:  # tudo depois do primeiro `--` é o comando a executar, intocado
        i = argv.index("--")
        argv, comando = argv[:i], argv[i + 1:]
    a = ap.parse_args(argv)
    a.comando = comando
    try:
        return a.f(a) or 0
    except Erro as e:
        sys.stderr.write("cofre: %s\n" % e)
        return 2


if __name__ == "__main__":
    sys.exit(main())
