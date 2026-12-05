"""Regressões isoladas da guarda; só biblioteca padrão, sem rede."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).with_name('conferir-sync.sh')
CONFIG = Path(__file__).with_name('harness_config.py')


class Guarda(unittest.TestCase):
    def executar(self, modo, esperado, ativa=True):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            script = raiz / 'ia/scripts/conferir-sync.sh'
            script.parent.mkdir(parents=True)
            shutil.copyfile(SCRIPT, script)
            shutil.copyfile(CONFIG, script.parent / 'harness_config.py')
            for area in ('skills/proprias', 'skills/externas', 'agents', 'comandos'):
                (raiz / 'ia' / area).mkdir(parents=True)
            binario = raiz / 'bin'
            binario.mkdir()
            rclone = binario / 'rclone'
            rclone.write_text('''#!/bin/bash
if [ "$1" = listremotes ]; then
  [ "$MODO" = sem_remote ] || echo 'gdrive:'
  exit 0
fi
case "$MODO" in
  historico) [[ "$*" = *--files-only*--include* ]] && [[ "$*" != *'--max-depth 2'* ]] && { echo 'carrossel/references/historico/SKILL.md'; exit 0; } ;;
  erro) exit 9 ;;
  agente_diferente) [[ "$*" = *ia/agents*--files-only* ]] && { echo 'agente.md'; exit 0; } ;;
  divergente) echo 'extra/'; exit 0 ;;
  erro_contagem) [[ "$*" = *--files-only* ]] && exit 9 ;;
esac
exit 0
''')
            rclone.chmod(0o700)
            env = dict(os.environ, PATH=str(binario) + ':/usr/bin:/bin', MODO=modo,
                       PROJETO_RAIZ=str(raiz), HARNESS_RCLONE='gdrive:')
            env.pop('HARNESS_CONFIG', None)
            env['HARNESS_SYNC'] = '1' if ativa else '0'
            # Evita qualquer rclone da máquina no caso ausente.
            if modo == 'ausente':
                rclone.unlink()
            r = subprocess.run(['/bin/bash', str(script)], env=env, text=True,
                               capture_output=True, timeout=10)
            self.assertEqual(r.returncode, esperado, r.stdout + r.stderr)
            if esperado:
                self.assertNotIn('✓', r.stdout)

    def test_inventario_vazio_valido(self):
        self.executar('ok', 0)

    def test_erro_na_nuvem_nao_vira_vazio(self):
        self.executar('erro', 2)

    def test_contagem_falha(self):
        self.executar('erro_contagem', 2)

    def test_divergencia(self):
        self.executar('divergente', 2)

    def test_agente_diferente(self):
        self.executar('agente_diferente', 2)

    def test_historico_nao_conta_como_skill_ativa(self):
        self.executar('historico', 0)

    def test_sem_remote(self):
        self.executar('sem_remote', 2)

    def test_sem_rclone(self):
        self.executar('ausente', 2)

    def test_desligada_por_padrao_nao_bloqueia(self):
        # sem rclone e com a guarda desligada: sai 0 sem consultar nada
        self.executar('ausente', 0, ativa=False)


if __name__ == '__main__':
    unittest.main()
