"""Stage reviewed prompt adapters, without adding any model or MCP."""
from pathlib import Path
import argparse
import json
import shutil

src = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('host', choices=['muse', 'opencode', 'claude', 'generic'])
parser.add_argument('destination', type=Path)
args = parser.parse_args()
dest = args.destination.absolute()
if dest.resolve() != dest or dest.name != 'super-agency' or dest == src.parent:
    parser.error('use a dedicated, unlinked super-agency plugin directory')
if dest.exists() and any(dest.iterdir()) and not (dest/'router.mjs').exists():
    parser.error('refusing to overwrite a different plugin')
dest.mkdir(parents=True,exist_ok=True)
for name in ('glossary.json','quality.mjs','specialists.json','router.mjs'):
    shutil.copyfile(src/name,dest/name)
if args.host=='muse':
    node = shutil.which('node')
    if not node:
        parser.error('Node required for the Muse hook')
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
