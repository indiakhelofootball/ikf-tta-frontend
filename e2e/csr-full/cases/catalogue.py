"""The one list of CSR test cases, read from the Markdown files in cases/md/.

Each case in those files is written as:

    ### G-01 Short title
    - Role: ...
    - Pre: ...
    - Steps: ...
    - Expect: ...
    - Writes data: yes/no
    - Server rule: ...
    - Source: file:line, ...

The Markdown is the source of truth for both the automated run (run_all.py)
and the hand checklist (make_checklist.py), so the two cannot drift apart.
"""

import re
from pathlib import Path

MD_DIR = Path(__file__).resolve().parent / 'md'
FILES = ['grants.md', 'staff.md', 'funder.md']

CASE = re.compile(r'^### ([A-Z]+-\d+[a-z]?) (.+)$')
SECTION = re.compile(r'^(?:## (.+)|### ([A-Z]\. .+))$')
FIELD = re.compile(r'^- (Role|Pre|Steps|Expect|Writes data|Server rule|Source)(?: \([^)]*\))?: ?(.*)$')
KEYS = {'Role': 'role', 'Pre': 'pre', 'Steps': 'steps', 'Expect': 'expect',
        'Writes data': 'writes', 'Server rule': 'server', 'Source': 'source'}

API_ONLY = re.compile(r'^\s*(1\.\s*)?(\(API\)\s*)?((Call|Send)\s+|As [^,]+, call\s+)?`(GET|POST|PATCH|PUT|DELETE) /api', re.I)


def _parse(path: Path):
    cases, area, cur, key = [], '', None, None
    for raw in path.read_text(encoding='utf-8').splitlines():
        line = raw.rstrip()
        m = SECTION.match(line)
        if m:
            area, cur, key = (m.group(1) or m.group(2)).strip(), None, None
            continue
        m = CASE.match(line)
        if m:
            cur = {'id': m.group(1), 'title': m.group(2).strip(), 'area': area, 'file': path.name,
                   **{v: '' for v in KEYS.values()}}
            cases.append(cur)
            key = None
            continue
        if cur is None:
            continue
        m = FIELD.match(line)
        if m:
            key = KEYS[m.group(1)]
            cur[key] = m.group(2).strip()
        elif key and line.strip() and not line.startswith('#'):
            cur[key] += '\n' + line.strip()
    for c in cases:
        w = c['writes'].lower()
        c['writes_data'] = w.startswith('yes')
        c['api_only'] = bool(API_ONLY.match(c['steps']))
        if c['api_only']:
            c['on_live'] = 'Automated only (direct API call; not a hand check)'
        elif c['writes_data']:
            c['on_live'] = 'Changes data: use the TEST grant only, then undo'
        else:
            c['on_live'] = 'Look only: safe on live'
    return cases


def load():
    out, seen = [], set()
    for name in FILES:
        p = MD_DIR / name
        if not p.exists():
            continue
        for c in _parse(p):
            if c['id'] in seen:
                raise ValueError(f'duplicate case id {c["id"]} in {name}')
            seen.add(c['id'])
            out.append(c)
    return out


CATALOGUE = load()
