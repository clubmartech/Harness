#!/usr/bin/env python3
"""Regressão: I/O bloqueado, acesso negado e links não podem virar sucesso falso."""
import contextlib
import importlib.util
import io
import os
from pathlib import Path
import sys
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch
from unittest.mock import Mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent))
from sonda_caminhos import SondaCaminhos


class SondaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()

    def test_existente_ausente_symlink_e_diretorio(self):
        arquivo = self.root / "nome com espaço e acentuação.md"
        arquivo.write_text("ok")
        link = self.root / "link"
        link.symlink_to(arquivo)
        quebrado = self.root / "quebrado"
        quebrado.symlink_to(self.root / "ausente")
        with SondaCaminhos() as s:
            for p, esperado in ((arquivo, "existe"), (self.root, "existe"),
                                (link, "existe"), (quebrado, "ausente"),
                                (arquivo / "filho", "ausente")):
                self.assertEqual(s.verificar(p)[0], esperado)
            self.assertEqual(s.verificar(arquivo), ("existe", ""))
            self.assertEqual(len(s.cache), 5)

    def test_bloqueio_tem_prazo_e_proxima_consulta_recupera(self):
        worker = self.root / "worker.py"
        worker.write_text(
            'import json,sys,time\n'
            'for linha in sys.stdin:\n'
            ' p=json.loads(linha)\n'
            ' if p=="lento": time.sleep(30)\n'
            ' print(json.dumps(["existe", ""]),flush=True)\n')
        inicio = time.monotonic()
        with SondaCaminhos(timeout=0.4, comando=[sys.executable, "-u", str(worker)]) as s:
            self.assertEqual(s.verificar("lento")[0], "inconclusivo")
            self.assertIsNone(s.processo)
            self.assertEqual(s.verificar("normal"), ("existe", ""))
            processo = s.processo
        self.assertIsNotNone(processo.poll())
        self.assertLess(time.monotonic() - inicio, 3)

    def test_acesso_negado_nao_e_ausencia(self):
        spec = importlib.util.spec_from_file_location("sonda_test", Path(__file__).with_name("sonda_caminhos.py"))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        saida = io.StringIO()
        with patch.object(m.sys, "stdin", io.StringIO('"negado"\n')), \
             patch.object(m.os, "stat", side_effect=PermissionError(13, "acesso negado")), \
             contextlib.redirect_stdout(saida):
            m.worker()
        self.assertIn('"inconclusivo"', saida.getvalue())
        self.assertNotIn('"ausente"', saida.getvalue())

    def test_processo_retido_nao_acumula_workers(self):
        with SondaCaminhos() as s:
            s.pendente = Mock()
            s.pendente.poll.return_value = None
            with patch('sonda_caminhos.subprocess.Popen') as abrir:
                self.assertEqual(s.verificar('outro')[0], 'inconclusivo')
                abrir.assert_not_called()
            s.pendente = None


class CatalogoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        (self.root / "INDICE.md").write_text("índice")
        (self.root / "ia").mkdir()
        spec = importlib.util.spec_from_file_location("catalogo_test", Path(__file__).with_name("catalogo.py"))
        self.m = importlib.util.module_from_spec(spec)
        with patch.dict(os.environ, {"PROJETO_RAIZ": str(self.root)}):
            spec.loader.exec_module(self.m)
        self.doc = self.root / "ia/doc.md"

    def validar(self, texto, status, excecoes=None):
        self.doc.write_text(texto)
        m = self.m
        out = io.StringIO()
        with patch.object(m, "docs", return_value=[self.doc]), \
             patch.object(m, "EXCECOES", excecoes or {}), \
             patch.object(m, "checar_estado", return_value=[]), \
             patch.object(m, "estado", return_value={}), \
             patch.object(m, "relatar_disparos"), \
             patch.object(m.SondaCaminhos, "verificar", return_value=status) as probe, \
             contextlib.redirect_stdout(out):
            erros = m.validar()
        return erros, out.getvalue(), probe.call_count

    def test_inconclusivo_falha_sem_tudo_verificado(self):
        erros, out, _ = self.validar('[fonte](arquivo.md)', ("inconclusivo", "timeout"))
        self.assertEqual(erros, 1)
        self.assertIn("NÃO VERIFICADO", out)
        self.assertNotIn("todo caminho citado existe", out)

    def test_ausente_e_reportado(self):
        erros, out, _ = self.validar('[fonte](arquivo.md)', ("ausente", ""))
        self.assertEqual(erros, 1)
        self.assertIn("não existe", out)

    def test_excecao_nao_dispara_io(self):
        erros, _, chamadas = self.validar('[fonte](arquivo.md)', ("inconclusivo", "timeout"),
                                          {"arquivo.md": "ausência deliberada"})
        self.assertEqual(erros, 0)
        self.assertEqual(chamadas, 0)

    def test_resolver_nao_faz_io_nem_perde_symlinks(self):
        with patch.object(Path, "resolve", side_effect=AssertionError("I/O fora da sonda")):
            alvo, _ = self.m.resolver("link/../arquivo.md", self.doc, True)
        self.assertEqual(str(alvo), str(self.doc.parent / "link/../arquivo.md"))

    def test_historico_nao_e_dependencia_ativa(self):
        erros, out, chamadas = self.validar(
            '# Doc\n## Histórico\n| 2020-01-01 | [antigo](antigo.md) |\n'
            '## Uso atual\n[atual](atual.md)\n', ("ausente", ""))
        self.assertEqual(erros, 1)
        self.assertEqual(chamadas, 1)
        self.assertIn("atual.md", out)
        self.assertNotIn("antigo.md", out)

    def test_historico_sem_data_continua_validado(self):
        erros, out, chamadas = self.validar(
            '# Doc\n## Histórico\n[ativo](ativo.md)\n', ("ausente", ""))
        self.assertEqual(erros, 1)
        self.assertEqual(chamadas, 1)
        self.assertIn('ativo.md', out)

    def test_doctor_acusa_falha_do_catalogo_sem_saida(self):
        script = Path(__file__).with_name("doctor.sh").read_text()
        inicio = script.index('if command -v python3', script.index('=== 3c.'))
        fim = script.index('echo "=== 4.', inicio)
        trecho = script[inicio:fim]
        prefixo = ('ROOT="$1"; SRC_SKILLS="$1/ia/skills"; HC_CATALOGO_GERADO="ia/skills/CATALOGO-GERADO.md"; problemas=0\n'
                   'alerta() { printf "  ! %s\\n" "$*"; problemas=$((problemas+1)); }\n'
                   'ok() { :; }\npython3() { return 7; }\n')
        resultado = subprocess.run(['bash', '-c', prefixo + trecho, 'teste', str(self.root)],
                                   text=True, capture_output=True, timeout=3)
        self.assertIn('não concluiu (código 7)', resultado.stdout)
        self.assertNotIn('todo caminho citado existe', resultado.stdout)


if __name__ == "__main__":
    unittest.main()
