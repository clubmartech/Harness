"""Regressões da fila de patches (propostas.py) num drive falso; só biblioteca padrão, sem rede."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).with_name("propostas.py")

SKILL = """---
name: exemplo
description: skill de teste
---

# Exemplo

## Armadilhas

- primeira armadilha
"""

DOC_CORTEX_SEM_LINT = """# Doc

texto antigo

## Histórico

| Data | O que mudou | Papel |
|---|---|---|
| 2026-01-01 | criado | cortex |
"""


class Fila(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.raiz = Path(self.tmp.name)
        (self.raiz / "INDICE.md").write_text("x")
        self.skill = self.raiz / "ia/skills/proprias/exemplo/SKILL.md"
        self.skill.parent.mkdir(parents=True)
        self.skill.write_text(SKILL, encoding="utf-8")
        self.fila = self.raiz / "ia/propostas/patches"
        self.env = dict(os.environ, PROJETO_RAIZ=str(self.raiz), PYTHONDONTWRITEBYTECODE="1")

    def tearDown(self):
        self.tmp.cleanup()

    def rodar(self, *args, entrada=None, esperado=0):
        r = subprocess.run([sys.executable, str(SCRIPT), *args], env=self.env, input=entrada,
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, esperado, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def propor(self, antigo="- primeira armadilha\n", novo="- primeira armadilha\n- segunda armadilha\n",
               alvo="ia/skills/proprias/exemplo/SKILL.md", titulo="Acrescentar segunda armadilha", esperado=0):
        spec = {"alvo": alvo, "titulo": titulo, "por_que": "correção do usuário em 2026-11-21",
                "muda": "a skill passa a avisar a segunda armadilha", "se_nao": "o erro se repete",
                "trocas": [{"antigo": antigo, "novo": novo}]}
        return self.rodar("propor", "--spec", "-", entrada=json.dumps(spec), esperado=esperado)

    def pendentes(self):
        return sorted(p.stem for p in self.fila.glob("*.md"))

    def test_propor_nao_aplica_e_aprovar_aplica(self):
        self.propor()
        self.assertEqual(self.skill.read_text(encoding="utf-8"), SKILL)
        [pid] = self.pendentes()
        diff = self.rodar("diff", pid)
        self.assertIn("+- segunda armadilha", diff)
        self.rodar("aprovar", pid, "--decisao", "Ana aprovou no chat", )
        self.assertIn("- segunda armadilha", self.skill.read_text(encoding="utf-8"))
        self.assertEqual(self.pendentes(), [])
        aplicada = (self.fila / "aplicadas" / (pid + ".md")).read_text(encoding="utf-8")
        self.assertIn("status: aplicada", aplicada)
        self.assertIn("Ana aprovou no chat", aplicada)

    def test_formato_preserva_trechos_com_crase_e_linha_final(self):
        antigo = "- primeira armadilha\n"
        novo = "- primeira armadilha\n\n```bash\necho oi\n```\n\n"
        self.propor(antigo=antigo, novo=novo)
        [pid] = self.pendentes()
        self.rodar("aprovar", pid, "--decisao", "teste de formato")
        self.assertEqual(self.skill.read_text(encoding="utf-8"), SKILL.replace(antigo, novo))

    def test_antigo_precisa_casar_uma_vez(self):
        saida = self.propor(antigo="não existe no arquivo", esperado=2)
        self.assertIn("aparece 0 vez", saida)
        self.assertEqual(self.pendentes(), [])

    def test_conflito_quando_alvo_muda(self):
        self.propor()
        [pid] = self.pendentes()
        self.skill.write_text(SKILL.replace("primeira", "outra"), encoding="utf-8")
        self.assertIn("! ", self.rodar("--validar"))
        self.rodar("aprovar", pid, "--decisao", "tentativa sobre arquivo mudado", esperado=1)
        self.assertEqual(self.pendentes(), [pid])

    def test_alvo_gerado_ou_fora_da_area_recusado(self):
        for alvo in (".claude/skills/x/SKILL.md", "ia/skills/proprias/x/SKILL.md.exe", "pasta-fora/x.md", "../fora.md"):
            self.propor(alvo=alvo, esperado=2)
        self.assertEqual(self.pendentes(), [])

    def test_segredo_recusado(self):
        saida = self.propor(novo="- api_key = abcd1234efgh5678ijkl\n", esperado=2)
        self.assertIn("segredo", saida)

    def test_duplicata_recusada(self):
        self.propor()
        self.propor(titulo="mesma coisa com outro título", esperado=2)

    def test_aprovar_exige_decisao_escrita(self):
        self.propor()
        [pid] = self.pendentes()
        self.rodar("aprovar", pid, "--decisao", "ok", esperado=2)
        self.assertEqual(self.skill.read_text(encoding="utf-8"), SKILL)

    def test_rejeitar_move_com_motivo(self):
        self.propor()
        [pid] = self.pendentes()
        self.rodar("rejeitar", pid, "--motivo", "regra só valia para aquela peça")
        self.assertEqual(self.pendentes(), [])
        self.assertTrue((self.fila / "rejeitadas" / (pid + ".md")).exists())
        self.assertEqual(self.skill.read_text(encoding="utf-8"), SKILL)

    def test_reverter_desfaz(self):
        self.propor()
        [pid] = self.pendentes()
        self.rodar("aprovar", pid, "--decisao", "aprovado para teste")
        self.rodar("reverter", pid, "--motivo", "piorou a skill")
        self.assertEqual(self.skill.read_text(encoding="utf-8"), SKILL)
        self.assertIn("status: revertida", (self.fila / "aplicadas" / (pid + ".md")).read_text(encoding="utf-8"))

    def test_historico_ganha_linha(self):
        doc = self.raiz / "ia/skills/proprias/exemplo/references/doc.md"
        doc.parent.mkdir(parents=True)
        doc.write_text(DOC_CORTEX_SEM_LINT, encoding="utf-8")
        self.propor(alvo="ia/skills/proprias/exemplo/references/doc.md", antigo="texto antigo", novo="texto novo")
        [pid] = self.pendentes()
        self.rodar("aprovar", pid, "--decisao", "aprovado para teste")
        texto = doc.read_text(encoding="utf-8")
        self.assertIn("texto novo", texto)
        self.assertRegex(texto, r"\|---\|---\|---\|\n\| \d{4}-\d\d-\d\d \| Acrescentar segunda armadilha \(patch `%s`" % pid)

    def test_criar_arquivo_novo_e_reverter_para_lixeira(self):
        spec = {"alvo": "ia/skills/proprias/exemplo/references/novo.md", "titulo": "Referência nova",
                "por_que": "p", "muda": "m", "se_nao": "s", "criar": "# Novo\n"}
        self.rodar("propor", "--spec", "-", entrada=json.dumps(spec))
        [pid] = self.pendentes()
        self.rodar("aprovar", pid, "--decisao", "aprovado para teste")
        novo = self.raiz / spec["alvo"]
        self.assertEqual(novo.read_text(encoding="utf-8"), "# Novo\n")
        lixeira = self.raiz / "home"
        self.env["HOME"] = str(lixeira)
        self.rodar("reverter", pid, "--motivo", "não precisava")
        self.assertFalse(novo.exists())
        self.assertEqual(len(list((lixeira / ".Trash").iterdir())), 1)

    def test_contexto_vazio_sem_pendencia(self):
        self.assertEqual(self.rodar("--contexto").strip(), "")
        self.propor()
        self.assertIn("1 patch", self.rodar("--contexto"))


if __name__ == "__main__":
    unittest.main()
