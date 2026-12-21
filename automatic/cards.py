"""Compile small, reviewed prompt cards from the specialist catalog."""
from pathlib import Path
import json

root = Path(__file__).resolve().parent
checks = {
    'Database Reliability Engineer':'Rehearse backfill, validate row parity and define the last safe rollback point.',
    'Backend Architect':'Trace failure, idempotency and recovery across service boundaries.',
    'API Platform Engineer':'Verify old and new clients against the same contract including errors and retries.',
    'Accessibility Auditor':'Exercise the critical path by keyboard and screen reader. Verify focus, labels and errors.',
    'SEO Specialist':'Preserve URL intent, redirect chains, canonicals, locale alternates and indexing.',
    'Performance Benchmarker':'Compare a measured baseline with explicit latency and throughput budgets under load.',
    'SRE (Site Reliability Engineer)':'Stage traffic changes with health thresholds, abort criteria and a rollback owner.',
    'Test Automation Engineer':'Require independent release checks, negative cases and evidence for each gate.',
    'DevOps Automator':'Make rollout repeatable. Verify configuration, monitoring and recovery before promotion.',
    'Frontend Developer':'Exercise responsive layout, interaction states and recovery from failed requests.',
    'UI Designer':'Check visual hierarchy, readable contrast, spacing and focus across screen sizes.',
    'Application Security Engineer':'Check authorization boundaries, secret handling and failure defaults.',
    'Software Architect':'Map dependencies and ownership. Make architecture decisions reversible where possible.',
}
def compile_cards():
    rows=json.loads((root.parent/'agency-index.json').read_text('utf8'))
    cards={name:checks.get(name,' '.join(description.split())[:150]) for _,name,description,_ in rows}
    if not checks.keys() <= cards.keys() or len(cards)!=len(rows):
        raise ValueError('missing role or ambiguous name')
    return json.dumps(list(cards.items()),ensure_ascii=False,indent=1)+'\n'

if __name__=='__main__':
    (root/'specialists.json').write_text(compile_cards(),encoding='utf8',newline='\n')

