"""Read-only playbook discovery. No persistent index or network."""
import json, re, sys, os
from pathlib import Path
root = Path(os.environ.get("SUPER_AGENCY_PROFILE", Path(__file__).resolve().parent)).resolve()
query = sys.argv[1].strip().lstrip('/').casefold() if len(sys.argv)>1 else ''
rows = []
def children(folder):
    if folder.is_symlink() or folder.is_junction() or not folder.is_dir():
        return ()
    return (p for p in sorted(folder.iterdir()) if not p.is_symlink() and not p.is_junction())

def add(key, path, local=False):
    if not path.is_file() or path.is_symlink() or path.resolve()!=path:
        return
    if query and query not in (key.casefold(),key.split('/')[-1].casefold()):
        return
    with path.open(encoding='utf-8-sig',errors='replace') as stream:
        head = stream.read(4096)
    match = re.search(r'(?m)^description:[ \t]*([^\n]+)',head)
    desc = match[1].strip(" '\"")[:200] if match else ''
    if desc in ('>-','>','|-','|','>+','|+'):
        parts = []
        for line in head[match.end():].splitlines():
            if not line.strip():
                continue
            if not line[0].isspace():
                break
            parts.append(line.strip())
        desc = ' '.join(parts)[:200]
    mode = 'auto' if local and re.match(r'\A---\n(?:(?!^---$).)*^mode: auto\n',head,re.M|re.S) else 'manual'
    rows.append([key,desc,mode,path.relative_to(root).as_posix()])

for author in children(root/'skills'):
    for skill in children(author):
        add(author.name+'/'+skill.name,skill/'SKILL.md')
for file in children(root/'playbooks'/'local'):
    if file.suffix=='.md':
        add('local/'+file.stem,file,True)
print(json.dumps(rows,indent=None))
