"""Super Agency: local, dependency-free specialist retrieval and team planning."""
import argparse
import sys
from collections import Counter
from functools import lru_cache
from hashlib import sha256
import json
import math
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
INDEX = ROOT / 'agency-index.json'
STOP = set('a an the to of for by and with in on my this from build make use review help me'.split())


def terms(text):
    return set(re.findall(r'[^\W_]+', text.casefold())) - STOP


def compile_index():
    rows = []
    for division in json.loads((ROOT/'divisions.json').read_text('utf8'))['divisions']:
        for path in sorted((ROOT/division).rglob('*.md'), key=lambda p: p.as_posix()):
            body = path.read_text('utf-8-sig')
            header = body.split('---', 2)[1]
            def field(key):
                value = re.search(r'^'+key+r':[ \t]*(.*(?:\n(?:[ \t]+[^\n]*|(?=\n)))*)', header, re.M)
                if not value:
                    raise ValueError(str(path))
                return ' '.join(value[1].strip(" >|-'\"\n").split())
            rows.append([path.relative_to(ROOT).as_posix(), field('name'),
                         field('description'), sha256(body.encode()).hexdigest()])
    return json.dumps(rows, ensure_ascii=False, indent=1)+'\n'


@lru_cache(maxsize=1)
def catalog():
    rows = json.loads(INDEX.read_text('utf8'))
    counts = Counter()
    entries = []
    for path, name, desc, digest in rows:
        title = terms(name+' '+Path(path).stem)
        detail = terms(desc)
        counts.update(title | detail)
        entries.append((path, name, title, detail, digest))
    return entries, {t: math.log((1+len(rows))/n) for t,n in counts.items()}


@lru_cache(maxsize=1)
def lookup():
    exact, postings = {}, {}
    for row in catalog()[0]:
        path, name, title, detail, digest = row
        for alias in (path, name, path[:-3]):
            exact.setdefault(alias.casefold(), []).append(row)
        for token in title | detail:
            postings.setdefault(token, []).append(row)
    return exact, postings


def route(query):
    _, weights = catalog()
    exact, postings = lookup()
    original = query
    query = re.sub(r'\baudit\b', 'auditor', query, flags=re.I) if 'accessibility' in query.lower() and '508' not in query else query
    q = terms(query)
    ranked = []
    if original.casefold() in exact:
        return [(1000, r[0], r[1], r[4]) for r in exact[original.casefold()]]
    candidates = {row[0]: row for token in q for row in postings.get(token, ())}
    for path, name, title, detail, digest in candidates.values():
        hits = q & (title | detail)
        if hits:
            score = sum(weights[t]*(4 if t in title else 1) for t in sorted(hits))
            ranked.append((round(score, 3), path, name, digest))
    return sorted(ranked, key=lambda r: (-r[0], r[1]))[:3]


def ambiguous(matches):
    return len(matches) > 1 and matches[0][0] == matches[1][0]


def read_source(path, digest):
    target = ROOT/path
    if target.resolve() != target or not target.is_relative_to(ROOT):
        raise ValueError('Invalid source path')
    text = target.read_text('utf-8-sig')
    if sha256(text.encode()).hexdigest() != digest:
        raise ValueError('Source changed. Review and rebuild the index.')
    return text


def brief(text, query, limit=2400):
    q = terms(query)
    lines = []
    heading = ''
    fence = None
    prose = []
    for i, line in enumerate(text.split('---', 2)[2].splitlines()):
        marker = re.match(r'^ {0,3}([~]{3,}|[\x60]{3,})(.*)$', line)
        if fence:
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = None
            continue
        if marker:
            fence = marker[1]
            continue
        prose.append(line)
        if line.startswith('#'):
            heading = line.lower()
        elif re.match(r'^(?:[-*]|\d+\.) ', line):
            priority = 3*len(q & terms(line))
            priority += 2*bool(re.search('critical|rules|verification|success|evidence', heading))
            lines.append((-priority, i, line))
    selected = []
    for _, i, line in sorted(lines):
        if len(line)+1 <= limit:
            selected.append((i, line))
            limit -= len(line)+1
    return '\n'.join(s for _,s in sorted(selected)) or '\n'.join(prose).strip()[:limit]


def roster(ready, run, capacity=30):
    if ready < 1 or not run.strip() or not 3 <= capacity <= 30:
        raise ValueError('Need ready work, stable run ID and 3..30 confirmed total slots')
    managers = min(4, (ready+7)//8, (capacity-1)//2)
    leaves = min(ready, capacity-1-managers)
    words = "Ash Birch Cedar Dove Elm Finch Gale Hawk Iris Jade Kite Lark Moss Nova Oak Pine Quartz Reed Sage Tide Vale Wren Yew Zephyr Coral Dune Ember Frost Grove Hazel Indigo Juniper Flint".split()
    names = iter(sorted(words[:capacity], key=lambda x: sha256((run+'|'+x).encode()).digest()))
    team = {'lead': next(names), 'teams': {}}
    for i in range(managers):
        team['teams'][next(names)] = [next(names) for _ in range(i, leaves, managers)]
    return team


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('action', choices=['prepare','validate','proof','batch','dispatch','library','recall','capture','promote','rules','connections','route','brief','full','fleet','compile','check'])
    cli.add_argument('query', nargs='?', default='')
    cli.add_argument('--ready', type=int)
    cli.add_argument('--run', default='')
    cli.add_argument('--capacity', type=int, default=30)
    a = cli.parse_args()
    sys.stdout.reconfigure(encoding='utf8')
    if a.action == 'prepare':
        matches = route(a.query)
        if a.action != 'route' and ambiguous(matches):
            cli.error('ambiguous specialist, use exact path: '+', '.join(r[1] for r in matches))
        if not matches:
            cli.error('no specialist matched')
        _, path, name, digest = matches[0]
        text = read_source(path, digest)
        result = dict(path=path, digest=digest[:12], specialist=name,
                      brief=brief(text, a.query))
        if a.ready is not None:
            result.update(roster(a.ready, a.run, a.capacity))
        print(json.dumps(result, ensure_ascii=False))
        return
    if a.action == 'proof':
        import runpy
        runpy.run_path(str(ROOT/'proof.py'), run_name='__main__')
        return
    if a.action == 'batch':
        for line in sys.stdin:
            task = json.loads(line)
            matches = route(task)
            result = dict(task=task, paths=[r[1] for r in matches])
            if ambiguous(matches):
                result['error'] = 'ambiguous specialist, use exact path'
            elif matches:
                _, path, name, digest = matches[0]
                result.update(digest=digest[:12], brief=brief(read_source(path, digest), task))
            print(json.dumps(result), flush=True)
        return
    if a.action == 'dispatch':
        import runpy
        sys.path.insert(0, str(ROOT))
        runpy.run_path(str(ROOT/'dispatch.py'), run_name='__main__')
        return
    if a.action in ('library','recall','capture','promote','rules','connections','validate'):
        import subprocess
        import os
        profile = Path(os.environ.get('SUPER_AGENCY_PROFILE', Path.home()/'.config'/'super-agency')).resolve()
        if not profile.is_dir():
            cli.error(f'missing private profile at {profile}: create it or set SUPER_AGENCY_PROFILE to a profile directory containing HOUSE-RULES.md')
        if a.action == 'rules':
            rules_path = profile/'HOUSE-RULES.md'
            if not rules_path.is_file():
                cli.error(f'missing HOUSE-RULES.md in profile {profile}: create HOUSE-RULES.md in the profile directory')
            try:
                print(rules_path.read_text('utf-8-sig'))
            except OSError:
                cli.error(f'cannot read HOUSE-RULES.md in profile {profile}')
            return
        if a.action == 'connections':
            manifest_path = profile/'connections.json'
            if not manifest_path.is_file():
                cli.error(f'missing connections.json in profile {profile}: create connections.json in the profile directory')
            try:
                manifest = json.loads(manifest_path.read_text('utf8'))
            except (OSError, ValueError):
                cli.error(f'invalid connections.json in profile {profile}: fix or recreate connections.json')
            rules_path = profile/'HOUSE-RULES.md'
            if not rules_path.is_file():
                cli.error(f'missing HOUSE-RULES.md in profile {profile}: create HOUSE-RULES.md in the profile directory')
            try:
                policy = rules_path.read_text('utf-8-sig')
            except OSError:
                cli.error(f'cannot read HOUSE-RULES.md in profile {profile}')
            parts = policy.split('## Fallback supplied to agents', 1)
            if len(parts) < 2:
                cli.error('HOUSE-RULES.md has no Fallback supplied to agents section')
            fallback = parts[1].split('## Maintenance', 1)[0].split('<!-- connect:core-end -->', 1)[0].strip()
            if not manifest or not fallback:
                cli.error('empty manifest or fallback')
            home = Path.home()
            exclude = {'.config/muse/agents/manager.md', '.config/muse/agents/general-purpose.md'}
            for rel in manifest:
                if rel in exclude:
                    continue
                target = home/rel
                if not target.is_relative_to(home) or '..' in target.parts or target.resolve()!=target:
                    cli.error('unsafe connection')
                if not target.is_file():
                    cli.error('missing connection '+str(rel))
                try:
                    connected = target.read_text('utf-8-sig')
                except OSError:
                    cli.error('cannot read connection '+str(rel))
                if fallback not in connected:
                    cli.error('stale connection '+str(rel))
            print(len(manifest), 'connections verified')
            return
        args = {'library':['catalog.py'], 'recall':['knowledge.py','route'],
                'capture':['knowledge.py','capture'], 'promote':['knowledge.py','promote'], 'validate':['knowledge.py','check']}[a.action]
        if a.query and a.action != 'connections':
            args.append(a.query)
        raise SystemExit(subprocess.call([sys.executable,'-I','-B',str(ROOT/args[0]),*args[1:]],
                                        env={**os.environ,'SUPER_AGENCY_PROFILE':str(profile)}))
    if a.action == 'compile':
        INDEX.write_text(compile_index(), encoding='utf8', newline='\n')
    elif a.action == 'check':
        if INDEX.read_text('utf8') != compile_index():
            cli.error('stale index')
        print(len(catalog()[0]), 'specialists verified')
    elif a.action == 'fleet':
        print(json.dumps(roster(int(a.query), a.run, a.capacity)))
    else:
        matches = route(a.query)
        if a.action != 'route' and ambiguous(matches):
            cli.error('ambiguous specialist, use exact path: '+', '.join(r[1] for r in matches))
        if a.action == 'route':
            print(json.dumps([dict(name=n, path=p, score=s) for s,p,n,_ in matches]))
        else:
            if not matches:
                cli.error('no specialist matched')
            _, path, name, digest = matches[0]
            text = read_source(path, digest)
            print(path, digest[:12])
            print(text if a.action == 'full' else brief(text, a.query))


if __name__ == '__main__':
    main()
