"""Regressões: arquivos preservados e adaptações não viram links operacionais falsos."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('catalogo', Path(__file__).with_name('catalogo.py'))
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)

class Auditoria(unittest.TestCase):
    def test_historico_preservado_nao_e_instrucao_ativa(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            names = ['skills/proprias/exemplo/SKILL.md',
                     'skills/proprias/exemplo/references/metodo.md',
                     'roles/regra.md',
                     'skills/proprias/exemplo/references/historico/2026/SKILL.md',
                     'skills/externas/_pendentes-exemplo/SKILL.md',
                     'contexto/_arquivo/antigo.md']
            for n in names:
                p = root/n; p.parent.mkdir(parents=True, exist_ok=True); p.write_text('[falta](ausente.md)')
            with patch.object(api, 'AI', root):
                active = {str(p.relative_to(root)) for p in api.docs()}
            self.assertEqual(active, set(names[:3]))

    def test_destino_adaptado_e_verificado_sem_editar_original(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); p = root/'ia/skills/externas/exemplo/SKILL.md'
            p.parent.mkdir(parents=True); source = '[musica](../ausente/SKILL.md)'; p.write_text(source)
            adaptations = {str(p.relative_to(root)): [['../ausente/SKILL.md', '../media-use/SKILL.md']]}
            with patch.object(api, 'RAIZ', root):
                text = api.texto_operacional(p, adaptations)
            self.assertEqual(text, '[musica](../media-use/SKILL.md)')
            self.assertEqual(p.read_text(), source)

    def test_referencia_ativa_sem_adaptacao_permanece_visivel(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); p = root/'ativo.md'; p.write_text('[falta](inexistente.md)')
            with patch.object(api, 'RAIZ', root):
                text = api.texto_operacional(p, {})
            self.assertIn('inexistente.md', text)

if __name__ == '__main__':
    unittest.main()
