"""Stage reviewed prompt adapters, without adding any model or MCP."""
from pathlib import Path
import argparse
import json
import shutil

src = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('host', choices=['muse', 'opencode', 'claude', 'generic'])
parser.add_argument('destination', type=Path, nargs='?')
parser.add_argument('--check', action='store_true', help='Verify Muse installation without writing files')
args = parser.parse_args()
if args.destination is None:
    if args.host != 'muse' or not args.check:
        parser.error('specify a dedicated destination')
    args.destination = Path.home()/'.config'/'muse'/'plugins'/'super-agency'
dest = args.destination.expanduser().absolute()
if dest.resolve() != dest or dest.name != 'super-agency' or dest == src.parent:
    parser.error('use a dedicated, unlinked super-agency plugin directory')
if dest.exists() and any(dest.iterdir()) and not (dest/'router.mjs').exists():
    parser.error('refusing to overwrite a different plugin')
shared=('glossary.json','quality.mjs','specialists.json','router.mjs')
if args.check and args.host!='muse':
    parser.error('--check currently supports Muse')
if args.host=='muse':
    node=shutil.which('node')
    if not node:
        parser.error('Node required for the Muse hook')
    targets=(*shared,'muse.mjs','guard.mjs','.muse-plugin/plugin.json')
    for name in targets:
        f=dest/name
        if f.resolve()!=f or (f.exists() and (not f.is_file() or f.stat().st_nlink>1)):
            parser.error('unsafe staging target: '+name)
    if args.check:
        for name in targets[:-1]:
            file=dest/name
            if not file.is_file() or file.read_text(encoding='utf8')!=(src/name).read_text(encoding='utf8'):
                parser.error('missing or stale plugin file: '+name)
        try:
            data=json.loads((dest/targets[-1]).read_text(encoding='utf8'))
            hooks=data['capabilities']['hooks']
            if data['name']!='super-agency' or len(hooks)!=2:
                parser.error('unexpected Muse plugin or hook count')
            for key,event,name in [('route','UserPromptSubmit','muse.mjs'),('guard','PreToolUse','guard.mjs')]:
                hook=next(h for h in hooks if h['id']==key)
                command=hook['command']
                if (hook['event']!=event or len(command)!=2 or
                    Path(command[0])!=Path(node) or Path(command[1])!=dest/name):
                    parser.error('stale hook command: '+key+'. Review before restaging and approving.')
        except (OSError,ValueError,KeyError,StopIteration,TypeError) as exc:
            parser.error('invalid Muse manifest: '+str(exc))
        print('Muse plugin files and hook paths match')
        raise SystemExit(0)
dest.mkdir(parents=True,exist_ok=True)
for name in shared:
    shutil.copyfile(src/name,dest/name)
if args.host=='muse':
    shutil.copyfile(src/'muse.mjs',dest/'muse.mjs')
    shutil.copyfile(src/'guard.mjs',dest/'guard.mjs')
    guard=dict(id='guard',event='PreToolUse',command=[node,str(dest/'guard.mjs')],timeoutMs=2000)
    manifest = dest/'.muse-plugin'
    manifest.mkdir(exist_ok=True)
    hook=dict(id='route',event='UserPromptSubmit',command=[node,str(dest/'muse.mjs')],timeoutMs=2000)
    data=dict(schemaVersion=1,name='super-agency',displayName='Super Agency',version='1.0.0',
              description='Select local specialist guidance for each request',
              compat=dict(source='native',manifestDir='.muse-plugin'),
              capabilities=dict(hooks=[hook,guard],skills=[],commands=[],mcpServers=[],reminders=[]))
    (manifest/'plugin.json').write_text(json.dumps(data,indent=2)+'\n',encoding='utf8')
elif args.host=='opencode':
    shutil.copyfile(src/'opencode.mjs',dest/'index.js')
    (dest/'package.json').write_text(json.dumps(dict(name='super-agency',version='1.0.0',type='module',private=True))+'\n',encoding='utf8')
elif args.host=='claude':
    node = shutil.which('node')
    if not node:
        parser.error('Node required for the Claude hook')
    shutil.copyfile(src/'claude.mjs',dest/'claude.mjs')
    manifest = dest/'.claude-plugin'
    manifest.mkdir(exist_ok=True)
    data=dict(name='super-agency',version='1.0.0',
              description='Select local specialist guidance for each request')
    (manifest/'plugin.json').write_text(json.dumps(data,indent=2)+'\n',encoding='utf8')
    hooks = dest/'hooks'
    hooks.mkdir(exist_ok=True)
    hook=dict(type='command',command=f'"{node}" "${{CLAUDE_PLUGIN_ROOT}}/claude.mjs"',timeout=10)
    payload=dict(hooks=dict(UserPromptSubmit=[dict(matcher='',hooks=[hook])]))
    (hooks/'hooks.json').write_text(json.dumps(payload,indent=2)+'\n',encoding='utf8')
else:
    shutil.copyfile(src/'generic.mjs',dest/'generic.mjs')
print(dest)
