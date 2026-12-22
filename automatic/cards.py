"""Compile the prompt title index from the specialist catalog."""
from pathlib import Path
import json

root = Path(__file__).resolve().parent
def compile_cards():
    rows=json.loads((root.parent/'agency-index.json').read_text('utf8'))
    names=[name for _,name,_,_ in rows]
    if len(set(names)) != len(rows):
        raise ValueError('ambiguous name')
    return json.dumps(names,ensure_ascii=False,indent=1)+'\n'

if __name__=='__main__':
    (root/'specialists.json').write_text(compile_cards(),encoding='utf8',newline='\n')

