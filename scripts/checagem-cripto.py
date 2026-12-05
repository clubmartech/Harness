#!/usr/bin/env python3
"""Checagem semanal de criptografia: troca de chaves pós-quântica, versões de TLS e SSH.

Mede de verdade (openssl s_client e ssh -v) e compara com a linha de base em
<fonte_loops>/checagem-cripto/linha-de-base.json (modelo: <fonte_loops>/_modelo/checagem-cripto-linha-de-base.exemplo.json). Só lê:
não muda servidor, config nem chave. A política e a revisão trimestral de melhorias ficam na
ficha de segurança do seu projeto (campo opcional `revisao.ficha` da linha de base).

    python3 <scripts>/checagem-cripto.py                 # mede e imprime
    python3 <scripts>/checagem-cripto.py --registrar     # + portão e diário do loop checagem-cripto
    python3 <scripts>/checagem-cripto.py --notificar     # + notificação do macOS se houver "!"

Linhas: "  ✓" esperado · "  -" informação · "  ↑" melhoria disponível (avaliar) · "  !" regressão
ou prazo vencido. Sai 1 com "!", 2 se não deu para medir, 0 no resto.
Só biblioteca padrão; precisa de OpenSSL 3.5+ (ex.: Homebrew no Mac) para testar ML-KEM.
"""
import datetime as dt
import json
import os
import re
import shutil
import socket
import subprocess
import sys
from pathlib import Path

LOOP = "checagem-cripto"
PQ_TLS = "X25519MLKEM768"
PQ_SSH = ("mlkem768x25519-sha256", "sntrup761x25519-sha512", "sntrup761x25519-sha512@openssh.com")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness_config

_CFG = harness_config.carregar()
LOG = Path.home() / "Library/Logs" / (_CFG.dados["agendamento"]["prefixo"] + "-cripto.log")


def raiz():
    return _CFG.raiz


def rodar(cmd, entrada="", tempo=15):
    try:
        r = subprocess.run(cmd, input=entrada, capture_output=True, text=True, timeout=tempo)
        return r.returncode, r.stdout + r.stderr
    except subprocess.TimeoutExpired:
        return 124, "tempo esgotado"
    except FileNotFoundError as e:
        return 127, str(e)


def versao(txt):
    m = re.search(r"(\d+)\.(\d+)", txt or "")
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def achar_openssl():
    for c in ("/opt/homebrew/bin/openssl", "/usr/local/bin/openssl", shutil.which("openssl") or ""):
        if c and os.path.exists(c):
            _, out = rodar([c, "version"])
            if out.startswith("OpenSSL") and versao(out.split()[1]) >= (3, 5):
                return c, out.split("(")[0].strip()
    return None, None


def tls(ossl, alvo, *extra):
    host, _, porta = alvo.partition(":")
    porta = porta or "443"
    _, out = rodar([ossl, "s_client", "-connect", f"{host}:{porta}", "-servername", host, *extra], tempo=12)
    grupo = re.search(r"Negotiated TLS1\.3 group: (\S+)", out)
    proto = re.search(r"New, (TLSv[\d.]+)", out)
    return (proto.group(1) if proto else None), (grupo.group(1) if grupo else None), out


def ssh_kex(alias):
    _, out = rodar(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-T", "-v", alias, "true"], tempo=25)
    kex = re.search(r"kex: algorithm: (\S+)", out)
    remoto = re.search(r"remote software version (\S+)", out)
    return (kex.group(1) if kex else None), (remoto.group(1) if remoto else None)


def main():
    args = set(sys.argv[1:])
    base_dir = raiz()
    if not base_dir:
        print("  ! raiz do projeto não encontrada")
        return 2
    loops = Path(__file__).resolve().parent / "loops.py"
    if "--registrar" in args and loops.exists():
        st, out = rodar([sys.executable, str(loops), "--checar", LOOP])
        if st != 0:
            print(f"parado no portão: {out.strip()}")
            return 0
    # CHECAGEM_CRIPTO_BASE troca a linha de base (teste de regressão com arquivo descartável)
    base_arq = os.environ.get("CHECAGEM_CRIPTO_BASE") or _CFG.p("fonte_loops") / LOOP / "linha-de-base.json"
    if not Path(base_arq).is_file():
        print(f"  ! linha de base ausente: {base_arq} (copie _modelo/checagem-cripto-linha-de-base.exemplo.json para lá e preencha)")
        return 2
    base = json.loads(Path(base_arq).read_text())
    linhas = []

    def ok(m): linhas.append("  ✓ " + m)
    def info(m): linhas.append("  - " + m)
    def melhora(m): linhas.append("  ↑ " + m)
    def alerta(m): linhas.append("  ! " + m)

    ossl, ossl_v = achar_openssl()
    if not ossl:
        print("  ! OpenSSL 3.5+ não encontrado (ex.: brew install openssl): sem como testar ML-KEM")
        return 2
    info(f"medido com {ossl_v}")

    # 1. HTTPS: o servidor precisa escolher o grupo híbrido quando o cliente oferece os dois.
    for h in base["web_pq"]:
        proto, grupo, out = tls(ossl, h, "-groups", f"{PQ_TLS}:X25519")
        if not proto:
            alerta(f"{h}: não conectou ({out.strip().splitlines()[-1][:80] if out.strip() else 'sem resposta'})")
        elif grupo == PQ_TLS:
            ok(f"{h}: {proto} com {grupo}")
        else:
            alerta(f"{h}: troca de chaves voltou a ser clássica ({proto}, {grupo})")

    # 2. Painéis: TLS 1.2 tem que ser recusado.
    for h in base["tls13_obrigatorio"]:
        proto, _, _ = tls(ossl, h, "-tls1_2")
        if proto == "TLSv1.2":
            alerta(f"{h}: aceitou TLS 1.2 (roteador sem tls.options=tls13@file?)")
        else:
            ok(f"{h}: TLS 1.2 recusado")

    # 3. E-mail aceito como clássico: avisa quando o provedor passar a oferecer ML-KEM.
    for alvo, porque in base.get("email_classico_aceito", {}).items():
        proto, grupo, _ = tls(ossl, alvo, "-groups", PQ_TLS)
        if proto and grupo == PQ_TLS:
            melhora(f"{alvo}: agora aceita {PQ_TLS} — tirar da lista de exceções")
        else:
            info(f"{alvo}: clássico ({porque})")

    # 4. SSH a partir desta máquina.
    for alias in base["ssh_pq"]:
        _, g = rodar(["ssh", "-G", alias])
        pref = re.search(r"^kexalgorithms (\S+)", g, re.M)
        primeiro = pref.group(1).split(",")[0] if pref else "?"
        kex, remoto = ssh_kex(alias)
        if kex in PQ_SSH:
            ok(f"ssh {alias}: {kex}")
        elif kex is None:
            alerta(f"ssh {alias}: não conectou")
        else:
            causa = (f"o servidor {remoto} não oferece troca pós-quântica" if primeiro in PQ_SSH
                     else f"preferência local começa por {primeiro}; ver Host * no ~/.ssh/config")
            alerta(f"ssh {alias}: {kex} ({causa})")
    for alias, porque in base.get("ssh_classico_aceito", {}).items():
        kex, remoto = ssh_kex(alias)
        if kex in PQ_SSH:
            melhora(f"ssh {alias}: agora negocia {kex} ({remoto}) — tirar da lista de exceções")
        elif kex is None:
            alerta(f"ssh {alias}: não conectou")
        else:
            info(f"ssh {alias}: {kex}, servidor {remoto} ({porque})")

    # 5. Servidor: versões e preferência do sshd (só leitura). Opcional: omita "servidor" na linha de base.
    v = base.get("servidor")
    if v:
        remoto = "ssh -V 2>&1; openssl version; sshd -T 2>/dev/null | grep -i ^kexalgorithms"
        proxy = v.get("proxy_comando_versao")  # ex.: "traefik version | grep -i '^Version'"; opcional
        if proxy:
            remoto += "; " + proxy
        st, out = rodar(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", v["alias"], remoto], tempo=40)
        if st != 0 and "OpenSSH" not in out:
            alerta(f"servidor: não deu para ler versões ({out.strip()[:80]})")
        else:
            m_ssh = re.search(r"OpenSSH_([\d.]+)", out)
            m_ssl = re.search(r"OpenSSL ([\d.]+)", out)
            m_kex = re.search(r"kexalgorithms (\S+)", out, re.I)
            m_trf = re.search(r"Version:\s+(\S+)", out) if proxy else None
            for nome, m, minimo in (("OpenSSH", m_ssh, v["openssh_min"]), ("OpenSSL", m_ssl, v["openssl_min"])):
                if not m:
                    alerta(f"servidor: versão do {nome} não lida")
                elif versao(m.group(1)) < versao(minimo):
                    alerta(f"servidor: {nome} {m.group(1)} abaixo do mínimo {minimo}")
                else:
                    ok(f"servidor: {nome} {m.group(1)}")
            if m_kex and m_kex.group(1).split(",")[0] in PQ_SSH:
                ok(f"servidor: sshd prefere {m_kex.group(1).split(',')[0]}")
            else:
                alerta(f"servidor: sshd não prefere troca pós-quântica ({m_kex.group(1)[:60] if m_kex else 'não lido'})")
            if m_trf:
                info(f"servidor: proxy {m_trf.group(1)}")

    # 6. Revisão trimestral de melhorias (feita por pessoa ou agente, com o roteiro da ficha).
    r = base.get("revisao", {"ultima": "1970-01-01", "intervalo_dias": 90})
    ultima = dt.date.fromisoformat(r["ultima"])
    dias = (dt.date.today() - ultima).days
    if dias > r["intervalo_dias"]:
        alerta(f"revisão de melhorias vencida: última em {r['ultima']} ({dias} dias); roteiro na ficha de segurança do projeto")
    else:
        info(f"revisão de melhorias em dia (última em {r['ultima']}, próxima até {ultima + dt.timedelta(days=r['intervalo_dias'])})")

    n_alerta = sum(1 for l in linhas if l.startswith("  !"))
    n_melhora = sum(1 for l in linhas if l.startswith("  ↑"))
    resumo = f"{n_alerta} ponto(s) de atenção, {n_melhora} melhoria(s) disponível(is)"
    print("\n".join(linhas))
    print(resumo)

    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a") as f:
        f.write(f"── {dt.datetime.now():%F %T} {socket.gethostname()}  {resumo}\n")
        f.writelines(l + "\n" for l in linhas if l.startswith(("  !", "  ↑")))

    if "--registrar" in args and loops.exists():
        primeiro = next((l[4:] for l in linhas if l.startswith(("  !", "  ↑"))), "tudo no esperado")
        resultado = "escalou" if (n_alerta or n_melhora) else "vazio"
        rodar([sys.executable, str(loops), "--registrar", LOOP, "--resultado", resultado,
               "--resumo", f"{resumo}: {primeiro}"[:200], "--evidencia", "checagem-cripto.py (s_client e ssh -v medidos)",
               "--escalacoes", str(n_alerta + n_melhora)])
    if "--notificar" in args and (n_alerta or n_melhora) and shutil.which("osascript"):
        primeiro = next(l[4:] for l in linhas if l.startswith(("  !", "  ↑"))).replace('"', "'")[:140]
        titulo = _CFG.dados["agendamento"]["prefixo"] + " · cripto: " + resumo
        rodar(["osascript", "-e", f'display notification "{primeiro}" with title "{titulo}"'])
    return 1 if n_alerta else 0


if __name__ == "__main__":
    sys.exit(main())
