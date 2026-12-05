#!/usr/bin/env python3
"""Regenera uma skill própria isoladamente, preservando a validação global do instalador."""
import argparse
import hashlib
import importlib.util
import json
import os
import tempfile
from pathlib import Path
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness_config

def main():
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('nome');ap.add_argument('--dry-run',action='store_true')
 args=ap.parse_args()
 cfg=harness_config.carregar();root=cfg.raiz;aqui=Path(__file__).resolve().parent
 guard=subprocess.run(['bash',str(aqui/'conferir-sync.sh')],capture_output=True,text=True,timeout=60)
 if guard.returncode:raise ValueError('Guarda de sincronização falhou: '+guard.stdout)
 spec=importlib.util.spec_from_file_location('interfaces',aqui/'interfaces.py')
 api=importlib.util.module_from_spec(spec);spec.loader.exec_module(api)
 data,byid=api.load(root)
 selected=[s for s in byid.values() if s['nome']==args.nome and s['escopo']=='propria']
 if len(selected)!=1:raise ValueError('Skill própria precisa ter um único contrato')
 s=selected[0];source=root/s['fonte'];folder=source.parent
 text=source.read_text()
 if not text.strip():raise ValueError('Fonte vazia')
 api.insert_after_frontmatter(text,api.own_block())
 profile=data['perfis'][s['perfil']]
 for component in profile['componentes']:
  if not (root/data['componentes'][component]['arquivo']).is_file():raise ValueError('Componente da skill ausente: '+component)
 for edge in s['relacoes']:
  if edge['skill'] not in byid:raise ValueError('Relação sem contrato: '+edge['skill'])
 files={p.relative_to(folder):p.read_bytes() for p in folder.rglob('*') if p.is_file() and '__pycache__' not in p.parts}
 contract=api.contract(s,data,byid).encode()
 files[Path('references/interface.md')]=contract
 digest=hashlib.sha256(text.encode()).hexdigest()
 for base in api.RUNTIMES:
  if not (root/base/'_GERADO-NAO-EDITAR.txt').is_file():raise ValueError('Runtime sem declaração de origem: '+base)
 targets=[]
 for base in api.RUNTIMES:
  target=root/base/args.nome
  targets.append(str(target.relative_to(root)))
  for relative,content in files.items():
   dest=target/relative
   if relative==Path('SKILL.md'):content=api.runtime_text(text,s,dest,root).encode()
   if not args.dry_run:
    try:
     decoded=content.decode()
    except UnicodeDecodeError:
     if not dest.exists() or dest.read_bytes()!=content:
      dest.parent.mkdir(parents=True,exist_ok=True)
      with tempfile.NamedTemporaryFile(dir=dest.parent,prefix='.'+dest.name+'.',delete=False) as handle:
       tmp=Path(handle.name);handle.write(content)
      tmp.chmod(dest.stat().st_mode & 0o777 if dest.exists() else 0o644)
      os.replace(tmp,dest)
    else:
     api.write(dest,decoded)
 if not args.dry_run:
  api.write(folder/'references/interface.md',contract.decode())
 if hashlib.sha256(source.read_bytes()).hexdigest()!=digest:raise ValueError('Fonte alterada durante a sincronização; repetir a partir da versão atual')
 errors=[]
 if not args.dry_run:
  for target in targets:errors.extend(api.compare(root,folder,root/target,data,byid))
 if errors:raise ValueError('\n'.join(errors))
 catalog=cfg.p('catalogo_gerado')
 catalog_updated=False
 if not args.dry_run and catalog.exists():
  before=catalog.read_text()
  lines=before.splitlines(keepends=True)
  matches=[n for n,line in enumerate(lines) if line.startswith('| ') and '**'+args.nome+'**' in line]
  if len(matches)==1:
   n=matches[0];parts=lines[n].split('|');size=source.stat().st_size
   parts[2]=' '+f"{size // 1024 or 1}KB ~{max(1, round(size / 4000))}k"+' '
   parts[3]=' '+str(sum(p.is_file() for p in (folder/'references').rglob('*')))+' '
   lines[n]='|'.join(parts)
   updated=''.join(lines)
   if updated!=before:
    if catalog.read_text()!=before:raise ValueError('Catálogo alterado por outra sessão; repetir a atualização')
    api.write(catalog,updated);catalog_updated=True

 print(json.dumps({'skill':args.nome,'fonte':s['fonte'],'runtimes':targets,'arquivos_por_runtime':len(files),'paridade':None if args.dry_run else not errors,'validacao_fonte':True,'simulacao':args.dry_run,'metricas_catalogo_atualizadas':catalog_updated,'escopo':'Somente a skill selecionada; não certifica a saúde global do acervo.'},ensure_ascii=False))
if __name__=='__main__':
 try:main()
 except (OSError,ValueError,KeyError,subprocess.TimeoutExpired) as exc:
  print(str(exc),file=sys.stderr);raise SystemExit(1)
