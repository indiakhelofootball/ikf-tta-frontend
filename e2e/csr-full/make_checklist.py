"""Write the hand checklist (xlsx) and a readable TEST_CASES.md from the catalogue.

    python make_checklist.py [results.json]

With a results.json from run_all.py, the sheet also shows what the automated
local run found for each case, so the hand tester knows where to look hardest.
"""

import json
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from cases.catalogue import CATALOGUE  # noqa: E402

HEAD_FILL = PatternFill('solid', fgColor='E8EEF4')
WRAP = Alignment(wrap_text=True, vertical='top')

INTRO = [
    ('CSR hand checklist', True),
    ('', False),
    ('Who: someone who knows CSR. One person per role is easiest; the "Who" column says which login each case needs.', False),
    ('Where: the live site. Work top to bottom inside one area; a case may rely on the one before it.', False),
    ('', False),
    ('Before you start on live', True),
    ('1. Ask an admin to create ONE grant named "TEST - delete me" for a test funder, with one TTA city ticked.', False),
    ('2. Every case marked "Changes data" is done on that TEST grant only, never on a real grant.', False),
    ('3. Cases marked "Look only" are safe on any grant: open, read, close. Do not press Save on them.', False),
    ('4. For the funder cases, onboard a test funder login on the TEST grant (Funders > Onboard Funder) and use a private browser window for it.', False),
    ('', False),
    ('While testing', True),
    ('Pick Pass, Fail or Blocked in the Result column. On Fail, write what you saw instead in Notes and take a screenshot.', False),
    ('"What you should see" quotes the screen text exactly; small wording differences are worth a note too.', False),
    ('', False),
    ('After testing', True),
    ('Super admin deletes the TEST grant (grant page > Delete), revokes the test funder login, and removes any test partner, contact or programme added.', False),
    ('', False),
    ('The "Automated only" sheet lists server checks that need direct API calls. They run in the automated local suite, not by hand.', False),
]

COLS = [('Result', 11), ('ID', 8), ('Area', 22), ('Case', 34), ('Who', 18), ('Before you start', 30),
        ('Steps', 60), ('What you should see', 60), ('On live', 22), ('Automated run', 14), ('Notes', 36)]


def sheet(ws, rows, auto):
    for i, (name, width) in enumerate(COLS, start=1):
        c = ws.cell(row=1, column=i, value=name)
        c.font = Font(bold=True)
        c.fill = HEAD_FILL
        ws.column_dimensions[c.column_letter].width = width
    dv = DataValidation(type='list', formula1='"Pass,Fail,Blocked"', allow_blank=True)
    ws.add_data_validation(dv)
    for r, case in enumerate(rows, start=2):
        values = ['', case['id'], case['area'], case['title'], case['role'], case['pre'], case['steps'],
                  case['expect'], case['on_live'], auto.get(case['id'], ''), '']
        for col, v in enumerate(values, start=1):
            cell = ws.cell(row=r, column=col, value=v)
            cell.alignment = WRAP
        dv.add(f'A{r}')
    ws.freeze_panes = 'C2'
    ws.auto_filter.ref = f'A1:K{len(rows) + 1}'


def main():
    auto = {}
    if len(sys.argv) > 1:
        data = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
        auto = {r['case_id']: r['status'] for r in data['results']}

    wb = Workbook()
    intro = wb.active
    intro.title = 'Read first'
    intro.column_dimensions['A'].width = 120
    for i, (text, bold) in enumerate(INTRO, start=1):
        c = intro.cell(row=i, column=1, value=text)
        c.font = Font(bold=bold, size=14 if i == 1 else 11)
        c.alignment = Alignment(wrap_text=True)
    total = len(CATALOGUE)
    hand = [c for c in CATALOGUE if not c['api_only']]
    api = [c for c in CATALOGUE if c['api_only']]
    row = len(INTRO) + 2
    intro.cell(row=row, column=1, value=f'{total} cases: {len(hand)} by hand, {len(api)} automated only.').font = Font(bold=True)
    intro.cell(row=row + 1, column=1,
               value='Progress: =COUNTIF(Checklist!A:A,"Pass") passed, =COUNTIF(Checklist!A:A,"Fail") failed '
                     '(type these formulas in any cell to count).')

    sheet(wb.create_sheet('Checklist'), hand, auto)
    sheet(wb.create_sheet('Automated only'), api, auto)
    out = HERE / 'CSR_Test_Checklist.xlsx'
    wb.save(out)

    lines = ['# CSR test cases', '',
             f'{total} cases, generated from `cases/md/` by `make_checklist.py`. Edit the files in `cases/md/`, not this one.', '']
    area = None
    for c in CATALOGUE:
        if c['area'] != area:
            area = c['area']
            lines += ['', f'## {area}', '']
        lines.append(f"- [ ] **{c['id']}** {c['title']} ({c['role']}; {c['on_live']})")
    (HERE / 'TEST_CASES.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(f'Wrote {out} ({len(hand)} hand, {len(api)} API) and TEST_CASES.md')


if __name__ == '__main__':
    main()
