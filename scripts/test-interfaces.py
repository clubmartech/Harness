#!/usr/bin/env python3
"""Testes dos contratos: preservação de fontes, deriva, descoberta e referências."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec=importlib.util.spec_from_file_location('interfaces',Path(__file__).with_name('interfaces.py'))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class InterfacesTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve()/'Projeto com espaços';self.root.mkdir()
        self.data={'perfis':{'teste':{'componentes':['regra'],'verificacao':'Conferir resultado.'}},
                   'componentes':{'regra':{'nome':'Regra','arquivo':'ia/regra.md','quando':'Quando pertinente.'}},'skills':[]}
        self.put('ia/regra.md','# Regra\n')
        for scope,area,name in [('propria','proprias','autoral'),('externa','externas','fornecedor')]:
            s={'id':scope+':'+name,'nome':name,'escopo':scope,'fonte':f'ia/skills/{area}/{name}/SKILL.md','perfil':'teste',
               'quando':'Quando necessário.','entrada':'Pedido.','saida':'Artefato.','limite':'Escopo.','relacoes':[]}
            self.data['skills'].append(s)
            self.put(s['fonte'],f'---\nname: {name}\ndescription: Exemplo de teste\n---\n\n# Método\n[recurso](../../errado.md)\n')
        self.data['skills'][1]['substituicoes_runtime']=[['../../errado.md','../correto.md']]
        self.ids={s['id']:s for s in self.data['skills']}
    def put(self,path,text):
        p=self.root/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text);return p
    def run_all(self):
        return m.generate(self.root,self.data,self.ids)+m.runtime(self.root,self.data,self.ids)+m.bridge(self.root)
    def test_leitura_retida_e_inconclusiva(self):
        import signal, sys, time
        from unittest.mock import patch
        original_alarm=signal.alarm
        original_handler=signal.getsignal(signal.SIGALRM)
        try:
            with patch.object(sys,'argv',['interfaces.py','--comparar','origem','runtime']), \
                 patch.object(m,'root_at',return_value=self.root), \
                 patch.object(m,'load',return_value=(self.data,self.ids)), \
                 patch.object(m,'compare',side_effect=lambda *a:time.sleep(5)), \
                 patch.object(signal,'alarm',side_effect=lambda n:original_alarm(1 if n else 0)):
                self.assertEqual(m.main(),3)
        finally:
            original_alarm(0)
            signal.signal(signal.SIGALRM,original_handler)

    def test_idempotencia(self):
        self.assertGreater(self.run_all(),0);self.assertEqual(self.run_all(),0)
    def test_fornecedor_intacto_adaptacao_apenas_no_runtime(self):
        p=self.root/self.data['skills'][1]['fonte'];original=p.read_bytes();self.run_all()
        self.assertEqual(p.read_bytes(),original)
        for base in m.RUNTIMES:
            txt=(self.root/base/'fornecedor/SKILL.md').read_text()
            self.assertIn('../correto.md',txt);self.assertNotIn('../../errado.md',txt)
            self.assertEqual(txt.count(m.START),1)
    def test_preserva_recursos_na_regeneracao(self):
        p=self.put('.agents/skills/fornecedor/assets/existente.txt','asset do usuário')
        self.run_all();self.assertEqual(p.read_text(),'asset do usuário')
    def test_dependencia_desconhecida(self):
        self.data['skills'][0]['relacoes']=[{'skill':'ausente','quando':'Condicional','entregar':'Pedido'}]
        self.assertTrue(any('destino desconhecido' in x for x in m.validate(self.root,self.data,self.ids)))
    def test_cobertura_obrigatoria(self):
        self.put('ia/skills/proprias/nova/SKILL.md','---\nname: nova\n---\n')
        self.assertTrue(any('Skill sem contrato' in x for x in m.validate(self.root,self.data,self.ids)))
    def test_colisao_de_runtime(self):
        self.data['skills'][1]['nome']='autoral'
        self.assertIn('Nomes de runtime repetidos',m.validate(self.root,self.data,self.ids))
    def test_compare_aceita_overlay_e_detecta_deriva(self):
        self.run_all();source=(self.root/self.data['skills'][1]['fonte']).parent;runtime=self.root/'.agents/skills/fornecedor'
        self.assertEqual(m.compare(self.root,source,runtime,self.data,self.ids),[])
        p=runtime/'SKILL.md';p.write_text(p.read_text()+'mudança não declarada\n')
        self.assertTrue(m.compare(self.root,source,runtime,self.data,self.ids))
    def test_pontes_portaveis(self):
        self.run_all()
        for area in ('ia','ia/skills','ia/skills/proprias'):
            p=self.root/area/'.agents/skills'
            self.assertTrue(p.is_symlink());self.assertEqual(p.resolve(),self.root/'.agents/skills')
        destination=self.root.with_name('Outro projeto');self.root.rename(destination)
        self.assertEqual((destination/'ia/skills/proprias/.agents/skills').resolve(),destination/'.agents/skills')
    def test_ponte_nao_sobrescreve_diretorio(self):
        p=self.put('ia/.agents/skills/local/SKILL.md','conteúdo existente')
        with self.assertRaises(ValueError):m.bridge(self.root)
        self.assertEqual(p.read_text(),'conteúdo existente')
    def test_simulacao_nao_escreve(self):
        before={str(p.relative_to(self.root)):p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        m.generate(self.root,self.data,self.ids,True);m.runtime(self.root,self.data,self.ids,True);m.bridge(self.root,True)
        after={str(p.relative_to(self.root)):p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        self.assertEqual(before,after)

if __name__=='__main__':unittest.main()
