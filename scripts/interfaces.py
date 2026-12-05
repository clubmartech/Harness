#!/usr/bin/env python3
"""Gera e confere contratos entre skills sem alterar originais de fornecedores.

Fonte: o arquivo `contratos_skills` do config (padrão ia/skills/interfaces.json). Saídas: catálogo e
interfaces das próprias; adaptações nos runtimes são derivadas da mesma fonte. Não publica nem chama
modelos. Os contratos são opcionais: sem o arquivo, --validar passa e --comparar vira comparação byte a byte.
"""
import argparse
import json
import os
from pathlib import Path
import re
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness_config
START = '<!-- INTERFACE:BEGIN -->'
END = '<!-- INTERFACE:END -->'
BLOCK = re.compile(r'\n?<!-- INTERFACE:BEGIN -->.*?<!-- INTERFACE:END -->\n?', re.S)
RUNTIMES = tuple(harness_config.carregar().runtimes_skills)

def C(root):
    return harness_config.com_raiz(root)

def root_at(path=None):
    if path:
        return Path(path).resolve()
    return harness_config.carregar().raiz

def write(path, text, dry=False):
    old = path.read_text() if path.exists() else None
    if old == text:
        return False
    if not dry:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                         prefix='.'+path.name+'.', delete=False) as handle:
            tmp = Path(handle.name)
            handle.write(text)
        try:
            tmp.chmod(path.stat().st_mode & 0o777 if path.exists() else 0o644)
            os.replace(tmp, path)
        finally:
            if tmp.exists(): tmp.unlink()
    return True

def load(root):
    arq = C(root).p('contratos_skills')
    if not arq.is_file():
        return {'skills': [], 'perfis': {}, 'componentes': {}, 'sem_contratos': True}, {}
    data = json.loads(arq.read_text())
    byid = {s['id']: s for s in data['skills']}
    if len(byid) != len(data['skills']):
        raise ValueError('IDs repetidos em interfaces.json')
    return data, byid

def description(skill_md):
    """description do frontmatter, achatada numa linha (aceita >-, | e aspas)."""
    text = skill_md.read_text()
    if not text.startswith('---'):
        return ''
    head = text.split('\n---', 1)[0]
    m = re.search(r'^description:[ \t]*(.*?)(?=^[A-Za-z0-9_-]+:|\Z)', head, re.S | re.M)
    if not m:
        return ''
    v = m.group(1).strip()
    if v[:2] in ('>-', '|-') or v[:1] in ('>', '|'):
        v = v.split('\n', 1)[1] if '\n' in v else ''
    v = ' '.join(v.split())
    if len(v) > 1 and v[0] == v[-1] and v[0] in '"\'':
        v = v[1:-1].replace('\\"', '"')
    return v

def sync_quando(root, data, dry=False):
    """O `quando` das próprias é a description da SKILL.md. Copiado à mão, deriva: contratos
    continuam mandando para skills já fundidas ou renomeadas."""
    changed = 0
    for s in data['skills']:
        if s['escopo'] != 'propria':
            continue
        d = description(root / s['fonte'])
        if d and ' '.join(s.get('quando', '').split()) != d:
            s['quando'] = d
            changed += 1
    if changed:
        write(C(root).p('contratos_skills'),
              json.dumps(data, ensure_ascii=False, indent=2) + '\n', dry)
    return changed

def validate(root, data, byid):
    errors = []
    if data.get('sem_contratos'):
        return errors   # contratos são opcionais
    c = C(root)
    names = [s['nome'] for s in byid.values() if s['escopo'] in ('propria','externa')]
    if len(set(names)) != len(names): errors.append('Nomes de runtime repetidos')
    profiles = data['perfis']
    components = data['componentes']
    expected = {str(p.relative_to(root)) for area in (c.p('fonte_skills'), c.p('fonte_externas'))
                for p in area.glob('*/SKILL.md')
                if not p.parent.name.startswith(('.', '_'))}
    declared = {s['fonte'] for s in byid.values() if s['escopo'] in ('propria','externa')}
    for path in sorted(expected - declared):
        errors.append('Skill sem contrato: ' + path)
    for path in sorted(declared - expected):
        errors.append('Contrato sem skill: ' + path)
    for key, c in components.items():
        if not (root/c['arquivo']).is_file():
            errors.append('Componente ausente: '+c['arquivo'])
    for key, p in profiles.items():
        for c in p['componentes']:
            if c not in components:
                errors.append(f'Perfil {key}: componente desconhecido {c}')
    for s in byid.values():
        if s['perfil'] not in profiles:
            errors.append(s['id']+': perfil desconhecido')
        for key in ('quando','entrada','saida','limite'):
            if not s.get(key): errors.append(s['id']+': campo vazio '+key)
        for edge in s['relacoes']:
            if edge['skill'] not in byid:
                errors.append(s['id']+': destino desconhecido '+edge['skill'])
            if edge['skill']==s['id']:
                errors.append(s['id']+': encaminhamento recursivo')
            if not edge.get('quando') or not edge.get('entregar'):
                errors.append(s['id']+': relação sem condição ou insumo')
    return errors

def anchor(id_):
    return id_.replace(':','-').replace('/','-').lower()

def contract(s, data, byid, catalog=False):
    p = data['perfis'][s['perfil']]
    text = [f"# Interface — {s['nome']}", '',
            'Documento gerado por `interfaces.py` (pasta de scripts do harness); editar o contrato no arquivo de contratos (`contratos_skills` do config).', '',
            f"**Quando entra:** {s['quando']}", '',
            f"**Recebe:** {s['entrada']}", '',
            f"**Entrega:** {s['saida']}", '',
            f"**Fronteira:** {s['limite']}", '',
            '## Componentes de contexto', '',
            'Os caminhos abaixo são relativos à raiz do projeto, não à pasta desta skill. Abra somente o componente necessário ao pedido. A instrução atual do usuário e as permissões do ambiente prevalecem sobre estes contratos.', '']
    for c in p['componentes']:
        item = data['componentes'][c]
        text.append(f"- **{item['nome']}** — `{item['arquivo']}`. {item['quando']}")
    text.extend(['', '## Relações', ''])
    if not s['relacoes']:
        text.append('Finalize a tarefa no seu escopo. Um novo encaminhamento depende de uma necessidade concreta, não de completar uma cadeia por hábito.')
    for edge in s['relacoes']:
        target = byid[edge['skill']]
        text.append(f"- **{edge['quando']} → {target['nome']}** (`{target['id']}`). Entregue: {edge['entregar']}. "
                    f"Localização: `{target['fonte']}`.")
    text.extend(['', '## Passagem e verificação', '',
                 'Passe objetivo, fatos com fonte, decisões já tomadas, artefatos, restrições e pendências. Reutilize o briefing; pergunte somente o que ainda muda materialmente a execução. Encaminhamento não é autorização para delegar a outro agente, publicar, enviar, gastar ou alterar outro sistema.', '',
                 p['verificacao'], '',
                 'A skill seguinte preserva a distinção entre fato, hipótese, exemplo e proposta. Memória pessoal, voz assinada e fatos do negócio permanecem nas respectivas fontes.', ''])
    return '\n'.join(text)

def own_block():
    return '\n'+START+'\n## Interface de entrada e passagem\n\nConsulte [o contrato desta skill](references/interface.md) quando precisar escolher contexto, formato ou encaminhar o resultado. Ele define entrada, saída, limites e relações; o método específico continua abaixo.\n'+END+'\n'

def insert_after_frontmatter(text, block):
    text = BLOCK.sub('\n', text)
    m = re.match(r'\A---\s*\n.*?\n---[^\n]*\n', text, re.S)
    if not m:
        raise ValueError('SKILL.md sem frontmatter reconhecível')
    return text[:m.end()].rstrip()+'\n'+block+'\n'+text[m.end():].lstrip()

def generate(root, data, byid, dry=False):
    changed = 0
    for s in byid.values():
        if s['escopo'] != 'propria': continue
        skill = root/s['fonte']
        changed += write(skill.parent/'references/interface.md', contract(s,data,byid), dry)
        changed += write(skill, insert_after_frontmatter(skill.read_text(), own_block()), dry)
    counts = {kind: sum(s['escopo']==kind for s in byid.values()) for kind in sorted({s['escopo'] for s in byid.values()})}
    lines = ['# Interfaces entre skills', '',
             'Gerado por `interfaces.py` a partir de `interfaces.json`. Este índice localiza contratos; não manda carregar todas as skills. Procure pelo id ou nome e leia a seção correspondente.', '',
             '**Cobertura:** '+ ' · '.join(f'{v} {k}' for k,v in counts.items())+'.', '',
             '## Como escolher', '',
             '1. Identifique o verbo, o artefato e quem assina. Se o pedido é claro, entre direto na skill específica.',
             '2. Produção por canal usa a skill do canal; método técnico usa a própria transferível; externa aprofunda o método. O contexto do projeto determina marca, negócio e caminhos.',
             '3. Para documentos, use a skill nativa do formato quando o ambiente tiver uma. Outras versões permanecem disponíveis para seu ambiente específico.',
             '4. Um fluxo encaminha somente quando a condição da relação ocorreu. Não passe por todas as skills e não reabra decisões já dadas.', '',
             '## Fontes por componente', '', '| Componente | Fonte do contrato |', '| --- | --- |']
    for c in data['componentes'].values():
        rel=os.path.relpath(root/c['arquivo'],C(root).p('skills'))
        lines.append(f"| {c['nome']} | [{c['nome']}]({rel}) |")
    lines += ['', '## Índice', '', '| Skill | Escopo | Entrada no sistema |', '| --- | --- | --- |']
    for s in byid.values():
        label=s['quando'].replace('|','/').replace('\n',' ')
        lines.append(f"| [{s['nome']}](#{anchor(s['id'])}) | {s['escopo']} | {label} |")
    for s in byid.values():
        lines += ['', f'<a id="{anchor(s["id"])}"></a>', '']
        lines.append(contract(s,data,byid).replace('# Interface —','##',1))
    changed += write(C(root).p('interfaces_md'),'\n'.join(lines)+'\n',dry)
    return changed

def runtime_text(source_text, s, runtime_file, root):
    if s['escopo']=='propria':
        return source_text
    for old,new in s.get('substituicoes_runtime',[]):
        source_text=source_text.replace(old,new)
    rel=os.path.relpath(C(root).p('interfaces_md'),runtime_file.parent)
    block = '\n'+START+f"\n**Interface do projeto:** [entrada, saída, contexto e relações]({rel}#{anchor(s['id'])}). Leia esta seção quando a tarefa envolver padrões do projeto ou passagem para outra skill. O conteúdo original abaixo é mantido; adaptações ficam declaradas em `interfaces.json` (`contratos_skills` do config).\n"+END+'\n'
    return insert_after_frontmatter(source_text,block)

def runtime_source(root,s):
    return root/s['fonte']

def runtime(root,data,byid,dry=False):
    changed=0
    for base in RUNTIMES:
        for s in byid.values():
            if s['escopo'] not in ('propria','externa'):continue
            target=root/base/s['nome']/'SKILL.md'
            source=runtime_source(root,s)
            if not source.is_file():raise ValueError('Fonte do runtime ausente: '+str(source))
            changed += write(target,runtime_text(source.read_text(),s,target,root),dry)
            if s['escopo']=='propria':
                changed += write(target.parent/'references/interface.md',contract(s,data,byid),dry)
    return changed

def compare(root,source,runtime_dir,data,byid):
    source=Path(source);runtime_dir=Path(runtime_dir)
    s=next((s for s in byid.values() if s['escopo'] in ('propria','externa') and (root/s['fonte']).parent==source),None)
    if not s and not data.get('sem_contratos'):return ['Fonte sem contrato: '+str(source)]
    errors=[]
    def files(p):
        return {str(f.relative_to(p)):f for f in p.rglob('*') if f.is_file() and '__pycache__' not in f.parts}
    a,b=files(source),files(runtime_dir)
    for name in sorted(set(a)|set(b)):
        if name not in a or name not in b:
            errors.append('Arquivo diferente: '+name);continue
        expected=a[name].read_bytes()
        if name=='SKILL.md' and s:expected=runtime_text(expected.decode(),s,b[name],root).encode()
        if expected!=b[name].read_bytes():errors.append('Conteúdo diferente: '+name)
    return errors

def bridge(root,dry=False):
    changed=0
    c=C(root)
    for area in (c.rel('ai_dir'),c.rel('skills'),c.rel('fonte_skills')):
        target=root/area/'.agents/skills'
        relative=os.path.relpath(root/'.agents/skills',target.parent)
        if target.is_symlink():
            if os.readlink(target)!=relative:raise ValueError('Ponte existente aponta para outro destino: '+str(target))
            continue
        if target.exists():raise ValueError('Diretório real existente; não sobrescrito: '+str(target))
        if not dry:
            target.parent.mkdir(parents=True,exist_ok=True)
            target.symlink_to(relative,target_is_directory=True)
        changed+=1
    return changed

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root');ap.add_argument('--validar',action='store_true')
    ap.add_argument('--gerar',action='store_true');ap.add_argument('--runtime',action='store_true')
    ap.add_argument('--pontes',action='store_true');ap.add_argument('--dry-run',action='store_true')
    ap.add_argument('--comparar',nargs=2,metavar=('FONTE','RUNTIME'))
    args=ap.parse_args()
    if args.comparar:
        # File Provider pode reter read() sem devolver OSError. Isso é leitura
        # inconclusiva (código 3), nunca evidência de conteúdo diferente.
        import signal
        def leitura_expirada(signum, frame):
            raise OSError('prazo de 15s excedido na comparação; leitura da pasta sincronizada inconclusiva')
        signal.signal(signal.SIGALRM, leitura_expirada)
        signal.alarm(15)
    try:
        root=root_at(args.root);data,byid=load(root)
        # Contrato novo nasce com `quando` vazio: sincronizar da description antes de validar.
        sincronizadas=sync_quando(root,data,args.dry_run) if args.gerar else 0
        # O doctor valida o catálogo uma vez antes das comparações por diretório.
        errors=[] if args.comparar else validate(root,data,byid)
        if errors:raise ValueError('\n'.join(errors))
        n=0
        if args.gerar:n+=sincronizadas;n+=generate(root,data,byid,args.dry_run)
        if args.runtime:n+=runtime(root,data,byid,args.dry_run)
        if args.pontes:n+=bridge(root,args.dry_run)
        if args.comparar:
            errors=compare(root,*args.comparar,data,byid)
            if errors:raise ValueError('\n'.join(errors))
        if not args.comparar:print(json.dumps({'contratos':len(byid),'alteracoes':n,'simulacao':args.dry_run},ensure_ascii=False))
    except OSError as e:
        # Arquivo que a nuvem não baixou (dataless) não abre em execução agendada (launchd):
        # é "não lido", não "diferente" — senão vira centenas de alarmes falsos no vigia.
        print('Ilegível: '+str(e),file=sys.stderr);return 3
    except (ValueError,KeyError) as e:
        print(str(e),file=sys.stderr);return 1
    finally:
        if args.comparar:
            signal.alarm(0)
    return 0

if __name__=='__main__':
    raise SystemExit(main())
