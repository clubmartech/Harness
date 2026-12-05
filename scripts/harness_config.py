#!/usr/bin/env python3
"""Configuração única do harness: caminhos e opções lidos de harness.config.json.

Quem usa:
  Python  import harness_config; C = harness_config.carregar(); C.p("fonte_skills"); C.rel("fonte_agentes")
  Shell   eval "$(python3 "$(dirname "$0")/harness_config.py" --sh)"   # exporta HC_RAIZ, HC_FONTE_SKILLS...
  CLI     python3 harness_config.py --get fonte_skills | --json | --raiz

Raiz do projeto, em ordem: PROJETO_RAIZ; CLAUDE_PROJECT_DIR; a pasta acima da pasta `ia/` em que este
script está (layout padrão `<raiz>/ia/scripts/`); o diretório atual.
Arquivo de configuração, em ordem: HARNESS_CONFIG; <pasta do script>/../harness.config.json;
<raiz>/harness.config.json; <raiz>/ia/harness.config.json; sem arquivo, valem os padrões abaixo.
Só biblioteca padrão.
"""
import json
import os
import shlex
import sys
from pathlib import Path

sys.dont_write_bytecode = True

PADRAO = {
    "ai_dir": "ia",
    "scripts": "ia/scripts",
    "skills": "ia/skills",
    "fonte_skills": "ia/skills/proprias",
    "fonte_externas": "ia/skills/externas",
    "fonte_agentes": "ia/agents",
    "fonte_comandos": "ia/comandos",
    "fonte_roles": "ia/roles",
    "fonte_loops": "ia/loops",
    "registro_loops": "ia/loops/REGISTRO.json",
    "fonte_de_verdade": "ia/FONTE-DE-VERDADE.json",
    "areas": "ia/AREAS.json",
    "contratos_skills": "ia/skills/interfaces.json",
    "estado_skills": "ia/skills/_estado.tsv",
    "disparos": "ia/skills/_disparos.jsonl",
    "catalogo_gerado": "ia/skills/CATALOGO-GERADO.md",
    "interfaces_md": "ia/skills/INTERFACES.md",
    "propostas": "ia/propostas",
    "cofre_dir": "ia/cofre",
    "indice": "INDICE.md",
    "contexto_projeto": "CONTEXTO-DO-PROJETO.md",
    "prefixo_proprias": "",
    "teto_description": 700,
    "runtimes": {
        "skills": [".claude/skills", ".agents/skills", ".antigravity/skills"],
        "agentes_md": ".claude/agents",
        "agentes_toml": ".codex/agents",
        "comandos": ".claude/commands",
    },
    "sincronizacao": {"ativa": False, "metodo": "rclone", "remote": "", "teto_s": 60},
    "agendamento": {"prefixo": "harness"},
}

AQUI = Path(__file__).resolve().parent


def achar_raiz() -> Path:
    for var in ("PROJETO_RAIZ", "CLAUDE_PROJECT_DIR"):
        v = os.environ.get(var)
        if v and Path(v).is_dir():
            return Path(v).resolve()
    # layout padrão: <raiz>/<ai_dir>/scripts/harness_config.py
    if AQUI.name == "scripts" and AQUI.parent.parent != AQUI.parent:
        return AQUI.parent.parent
    return Path.cwd().resolve()


def _mesclar(base: dict, extra: dict) -> dict:
    saida = dict(base)
    for k, v in (extra or {}).items():
        if k.startswith("_"):
            continue
        if isinstance(v, dict) and isinstance(saida.get(k), dict):
            saida[k] = _mesclar(saida[k], v)
        else:
            saida[k] = v
    return saida


class Config:
    def __init__(self, raiz: Path, dados: dict, arquivo):
        self.raiz = raiz
        self.dados = dados
        self.arquivo = arquivo

    def get(self, chave, padrao=None):
        return self.dados.get(chave, padrao)

    def rel(self, chave) -> str:
        return str(self.dados[chave]).strip("/")

    def p(self, chave) -> Path:
        return self.raiz / self.rel(chave)

    @property
    def runtimes_skills(self):
        return list(self.dados["runtimes"]["skills"])

    @property
    def runtime_agentes_md(self) -> str:
        return self.dados["runtimes"]["agentes_md"]

    @property
    def runtime_agentes_toml(self) -> str:
        return self.dados["runtimes"]["agentes_toml"]

    @property
    def runtime_comandos(self) -> str:
        return self.dados["runtimes"]["comandos"]

    @property
    def sync(self) -> dict:
        return self.dados["sincronizacao"]

    @property
    def script_dir(self) -> Path:
        return self.p("scripts")


def _achar_arquivo(raiz: Path):
    env = os.environ.get("HARNESS_CONFIG")
    if env:
        return Path(env).expanduser()
    for cand in (AQUI.parent / "harness.config.json", raiz / "harness.config.json",
                 raiz / "ia" / "harness.config.json"):
        if cand.is_file():
            return cand
    return None


def carregar() -> Config:
    raiz = achar_raiz()
    arq = _achar_arquivo(raiz)
    dados = PADRAO
    if arq is not None:
        try:
            dados = _mesclar(PADRAO, json.loads(arq.read_text(encoding="utf-8")))
        except (OSError, ValueError) as e:
            sys.exit(f"! harness.config.json ilegível ({arq}): {e}")
    return Config(raiz, dados, arq)


def com_raiz(raiz) -> Config:
    """Mesma configuração, com outra raiz (testes e ferramentas que recebem --root)."""
    base = carregar()
    return Config(Path(raiz).resolve(), base.dados, base.arquivo)


def _sh(c: Config) -> str:
    q = shlex.quote
    linhas = [f"HC_RAIZ={q(str(c.raiz))}",
              f"HC_ARQUIVO={q(str(c.arquivo) if c.arquivo else '')}"]
    for chave, v in c.dados.items():
        if isinstance(v, (str, int)) and not isinstance(v, bool):
            linhas.append(f"HC_{chave.upper()}={q(str(v))}")
    rt = c.dados["runtimes"]
    linhas.append("HC_RUNTIMES_SKILLS=(" + " ".join(q(x) for x in rt["skills"]) + ")")
    linhas.append(f"HC_RUNTIME_AGENTES_MD={q(rt['agentes_md'])}")
    linhas.append(f"HC_RUNTIME_AGENTES_TOML={q(rt['agentes_toml'])}")
    linhas.append(f"HC_RUNTIME_COMANDOS={q(rt['comandos'])}")
    s = c.sync
    remote = os.environ.get("HARNESS_RCLONE") or s.get("remote", "")
    ativa = os.environ.get("HARNESS_SYNC")
    ativa = (ativa == "1") if ativa in ("0", "1") else bool(s.get("ativa"))
    linhas.append(f"HC_SYNC_ATIVA={'1' if ativa else '0'}")
    linhas.append(f"HC_SYNC_METODO={q(str(s.get('metodo', 'rclone')))}")
    linhas.append(f"HC_SYNC_REMOTE={q(remote)}")
    linhas.append(f"HC_SYNC_TETO={int(s.get('teto_s', 60))}")
    linhas.append(f"HC_AGENDAMENTO_PREFIXO={q(c.dados['agendamento']['prefixo'])}")
    return "\n".join(linhas)


if __name__ == "__main__":
    cfg = carregar()
    a = sys.argv[1:]
    if a[:1] == ["--sh"]:
        print(_sh(cfg))
    elif a[:1] == ["--get"] and len(a) == 2:
        v = cfg.dados.get(a[1])
        print(v if isinstance(v, (str, int)) else json.dumps(v, ensure_ascii=False))
    elif a[:1] == ["--raiz"]:
        print(cfg.raiz)
    elif a[:1] == ["--json"]:
        print(json.dumps({"raiz": str(cfg.raiz), "arquivo": str(cfg.arquivo or ""), **cfg.dados},
                         ensure_ascii=False, indent=2))
    else:
        sys.exit(__doc__)
