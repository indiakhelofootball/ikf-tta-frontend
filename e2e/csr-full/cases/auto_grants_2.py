"""Automated grant cases G-66 to G-135 (contracts, athletes, funder tab, utilisation, TTA removals).

Fixture map (inventory name -> this stack):
- GA: a fresh grant per case from helpers.new_grant (funder FUND-A = "Alpha Steel Limited",
  TTA project "E2E Trials Project", Season 5, 2026-04-01 to 2027-03-31).
- GB: a fresh unlinked grant with no dates. GC: a fresh grant with a manual tag, then Closed.
- PR1..PR5: new PaymentRequests on the seeded vendor and work order, one per case.
- T1/T2 and C1/C2/C3: a new Trial per case in "E2E Trials Project" Season 5 with uniquely named
  cities, deleted again when the case ends.
"""

import json
import re
import time
from contextlib import contextmanager
from pathlib import Path

from openpyxl import Workbook, load_workbook
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from pypdf import PdfReader

from harness.runner import auto
from harness.browser import FE

from .helpers import assert_no_text, django_shell, expect_ok, new_grant, unique
from .helpers import wait_text as _wait_text

PW = 'E2e-Pass-2026'
FUNDER_PW = 'Str0ng-Pass-2026'
NOPERM = 'You do not have permission to perform this action on this module.'
CLOSED_MSG = 'This grant is Closed and its certificate is frozen. Reopen the grant to change its expenses.'
_sfx = iter(range(1, 10000))
_stamp = time.strftime('%H%M%S')


def wait_text(page, text):
    _wait_text(page, text, timeout=45000)


def tag_id():
    return f'{_stamp}{next(_sfx)}'


LOCKED = ('OperationalError', 'database is locked')


def retry(fn, tries=8):
    for i in range(tries):
        try:
            return fn()
        except (AssertionError, RuntimeError) as e:
            if i == tries - 1 or not any(k in str(e) for k in LOCKED):
                raise
            time.sleep(1.5 * (i + 1))


class RetryApi:
    def __init__(self, inner):
        self.inner = inner

    def call(self, method, path, data=None):
        for i in range(8):
            status, body = self.inner.call(method, path, data)
            if status == 500 and any(k in str(body) for k in LOCKED) and i < 7:
                time.sleep(1.5 * (i + 1))
                continue
            return status, body


def api(run, role=None):
    cache = run.__dict__.setdefault('_g2api', {})
    if role not in cache:
        cache[role] = retry(lambda: run.api(role))
    return RetryApi(cache[role])


def sh(run, code):
    out = retry(lambda: django_shell(run.seed, code))
    for line in out.splitlines():
        if line.startswith('OUT='):
            return json.loads(line[4:])
    raise AssertionError(f'shell printed no OUT= line:\n{out[-800:]}')


def ensure_user(run, key, role, grants):
    name = f'g2_{key}'
    if name in run.seed['users']:
        return name
    email = f'g2.{key}@e2e.test'
    sh(run, f"""
import json
from django.contrib.auth import get_user_model
from permissions.models import UserModulePermission
U = get_user_model()
u = U.objects.filter(email={email!r}).first()
if not u:
    u = U.objects.create_user(email={email!r}, password={PW!r}, role={role!r}, first_name='G2', last_name={key.title()!r})
    for m, e in {list(grants)!r}:
        UserModulePermission.objects.create(user=u, module=m, can_view=True, can_edit=e)
print('OUT=' + json.dumps({{'id': u.id}}))
""")
    run.seed['users'][name] = {'email': email, 'password': PW, 'role': role}
    return name


def trials_editor(run):
    return ensure_user(run, 'trialsed', 'REP', [('trials', True)])


def make_payment(run, status='Payment Done', gross='10000.00', payment_date=None, invoice_date='2026-06-01'):
    no = f'PR-G2-{tag_id()}'
    pd = repr(payment_date) if payment_date else 'None'
    return sh(run, f"""
import json
from decimal import Decimal
from payments.models import PaymentRequest
from vendors.models import Vendor
from workorders.models import WorkOrder
v = Vendor.objects.get(id={run.seed['ids']['vendor']})
wo = WorkOrder.objects.get(work_order_number='WO-E2E-001')
p = PaymentRequest.objects.create(request_number={no!r}, vendor=v, work_order=wo, gross_amount=Decimal({gross!r}),
    status={status!r}, invoice_date={invoice_date!r}, payment_date={pd})
print('OUT=' + json.dumps({{'id': p.id, 'no': p.request_number, 'gross': str(p.gross_amount)}}))
""")


def set_payment_status(run, pid, status):
    sh(run, f"""
from payments.models import PaymentRequest
PaymentRequest.objects.filter(id={pid}).update(status={status!r})
print('OUT=1')
""")


def make_trial(run, cities, season='Season 5'):
    t = tag_id()
    names = {c: f'{c} G{t}' for c in cities}
    rows = [(names[c], f'G2C-{t}-{i}') for i, c in enumerate(cities)]
    out = sh(run, f"""
import json
from trials.models import Trial, TrialCity
tr = Trial.objects.create(trial_name='G2 Trial {t}', trial_code='G2T-{t}', season={season!r},
                          trial_type={run.seed['project']!r})
res = {{}}
for name, code in {rows!r}:
    c = TrialCity.objects.create(trial=tr, city_code=code, city_name=name, state='Rajasthan', assigned_by='e2e')
    res[name] = {{'id': c.id, 'code': code}}
print('OUT=' + json.dumps({{'id': tr.id, 'name': tr.trial_name, 'code': tr.trial_code, 'cities': res}}))
""")
    out['n'] = names
    return out


def drop_trial(run, trial):
    sh(run, f"""
from trials.models import Trial
Trial.objects.filter(id={trial['id']}).delete()
print('OUT=1')
""")


def grant(run, prefix='G2 Grant', amount='1000000', **extra):
    return retry(lambda: new_grant(run, name=unique(prefix), sanctionedAmount=amount, **extra))


def unlinked_grant(run, prefix='G2 Unlinked', amount='500000'):
    return retry(lambda: new_grant(run, name=unique(prefix), sanctionedAmount=amount, projectRefId=None,
                                   season='', cityIds=[], startDate=None, endDate=None))


def api_tag(run, gid, manual=None, date=None, payment=None, note='', role='super'):
    body = {'projectId': gid, 'note': note}
    if payment is not None:
        body['paymentId'] = payment
    else:
        body.update({'paymentId': None, 'manualAmount': manual, 'expenseDate': date})
    return expect_ok(api(run, role).call('POST', '/csr/expense-tags/', body), 201)


def set_status(run, gid, status):
    expect_ok(api(run, 'super').call('PATCH', f'/csr/projects/{gid}/', {'status': status}), 200)


def api_contract(run, gid, reference, title='', amount='100000', **extra):
    body = {'projectId': gid, 'reference': reference, 'title': title, 'amount': amount}
    body.update(extra)
    return expect_ok(api(run, 'super').call('POST', '/csr/work-orders/', body), 201)


def api_deliverable(run, wo, title, status='Pending', target=10, done=0, visible=True):
    return expect_ok(api(run, 'super').call('POST', '/csr/deliverables/', {
        'workOrderId': wo, 'title': title, 'status': status, 'targetCount': target,
        'completedCount': done, 'visibleToClient': visible}), 201)


def api_athlete(run, gid, name, dob=None, **extra):
    body = {'projectId': gid, 'fullName': name, 'dob': dob, 'status': 'Participated'}
    body.update(extra)
    return expect_ok(api(run, 'super').call('POST', '/csr/athletes/', body), 201)


def open_page(run, role=None, path=None):
    # Other suites share this stack, so a sign-in or first load can be slow or hit a locked SQLite file.
    if role:
        u = run.user(role)
        for i in range(4):
            try:
                run.browser.staff_state(u['email'], u['password'])
                break
            except PlaywrightTimeout:
                if i == 3:
                    raise
    page = run.page(role)
    page.set_default_timeout(45000)
    if path:
        page.goto(FE + path)
        page.wait_for_load_state('networkidle')
    return page


def grant_page(run, role, gid, tab=None):
    page = open_page(run, role, path=f'/csr/{gid}')
    page.get_by_role('tab', name='Overview').wait_for()
    if tab:
        open_tab(page, tab)
    return page


def open_tab(page, tab):
    page.get_by_role('tab', name=re.compile('^' + re.escape(tab))).click()
    page.wait_for_load_state('networkidle')


def field_error(scope, label, text, timeout=15):
    inp = scope.get_by_label(label, exact=True)
    deadline = time.time() + timeout
    while True:
        desc = inp.get_attribute('aria-describedby')
        got = (scope.page.locator(f'[id="{desc}"]').text_content() or '') if desc else ''
        if text in got:
            return
        if time.time() > deadline:
            if not desc:
                raise AssertionError(f'{label}: no helper text shown (expected {text!r})')
            raise AssertionError(f'{label}: expected {text!r} under the field, got {got!r}')
        scope.page.wait_for_timeout(200)


# The theme upper-cases some captions in CSS; the case text quotes the words as written.
PLAIN_TEXT = """e => {
  const st = document.createElement('style');
  st.textContent = '*{text-transform:none !important}';
  document.head.appendChild(st);
  const t = e.innerText;
  st.remove();
  return t;
}"""


def body_text(locator):
    return re.sub(r'\s+', ' ', locator.evaluate(PLAIN_TEXT)).strip()


def expect_in(text, *parts):
    for p in parts:
        if p not in text:
            raise AssertionError(f'expected {p!r} in {text[:600]!r}')


def card(page, ref):
    return page.locator('.MuiCard-root').filter(has=page.get_by_text(ref, exact=True))


def run_dir(run):
    return Path(run.shots_dir).parent


def pdf_text(path):
    return '\n'.join(p.extract_text() or '' for p in PdfReader(str(path)).pages)


def save_download(run, page, click, name):
    with page.expect_download() as d:
        click()
    dl = d.value
    out = run_dir(run) / 'downloads'
    out.mkdir(exist_ok=True)
    path = out / f'{run.result.case_id}_{name}_{dl.suggested_filename}'
    dl.save_as(str(path))
    return dl.suggested_filename, path


def write_xlsx(run, name, rows, sheet='Athletes'):
    wb = Workbook()
    ws = wb.active
    ws.title = sheet
    for r in rows:
        ws.append(r)
    out = run_dir(run) / 'uploads'
    out.mkdir(exist_ok=True)
    path = out / f'{run.result.case_id}_{name}.xlsx'
    wb.save(str(path))
    return path


def delay_route(page, pattern, method=None, ms=1200):
    def handler(route):
        if method and route.request.method != method:
            route.continue_()
            return
        time.sleep(ms / 1000)
        route.continue_()
    page.route(pattern, handler)


def requests_to(page, fragment, method=None):
    seen = []
    page.on('request', lambda r: seen.append(r) if fragment in r.url and (method is None or r.method == method) else None)
    return seen


def toast(page, text, timeout=45000):
    # Not by role: a toast shown while a dialog is open sits in an aria-hidden part of the page.
    page.locator('.MuiSnackbar-root .MuiAlert-root').filter(has_text=text).first.wait_for(timeout=timeout)


def rupee(n):
    n = int(n)
    s = str(n)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ','.join(parts) + ',' + tail
    return f'₹{s}'


# ---------------------------------------------------------------- E. Contracts and deliverables

@auto('G-66')
def record_grant_contract(run):
    g = grant(run, 'G2 Contract')
    page = grant_page(run, 'editor', g['id'], 'Contracts')
    wait_text(page, 'No grant contracts recorded for this project.')
    run.step('Contracts tab shows the empty state', page)
    page.get_by_role('button', name='Record Contract').click()
    dlg = page.get_by_role('dialog')
    dlg.get_by_text('Record the grant contract').wait_for()
    dlg.get_by_label('Reference').fill('ACME-2026-01')
    dlg.get_by_label('Title').fill('Grant agreement')
    dlg.get_by_label('Contract Amount (₹)').fill('1000000')
    dlg.get_by_label('Start Date').fill('2026-04-01')
    dlg.get_by_label('End Date').fill('2027-03-31')
    dlg.get_by_label('Document Name').fill('Signed.pdf')
    dlg.get_by_label('Document Link').fill('https://drive.google.com/x')
    run.step('Dialog "Record the grant contract" filled', page)
    dlg.get_by_role('button', name='Save').click()
    toast(page, 'Grant contract added.')
    c = card(page, 'ACME-2026-01')
    c.wait_for()
    expect_in(body_text(c), 'Grant agreement · ₹10,00,000', 'No deliverables')
    run.step('Toast "Grant contract added." and card ACME-2026-01 with no deliverables', page)

    lst = open_page(run, 'editor', path='/csr/projects')
    lst.get_by_placeholder(re.compile('Search')).first.fill(g['name'])
    lst.get_by_text(g['name']).first.click()
    wait_text(lst, 'ACME-2026-01')
    lst.get_by_role('link', name='Open contract').wait_for()
    run.step('Projects list: Contract fact "ACME-2026-01" and "Open contract"', lst)


@auto('G-67')
def contract_form_validation(run):
    g = grant(run, 'G2 Contract Val')
    page = grant_page(run, 'editor', g['id'], 'Contracts')
    page.get_by_role('button', name='Record Contract').click()
    dlg = page.get_by_role('dialog')
    dlg.get_by_role('button', name='Save').click()
    field_error(dlg, 'Reference', 'Give the contract a reference or a title')
    field_error(dlg, 'Contract Amount (₹)', 'Enter an amount')
    run.step('Blank: reference/title and amount refused', page)
    dlg.get_by_label('Contract Amount (₹)').fill('-1')
    dlg.get_by_role('button', name='Save').click()
    field_error(dlg, 'Contract Amount (₹)', "The amount can't be negative.")
    run.step('Amount -1 refused', page)
    dlg.get_by_label('Reference').fill('X')
    dlg.get_by_label('Contract Amount (₹)').fill('0')
    dlg.get_by_label('Start Date').fill('2026-06-01')
    dlg.get_by_label('End Date').fill('2026-05-01')
    dlg.get_by_role('button', name='Save').click()
    field_error(dlg, 'End Date', 'End date is before the start date')
    run.step('End before start refused under End Date', page)
    dlg.get_by_label('End Date').fill('2026-07-01')
    dlg.get_by_role('button', name='Save').click()
    toast(page, 'Grant contract added.')
    run.step('Amount 0 with valid dates accepted', page)
    status, body = api(run, 'editor').call('POST', '/csr/work-orders/',
                                          {'projectId': g['id'], 'reference': 'NEG', 'amount': '-1'})
    if status != 400 or "The amount can't be negative." not in str(body.get('amount') if isinstance(body, dict) else body):
        raise AssertionError(f'negative amount: expected 400 on amount, got {status} {body}')
    run.step('API refuses a negative amount with 400 on amount')


@auto('G-68')
def contract_link_scheme(run):
    g = grant(run, 'G2 Contract Link')
    page = grant_page(run, 'editor', g['id'], 'Contracts')
    page.get_by_role('button', name='Record Contract').click()
    dlg = page.get_by_role('dialog')
    dlg.get_by_text('Link to the signed contract. Must be an http or https address.').wait_for()
    dlg.get_by_label('Reference').fill('X')
    dlg.get_by_label('Contract Amount (₹)').fill('1')
    dlg.get_by_label('Document Link').fill('javascript:alert(1)')
    with page.expect_response(lambda r: '/api/csr/work-orders/' in r.url and r.request.method == 'POST',
                              timeout=45000) as resp:
        dlg.get_by_role('button', name='Save').click()
    if resp.value.status != 400:
        raise AssertionError(f'Save: expected a 400 from the server, got {resp.value.status}')
    field_error(dlg, 'Document Link', 'Enter a valid http:// or https:// link.')
    dlg.get_by_text('Record the grant contract').wait_for()
    run.step('Dialog stays with "Enter a valid http:// or https:// link." under Document Link', page)
    status, body = api(run, 'editor').call('POST', '/csr/work-orders/', {
        'projectId': g['id'], 'reference': 'X', 'amount': '1', 'contractDriveLink': 'javascript:alert(1)'})
    if status != 400 or 'contractDriveLink' not in str(body):
        raise AssertionError(f'expected 400 on contractDriveLink, got {status} {body}')
    run.step('API answers 400 on the link field')


@auto('G-69')
def edit_and_delete_contract(run):
    g = grant(run, 'G2 Contract Edit')
    wo = api_contract(run, g['id'], 'ACME-2026-01', 'Grant agreement', '1000000')
    d = api_deliverable(run, wo['id'], 'G2 kit delivered')
    page = grant_page(run, 'editor', g['id'], 'Contracts')
    page.get_by_role('button', name='Edit contract').click()
    dlg = page.get_by_role('dialog')
    dlg.get_by_text('Edit grant contract').wait_for()
    dlg.get_by_label('Title').fill('Grant agreement amended')
    dlg.get_by_role('button', name='Save').click()
    toast(page, 'Grant contract updated.')
    expect_in(body_text(card(page, 'ACME-2026-01')), 'Grant agreement amended')
    run.step('Edit: "Edit grant contract", toast "Grant contract updated."', page)
    page.get_by_role('button', name='Delete contract').click()
    dlg = page.get_by_role('dialog')
    dlg.get_by_text('Delete grant contract', exact=True).wait_for()
    dlg.get_by_text('Delete grant contract "ACME-2026-01"? Its deliverables go with it.').wait_for()
    run.step('Delete dialog names the contract and its deliverables', page)
    dlg.get_by_role('button', name='Delete').click()
    toast(page, 'Grant contract deleted.')
    wait_text(page, 'No grant contracts recorded for this project.')
    status, _ = api(run, 'super').call('GET', f'/csr/deliverables/{d["id"]}/')
    if status != 404:
        raise AssertionError(f'deliverable should be gone with its contract, GET answered {status}')
    run.step('Toast "Grant contract deleted."; card and deliverable gone', page)


@auto('G-70')
def contract_search_and_filter(run):
    g = grant(run, 'G2 Contract Filter')
    t = tag_id()
    done = api_contract(run, g['id'], f'DONE-{t}', 'Completed work')
    api_deliverable(run, done['id'], 'All done', status='Completed', target=1, done=1)
    api_contract(run, g['id'], f'EMPTY-{t}', 'Nothing yet')
    page = grant_page(run, 'viewer', g['id'], 'Contracts')
    card(page, f'DONE-{t}').wait_for()
    page.get_by_placeholder('Search by reference, title or note…').fill(f'EMPTY-{t}'[:8])
    card(page, f'EMPTY-{t}').wait_for()
    if card(page, f'DONE-{t}').count():
        raise AssertionError('search did not narrow to the matching card')
    run.step('Search narrows to the matching card', page)
    page.get_by_placeholder('Search by reference, title or note…').fill('')
    page.get_by_label('Deliverables').click()
    opts = [o.strip() for o in page.get_by_role('option').all_inner_texts()]
    if opts != ['All', 'No deliverables', 'Pending', 'In Progress', 'Completed']:
        raise AssertionError(f'filter options {opts}')
    run.step('Filter options All / No deliverables / Pending / In Progress / Completed', page)
    page.get_by_role('option', name='Completed', exact=True).click()
    card(page, f'DONE-{t}').wait_for()
    if card(page, f'EMPTY-{t}').count():
        raise AssertionError('Completed filter still shows the contract with no deliverables')
    run.step('Completed shows only the completed contract', page)
    page.get_by_label('Deliverables').click()
    page.get_by_role('option', name='No deliverables', exact=True).click()
    card(page, f'EMPTY-{t}').wait_for()
    if card(page, f'DONE-{t}').count():
        raise AssertionError('No deliverables filter still shows the completed contract')
    run.step('No deliverables shows only the empty contract', page)
    page.get_by_label('Deliverables').click()
    page.get_by_role('option', name='Pending', exact=True).click()
    wait_text(page, 'No contracts match the current filters.')
    run.step('Pending: "No contracts match the current filters."', page)


@auto('G-71')
def add_deliverable_visible_by_default(run):
    g = grant(run, 'G2 Deliverable Add')
    api_contract(run, g['id'], 'ACME-2026-01', 'Grant agreement')
    page = grant_page(run, 'editor', g['id'], 'Contracts')
    page.get_by_role('button', name='Toggle contract details').click()
    page.get_by_role('button', name='Add Deliverable').click()
    dlg = page.get_by_role('dialog')
    dlg.get_by_text('New Deliverable — ACME-2026-01').wait_for()
    sw = dlg.get_by_role('switch', name='Visible to funder')
    if not sw.is_checked():
        raise AssertionError('"Visible to funder" should start on')
    dlg.get_by_text("The funder sees this deliverable's title, status, counts and due date on their portal, "
                    'unless you switch this off. The description stays internal.').wait_for()
    dlg.get_by_label('Title').fill('200 girls trained')
    dlg.get_by_label('Target Count').fill('200')
    dlg.get_by_label('Completed Count').fill('50')
    dlg.get_by_label('Due Date').fill('2026-12-31')
    dlg.get_by_label('Status').click()
    opts = [o.strip() for o in page.get_by_role('option').all_inner_texts()]
    if opts != ['Pending', 'In Progress', 'Completed', 'Not Delivered']:
        raise AssertionError(f'status options {opts}')
    page.get_by_role('option', name='In Progress').click()
    run.step('Dialog "New Deliverable — ACME-2026-01" with the switch on', page)
    dlg.get_by_role('button', name='Save').click()
    toast(page, 'Deliverable added.')
    tog = page.get_by_role('button', name='Toggle contract details')
    if not page.get_by_text('200 girls trained').count():
        tog.click()
    wait_text(page, 'Deliverables (0 of 1 completed)')
    row = page.locator('li').filter(has_text='200 girls trained')
    expect_in(body_text(row), 'Visible', 'In Progress')
    run.step('Toast "Deliverable added."; row "Visible" + "In Progress"; 0 of 1 completed', page)


@auto('G-72')
def deliverable_hidden_from_funder(run):
    g = grant(run, 'G2 Deliverable Hide')
    wo = api_contract(run, g['id'], 'ACME-2026-01', 'Grant agreement')
    d = api_deliverable(run, wo['id'], '200 girls trained', status='In Progress', target=200, done=50)
    page = grant_page(run, 'editor', g['id'], 'Contracts')
    page.get_by_role('button', name='Toggle contract details').click()
    page.get_by_role('button', name='Edit deliverable 200 girls trained').click()
    dlg = page.get_by_role('dialog')
    dlg.get_by_role('switch', name='Visible to funder').click()
    dlg.get_by_role('button', name='Save').click()
    toast(page, 'Deliverable updated.')
    if not page.get_by_text('200 girls trained').count():
        page.get_by_role('button', name='Toggle contract details').click()
    expect_in(body_text(page.locator('li').filter(has_text='200 girls trained')), 'Not visible')
    run.step('Toast "Deliverable updated."; row pill "Not visible"', page)
    page.get_by_role('button', name='Preview as funder').click()
    page.wait_for_url(f'**/csr/{g["id"]}/funder-preview')
    page.get_by_role('tab', name=re.compile(r'^Deliverables')).click()
    page.wait_for_load_state('networkidle')
    page.wait_for_timeout(500)
    assert_no_text(page, '200 girls trained')
    run.step('Preview as funder: the hidden deliverable is not listed', page)
    expect_ok(api(run, 'editor').call('PATCH', f'/csr/deliverables/{d["id"]}/', {'visibleToClient': True}), 200)
    page.reload()
    page.get_by_role('tab', name=re.compile(r'^Deliverables')).click()
    wait_text(page, '200 girls trained')
    run.step('Switched back on, the preview lists it again', page)


@auto('G-73')
def deliverable_form_validation(run):
    g = grant(run, 'G2 Deliverable Val')
    wo = api_contract(run, g['id'], 'VAL-1', 'Validation')
    page = grant_page(run, 'editor', g['id'], 'Contracts')
    page.get_by_role('button', name='Toggle contract details').click()
    page.get_by_role('button', name='Add Deliverable').click()
    dlg = page.get_by_role('dialog')
    save = dlg.get_by_role('button', name='Save')
    save.click()
    field_error(dlg, 'Title', 'Required')
    run.step('Blank title: "Required"', page)
    dlg.get_by_label('Title').fill('Validation row')
    dlg.get_by_label('Target Count').fill('-1')
    save.click()
    field_error(dlg, 'Target Count', 'Cannot be negative')
    dlg.get_by_label('Target Count').fill('10')
    dlg.get_by_label('Completed Count').fill('-1')
    save.click()
    field_error(dlg, 'Completed Count', 'Cannot be negative')
    run.step('Negative target and completed: "Cannot be negative"', page)
    dlg.get_by_label('Completed Count').fill('11')
    save.click()
    field_error(dlg, 'Completed Count', 'More than the target')
    run.step('Completed 11 of 10: "More than the target"', page)
    body = expect_ok(api(run, 'super').call('GET', f'/csr/work-orders/{wo["id"]}/'), 200)
    if body.get('deliverables'):
        raise AssertionError(f'nothing should be saved, found {body["deliverables"]}')
    run.step('Nothing was saved')


@auto('G-74')
def delete_deliverable(run):
    g = grant(run, 'G2 Deliverable Del')
    wo = api_contract(run, g['id'], 'DEL-1', 'Delete one')
    api_deliverable(run, wo['id'], 'G2 kit to delete')
    page = grant_page(run, 'editor', g['id'], 'Contracts')
    page.get_by_role('button', name='Toggle contract details').click()
    page.get_by_role('button', name='Delete deliverable G2 kit to delete').click()
    dlg = page.get_by_role('dialog')
    dlg.get_by_text('Delete deliverable', exact=True).wait_for()
    dlg.get_by_text('Delete deliverable "G2 kit to delete"?').wait_for()
    run.step('Dialog "Delete deliverable" names it', page)
    dlg.get_by_role('button', name='Delete').click()
    toast(page, 'Deliverable deleted.')
    body = expect_ok(api(run, 'super').call('GET', f'/csr/work-orders/{wo["id"]}/'), 200)
    if body.get('deliverables'):
        raise AssertionError('deliverable still on the contract')
    run.step('Toast "Deliverable deleted."; gone from the contract', page)


@auto('G-75')
def contract_rollup_label(run):
    g = grant(run, 'G2 Rollup')
    t = tag_id()
    a = api_contract(run, g['id'], f'RA-{t}')
    api_deliverable(run, a['id'], 'a1', status='Completed')
    b = api_contract(run, g['id'], f'RB-{t}')
    api_deliverable(run, b['id'], 'b1', status='Pending')
    c = api_contract(run, g['id'], f'RC-{t}')
    api_deliverable(run, c['id'], 'c1', status='Completed')
    api_deliverable(run, c['id'], 'c2', status='Pending')
    page = grant_page(run, 'viewer', g['id'], 'Contracts')
    for ref, chip, sub in ((f'RA-{t}', 'Completed', '1/1 deliverables'),
                           (f'RB-{t}', 'Pending', '0/1 deliverables'),
                           (f'RC-{t}', 'In Progress', '1/2 deliverables')):
        cd = card(page, ref)
        cd.wait_for()
        cd.locator('.MuiChip-root').filter(has_text=re.compile(f'^{chip}$')).wait_for()
        expect_in(body_text(cd), sub)
    run.step('Roll-ups Completed / Pending / In Progress with 1/1, 0/1, 1/2', page)


@auto('G-76')
def contracts_read_only_for_viewer(run):
    g = grant(run, 'G2 Contract RO')
    wo = api_contract(run, g['id'], 'RO-1', 'Read only', '250000', startDate='2026-04-01', endDate='2027-03-31',
                      contractDriveLink='https://example.org/signed.pdf', notes='Signed in April')
    api_deliverable(run, wo['id'], 'RO deliverable')
    page = grant_page(run, 'viewer', g['id'], 'Contracts')
    page.get_by_role('button', name='Toggle contract details').click()
    wait_text(page, 'RO deliverable')
    for name in ('Record Contract', 'Edit contract', 'Delete contract', 'Add Deliverable',
                 'Edit deliverable RO deliverable', 'Delete deliverable RO deliverable'):
        if page.get_by_role('button', name=name).count():
            raise AssertionError(f'viewer sees {name!r}')
    for label in ('Reference', 'Title', 'Amount', 'Start', 'End', 'Document', 'Notes'):
        page.locator('.MuiCollapse-root .MuiTypography-caption').filter(has_text=re.compile(f'^{label}$')).first.wait_for()
    page.get_by_role('link', name='Open contract').wait_for()
    wait_text(page, 'Signed in April')
    run.step('Viewer: no write controls; fields readable with "Open contract"', page)
    status, _ = api(run, 'viewer').call('POST', '/csr/work-orders/', {'projectId': g['id'], 'reference': 'V', 'amount': '1'})
    if status != 403:
        raise AssertionError(f'viewer contract write answered {status}')
    run.step('Viewer write refused 403')


@auto('G-77')
def preview_as_funder(run):
    g = grant(run, 'G2 Preview')
    page = grant_page(run, 'viewer', g['id'])
    page.get_by_role('button', name='Preview as funder').click()
    page.wait_for_url(f'**/csr/{g["id"]}/funder-preview')
    wait_text(page, f'Preview — this is what the funder of {g["name"]} sees')
    run.step('Funder preview with its banner', page)
    page.get_by_role('button', name='Back', exact=True).click()
    page.wait_for_url(re.compile(rf'/csr/{g["id"]}$'))
    run.step('Back returns to the grant', page)


# ---------------------------------------------------------------- F. Athletes tab

def athlete_count(run, gid):
    body = expect_ok(api(run, 'super').call('GET', f'/csr/athletes/?project={gid}&limit=1000'), 200)
    return body['count'] if isinstance(body, dict) else len(body)


@auto('G-78')
def add_athlete_by_hand(run):
    g = grant(run, 'G2 Athlete Add')
    page = grant_page(run, 'editor', g['id'], 'Athletes (0)')
    wait_text(page, 'No athletes added yet')
    page.get_by_role('button', name='Add Athlete').click()
    dlg = page.get_by_role('dialog')
    dlg.get_by_role('heading', name='Add Athlete').wait_for()
    for label in ('Full Name', 'Jersey Number', 'Date of Birth (DOB)', 'Age', 'Category', 'Gender', 'Position',
                  'City', 'Status', 'School / Club / Academy', 'Notes'):
        dlg.get_by_label(re.compile(rf'^{re.escape(label)}(\s*\*)?$')).first.wait_for()
    run.step('Dialog "Add Athlete" with all its fields', page)
    posts = requests_to(page, '/csr/athletes/', 'POST')
    name = dlg.get_by_label(re.compile(r'^Full Name'))
    dlg.get_by_role('button', name='Add Athlete').click()
    if not name.evaluate('e => e === document.activeElement && e.validity.valueMissing'):
        raise AssertionError('the browser did not stop on the blank Full Name')
    run.step("Blank Full Name: the browser's own required-field prompt on the field", page)
    name.fill('   ')
    dlg.get_by_role('button', name='Add Athlete').click()
    dlg.get_by_text('Full name is required.').wait_for()
    if posts:
        raise AssertionError('a blank name was sent to the server')
    run.step('Only spaces: "Full name is required."; nothing sent in either case', page)
    dlg.get_by_label(re.compile(r'^Full Name')).fill('Manpreet Singh')
    dlg.get_by_label('Date of Birth (DOB)').fill('2010-06-15')
    dlg.get_by_label('Category').click()
    page.get_by_role('option', name='U17', exact=True).click()
    dlg.get_by_role('button', name='Add Athlete').click()
    toast(page, 'Athlete added successfully.')
    row = page.locator('.lrow').filter(has_text='Manpreet Singh')
    expect_in(body_text(row), 'Participated', 'U17')
    wait_text(page, 'Showing 1 of 1 athlete scouted on this project')
    for h in ('#', 'Athlete', 'Category / Age / Gender', 'Position', 'City / Club', 'Status', 'Manage'):
        page.locator('.lgrid-head span').filter(has_text=re.compile(f'^{re.escape(h)}$')).first.wait_for()
    run.step('Toast "Athlete added successfully."; row "Participated"; footer and columns', page)


@auto('G-79')
def duplicate_athlete_refused(run):
    g = grant(run, 'G2 Athlete Dup')
    api_athlete(run, g['id'], 'Manpreet Singh', '2010-06-15')
    page = grant_page(run, 'editor', g['id'], 'Athletes')
    page.get_by_role('button', name='Add Athlete').click()
    dlg = page.get_by_role('dialog')
    dlg.get_by_label(re.compile(r'^Full Name')).fill('Manpreet Singh')
    dlg.get_by_label('Date of Birth (DOB)').fill('2010-06-15')
    dlg.get_by_role('button', name='Add Athlete').click()
    dlg.get_by_text('fullName: Manpreet Singh is already registered for this project with this date of birth.').wait_for()
    if athlete_count(run, g['id']) != 1:
        raise AssertionError('the duplicate was saved')
    run.step('Dialog stays with the duplicate refusal', page)


@auto('G-80')
def edit_and_delete_athlete(run):
    g = grant(run, 'G2 Athlete Edit')
    api_athlete(run, g['id'], 'Arjun Rao', '2011-02-02')
    page = grant_page(run, 'editor', g['id'], 'Athletes')
    page.locator('button[aria-label="Edit athlete Arjun Rao"]').click()
    dlg = page.get_by_role('dialog')
    dlg.get_by_role('heading', name='Edit Athlete').wait_for()
    dlg.get_by_label('Status').click()
    page.get_by_role('option', name='Shortlisted').click()
    delay_route(page, '**/api/csr/athletes/**', 'PUT')
    dlg.get_by_role('button', name='Update Athlete').click()
    dlg.get_by_role('button', name='Saving...').wait_for()
    toast(page, 'Athlete updated successfully.')
    expect_in(body_text(page.locator('.lrow').filter(has_text='Arjun Rao')), 'Shortlisted')
    run.step('"Saving..." then "Athlete updated successfully."; pill "Shortlisted"', page)
    page.locator('button[aria-label="Delete athlete Arjun Rao"]').click()
    dlg = page.get_by_role('dialog')
    dlg.get_by_text('Delete athlete', exact=True).wait_for()
    dlg.get_by_text('Delete athlete "Arjun Rao"?').wait_for()
    dlg.get_by_role('button', name='Delete').click()
    toast(page, 'Athlete deleted.')
    wait_text(page, 'No athletes added yet')
    run.step('Delete dialog, toast "Athlete deleted."', page)


@auto('G-81')
def download_athlete_template(run):
    g = grant(run, 'G2 Athlete Template')
    page = grant_page(run, 'editor', g['id'], 'Athletes')
    name, path = save_download(run, page, lambda: page.get_by_role('button', name='Download template').click(), 'tpl')
    if name != 'athletes-template.xlsx':
        raise AssertionError(f'file name {name}')
    sheets = load_workbook(str(path)).sheetnames
    if sheets != ['Athletes', 'Allowed values']:
        raise AssertionError(f'sheets {sheets}')
    run.step('athletes-template.xlsx with sheets "Athletes" and "Allowed values"', page)


HEAD = ['Full Name', 'Date of Birth', 'Gender', 'Category', 'Position', 'Status']


def upload(page, path):
    page.locator('input[data-testid="athlete-file"]').set_input_files(str(path))


@auto('G-82')
def upload_clean_excel(run):
    g = grant(run, 'G2 Athlete Upload')
    api_athlete(run, g['id'], 'Manpreet Singh', '2010-06-15')
    path = write_xlsx(run, 'clean', [HEAD, ['Kiran Patel', '2011-01-10', 'Male', 'U15', 'Forward', 'Participated'],
                                     ['Sana Shaikh', '2010-09-09', 'Female', '', 'Defender', 'Shortlisted'],
                                     ['Manpreet Singh', '2010-06-15', '', '', '', '']])
    page = grant_page(run, 'editor', g['id'], 'Athletes (1)')
    delay_route(page, '**/athletes/bulk/**', 'POST')
    upload(page, path)
    page.get_by_role('button', name='Upload Excel').filter(has_text='Checking…').wait_for()
    run.step('"Checking…" while the file is checked', page)
    dlg = page.get_by_role('dialog')
    dlg.get_by_text('Check the athletes before adding').wait_for()
    dlg.get_by_text('Ready to add 2 · Already on this grant or repeated in the file 1 · Need fixing 0').wait_for()
    heads = [h.strip() for h in dlg.locator('th').all_inner_texts()]
    if heads != ['Row', 'Name', 'Date of birth', 'Category', 'Result', 'Problems']:
        raise AssertionError(f'columns {heads}')
    expect_in(body_text(dlg.locator('tr').filter(has_text='Kiran Patel')), 'Ready')
    expect_in(body_text(dlg.locator('tr').filter(has_text='Manpreet Singh')), 'Already listed')
    if athlete_count(run, g['id']) != 1:
        raise AssertionError('the check wrote athletes')
    run.step('Preview counts, columns, Ready / Already listed; nothing written yet', page)
    dlg.get_by_role('button', name='Add 2 athletes').click()
    dlg.get_by_role('button', name='Adding…').wait_for()
    toast(page, 'Added 2 athletes. Skipped 1 already listed.')
    page.get_by_role('tab', name='Athletes (3)').wait_for()
    if dlg.count() and dlg.is_visible():
        raise AssertionError('dialog still open')
    run.step('"Adding…", toast, list grows to 3', page)


@auto('G-83')
def upload_with_bad_rows(run):
    g = grant(run, 'G2 Athlete Bad')
    path = write_xlsx(run, 'bad', [HEAD, ['Good Player', '2011-01-10', 'Male', '', '', ''],
                                   ['Wrong Band', '2011-01-11', 'Male', 'U99', '', ''],
                                   ['', '2011-01-12', 'Male', '', 'Forward', '']])
    page = grant_page(run, 'editor', g['id'], 'Athletes')
    upload(page, path)
    dlg = page.get_by_role('dialog')
    dlg.get_by_text(re.compile(r'Need fixing 2$')).wait_for()
    u99 = dlg.locator('tr').filter(has_text='Wrong Band')
    expect_in(body_text(u99), 'Use one of U11, U13, U15, U17, U19, U21 or Senior, or leave it blank.', 'Needs fixing')
    results = [r.strip() for r in dlg.locator('td[data-label="Result"]').all_inner_texts()]
    if results != ['Needs fixing', 'Needs fixing', 'Ready']:
        raise AssertionError(f'rows needing fixes should come first: {results}')
    add = dlg.get_by_role('button', name='Add 1 athlete')
    if add.is_enabled():
        raise AssertionError('"Add 1 athlete" should be disabled')
    run.step('Need fixing 2, U99 problem, fixes listed first, Add disabled', page)
    dlg.get_by_role('button', name='Cancel').click()
    dlg.wait_for(state='hidden')
    if athlete_count(run, g['id']) != 0:
        raise AssertionError('Cancel saved athletes')
    run.step('Cancel closes with nothing saved', page)
    zero = write_xlsx(run, 'zero', [HEAD, ['Only Bad', '2011-01-10', '', 'U99', '', '']])
    upload(page, zero)
    btn = page.get_by_role('dialog').get_by_role('button', name='Add 0 athletes')
    btn.wait_for()
    if btn.is_enabled():
        raise AssertionError('Add should stay disabled with 0 ready rows')
    run.step('A preview with 0 ready rows keeps Add disabled', page)


@auto('G-84')
def file_level_refusals(run):
    g = grant(run, 'G2 Athlete Files')
    up = run_dir(run) / 'uploads'
    up.mkdir(exist_ok=True)
    big = up / 'G-84_big.xlsx'
    big.write_bytes(b'0' * (5 * 1024 * 1024 + 10))
    nohead = write_xlsx(run, 'nohead', [['Player Age', 'Town'], ['12', 'Kota']])
    onlyhead = write_xlsx(run, 'onlyhead', [HEAD])
    many = write_xlsx(run, 'many', [HEAD] + [[f'P {i}', '', '', '', '', ''] for i in range(2001)])
    text = up / 'G-84_text.xlsx'
    text.write_text('this is not a spreadsheet', encoding='utf-8')
    damaged = up / 'G-84_damaged.xlsx'
    damaged.write_bytes(onlyhead.read_bytes()[:400])
    page = grant_page(run, 'editor', g['id'], 'Athletes')
    sent = requests_to(page, '/athletes/bulk/')
    for path, msg in ((big, 'This file is larger than 5 MB. Upload a smaller file.'),
                      (nohead, "No Full Name column was found. Use the template's header row."),
                      (onlyhead, 'The file has no athlete rows.'),
                      (many, 'The file has 2001 athlete rows. Upload at most 2000 at a time.'),
                      (damaged, 'This file could not be read as an Excel workbook.'),
                      (text, "No Full Name column was found. Use the template's header row.")):
        upload(page, path)
        try:
            page.locator('.athimp-alert').filter(has_text=msg).wait_for(timeout=20000)
        except Exception:
            got = page.locator('.athimp-alert').all_inner_texts() or page.get_by_role('dialog').all_inner_texts()
            raise AssertionError(f'{path.name}: expected {msg!r}, screen shows {got}')
        run.step(f'{path.name}: "{msg}"', page)
    if sent:
        raise AssertionError(f'{len(sent)} upload request(s) were sent')
    status, body = api(run, 'editor').call('POST', f'/csr/projects/{g["id"]}/athletes/bulk/',
                                          {'dryRun': True, 'rows': [{'fullName': 'x'}] * 2001})
    if status != 400 or 'Send between 1 and 2000 rows.' not in str(body):
        raise AssertionError(f'2001 rows by API: {status} {body}')
    run.step('No request sent; the API refuses 2001 rows itself')


@auto('G-85')
def real_run_refused(run):
    g = grant(run, 'G2 Athlete Refused')
    path = write_xlsx(run, 'clean', [HEAD, ['Ravi Das', '2011-01-10', '', '', '', ''],
                                     ['Mohan Lal', '2011-02-10', '', '', '', '']])
    page = grant_page(run, 'editor', g['id'], 'Athletes')
    reply = {'status': 400, 'body': {'valid': 1, 'invalid': 1, 'duplicates': 0, 'rows': [
        {'row': 1, 'result': 'ok', 'fullName': 'Ravi Das', 'category': '', 'errors': {}},
        {'row': 2, 'result': 'error', 'fullName': 'Mohan Lal', 'category': '',
         'errors': {'dob': ['Date has wrong format.']}}]}}

    def handler(route):
        data = route.request.post_data_json or {}
        if data.get('dryRun') is False:
            route.fulfill(status=reply['status'], content_type='application/json', body=json.dumps(reply['body']))
        else:
            route.continue_()
    page.route('**/athletes/bulk/**', handler)
    upload(page, path)
    dlg = page.get_by_role('dialog')
    dlg.get_by_role('button', name='Add 2 athletes').click()
    dlg.get_by_text('Nothing was saved. Fix the rows marked below and upload again.').wait_for()
    expect_in(body_text(dlg.locator('tr').filter(has_text='Mohan Lal')), 'Needs fixing', 'Date of Birth: Date has wrong format.')
    run.step('Refused real run: dialog stays, rows re-marked', page)
    dlg.get_by_role('button', name='Cancel').click()
    reply['status'] = 500
    reply['body'] = {'valid': 2, 'invalid': 0, 'duplicates': 0, 'rows': [],
                     'detail': 'Nothing was saved: the database refused the upload. Try again.'}
    upload(page, path)
    dlg = page.get_by_role('dialog')
    dlg.get_by_role('button', name='Add 2 athletes').click()
    dlg.get_by_text('Nothing was saved: the database refused the upload. Try again.').wait_for()
    if athlete_count(run, g['id']) != 0:
        raise AssertionError('athletes were saved')
    run.step('A 500 shows the database refusal; nothing saved', page)


@auto('G-86')
def more_than_100_athletes(run):
    g = grant(run, 'G2 Athlete Many')
    rows = [{'fullName': f'Bulk Player {i:03d}', 'dob': '', 'gender': '', 'category': '', 'position': '',
             'status': '', 'jerseyNumber': '', 'schoolOrClub': '', 'city': '', 'notes': ''} for i in range(252)]
    expect_ok(api(run, 'editor').call('POST', f'/csr/projects/{g["id"]}/athletes/bulk/', {'dryRun': False, 'rows': rows}), 201)
    page = grant_page(run, 'viewer', g['id'], 'Athletes (252)')
    wait_text(page, 'Showing 252 of 252 athletes scouted on this project')
    run.step('Tab "Athletes (252)" and footer "Showing 252 of 252 ..."', page)
    p2 = open_page(run, 'viewer')
    p2.route(re.compile(r'.*/api/csr/athletes/\?.*'), lambda r: r.fulfill(status=500, body='{"detail":"boom"}',
                                                                         content_type='application/json'))
    p2.goto(f'{FE}/csr/{g["id"]}')
    p2.get_by_role('tab', name='Athletes', exact=True).click()
    wait_text(p2, 'Could not load athletes.')
    run.step('A failed page shows the load error, not a partial list', p2)


@auto('G-87')
def athletes_read_only_for_viewer(run):
    g = grant(run, 'G2 Athlete RO')
    api_athlete(run, g['id'], 'Viewer Seen', '2011-03-03')
    page = grant_page(run, 'viewer', g['id'], 'Athletes')
    wait_text(page, 'Beneficiaries and scouted football players supported under this grant.')
    page.locator('.lrow').filter(has_text='Viewer Seen').click()
    page.wait_for_timeout(400)
    for name in ('Download template', 'Upload Excel', 'Add Athlete', 'Edit athlete Viewer Seen',
                 'Delete athlete Viewer Seen'):
        if page.get_by_role('button', name=name).count():
            raise AssertionError(f'viewer sees {name!r}')
    if page.get_by_role('dialog').count():
        raise AssertionError('clicking the row opened a dialog for a viewer')
    run.step('Viewer: text shown, no import or edit controls, row opens nothing', page)
    a = api(run, 'viewer')
    s1, _ = a.call('POST', '/csr/athletes/', {'projectId': g['id'], 'fullName': 'Nope'})
    s2, _ = a.call('POST', f'/csr/projects/{g["id"]}/athletes/bulk/', {'dryRun': True, 'rows': [{'fullName': 'x'}]})
    if (s1, s2) != (403, 403):
        raise AssertionError(f'viewer writes answered {s1}, {s2}')
    run.step('Athlete POST and bulk POST are 403 for a viewer')


# ---------------------------------------------------------------- G. Funder tab

def onboard(run, gid, who='Funder'):
    email = f'g2.funder.{tag_id()}@e2e.test'
    body = expect_ok(api(run, 'admin').call('POST', '/csr/clients/', {
        'projectId': gid, 'email': email, 'password': 'Str0ng-Pass-2026', 'firstName': who, 'lastName': 'G2'}), 201)
    return body['clientUser'], email


def drop_branding(run, gid):
    a = api(run, 'admin')
    body = expect_ok(a.call('GET', '/csr/branding/?limit=1000'), 200)
    rows = [b for b in (body['results'] if isinstance(body, dict) else body) if b['projectId'] == gid]
    if len(rows) != 1:
        raise AssertionError(f'onboarding should make one branding row, found {rows}')
    expect_ok(a.call('DELETE', f'/csr/branding/{rows[0]["id"]}/'), 204)


def funder_rows(page):
    return page.locator('.lgrid--funders.lrow')


@auto('G-88')
def funder_tab_by_role(run):
    g = grant(run, 'G2 Funder Tab Roles')
    for role, present in (('admin', True), ('super', True), ('editor', False), ('viewer', False)):
        page = grant_page(run, role, g['id'])
        n = page.get_by_role('tab', name='Funder', exact=True).count()
        if bool(n) != present:
            raise AssertionError(f'{role}: Funder tab present={bool(n)}, expected {present}')
        run.step(f'{role}: Funder tab {"present" if present else "absent"}', page)
    for role in ('editor', 'viewer'):
        for path in ('/csr/clients/', '/csr/branding/'):
            status, _ = api(run, role).call('GET', path)
            if status != 403:
                raise AssertionError(f'{role} GET {path}: {status}')
    run.step('editor and viewer get 403 from /csr/clients/ and /csr/branding/')


@auto('G-89')
def funder_tab_content(run):
    ga = grant(run, 'G2 Funder GA')
    own, own_email = onboard(run, ga['id'], 'Own')
    gx = grant(run, 'G2 Funder GX')
    other, other_email = onboard(run, gx['id'], 'Other')
    expect_ok(api(run, 'admin').call('PATCH', f'/csr/clients/{other["id"]}/years/', {'extraProjectIds': [ga['id']]}), 200)
    page = grant_page(run, 'admin', ga['id'], 'Funder')
    page.get_by_role('heading', name='Funder logins').wait_for()
    wait_text(page, 'The read-only logins that sign in to this grant.')
    page.get_by_role('button', name='Onboard Funder').wait_for()
    rows = page.locator('.twrap').first.locator('.lgrid--funders.lrow')
    rows.first.wait_for()
    texts = [body_text(r) for r in rows.all()]
    if len(texts) != 1 or own_email not in texts[0]:
        raise AssertionError(f'login table should list only this grant\'s login: {texts}')
    head = page.locator('.twrap').first.locator('.lgrid-head')
    if head.locator('span').all_text_contents() != ['Onboarded', 'Funder', 'Email', 'Grant', 'Access'] or head.is_visible():
        raise AssertionError('the login table should be stacked here, its headings hidden')
    expect_in(texts[0], 'Own G2', ga['name'], own['portalPath'])
    if not re.search(r'[0-9]{2} [A-Z][a-z]{2,3} [0-9]{4}', texts[0]):
        raise AssertionError(f'no onboarded date in {texts[0]!r}')
    row = rows.first
    row.get_by_role('button', name=f'Copy portal link for {own_email}').wait_for()
    for b in ('Copy link', 'Other years', 'Reset password', 'Revoke'):
        row.locator('button').filter(has_text=re.compile(f'^{b}$')).wait_for()
    run.step('Funder logins: heading, columns, only this grant\'s login with its buttons', page)
    sec = page.get_by_role('region', name='Logins of other grants that also open this one')
    sec.get_by_text('Also open this grant as another year').wait_for()
    expect_in(body_text(sec), other_email, f'Signs in to {gx["name"]}')
    if sec.get_by_role('button').count():
        raise AssertionError('the other year login should be read-only here')
    page.get_by_role('heading', name='Portal branding').wait_for()
    brands = page.locator('.setrow-s')
    brands.first.wait_for()
    if brands.all_text_contents() != [own['portalPath']]:
        raise AssertionError(f'branding rows {brands.all_text_contents()}, expected only {own["portalPath"]}')
    run.step('"Also open this grant as another year" lists the other login read-only; Portal branding', page)

    empty = grant(run, 'G2 Funder Empty')
    p2 = grant_page(run, 'admin', empty['id'], 'Funder')
    wait_text(p2, 'No funder login on this grant yet')
    wait_text(p2, 'No branding for this grant yet')
    p2.get_by_role('button', name='New', exact=True).first.wait_for()
    run.step('No login and no branding: both empty states and "New"', p2)

    nob = grant(run, 'G2 Funder NoBrand')
    onboard(run, nob['id'], 'NoBrand')
    drop_branding(run, nob['id'])
    p3 = grant_page(run, 'admin', nob['id'], 'Funder')
    wait_text(p3, 'No portal link. Set it up under Portal branding below.')
    run.step('A login with no branding: "No portal link. Set it up under Portal branding below."', p3)


@auto('G-90')
def onboard_from_funder_tab(run):
    ga = grant(run, 'G2 Funder Onboard')
    grant(run, 'G2 Funder Onboard Other')
    page = grant_page(run, 'admin', ga['id'], 'Funder')
    page.get_by_role('button', name='Onboard Funder').click()
    dlg = page.get_by_role('dialog')
    dlg.get_by_text('Onboard a Funder').wait_for()
    dlg.get_by_label('Project').click()
    opts = [o.strip() for o in page.get_by_role('option').all_inner_texts()]
    if opts != [f'{run.seed["funders"]["alpha"]} — {ga["name"]}']:
        raise AssertionError(f'project options {opts}')
    run.step('The project list offers only this grant', page)
    page.get_by_role('option').first.click()
    email = f'g2.onboard.{tag_id()}@e2e.test'
    dlg.get_by_label('First Name').fill('New')
    dlg.get_by_label('Last Name').fill('Funder')
    dlg.get_by_label('Email').fill(email)
    dlg.get_by_label('Initial Password').fill('Str0ng-Pass-2026')
    dlg.get_by_role('button', name='Create Funder').click()
    page.get_by_role('dialog').filter(has_text='Send these to the funder').wait_for()
    page.get_by_role('dialog').get_by_role('button').filter(has_text=re.compile('Done|Close')).first.click()
    funder_rows(page).filter(has_text=email).wait_for()
    run.step('The new login appears in the table', page)
    status, body = api(run, 'admin').call('POST', '/csr/clients/', {
        'projectId': ga['id'], 'email': email, 'password': 'Str0ng-Pass-2026', 'firstName': 'D', 'lastName': 'D'})
    if status != 400:
        raise AssertionError(f'duplicate email answered {status} {body}')
    run.step('The API refuses the same email again (400)')


@auto('G-91')
def revoke_and_restore_from_tab(run):
    ga = grant(run, 'G2 Funder Revoke')
    _, email = onboard(run, ga['id'], 'Revoke')
    page = grant_page(run, 'admin', ga['id'], 'Funder')
    row = funder_rows(page).filter(has_text=email)
    row.get_by_role('button', name='Revoke').click()
    dlg = page.get_by_role('dialog')
    dlg.get_by_text('Revoke portal access', exact=True).wait_for()
    dlg.get_by_role('button', name='Revoke').click()
    row.locator('.pill').filter(has_text='Revoked').wait_for()
    row.get_by_role('button', name='Restore').wait_for()
    run.step('Revoked: pill "Revoked" and a "Restore" button', page)
    row.get_by_role('button', name='Restore').click()
    dlg = page.get_by_role('dialog')
    dlg.get_by_text('Restore portal access', exact=True).wait_for()
    dlg.get_by_role('button', name='Restore').click()
    row.get_by_role('button', name='Revoke').wait_for()
    if row.locator('.pill').filter(has_text='Revoked').count():
        raise AssertionError('Revoked pill still shown after restore')
    run.step('Restored: the pill is gone', page)


# ---------------------------------------------------------------- H. Utilisation, expenses and certificate

def util_page(run, role, gid):
    return grant_page(run, role, gid, 'Utilisation')


def tag_rows(page):
    return page.locator('.lgrid--expenses.lrow')


def row_with(page, amount):
    return tag_rows(page).filter(has=page.locator('.fig', has_text=re.compile(f'^{re.escape(amount)}$')))


def expect_pill(page, amount, text):
    pill = row_with(page, amount).locator('.pill')
    got = (pill.text_content() or '').strip()
    if got != text:
        raise AssertionError(f'{amount}: pill {got!r}, expected {text!r}')
    return pill


def cert(run, gid, role='super'):
    return expect_ok(api(run, role).call('GET', f'/csr/projects/{gid}/utilisation-certificate/'), 200)


def gc_grant(run, prefix='G2 GC'):
    g = grant(run, prefix)
    api_tag(run, g['id'], manual='5000', date='2026-05-01', note='Kit')
    set_status(run, g['id'], 'Closed')
    return g


def util_ready(page, search):
    # The page asks for one certificate per grant, so a stack with many grants loads slowly.
    page.get_by_role('heading', name='Work Utilisation', level=2).wait_for()
    page.locator('.utot-strip').wait_for(timeout=180000)
    page.get_by_label('Search grants').fill(search)


def util_list(run, role, search):
    page = open_page(run, role)
    page.goto(FE + '/csr/utilisation')
    util_ready(page, search)
    return page


def util_row(page, name):
    return page.locator('.lwrap').filter(has=page.locator('.lgrid--util.lrow', has_text=name))


def click_download(run, page, button, tag):
    return save_download(run, page, lambda: page.get_by_role('button', name=button).click(), tag)


def expect_tab(page, name):
    tab = page.get_by_role('tab', name=name)
    tab.wait_for()
    if tab.get_attribute('aria-selected') != 'true':
        raise AssertionError(f'the grant is not on tab {name!r}')


FROZEN_AT = re.compile(r'\d{1,2} [A-Z][a-z]{2,3} \d{4}, \d{1,2}:\d{2}\s?(am|pm|AM|PM)')


@auto('G-92')
def utilisation_tab_live_empty(run):
    g = grant(run, 'G2 Util Empty')
    page = util_page(run, 'editor', g['id'])
    page.locator('label[for="uc-type"]').filter(has_text=re.compile('^Certificate type$')).wait_for()
    page.locator('#uc-type').wait_for()
    wait_text(page, 'Optional. For example Final / Closure. Printed on the Utilisation Certificate.')
    alert = page.get_by_role('alert').filter(has_text='Figures update as expenses are tagged and payments complete.')
    alert.wait_for()
    alert.locator('.MuiChip-root', has_text='Live').wait_for()
    wait_text(page, 'Sanctioned: ₹10,00,000 · Utilised: ₹0')
    page.get_by_role('button', name='Tag Expense').wait_for()
    if page.get_by_role('button', name='Generate Certificate').is_enabled():
        raise AssertionError('Generate Certificate should be disabled with no expenses')
    heads = [h.strip() for h in page.locator('.lgrid--expenses.lgrid-head span').all_text_contents()]
    if heads != ['Amount', 'Payment', 'Note', 'Counted']:
        raise AssertionError(f'columns {heads}')
    wait_text(page, 'No expenses tagged yet')
    if page.locator('.tfoot').count():
        raise AssertionError('no footer count expected')
    run.step('Live, empty Utilisation tab as described', page)


@auto('G-93')
def utilisation_for_viewer_and_editor(run):
    g = grant(run, 'G2 Util Viewer Editor')
    tag = api_tag(run, g['id'], manual='5000', date='2026-05-01', note='Kit for camp', role='editor')
    for role in ('viewer', 'editor'):
        page = util_page(run, role, g['id'])
        row = row_with(page, '₹5,000')
        row.wait_for()
        expect_in(body_text(row), 'Manual', 'Kit for camp')
        expect_pill(page, '₹5,000', 'Counted')
        if role == 'viewer':
            if page.get_by_role('button', name='Tag Expense').count():
                raise AssertionError('the viewer sees Tag Expense')
            if row.locator('button').count():
                raise AssertionError('the viewer sees a bin on the row')
            page.locator('.pform-field').get_by_text('Not set', exact=True).wait_for()
            if page.locator('#uc-type').count():
                raise AssertionError('viewer gets an editable certificate type')
        else:
            page.get_by_role('button', name='Tag Expense').wait_for()
            bin_ = row.get_by_role('button', name='Remove tag Manual')
            bin_.wait_for()
            if bin_.get_attribute('title') != 'Remove tag':
                raise AssertionError(f'bin title {bin_.get_attribute("title")!r}')
            page.locator('#uc-type').wait_for()
        name, _ = click_download(run, page, 'Generate Certificate', role)
        if not name.endswith('.pdf'):
            raise AssertionError(f'download {name}')
        run.step(f'{role}: tag listed; ' + ('no Tag Expense, no bin, type as text' if role == 'viewer'
                                            else 'Tag Expense, bin "Remove tag", editable type') +
                 '; the certificate downloads', page)
        a = api(run, role)
        expect_ok(a.call('GET', f'/csr/expense-tags/?project={g["id"]}'), 200)
        expect_ok(a.call('GET', f'/csr/projects/{g["id"]}/utilisation-certificate/'), 200)
    a = api(run, 'viewer')
    s, b = a.call('POST', '/csr/expense-tags/', {'projectId': g['id'], 'manualAmount': '1', 'expenseDate': '2026-05-01'})
    if s != 403 or NOPERM not in str(b):
        raise AssertionError(f'viewer POST tag: {s} {b}')
    s, b = a.call('DELETE', f'/csr/expense-tags/{tag["id"]}/')
    if s != 403 or NOPERM not in str(b):
        raise AssertionError(f'viewer DELETE tag: {s} {b}')
    expect_ok(api(run, 'super').call('GET', f'/csr/expense-tags/{tag["id"]}/'), 200)
    run.step('API: both read 200; the viewer\'s POST and DELETE are 403 and the tag stays')


@auto('G-94')
def certificate_type_saves_on_leave(run):
    g = grant(run, 'G2 Cert Type')
    page = util_page(run, 'editor', g['id'])
    puts = requests_to(page, f'/csr/projects/{g["id"]}/', 'PUT')
    patches = requests_to(page, f'/csr/projects/{g["id"]}/', 'PATCH')
    box = page.locator('#uc-type')
    box.fill('Final')
    box.press('Enter')
    toast(page, 'Certificate type saved.')
    run.step('Enter saves: "Certificate type saved."', page)
    box.fill('')
    page.get_by_text('Sanctioned:').click()
    toast(page, 'Certificate type cleared.')
    if puts or [p.post_data_json for p in patches] != [{'utilisationType': 'Final'}, {'utilisationType': ''}]:
        raise AssertionError(f'expected two PATCHes of utilisationType only, got '
                             f'{[p.post_data for p in patches]} and {len(puts)} PUT')
    run.step('Clearing and leaving: "Certificate type cleared."; only utilisationType is sent', page)
    box.fill('Final')
    box.press('Enter')
    toast(page, 'Certificate type saved.')
    set_status(run, g['id'], 'Closed')
    page.reload()
    open_tab(page, 'Utilisation')
    page.locator('label[for="uc-type"]').filter(has_text='Certificate type for the next issue').wait_for()
    wait_text(page, 'Changing this does not alter the issued version; it applies when the certificate is issued again.')
    page.locator('#uc-type').fill('Closure')
    page.locator('#uc-type').press('Enter')
    toast(page, 'Certificate type saved.')
    frozen = cert(run, g['id'])
    if frozen.get('utilisationType') != 'Final':
        raise AssertionError(f'frozen certificate type changed: {frozen.get("utilisationType")}')
    run.step('Closed: label "for the next issue", still saves, frozen type stays "Final"', page)
    v = util_page(run, 'viewer', g['id'])
    v.locator('.pform-field').get_by_text('Closure', exact=True).wait_for()
    run.step('Viewer sees the type as plain text', v)


@auto('G-95')
def work_utilisation_lists_both_figures(run):
    key = f'G2U{tag_id()}'
    ga = grant(run, f'{key} GA')
    api_tag(run, ga['id'], manual='5000', date='2026-05-01', note='Kit')
    pr2 = make_payment(run, 'Draft', '2500.00')
    api_tag(run, ga['id'], payment=pr2['id'], note='Draft spend')
    gb = unlinked_grant(run, f'{key} GB')
    gc = gc_grant(run, f'{key} GC')
    page = open_page(run, 'viewer')
    page.goto(FE + '/csr')
    page.locator('button.qa').filter(has_text='Utilisation').click(timeout=180000)
    page.wait_for_url('**/csr/utilisation')
    util_ready(page, key)
    wait_text(page, 'Every grant, with what has actually been spent against it. Only expenses whose payment has '
                    'completed are counted — anything tagged but still in flight is shown separately, never folded '
                    'into the total.')
    strip = page.locator('.utot-strip')
    strip.get_by_text('of ₹25,00,000 sanctioned across 3 grants').wait_for()
    expect_in(body_text(strip.locator('.utot-stat').nth(0)), '₹10,000')
    expect_in(body_text(strip.locator('.utot-stat').nth(1)), '₹25,00,000', 'across every grant in view')
    expect_in(body_text(strip.locator('.utot-stat--warn')), '₹2,500', '1 expense tagged, payment not yet complete')
    heads = [h.strip() for h in page.locator('.lgrid--util.lgrid-head span').all_text_contents()]
    if heads != ['Funder', 'Utilised', 'Not counted', 'Grant', 'Certificate']:
        raise AssertionError(f'columns {heads}')
    cells = [c.strip() for c in util_row(page, ga['name']).locator('.lrow > span').all_text_contents()]
    want = [run.seed['funders']['alpha'], '₹5,000', '₹2,500', ga['name'], 'Live']
    if cells != want:
        raise AssertionError(f'GA row {cells}, expected {want}')
    cells = [c.strip() for c in util_row(page, gc['name']).locator('.lrow > span').all_text_contents()]
    want = [run.seed['funders']['alpha'], '₹5,000', '₹0', gc['name'], 'Frozen · v1']
    if cells != want:
        raise AssertionError(f'GC row {cells}, expected {want}')
    run.step('Strip, columns and rows: GA live with both figures, Closed GC included as Frozen · v1', page)
    page.get_by_label('Search grants').fill(gb['name'])
    strip.get_by_text('across 1 grant').first.wait_for()
    if page.locator('.utot-stat--warn').count():
        raise AssertionError('"Not counted" shown with nothing excluded')
    run.step('The "Not counted" stat is absent when nothing is excluded', page)


def detail_pairs(detail):
    keys = [k.strip() for k in detail.locator('.dk').all_text_contents()]
    return dict(zip(keys, [v.strip() for v in detail.locator('.dv').all_text_contents()]))


@auto('G-96')
def work_utilisation_row_detail(run):
    key = f'G2D{tag_id()}'
    ga = grant(run, f'{key} GA')
    api_tag(run, ga['id'], manual='5000', date='2026-05-01', note='Kit')
    pr2 = make_payment(run, 'Draft', '2500.00')
    api_tag(run, ga['id'], payment=pr2['id'])
    pr5 = make_payment(run, 'Payment Done', '3000.00', payment_date='2026-03-15')
    api_tag(run, ga['id'], payment=pr5['id'])
    gb = unlinked_grant(run, f'{key} GB')
    over = grant(run, f'{key} Over', amount='1000')
    api_tag(run, over['id'], manual='1500', date='2026-05-01')
    page = util_list(run, 'viewer', key)
    page.get_by_role('button', name=f'Show certificate figures for {ga["name"]}').click()
    det = util_row(page, ga['name']).locator('.ldetail')
    det.wait_for()
    want = {'Sanctioned': '₹10,00,000', 'Against sanction': '0.5%', 'Not counted': '₹2,500 across 1 expense',
            'Line items on the certificate': '1', 'TTA project': f'{run.seed["project"]} · Season 5',
            'Outside the grant period': '1 tagged expense is not included (2026-04-01 to 2027-03-31)'}
    if detail_pairs(det) != want:
        raise AssertionError(f'GA detail {detail_pairs(det)}, expected {want}')
    run.step('Row detail figures for GA', page)
    page.get_by_role('button', name=f'Show certificate figures for {gb["name"]}').click()
    got = detail_pairs(util_row(page, gb['name']).locator('.ldetail'))
    if got.get('TTA project') != 'Not linked yet' or got.get('Outside the grant period') != 'None':
        raise AssertionError(f'GB detail {got}')
    page.get_by_role('button', name=f'Show certificate figures for {over["name"]}').click()
    got = detail_pairs(util_row(page, over['name']).locator('.ldetail'))
    if got.get('Against sanction') != '150.0% — over sanction':
        raise AssertionError(f'over-spent detail {got}')
    if not det.is_visible():
        raise AssertionError('opening another row closed GA')
    run.step('Unlinked and over-sanction wording; several rows open at once', page)
    page.get_by_role('button', name=f'Hide certificate figures for {ga["name"]}').click()
    det.wait_for(state='detached')
    util_row(page, ga['name']).locator('.lrow .t1').click()
    page.wait_for_url(re.compile(rf'/csr/{ga["id"]}$'))
    expect_tab(page, 'Utilisation')
    run.step('The chevron hides the detail; the row opens the grant on Utilisation', page)


@auto('G-97')
def work_utilisation_search_paging_failure(run):
    key = f'G2P{tag_id()}'
    gs = [grant(run, f'{key} N{i}') for i in range(7)]
    for g in (gs[0], gs[6]):
        api_tag(run, g['id'], manual='1000', date='2026-05-01')
    bad = gs[3]
    page = open_page(run, 'viewer')
    page.route(f'**/api/csr/projects/{bad["id"]}/utilisation-certificate/**',
               lambda r: r.fulfill(status=500, body='{"detail":"boom"}', content_type='application/json'))
    page.goto(FE + '/csr/utilisation')
    util_ready(page, key)
    wait_text(page, re.compile(r'^Showing 1-5 of 7 matching, of \d+ grants$'))
    wait_text(page, 'Page 1 of 2')
    expect_in(body_text(page.locator('.utot-stat').nth(0)), '₹2,000')
    if page.locator('.lgrid--util.lrow').count() != 5:
        raise AssertionError('5 rows a page expected')
    run.step('7 matching grants: 5 a page; the strip covers all 7, not only the page', page)
    page.get_by_role('button', name='Next').click()
    wait_text(page, re.compile(r'^Showing 6-7 of 7 matching, of \d+ grants$'))
    wait_text(page, 'Page 2 of 2')
    run.step('Page 2: "Showing 6-7 of 7"', page)
    page.get_by_role('button', name='Previous').click()
    wait_text(page, 'Page 1 of 2')
    page.get_by_role('button', name='Next').click()
    wait_text(page, 'Page 2 of 2')
    page.get_by_label('Search grants').fill(gs[5]['name'])
    wait_text(page, re.compile(r'^Showing 1 of 1 matching, of \d+ grants$'))
    page.get_by_label('Search grants').fill(key)
    wait_text(page, 'Page 1 of 2')
    run.step('A search goes back to page 1: "Showing 1 of 1 matching"', page)
    page.get_by_label('Search grants').fill(run.seed['funders']['beta'])
    page.locator('.lgrid--util.lrow').first.wait_for()
    names = {n.strip() for n in page.locator('.lgrid--util.lrow .t1').all_text_contents()}
    if names != {run.seed['funders']['beta']}:
        raise AssertionError(f'funder search shows {names}')
    page.get_by_label('Search grants').fill('zzz')
    wait_text(page, 'No grants match')
    wait_text(page, 'Clear the search.')
    run.step('Search matches the funder; "zzz": "No grants match" / "Clear the search."', page)
    page.get_by_label('Search grants').fill(bad['name'])
    cells = [c.strip() for c in util_row(page, bad['name']).locator('.lrow > span').all_text_contents()]
    if cells[1:3] != ['Unavailable', '—']:
        raise AssertionError(f'failing grant row {cells}')
    page.get_by_role('button', name=f'Show certificate figures for {bad["name"]}').click()
    wait_text(page, 'Figures are unavailable for this grant.')
    run.step('The failing grant reads "Unavailable"; the rest of the page still loads', page)


def expense_form(run, role, gid):
    page = open_page(run, role, path=f'/csr/expenses/new?project={gid}')
    page.get_by_role('heading', name='Tag an expense', level=2).wait_for()
    return page


def submit_tag(page):
    page.get_by_role('button', name='Tag', exact=True).click()


@auto('G-98')
def tag_expense_opens_form(run):
    g = grant(run, 'G2 Tag Form')
    page = util_page(run, 'editor', g['id'])
    page.get_by_role('button', name='Tag Expense').click()
    page.wait_for_url(f'**/csr/expenses/new?project={g["id"]}')
    crumb = page.get_by_role('navigation', name='Breadcrumb')
    expect_in(body_text(crumb), 'Grant', '/', 'Tag an Expense')
    page.get_by_role('heading', name='Tag an expense', level=2).wait_for()
    sub = page.locator('form.pform p.pform-sub')
    if body_text(sub) != 'This records a typed figure.':
        raise AssertionError(f'sub-line {body_text(sub)!r}')
    labels = [x.strip() for x in page.locator('form.pform label').all_text_contents()]
    if labels != ['Amount (₹) *', 'Expense Date *', 'Note (optional)']:
        raise AssertionError(f'fields {labels}')
    wait_text(page, 'When the money was spent. The certificate files it under this date.')
    page.get_by_role('button', name='Cancel').wait_for()
    page.get_by_role('button', name='Tag', exact=True).wait_for()
    if page.locator('form.pform select, form.pform [role=combobox]').count():
        raise AssertionError('a picker is offered on the expense form')
    run.step('Expense form: breadcrumb, heading, three fields, no payment picker', page)
    crumb.get_by_role('button', name='Grant').click()
    page.wait_for_url(re.compile(rf'/csr/{g["id"]}$'))
    expect_tab(page, 'Utilisation')
    run.step('Breadcrumb "Grant" returns to the Utilisation tab', page)
    p2 = open_page(run, 'editor', path='/csr/expenses/new')
    p2.get_by_role('heading', name='No grant selected').wait_for()
    wait_text(p2, "An expense tag has to belong to a grant. Open it from the grant's Utilisation tab.")
    run.step('No project parameter: "No grant selected"', p2)
    p2.get_by_role('button', name='Back to projects').click()
    p2.wait_for_url('**/csr/projects')
    run.step('"Back to projects" goes to the grants list', p2)


@auto('G-99')
def tag_manual_expense(run):
    g = grant(run, 'G2 Tag Manual')
    page = expense_form(run, 'editor', g['id'])
    page.locator('#x-amount').fill('5000')
    page.locator('#x-date').fill('2026-05-01')
    page.locator('#x-note').fill('Kit for Jaipur camp')
    delay_route(page, '**/api/csr/expense-tags/**', 'POST')
    submit_tag(page)
    page.get_by_role('button', name='Saving…').wait_for()
    page.wait_for_url(re.compile(rf'/csr/{g["id"]}$'))
    toast(page, 'Expense tagged.')
    expect_tab(page, 'Utilisation')
    expect_in(body_text(row_with(page, '₹5,000')), 'Manual', 'Kit for Jaipur camp')
    expect_pill(page, '₹5,000', 'Counted')
    wait_text(page, 'Sanctioned: ₹10,00,000 · Utilised: ₹5,000')
    wait_text(page, 'Showing 1 of 1 expense tagged to this grant')
    if not page.get_by_role('button', name='Generate Certificate').is_enabled():
        raise AssertionError('Generate Certificate should be enabled')
    run.step('"Saving…", then Utilisation with the row, totals and footer; Generate enabled', page)
    u = util_list(run, 'editor', g['name'])
    expect_in(body_text(util_row(u, g['name'])), '₹5,000')
    run.step('Work Utilisation shows ₹5,000', u)
    tags = expect_ok(api(run, 'super').call('GET', f'/csr/expense-tags/?project={g["id"]}'), 200)['results']
    if len(tags) != 1 or tags[0]['expenseDate'] != '2026-05-01' or float(tags[0]['manualAmount']) != 5000:
        raise AssertionError(f'stored tag {tags}')
    run.step('Stored once, with the typed amount and date')


@auto('G-100')
def expense_form_refusals(run):
    g = grant(run, 'G2 Tag Refuse')
    page = expense_form(run, 'editor', g['id'])
    posts = requests_to(page, '/csr/expense-tags/', 'POST')
    amount_help = page.locator('#x-amount-help')
    submit_tag(page)
    amount_help.filter(has_text='Enter an amount').wait_for()
    run.step('Blank: "Enter an amount"', page)
    for value in ('0', '-500'):
        page.locator('#x-amount').fill(value)
        amount_help.wait_for(state='detached')
        submit_tag(page)
        amount_help.filter(has_text='The expense amount must be more than ₹0.').wait_for()
        run.step(f'{value}: "The expense amount must be more than ₹0."; typing had cleared the old message', page)
    page.locator('#x-amount').fill('500')
    submit_tag(page)
    date_help = page.locator('#x-date-help')
    date_help.filter(has_text='Enter the date this expense was incurred').wait_for()
    run.step('No date: "Enter the date this expense was incurred"', page)
    page.locator('#x-date').fill('2026-05-01')
    date_help.filter(has_text='When the money was spent.').wait_for()
    if posts:
        raise AssertionError(f'{len(posts)} request(s) sent')
    for value, msg in (('0', 'The expense amount must be more than ₹0.'),
                       ('-500', 'The expense amount must be more than ₹0.'), ('1.234', 'decimal places')):
        s, b = api(run, 'editor').call('POST', '/csr/expense-tags/', {
            'projectId': g['id'], 'paymentId': None, 'manualAmount': value, 'expenseDate': '2026-05-01'})
        if s != 400 or not isinstance(b, dict) or msg not in str(b.get('manualAmount')):
            raise AssertionError(f'API amount {value}: {s} {b}')
    run.step('No request sent; the API refuses 0, -500 and three decimals on manualAmount')


@auto('G-101')
def expense_date_outside_period(run):
    g = grant(run, 'G2 Tag Period')
    page = expense_form(run, 'editor', g['id'])
    posts = requests_to(page, '/csr/expense-tags/', 'POST')
    page.locator('#x-amount').fill('500')
    page.locator('#x-date').fill('2026-03-31')
    msg = 'The expense date must fall within the grant period (2026-04-01 to 2027-03-31).'
    page.locator('#x-date-help.bad').filter(has_text=msg).wait_for()
    submit_tag(page)
    page.wait_for_timeout(800)
    if posts:
        raise AssertionError('an outside date was sent')
    run.step('2026-03-31: the help turns red with the period rule; Tag sends nothing', page)
    page.locator('#x-date').fill('2027-03-31')
    submit_tag(page)
    page.wait_for_url(re.compile(rf'/csr/{g["id"]}$'))
    toast(page, 'Expense tagged.')
    run.step('2027-03-31 saves (the last day is inside)', page)
    expect_ok(api(run, 'editor').call('POST', '/csr/expense-tags/', {
        'projectId': g['id'], 'paymentId': None, 'manualAmount': '1', 'expenseDate': '2026-04-01'}), 201)
    s, b = api(run, 'editor').call('POST', '/csr/expense-tags/', {
        'projectId': g['id'], 'paymentId': None, 'manualAmount': '1', 'expenseDate': '2026-03-31'})
    if s != 400 or not isinstance(b, dict) or msg not in str(b.get('expenseDate')):
        raise AssertionError(f'API outside date: {s} {b}')
    run.step('API: 2026-04-01 accepted, 2026-03-31 refused on expenseDate')
    gb = unlinked_grant(run, 'G2 Tag Undated')
    p2 = expense_form(run, 'editor', gb['id'])
    p2.locator('#x-amount').fill('500')
    p2.locator('#x-date').fill('2020-01-01')
    submit_tag(p2)
    p2.wait_for_url(re.compile(rf'/csr/{gb["id"]}$'))
    toast(p2, 'Expense tagged.')
    run.step('An undated grant accepts 2020-01-01', p2)


@auto('G-102')
def expense_form_needs_csr_edit(run):
    g = grant(run, 'G2 Tag Denied')
    page = open_page(run, 'editor', path=f'/csr/expenses/new?project={g["id"]}')
    page.get_by_role('heading', name='Tag an expense', level=2).wait_for()
    run.step('CSR editor: the expense form opens', page)
    page = open_page(run, 'viewer', path=f'/csr/expenses/new?project={g["id"]}')
    page.get_by_role('heading', name='You can view CSR, but not change it').wait_for()
    wait_text(page, 'Ask an admin for edit access to make this change.')
    page.locator('button.ghostbtn').filter(has_text='Go back').wait_for()
    run.step('CSR viewer: the CSR no-edit page', page)
    page = open_page(run, 'cert_only', path=f'/csr/expenses/new?project={g["id"]}')
    page.wait_for_url('**/unauthorized')
    run.step('leftover-certificate user: /unauthorized', page)
    for role in ('viewer', 'cert_only'):
        s, b = api(run, role).call('POST', '/csr/expense-tags/', {
            'projectId': g['id'], 'paymentId': None, 'manualAmount': '1', 'expenseDate': '2026-05-01'})
        if s != 403 or NOPERM not in str(b):
            raise AssertionError(f'{role} POST tag answered {s} {b}')
    run.step('API: POST refused 403 for the viewer and the leftover-certificate user')


@auto('G-103')
def api_one_funding_source(run):
    g = grant(run, 'G2 Tag Sources')
    pr3 = make_payment(run, 'Sent to Accounts', '3000.00')
    gone = grant(run, 'G2 Tag Gone')
    expect_ok(api(run, 'super').call('DELETE', f'/csr/projects/{gone["id"]}/'), 204)
    a = api(run, 'editor')
    one = 'Provide exactly one funding source: a linked payment OR a manual amount.'
    checks = [
        ({'projectId': g['id'], 'paymentId': pr3['id'], 'manualAmount': '100'}, 'non_field_errors', one),
        ({'projectId': g['id']}, 'non_field_errors', one),
        ({'projectId': g['id'], 'paymentId': pr3['id'], 'expenseDate': '2026-05-01'}, 'non_field_errors',
         'A tagged payment already carries its own date, so an expense date cannot be set here. Clear it, '
         'or tag a manual amount instead.'),
        ({'projectId': gone['id'], 'manualAmount': '100'}, 'projectId',
         f'Invalid pk "{gone["id"]}" - object does not exist.'),
    ]
    for body, field, msg in checks:
        s, b = a.call('POST', '/csr/expense-tags/', body)
        if s != 400 or not isinstance(b, dict) or b.get(field) != [msg]:
            raise AssertionError(f'{body}: expected 400 {field}: {msg!r}, got {s} {b}')
        run.step(f'400 {field}: {msg}')
    for query in (f'project={g["id"]}', f'payment={pr3["id"]}'):
        if expect_ok(a.call('GET', f'/csr/expense-tags/?{query}'), 200)['count']:
            raise AssertionError(f'a tag was written ({query})')
    run.step('Nothing written')


@auto('G-105')
def tagged_payment_on_utilisation(run):
    ga = grant(run, 'G2 Tag Payment')
    pr1 = make_payment(run, 'Payment Done', '12345.00', payment_date='2026-06-10')
    api_tag(run, ga['id'], payment=pr1['id'], note='Coach fees June', role='editor')
    run.step('API: a CSR editor tags PR1 to GA (201)')
    page = util_page(run, 'editor', ga['id'])
    expect_in(body_text(row_with(page, '₹12,345')), 'Payment', 'Coach fees June')
    expect_pill(page, '₹12,345', 'Counted')
    whole = page.locator('body').inner_text()
    for leak in (pr1['no'], run.seed['vendor_names']['linked']):
        if leak in whole:
            raise AssertionError(f'{leak!r} shown on the CSR side')
    wait_text(page, 'Utilised: ₹12,345')
    run.step('CSR side: amount, Payment, note, Counted; no vendor or request number', page)
    tags = expect_ok(api(run, 'editor').call('GET', f'/csr/expense-tags/?payment={pr1["id"]}'), 200)['results']
    if len(tags) != 1 or tags[0]['manualAmount'] is not None or tags[0]['expenseDate'] is not None:
        raise AssertionError(f'stored tag {tags}')
    run.step('Stored with the payment, no manual amount and no typed date')


@auto('G-106')
def payment_tagged_once(run):
    ga = grant(run, 'G2 TagOnce GA')
    gb = unlinked_grant(run, 'G2 TagOnce GB')
    pr1 = make_payment(run, 'Payment Done', '4000.00', payment_date='2026-06-10')
    api_tag(run, ga['id'], payment=pr1['id'])
    s, b = api(run, 'editor').call('POST', '/csr/expense-tags/', {'projectId': gb['id'], 'paymentId': pr1['id']})
    msg = f'This payment is already tagged to "{ga["name"]}". A payment may be tagged to only one CSR project.'
    if s != 400 or not isinstance(b, dict) or b.get('paymentId') != [msg]:
        raise AssertionError(f'second tag: {s} {b}')
    run.step('The API refuses the second tag with 400 on paymentId')


@auto('G-107')
def only_payment_done_counts(run):
    ga = grant(run, 'G2 Counts')
    api_tag(run, ga['id'], manual='5000', date='2026-05-01')
    pr1 = make_payment(run, 'Payment Done', '10000.00', payment_date='2026-06-10')
    pr2 = make_payment(run, 'Draft', '2000.00')
    pr3 = make_payment(run, 'Sent to Accounts', '3000.00')
    pr4 = make_payment(run, 'Payment Bounced', '4000.00')
    for p in (pr1, pr2, pr3, pr4):
        api_tag(run, ga['id'], payment=p['id'])
    page = util_page(run, 'editor', ga['id'])
    for amount, pill in (('₹5,000', 'Counted'), ('₹10,000', 'Counted'), ('₹2,000', 'Draft'),
                         ('₹3,000', 'Sent to Accounts'), ('₹4,000', 'Payment Bounced')):
        expect_pill(page, amount, pill)
    wait_text(page, 'Utilised: ₹15,000')
    wait_text(page, '3 tagged expenses are not counted — 3 where the payment has not completed.')
    c = cert(run, ga['id'])
    excluded = sorted(float(x['amount']) for x in c['excludedItems'])
    if float(c['totalUtilised']) != 15000 or excluded != [2000, 3000, 4000]:
        raise AssertionError(f'certificate disagrees: {c["totalUtilised"]} excluded {excluded}')
    run.step('Pills by status, face values, Utilised 15,000, 3 not counted; the certificate agrees', page)
    u = util_list(run, 'editor', ga['name'])
    expect_in(body_text(util_row(u, ga['name'])), '₹15,000', '₹9,000')
    run.step('Work Utilisation: 15,000 utilised, 9,000 not counted', u)
    set_payment_status(run, pr2['id'], 'Payment Done')
    page.reload()
    open_tab(page, 'Utilisation')
    wait_text(page, 'Utilised: ₹17,000')
    expect_pill(page, '₹2,000', 'Counted')
    wait_text(page, '2 tagged expenses are not counted — 2 where the payment has not completed.')
    run.step('PR2 completes: Counted, Utilised 17,000, 2 not counted', page)


@auto('G-108')
def tagged_expense_outside_period(run):
    ga = grant(run, 'G2 Outside')
    api_tag(run, ga['id'], manual='5000', date='2026-05-01', note='Kit')
    pr5 = make_payment(run, 'Payment Done', '3000.00', payment_date='2026-03-15')
    api_tag(run, ga['id'], payment=pr5['id'])
    page = util_page(run, 'editor', ga['id'])
    title = expect_pill(page, '₹3,000', 'Outside period').get_attribute('title')
    if title != ('Dated 2026-03-15, outside the grant period (2026-04-01 to 2027-03-31), so it is not on the '
                 'Utilisation Certificate.'):
        raise AssertionError(f'hover title {title!r}')
    wait_text(page, '1 tagged expense is not counted — 1 dated outside the grant period.')
    wait_text(page, re.compile(r'Utilised: ₹5,000$'))
    run.step('PR5 "Outside period" with its hover title; caption; Utilised 5,000', page)
    _, path = click_download(run, page, 'Generate Certificate', 'cert')
    text = pdf_text(path)
    expect_in(text, '1 tagged expense(s) fall outside this period and are not included.', 'INR 5,000.00')
    if '3,000.00' in text:
        raise AssertionError('PR5 is a line on the certificate')
    run.step('The PDF states 1 outside the period and has no PR5 line')


@auto('G-109')
def editor_removes_tag(run):
    ga = grant(run, 'G2 Untag')
    api_tag(run, ga['id'], manual='5000', date='2026-05-01')
    pr1 = make_payment(run, 'Payment Done', '6000.00', payment_date='2026-06-10')
    api_tag(run, ga['id'], payment=pr1['id'])
    page = util_page(run, 'editor', ga['id'])
    wait_text(page, 'Utilised: ₹11,000')
    manual = page.get_by_role('button', name='Remove tag Manual')
    if manual.get_attribute('title') != 'Remove tag':
        raise AssertionError(f'bin title {manual.get_attribute("title")!r}')
    manual.click()
    dlg = page.get_by_role('dialog')
    dlg.get_by_role('heading', name='Remove expense tag').wait_for()
    dlg.get_by_text('Remove this expense tag?').wait_for()
    run.step('A CSR editor gets the bin; dialog "Remove expense tag"', page)
    dlg.get_by_role('button', name='Cancel').click()
    dlg.wait_for(state='detached')
    row_with(page, '₹5,000').wait_for()
    manual.click()
    page.get_by_role('dialog').get_by_role('button', name='Remove').click()
    toast(page, 'Expense tag removed.')
    wait_text(page, 'Utilised: ₹6,000')
    if row_with(page, '₹5,000').count():
        raise AssertionError('the removed row is still listed')
    run.step('Cancel kept the row; Remove: toast, row gone, Utilised drops', page)
    page.get_by_role('button', name='Remove tag Payment').click()
    page.get_by_role('dialog').get_by_role('button', name='Remove').click()
    wait_text(page, 'No expenses tagged yet')
    run.step("PR1's tag removed as well", page)
    expect_ok(api(run, 'editor').call('POST', '/csr/expense-tags/', {'projectId': ga['id'], 'paymentId': pr1['id']}),
              201)
    run.step('PR1 is free: the API tags it again (201)')


@auto('G-110')
def view_alone_cannot_remove_tags(run):
    ga = grant(run, 'G2 NoUntag')
    tag = api_tag(run, ga['id'], manual='5000', date='2026-05-01')
    for role in ('viewer', 'admin_nocsr'):
        page = util_page(run, role, ga['id'])
        row_with(page, '₹5,000').wait_for()
        if tag_rows(page).locator('button').count():
            raise AssertionError(f'{role} sees a bin')
        if page.get_by_role('button', name='Tag Expense').count():
            raise AssertionError(f'{role} sees Tag Expense')
        s, b = api(run, role).call('DELETE', f'/csr/expense-tags/{tag["id"]}/')
        if s != 403 or NOPERM not in str(b):
            raise AssertionError(f'{role} DELETE: {s} {b}')
        run.step(f'{role}: the tab and the row, no bin, no Tag Expense; DELETE 403', page)
    expect_ok(api(run, 'super').call('GET', f'/csr/expense-tags/{tag["id"]}/'), 200)
    run.step('The tag stays')


@auto('G-111')
def generate_disabled_until_expense(run):
    ga = grant(run, 'G2 Gen Enable')
    page = util_page(run, 'editor', ga['id'])
    wait_text(page, 'No expenses tagged yet')
    if page.get_by_role('button', name='Generate Certificate').is_enabled():
        raise AssertionError('enabled with no tags')
    run.step('No tags: "Generate Certificate" disabled', page)
    api_tag(run, ga['id'], manual='5000', date='2026-05-01')
    page.reload()
    open_tab(page, 'Utilisation')
    row_with(page, '₹5,000').wait_for()
    if not page.get_by_role('button', name='Generate Certificate').is_enabled():
        raise AssertionError('still disabled after a tag')
    run.step('One manual tag: enabled', page)
    gd = grant(run, 'G2 Gen Draft')
    pr2 = make_payment(run, 'Draft', '2500.00')
    api_tag(run, gd['id'], payment=pr2['id'])
    p2 = util_page(run, 'editor', gd['id'])
    row_with(p2, '₹2,500').wait_for()
    _, path = click_download(run, p2, 'Generate Certificate', 'draft')
    text = pdf_text(path)
    expect_in(text, 'Total Utilised: INR 0.00', 'No expenses are recorded against this grant.')
    if '2,500.00' in text:
        raise AssertionError('the Draft payment is a line on the certificate')
    run.step('A Draft-only grant also enables it; the PDF has INR 0.00 and the placeholder', p2)


@auto('G-112')
def certificate_pdf_uses_server_figures(run):
    ga = grant(run, 'G2 Cert PDF', utilisationType='Final')
    api_tag(run, ga['id'], manual='5000', date='2026-05-01', note='Kit')
    pr1 = make_payment(run, 'Payment Done', '7000.00', payment_date='2026-06-10')
    api_tag(run, ga['id'], payment=pr1['id'])
    pr2 = make_payment(run, 'Draft', '2500.00')
    api_tag(run, ga['id'], payment=pr2['id'])
    page = util_page(run, 'editor', ga['id'])
    row_with(page, '₹5,000').wait_for()
    url = f'/csr/projects/{ga["id"]}/utilisation-certificate/'
    gets = requests_to(page, url, 'GET')
    name, path = click_download(run, page, 'Generate Certificate', 'v0')
    if name != f'utilisation_certificate_{ga["name"].replace(" ", "_")}_{ga["id"]}_v0.pdf':
        raise AssertionError(f'file name {name}')
    if len(gets) != 1:
        raise AssertionError(f'{len(gets)} certificate GETs')
    text = pdf_text(path)
    expect_in(text, 'Utilisation Certificate', 'Certificate type: Final', f'Project: {ga["name"]}',
              f'Client / Funder: {run.seed["funders"]["alpha"]}', 'Sanctioned: INR 10,00,000.00',
              'Total Utilised: INR 12,000.00', 'Period: 2026-04-01 to 2027-03-31',
              'Live — figures may still change')
    flat = re.sub(r'\s+', ' ', text)
    expect_in(flat, 'Date Source Note Amount', '2026-05-01 Manual Kit INR 5,000.00', '2026-06-10 Payment INR 7,000.00')
    for leak in ('2,500.00', pr1['no'], pr2['no'], run.seed['vendor_names']['linked']):
        if leak in text:
            raise AssertionError(f'{leak!r} printed on the certificate')
    run.step('One GET; the PDF has every line; PR2, vendor and request numbers are absent', page)

    def doctor(route):
        resp = route.fetch()
        route.fulfill(response=resp, body=json.dumps({**resp.json(), 'totalUtilised': '1'}))
    page.route(f'**{url}', doctor)
    _, path = click_download(run, page, 'Generate Certificate', 'changed')
    expect_in(pdf_text(path), 'Total Utilised: INR 1.00')
    page.unroute(f'**{url}')
    run.step('A changed reply prints INR 1.00: the browser does not re-sum')
    page.route(f'**{url}', lambda r: r.fulfill(
        status=500, content_type='application/json', body='{"detail":"Certificate store down"}'))
    page.get_by_role('button', name='Generate Certificate').click()
    toast(page, 'Certificate store down')
    page.unroute(f'**{url}')
    run.step('A failed GET shows its message in an error toast', page)

    ge = util_page(run, 'editor', ga['id'])
    row_with(ge, '₹5,000').wait_for()
    delay_route(ge, f'**/api/csr/projects/{ga["id"]}/', 'PATCH')
    ge.locator('#uc-type').fill('Closure')
    _, path = click_download(run, ge, 'Generate Certificate', 'typed')
    expect_in(pdf_text(path), 'Certificate type: Closure')
    run.step('Typing a type then Generate waits for the save: the PDF has the new type', ge)


@auto('G-113')
def closed_grant_frozen_tab(run):
    gc = gc_grant(run, 'G2 Frozen')
    page = util_page(run, 'editor', gc['id'])
    row_with(page, '₹5,000').wait_for()
    alert = page.get_by_role('alert').filter(has_text='and no longer change.')
    t = body_text(alert)
    m = re.search(r'Figures were locked on (.+?) and no longer change\.', t)
    if not m or not FROZEN_AT.fullmatch(m.group(1)):
        raise AssertionError(f'alert text {t!r}')
    expect_in(t, 'This grant is Closed. Reopen it to change its expenses.', 'Frozen · v1')
    alert.get_by_test_id('LockIcon').wait_for()
    wait_text(page, f'Live totals. The frozen certificate reports the figures as at {m.group(1)}.')
    if page.get_by_role('button', name='Tag Expense').count():
        raise AssertionError('Tag Expense shown on a Closed grant')
    run.step('Lock alert, chip "Frozen · v1", caption, no "Tag Expense"', page)
    name, path = click_download(run, page, 'Download Frozen Certificate', 'v1')
    if not name.endswith('_v1.pdf'):
        raise AssertionError(f'file {name}')
    if not re.search(r'Frozen v1 — figures as at \d', pdf_text(path)):
        raise AssertionError('the PDF has no "Frozen v1 — figures as at <time>" stamp')
    run.step('"Download Frozen Certificate": _v1.pdf with the frozen stamp', page)
    p2 = util_page(run, 'super', gc['id'])
    row_with(p2, '₹5,000').wait_for()
    if tag_rows(p2).locator('button').count():
        raise AssertionError('super admin gets a bin on a Closed grant')
    run.step('Super admin: no bin either', p2)
    u = util_list(run, 'editor', gc['name'])
    util_row(u, gc['name']).locator('.pill', has_text='Frozen · v1').wait_for()
    run.step('Work Utilisation: "Frozen · v1"', u)


@auto('G-114')
def closed_grant_refuses_expense_writes(run):
    gc = grant(run, 'G2 Closed API')
    gc_tag = api_tag(run, gc['id'], manual='5000', date='2026-05-01', note='Kit')
    set_status(run, gc['id'], 'Closed')
    ga = grant(run, 'G2 Open API')
    ga_tag = api_tag(run, ga['id'], manual='300', date='2026-05-01')
    pr3 = make_payment(run, 'Sent to Accounts', '3000.00')
    tags = '/csr/expense-tags/'
    calls = [
        ('editor', 'POST', tags, {'projectId': gc['id'], 'manualAmount': '100'}),
        ('editor', 'POST', tags, {'projectId': gc['id'], 'paymentId': pr3['id']}),
        ('editor', 'PATCH', f'{tags}{gc_tag["id"]}/', {'note': 'changed'}),
        ('editor', 'PATCH', f'{tags}{gc_tag["id"]}/', {'projectId': ga['id']}),
        ('editor', 'PATCH', f'{tags}{ga_tag["id"]}/', {'projectId': gc['id']}),
        ('super', 'DELETE', f'{tags}{gc_tag["id"]}/', None),
    ]
    for role, method, path, body in calls:
        s, b = api(run, role).call(method, path, body)
        if s != 409 or b != {'detail': CLOSED_MSG, 'code': 'grant_closed'}:
            raise AssertionError(f'{role} {method} {path} {body}: {s} {b}')
        run.step(f'{role} {method} {body or "the Closed grant tag"}: 409 grant_closed')
    sup = api(run, 'super')
    t1 = expect_ok(sup.call('GET', f'{tags}{gc_tag["id"]}/'), 200)
    t2 = expect_ok(sup.call('GET', f'{tags}{ga_tag["id"]}/'), 200)
    if (t1['note'], t1['projectId'], t2['projectId']) != ('Kit', gc['id'], ga['id']):
        raise AssertionError(f'a tag changed: {t1} {t2}')
    if expect_ok(sup.call('GET', f'{tags}?project={gc["id"]}'), 200)['count'] != 1:
        raise AssertionError('a tag was added to the Closed grant')
    run.step('Nothing changed')


@auto('G-115')
def expense_form_on_closed_grant(run):
    gc = gc_grant(run, 'G2 Closed Form')
    page = open_page(run, 'editor', path=f'/csr/expenses/new?project={gc["id"]}')
    state = page.locator('.pform-state-bad')
    state.get_by_role('heading', name='Expenses cannot be tagged').wait_for()
    state.get_by_text(CLOSED_MSG, exact=True).wait_for()
    if page.locator('#x-amount').count():
        raise AssertionError('the expense form is offered for a Closed grant')
    run.step('"Expenses cannot be tagged" with the Closed message; no form', page)
    state.get_by_role('button', name='Back to grant').click()
    page.wait_for_url(re.compile(rf'/csr/{gc["id"]}$'))
    expect_tab(page, 'Utilisation')
    run.step('"Back to grant" returns to the Utilisation tab', page)
    if expect_ok(api(run, 'super').call('GET', f'/csr/expense-tags/?project={gc["id"]}'), 200)['count'] != 1:
        raise AssertionError('a tag was added to the Closed grant')


def edit_status(run, gid, status):
    page = open_page(run, 'editor', path=f'/csr/projects/{gid}/edit')
    page.locator('#csr-status').select_option(status)
    page.get_by_role('button', name='Save', exact=True).click()
    toast(page, 'Project updated.')
    return page


@auto('G-116')
def reopen_and_close_again(run):
    gc = gc_grant(run, 'G2 Reopen')
    run.step('CSR editor sets Status "Active" on the form and saves', edit_status(run, gc['id'], 'Active'))
    page = util_page(run, 'editor', gc['id'])
    row_with(page, '₹5,000').wait_for()
    alert = page.get_by_role('alert').filter(has_text='Reopened')
    t = body_text(alert)
    m = re.search(r'Reopened: figures are live again\. Last frozen as v1 on (.+?); closing again issues v2\.', t)
    if not m or not FROZEN_AT.fullmatch(m.group(1)):
        raise AssertionError(f'reopened alert {t!r}')
    alert.locator('.MuiChip-root', has_text='Live').wait_for()
    page.get_by_role('button', name='Generate Certificate').wait_for()
    run.step('Chip "Live", the reopened alert, "Generate Certificate"', page)
    page.get_by_role('button', name='Tag Expense').click()
    page.locator('#x-amount').fill('2000')
    page.locator('#x-date').fill('2026-06-01')
    submit_tag(page)
    toast(page, 'Expense tagged.')
    run.step('A reopened grant takes 2000: "Expense tagged."', page)
    edit_status(run, gc['id'], 'Closed')
    p3 = util_page(run, 'editor', gc['id'])
    p3.locator('.MuiChip-root', has_text='Frozen · v2').wait_for()
    row_with(p3, '₹2,000').wait_for()
    name, path = click_download(run, p3, 'Download Frozen Certificate', 'v2')
    if not name.endswith('_v2.pdf'):
        raise AssertionError(f'file {name}')
    expect_in(pdf_text(path), 'Total Utilised: INR 7,000.00')
    run.step('Closed again: "Frozen · v2", _v2.pdf with INR 7,000.00', p3)


DRIFT = ("Since this certificate was frozen, the grant's expenses have changed (for example a payment bounced). "
         'Reopen and close the grant to issue a corrected certificate.')


@auto('G-117')
def drift_after_bounce(run):
    ga = grant(run, 'G2 Drift Bounce')
    pr1 = make_payment(run, 'Payment Done', '9000.00', payment_date='2026-06-10')
    api_tag(run, ga['id'], payment=pr1['id'])
    set_status(run, ga['id'], 'Closed')
    before = util_page(run, 'editor', ga['id'])
    row_with(before, '₹9,000').wait_for()
    assert_no_text(before, 'Since this certificate was frozen')
    set_payment_status(run, pr1['id'], 'Payment Bounced')
    page = util_page(run, 'editor', ga['id'])
    page.get_by_role('alert').filter(has_text=DRIFT).wait_for()
    expect_pill(page, '₹9,000', 'Payment Bounced')
    wait_text(page, re.compile(r'Utilised: ₹0$'))
    _, path = click_download(run, page, 'Download Frozen Certificate', 'v1')
    expect_in(pdf_text(path), 'Total Utilised: INR 9,000.00')
    run.step('Drift warning after the bounce (not before); live total 0; frozen v1 still has PR1', page)
    listed = expect_ok(api(run, 'editor').call('GET', '/csr/projects/?limit=1000'), 200)['results']
    if 'certificateDrift' in next(p for p in listed if p['id'] == ga['id']):
        raise AssertionError('certificateDrift is on the list payload')
    set_status(run, ga['id'], 'Active')
    act = util_page(run, 'editor', ga['id'])
    act.get_by_role('alert').filter(has_text='Reopened').wait_for()
    assert_no_text(act, 'Since this certificate was frozen')
    run.step('Not on the Active grant, nor on the list payload', act)
    set_status(run, ga['id'], 'Closed')
    page.reload()
    open_tab(page, 'Utilisation')
    page.locator('.MuiChip-root', has_text='Frozen · v2').wait_for()
    assert_no_text(page, 'Since this certificate was frozen')
    run.step('Reopened and closed: "Frozen · v2" and no warning', page)


@auto('G-118')
def drift_after_draft_completes(run):
    ga = grant(run, 'G2 Drift Draft')
    pr2 = make_payment(run, 'Draft', '2500.00')
    api_tag(run, ga['id'], payment=pr2['id'])
    set_status(run, ga['id'], 'Closed')
    set_payment_status(run, pr2['id'], 'Payment Done')
    page = util_page(run, 'editor', ga['id'])
    page.get_by_role('alert').filter(has_text=DRIFT).wait_for()
    expect_pill(page, '₹2,500', 'Counted')
    c = cert(run, ga['id'])
    if float(c['totalUtilised']) != 0 or c['lineItems']:
        raise AssertionError(f'the frozen certificate changed: {c["totalUtilised"]} {c["lineItems"]}')
    run.step('Drift warning; PR2 "Counted"; the frozen certificate still excludes it', page)
    set_status(run, ga['id'], 'Active')
    set_status(run, ga['id'], 'Closed')
    if float(cert(run, ga['id'])['totalUtilised']) != 2500:
        raise AssertionError('reopen and close did not bring PR2 in')
    run.step('After reopen and close the certificate includes PR2')


@auto('G-119')
def leftover_certificate_row_gives_nothing(run):
    role = 'cert_only'
    ga = grant(run, 'G2 Leftover Cert')
    for path in ('/csr/utilisation', f'/csr/{ga["id"]}'):
        page = open_page(run, role, path=path)
        page.wait_for_url('**/unauthorized')
        run.step(f'{path}: /unauthorized', page)
    pr1 = make_payment(run, 'Payment Done', '1500.00', payment_date='2026-06-10')
    a = api(run, role)
    for method, path, body in (
            ('GET', f'/csr/expense-tags/?project={ga["id"]}', None),
            ('GET', f'/csr/projects/{ga["id"]}/utilisation-certificate/', None),
            ('POST', '/csr/expense-tags/', {'projectId': ga['id'], 'paymentId': pr1['id']})):
        s, b = a.call(method, path, body)
        if s != 403 or NOPERM not in str(b):
            raise AssertionError(f'{method} {path}: {s} {b}')
    if expect_ok(api(run, 'super').call('GET', f'/csr/expense-tags/?payment={pr1["id"]}'), 200)['count']:
        raise AssertionError('PR1 was tagged')
    run.step('API: reading tags, reading the certificate and tagging are all 403; nothing written')
    grants = expect_ok(a.call('GET', '/permissions/me/'), 200).get('grants') or {}
    if 'csr_certificate' in grants:
        raise AssertionError(f'csr_certificate still reported: {grants}')
    run.step('/permissions/me/ does not report the leftover row')


@auto('G-120')
def funder_and_outsider_refused(run):
    ga = grant(run, 'G2 Outsiders')
    api_tag(run, ga['id'], manual='100', date='2026-05-01')
    _, email = onboard(run, ga['id'], 'Outsider')
    run.seed['users']['g2_own_funder'] = {'email': email, 'password': FUNDER_PW, 'role': 'CSR_CLIENT'}
    for role in ('g2_own_funder', 'tta_only'):
        for path in (f'/csr/expense-tags/?project={ga["id"]}', f'/csr/projects/{ga["id"]}/utilisation-certificate/'):
            s, b = api(run, role).call('GET', path)
            if s != 403:
                raise AssertionError(f'{role} GET {path}: {s} {b}')
        run.step(f'{role}: 403 on expense tags and on the internal certificate')


@auto('G-133')
def unpaid_outside_period_is_not_paid(run):
    ga = grant(run, 'G2 Unpaid Outside')
    pr6 = make_payment(run, 'Draft', '2000.00', invoice_date='2026-03-01')
    api_tag(run, ga['id'], payment=pr6['id'])
    page = util_page(run, 'editor', ga['id'])
    pill = expect_pill(page, '₹2,000', 'Draft')
    if pill.get_attribute('title'):
        raise AssertionError(f'an unpaid tag carries the period title {pill.get_attribute("title")!r}')
    wait_text(page, '1 tagged expense is not counted — 1 where the payment has not completed.')
    wait_text(page, re.compile(r'Utilised: ₹0$'))
    run.step('Unpaid and dated before the grant: pill "Draft", counted as not paid', page)
    c = cert(run, ga['id'])
    got = [(float(x['amount']), x.get('status')) for x in c['excludedItems']]
    if got != [(2000.0, 'Draft')] or c['outOfPeriodCount'] != 0:
        raise AssertionError(f'certificate: excluded {got}, outOfPeriodCount {c["outOfPeriodCount"]}')
    u = util_list(run, 'editor', ga['name'])
    u.get_by_role('button', name=f'Show certificate figures for {ga["name"]}').click()
    det = util_row(u, ga['name']).locator('.ldetail')
    det.wait_for()
    pairs = detail_pairs(det)
    if (pairs.get('Not counted'), pairs.get('Outside the grant period')) != ('₹2,000 across 1 expense', 'None'):
        raise AssertionError(f'Work Utilisation detail {pairs}')
    run.step('The certificate and Work Utilisation agree: not counted, not outside the period', u)
    set_payment_status(run, pr6['id'], 'Payment Done')
    page.reload()
    open_tab(page, 'Utilisation')
    wait_text(page, '1 tagged expense is not counted — 1 dated outside the grant period.')
    title = expect_pill(page, '₹2,000', 'Outside period').get_attribute('title')
    if title != ('Dated 2026-03-01, outside the grant period (2026-04-01 to 2027-03-31), so it is not on the '
                 'Utilisation Certificate.'):
        raise AssertionError(f'hover title {title!r}')
    c = cert(run, ga['id'])
    if c['excludedItems'] or c['outOfPeriodCount'] != 1:
        raise AssertionError(f'paid: excluded {c["excludedItems"]}, outOfPeriodCount {c["outOfPeriodCount"]}')
    run.step('Once paid the period applies: "Outside period", outOfPeriodCount 1', page)


@auto('G-134')
def frozen_certificate_with_no_tags(run):
    g = grant(run, 'G2 Frozen Empty')
    set_status(run, g['id'], 'Closed')
    page = util_page(run, 'editor', g['id'])
    wait_text(page, 'No expenses tagged yet')
    button = page.get_by_role('button', name='Download Frozen Certificate')
    button.wait_for()
    if not button.is_enabled():
        raise AssertionError('"Download Frozen Certificate" is disabled with no tags')
    run.step('Closed with no tags: "Download Frozen Certificate" enabled', page)
    name, path = click_download(run, page, 'Download Frozen Certificate', 'v1')
    if not name.endswith('_v1.pdf'):
        raise AssertionError(f'file {name}')
    expect_in(pdf_text(path), 'Total Utilised: INR 0.00')
    run.step('The frozen v1 downloads with INR 0.00', page)


@auto('G-135')
def expense_list_failure(run):
    ga = grant(run, 'G2 Tags Fail')
    api_tag(run, ga['id'], manual='5000', date='2026-05-01')
    page = open_page(run, 'editor')

    def fail(route):
        if route.request.method == 'GET':
            route.fulfill(status=500, content_type='application/json', body='{"detail":"boom"}')
        else:
            route.continue_()
    page.route('**/api/csr/expense-tags/**', fail)
    page.goto(FE + f'/csr/{ga["id"]}')
    page.get_by_role('tab', name='Overview').wait_for()
    open_tab(page, 'Utilisation')
    alert = page.get_by_role('alert').filter(has_text='Could not load expense tags.')
    alert.wait_for()
    alert.get_by_role('button', name='Retry').wait_for()
    wait_text(page, re.compile(r'^Sanctioned: ₹10,00,000$'))
    assert_no_text(page, 'Utilised:')
    assert_no_text(page, 'No expenses tagged yet')
    if not page.get_by_role('button', name='Generate Certificate').is_enabled():
        raise AssertionError('"Generate Certificate" disabled while the list failed')
    run.step('Failed list: "Could not load expense tags." with Retry, no Utilised, Generate enabled', page)
    page.unroute('**/api/csr/expense-tags/**')
    alert.get_by_role('button', name='Retry').click()
    row_with(page, '₹5,000').wait_for()
    wait_text(page, 'Utilised: ₹5,000')
    run.step('Retry loads the row and the total', page)


# ---------------------------------------------------------------- I. TTA side: removing a city or trial CSR uses

@contextmanager
def own_trial(run, *cities):
    t = make_trial(run, cities)
    try:
        yield t
    finally:
        drop_trial(run, t)


def city(trial, short):
    return trial['cities'][trial['n'][short]]


def funding(run, prefix, trial, *shorts):
    return grant(run, prefix, cityIds=[city(trial, s)['id'] for s in shorts])


def put_in_city(run, gid, city_id, activities=0, athletes=0):
    sh(run, f"""
import datetime
from csr.models import CSRActivity, CSRAthlete
for i in range({activities}):
    CSRActivity.objects.create(project_id={gid}, activity_type_id={run.seed['ids']['type_trial']},
        title='G2 activity %d' % i, status='Planned', date=datetime.date(2026, 12, 20), trial_city_id={city_id},
        location='Sawai Mansingh Stadium', delivery_mode='Self')
for i in range({athletes}):
    CSRAthlete.objects.create(project_id={gid}, full_name='G2 athlete %d' % i, trial_city_id={city_id})
print('OUT=1')
""")


def in_use(grants_part, activities='0 activities', athletes='0 athletes', several=False):
    subject, pronoun = ('These cities are', 'them') if several else ('This city is', 'it')
    return (f'{subject} used in CSR: {grants_part}, {activities}, {athletes}. '
            f'Removing {pronoun} takes {pronoun} off those records.')


def trial_page(run, role, trial):
    page = open_page(run, role, path=f'/trials/{trial["id"]}')
    page.get_by_role('button', name='Back to Projects').wait_for()
    return page


def city_row(page, trial, short):
    return page.get_by_role('row').filter(has_text=trial['n'][short])


def ask_remove(page, trial, short):
    city_row(page, trial, short).get_by_role('button', name='Remove city').click()
    dlg = page.get_by_role('dialog').filter(has_text='Remove Region?')
    want = f'Remove {trial["n"][short]} from this project? This does not affect other projects.'
    dlg.wait_for()
    expect_in(body_text(dlg), want)
    dlg.get_by_role('button', name='Remove', exact=True).click()


def used_in_csr(page, message):
    dlg = page.get_by_role('dialog').filter(has=page.get_by_role('heading', name='Used in CSR'))
    dlg.wait_for()
    got = body_text(dlg.locator('.MuiDialogContent-root'))
    if got != message:
        raise AssertionError(f'dialog says {got!r}, expected {message!r}')
    for b in ('Cancel', 'Remove anyway'):
        dlg.get_by_role('button', name=b).wait_for()
    return dlg


def trial_codes(run, trial):
    s, b = api(run, 'super').call('GET', f'/trials/{trial["id"]}/')
    if s == 404:
        return None
    body = expect_ok((s, b), 200)
    body = body.get('trial', body)
    return {(c.get('code') if isinstance(c, dict) else c) for c in body['assignedCities']}


def grant_city_names(run, gid):
    return [c['cityName'] for c in expect_ok(api(run, 'super').call('GET', f'/csr/projects/{gid}/'), 200)['cities']]


@auto('G-121')
def removing_used_city_asks_first(run):
    with own_trial(run, 'Jaipur', 'Kota') as t:
        ga = funding(run, 'G2 Use GA', t, 'Jaipur')
        page = trial_page(run, trials_editor(run), t)
        delay_route(page, f'**/api/trials/{t["id"]}/cities/**', 'DELETE')
        ask_remove(page, t, 'Jaipur')
        page.get_by_role('button', name='Removing...').wait_for()
        used_in_csr(page, in_use(f'1 grant ({ga["name"]})'))
        page.get_by_text('Remove Region?').wait_for(state='detached')
        if city(t, 'Jaipur')['code'] not in trial_codes(run, t):
            raise AssertionError('the city was removed before the question was answered')
        run.step('"Remove Region?", "Removing...", then "Used in CSR" in plain words; the city stays', page)
        s, b = api(run, trials_editor(run)).call(
            'DELETE', f'/trials/{t["id"]}/cities/{city(t, "Jaipur")["code"]}/')
        want = {'code': 'csr_in_use', 'detail': in_use(f'1 grant ({ga["name"]})'),
                'csrUse': {'grants': [{'id': ga['id'], 'name': ga['name']}], 'activities': 0, 'athletes': 0}}
        if s != 409 or b != want:
            raise AssertionError(f'API: {s} {b}, expected 409 {want}')
        run.step('The API answers 409 csr_in_use with the counts')


@auto('G-122')
def cancel_keeps_the_city(run):
    with own_trial(run, 'Jaipur', 'Kota') as t:
        ga = funding(run, 'G2 Cancel GA', t, 'Jaipur')
        page = trial_page(run, trials_editor(run), t)
        ask_remove(page, t, 'Jaipur')
        dlg = used_in_csr(page, in_use(f'1 grant ({ga["name"]})'))
        later = requests_to(page, f'/trials/{t["id"]}/')
        dlg.get_by_role('button', name='Cancel').click()
        page.get_by_role('dialog').wait_for(state='detached')
        page.wait_for_timeout(800)
        if later:
            raise AssertionError(f'Cancel sent {[(r.method, r.url) for r in later]}')
        city_row(page, t, 'Jaipur').wait_for()
        if city(t, 'Jaipur')['code'] not in trial_codes(run, t):
            raise AssertionError('the city left the trial')
        run.step('Cancel closes both dialogs, sends nothing, the city stays', page)
        g = grant_page(run, 'viewer', ga['id'])
        g.get_by_text(f'Cities this grant funds: {t["n"]["Jaipur"]}', exact=True).wait_for()
        run.step('The grant still lists the city', g)


@auto('G-123')
def remove_anyway_takes_it_off_csr(run):
    with own_trial(run, 'Jaipur', 'Kota') as t:
        ga = funding(run, 'G2 Anyway GA', t, 'Jaipur', 'Kota')
        put_in_city(run, ga['id'], city(t, 'Jaipur')['id'], activities=1)
        page = trial_page(run, trials_editor(run), t)
        ask_remove(page, t, 'Jaipur')
        dlg = used_in_csr(page, in_use(f'1 grant ({ga["name"]})', '1 activity'))
        deletes = requests_to(page, f'/trials/{t["id"]}/cities/', 'DELETE')
        delay_route(page, f'**/api/trials/{t["id"]}/cities/**', 'DELETE')
        dlg.get_by_role('button', name='Remove anyway').click()
        busy = dlg.get_by_role('button', name='Working…')
        busy.wait_for()
        if busy.is_enabled() or dlg.get_by_role('button', name='Cancel').is_enabled():
            raise AssertionError('the buttons stay live while the removal runs')
        toast(page, 'Region removed')
        city_row(page, t, 'Jaipur').wait_for(state='detached')
        if [r.url.split('?')[-1] for r in deletes] != ['confirmCsr=true']:
            raise AssertionError(f'DELETE calls {[r.url for r in deletes]}')
        run.step('"Remove anyway" resends with confirmCsr=true; toast "Region removed"; the city is gone', page)
        g = grant_page(run, 'editor', ga['id'])
        g.get_by_text(f'Cities this grant funds: {t["n"]["Kota"]}', exact=True).wait_for()
        run.step('Grant overview lists only the other city, with no stale-city note', g)
        open_tab(g, 'Activities')
        row = g.locator('.lrow').filter(has_text='G2 activity 0')
        row.get_by_text('Sawai Mansingh Stadium', exact=True).wait_for()
        if t['n']['Jaipur'] in body_text(row):
            raise AssertionError('the activity still shows the removed city')
        run.step("The activity's Location reads the venue alone", g)
        g.goto(f'{FE}/csr/projects/{ga["id"]}/edit')
        g.locator('label.chk').filter(has_text=t['n']['Kota']).wait_for()
        if g.locator('label.chk').filter(has_text=t['n']['Jaipur']).count():
            raise AssertionError('the removed city is still in the picker')
        run.step('The removed city is not in the picker', g)


@auto('G-124')
def activity_or_athlete_alone_asks(run):
    with own_trial(run, 'Jaipur', 'Kota', 'Ajmer') as t:
        g1 = unlinked_grant(run, 'G2 Activity Only')
        put_in_city(run, g1['id'], city(t, 'Kota')['id'], activities=1)
        g2 = unlinked_grant(run, 'G2 Athlete Only')
        put_in_city(run, g2['id'], city(t, 'Ajmer')['id'], athletes=1)
        page = trial_page(run, trials_editor(run), t)
        ask_remove(page, t, 'Kota')
        dlg = used_in_csr(page, in_use('0 grants', '1 activity'))
        run.step('One activity alone: "0 grants, 1 activity, 0 athletes"', page)
        dlg.get_by_role('button', name='Cancel').click()
        page.get_by_role('dialog').wait_for(state='detached')
        ask_remove(page, t, 'Ajmer')
        used_in_csr(page, in_use('0 grants', athletes='1 athlete'))
        run.step('One athlete alone: "0 grants, 0 activities, 1 athlete"', page)


@auto('G-125')
def plural_wording_and_deleted_grants(run):
    with own_trial(run, 'Jaipur', 'Kota', 'Ajmer') as t:
        vard = funding(run, 'G2 Vardhman', t, 'Kota')
        apex = funding(run, 'G2 Apex', t, 'Kota')
        put_in_city(run, vard['id'], city(t, 'Kota')['id'], activities=1, athletes=2)
        gone = funding(run, 'G2 Gone', t, 'Ajmer')
        put_in_city(run, gone['id'], city(t, 'Ajmer')['id'], activities=1, athletes=1)
        expect_ok(api(run, 'super').call('DELETE', f'/csr/projects/{gone["id"]}/'), 204)
        page = trial_page(run, trials_editor(run), t)
        ask_remove(page, t, 'Kota')
        dlg = used_in_csr(page, in_use(f'2 grants ({apex["name"]}, {vard["name"]})', '1 activity', '2 athletes'))
        run.step('Two grants named in order, 1 activity, 2 athletes', page)
        dlg.get_by_role('button', name='Cancel').click()
        page.get_by_role('dialog').wait_for(state='detached')
        ask_remove(page, t, 'Ajmer')
        toast(page, 'Region removed')
        if page.get_by_role('heading', name='Used in CSR').count():
            raise AssertionError('a deleted grant still raised the question')
        city_row(page, t, 'Ajmer').wait_for(state='detached')
        run.step('A city only a deleted grant held is removed at once', page)


@auto('G-126')
def unused_city_removed_without_asking(run):
    with own_trial(run, 'Jaipur', 'Kota') as t:
        ga = funding(run, 'G2 Unused GA', t, 'Jaipur')
        page = trial_page(run, trials_editor(run), t)
        ask_remove(page, t, 'Kota')
        toast(page, 'Region removed')
        if page.get_by_role('heading', name='Used in CSR').count():
            raise AssertionError('asked about a city CSR does not use')
        city_row(page, t, 'Kota').wait_for(state='detached')
        if grant_city_names(run, ga['id']) != [t['n']['Jaipur']]:
            raise AssertionError('the grant lost its own city')
        run.step('No question, toast "Region removed", the city is gone', page)


@auto('G-127')
def rep_assignment_still_refuses(run):
    with own_trial(run, 'Jaipur', 'Kota') as t:
        funding(run, 'G2 REP GA', t, 'Jaipur')
        name = t['n']['Jaipur']
        rep = f'G2 United {tag_id()}'
        sh(run, f"""
from reps.models import REP, REPCityAssignment
r = REP.objects.create(rep_name={rep!r}, contact_name='G2', phone='9000000000', email='g2rep@e2e.test')
REPCityAssignment.objects.create(rep=r, trial_id={t['id']}, city={name!r}, state='Rajasthan')
print('OUT=1')
""")
        msg = f'Cannot remove {name} — {rep} still assigned there. Reassign or remove the REP first.'
        try:
            page = trial_page(run, trials_editor(run), t)
            ask_remove(page, t, 'Jaipur')
            toast(page, msg)
            if page.get_by_role('heading', name='Used in CSR').count():
                raise AssertionError('"Used in CSR" offered although a REP holds the city')
            run.step('Error toast names the REP; "Remove anyway" is not offered', page)
            code = city(t, 'Jaipur')['code']
            s, b = api(run, trials_editor(run)).call('DELETE', f'/trials/{t["id"]}/cities/{code}/?confirmCsr=true')
            if s != 409 or b != {'error': msg}:
                raise AssertionError(f'confirmCsr with a REP assigned: {s} {b}')
            if code not in trial_codes(run, t):
                raise AssertionError('the city was removed')
            run.step('API: confirmCsr does not pass the REP guard; same error, no code; the city stays')
        finally:
            sh(run, f"from reps.models import REP\nREP.objects.filter(rep_name={rep!r}).delete()\nprint('OUT=1')")


def trial_card(page, trial):
    page.get_by_placeholder('Search projects, codes, regions...').fill(trial['code'])
    cards = page.locator('.MuiCard-root').filter(has=page.get_by_role('button', name='Open'))
    cards.nth(1).wait_for(state='detached')
    cards.wait_for()
    return cards


def type_delete(page, trial):
    dlg = page.get_by_role('dialog').filter(has_text='Delete Trial?')
    expect_in(body_text(dlg), f'Trial Code: {trial["code"]}')
    go = dlg.get_by_role('button', name='Delete Trial')
    box = dlg.get_by_placeholder('DELETE')
    for wrong in ('', 'delete', 'DELET'):
        box.fill(wrong)
        if go.is_enabled():
            raise AssertionError(f'"Delete Trial" enabled with {wrong!r}')
    box.fill('DELETE')
    go.click()


def card_bin(card_loc):
    return card_loc.locator('button.MuiButton-outlinedError, button.MuiButton-colorError')


@auto('G-128')
def deleting_trial_from_list_asks(run):
    with own_trial(run, 'Jaipur', 'Kota') as t:
        ga = funding(run, 'G2 List GA', t, 'Jaipur', 'Kota')
        page = open_page(run, trials_editor(run), path='/trials')
        c = trial_card(page, t)
        message = in_use(f'1 grant ({ga["name"]})', several=True)
        card_bin(c).click()
        type_delete(page, t)
        dlg = used_in_csr(page, message)
        page.get_by_text('Delete Trial?').wait_for(state='detached')
        run.step('"Delete Trial" needs DELETE exactly; then "Used in CSR" for both cities', page)
        dlg.get_by_role('button', name='Cancel').click()
        page.get_by_role('dialog').wait_for(state='detached')
        c.wait_for()
        if trial_codes(run, t) is None:
            raise AssertionError('Cancel deleted the trial')
        run.step('Cancel: the trial stays', page)
        card_bin(c).click()
        type_delete(page, t)
        used_in_csr(page, message).get_by_role('button', name='Remove anyway').click()
        toast(page, 'Project deleted')
        c.wait_for(state='detached')
        if trial_codes(run, t) is not None:
            raise AssertionError('the trial still exists')
        run.step('"Remove anyway": toast "Project deleted"; gone from the list', page)
        g = grant_page(run, 'viewer', ga['id'])
        wait_text(g, 'No cities recorded for this grant.')
        run.step('The grant now has no cities', g)


@auto('G-129')
def deleting_trial_from_its_page_asks(run):
    with own_trial(run, 'Jaipur', 'Kota') as t:
        ga = funding(run, 'G2 Page GA', t, 'Jaipur')
        page = trial_page(run, trials_editor(run), t)
        message = in_use(f'1 grant ({ga["name"]})')
        page.get_by_role('button', name='Delete', exact=True).click()
        type_delete(page, t)
        dlg = used_in_csr(page, message)
        run.step('"Used in CSR" for the one city CSR uses', page)
        pattern = f'**/api/trials/{t["id"]}/?confirmCsr=true'
        page.route(pattern, lambda r: r.fulfill(
            status=500, content_type='application/json', body='{"detail":"Trial store down"}'))
        dlg.get_by_role('button', name='Remove anyway').click()
        toast(page, 'Trial store down')
        page.unroute(pattern)
        run.step('A failed confirmed delete shows its message', page)
        page.get_by_role('button', name='Delete', exact=True).click()
        type_delete(page, t)
        used_in_csr(page, message).get_by_role('button', name='Remove anyway').click()
        page.wait_for_url(re.compile(r'/trials/?$'))
        page.get_by_placeholder('Search projects, codes, regions...').fill(t['code'])
        wait_text(page, 'Try adjusting your search or filters')
        if trial_codes(run, t) is not None:
            raise AssertionError('the trial still exists')
        run.step('"Remove anyway" lands on /trials and the trial is gone', page)


@auto('G-130')
def grant_without_city_must_pick_one(run):
    with own_trial(run, 'Jaipur', 'Kota') as t:
        ga = funding(run, 'G2 Repick GA', t, 'Jaipur')
        code = city(t, 'Jaipur')['code']
        expect_ok(api(run, trials_editor(run)).call('DELETE', f'/trials/{t["id"]}/cities/{code}/?confirmCsr=true'), 200)
        page = grant_page(run, 'editor', ga['id'])
        wait_text(page, 'No cities recorded for this grant.')
        run.step('Overview: "No cities recorded for this grant."', page)
        page.goto(f'{FE}/csr/projects/{ga["id"]}/edit')
        kota = page.locator('label.chk').filter(has_text=f'{t["n"]["Kota"]}, Rajasthan')
        kota.wait_for()
        writes = [requests_to(page, f'/csr/projects/{ga["id"]}/', m) for m in ('PUT', 'PATCH')]
        page.locator('#csr-desc').fill('Only the description changed')
        page.get_by_role('button', name='Save', exact=True).click()
        page.locator('#csr-cities-help.bad').filter(has_text='Pick the cities this grant funds.').wait_for()
        page.wait_for_timeout(500)
        if any(writes):
            raise AssertionError('the save was sent')
        run.step('Save refused under the picker: "Pick the cities this grant funds."; nothing sent', page)
        stored = expect_ok(api(run, 'editor').call('GET', f'/csr/projects/{ga["id"]}/'), 200)
        s, b = api(run, 'editor').call('PUT', f'/csr/projects/{ga["id"]}/', {
            k: stored[k] for k in ('name', 'funderId', 'sanctionedAmount', 'projectRefId', 'season', 'financialYear',
                                   'startDate', 'endDate', 'status', 'cityIds')})
        if s != 400 or not isinstance(b, dict) or b.get('cityIds') != ['Pick the cities this grant funds.']:
            raise AssertionError(f'PUT with no cities: {s} {b}')
        run.step('The API refuses the same save with 400 on cityIds')
        kota.locator('input').check()
        page.get_by_role('button', name='Save', exact=True).click()
        toast(page, 'Project updated.')
        if grant_city_names(run, ga['id']) != [t['n']['Kota']]:
            raise AssertionError('the picked city was not saved')
        run.step('Ticking the other city saves: "Project updated."', page)


@auto('G-131')
def who_can_remove_cities_and_trials(run):
    with own_trial(run, 'Jaipur', 'Kota') as t:
        page = open_page(run, 'trials_viewer', path='/trials')
        c = trial_card(page, t)
        c.get_by_role('button', name='Open').wait_for()
        if card_bin(c).count():
            raise AssertionError('trials viewer sees a bin on the card')
        run.step('Trials viewer: no bin on the card', page)
        page = trial_page(run, 'trials_viewer', t)
        city_row(page, t, 'Jaipur').wait_for()
        for name in ('Delete', 'Edit city', 'Remove city'):
            if page.get_by_role('button', name=name, exact=True).count():
                raise AssertionError(f'trials viewer sees {name!r}')
        run.step('Trials viewer: no Delete, no Edit or Remove on the city rows', page)
        for role in ('trials_viewer', 'editor'):
            for path in (f'/trials/{t["id"]}/cities/{city(t, "Jaipur")["code"]}/', f'/trials/{t["id"]}/'):
                s, b = api(run, role).call('DELETE', path)
                if s != 403 or NOPERM not in str(b):
                    raise AssertionError(f'{role} DELETE {path}: {s} {b}')
        if len(trial_codes(run, t) or ()) != 2:
            raise AssertionError('a refused delete changed the trial')
        run.step('API: both deletes 403 for the trials viewer and for the CSR editor')
        page = open_page(run, 'editor', path='/trials')
        page.wait_for_url('**/unauthorized')
        run.step('CSR editor on /trials: /unauthorized', page)
        for role in (trials_editor(run), 'super'):
            page = open_page(run, role, path='/trials')
            card_bin(trial_card(page, t)).wait_for()
            page = trial_page(run, role, t)
            page.get_by_role('button', name='Delete', exact=True).wait_for()
            for name in ('Edit city', 'Remove city'):
                city_row(page, t, 'Jaipur').get_by_role('button', name=name).wait_for()
            run.step(f'{role}: every control is there', page)


@auto('G-132')
def confirm_in_body_and_bulk_replace(run):
    with own_trial(run, 'Jaipur', 'Kota', 'Ajmer') as t:
        ga = funding(run, 'G2 Bulk GA', t, 'Jaipur', 'Kota', 'Ajmer')
        a = api(run, trials_editor(run))
        codes = {s: city(t, s)['code'] for s in ('Jaipur', 'Kota', 'Ajmer')}
        expect_ok(a.call('DELETE', f'/trials/{t["id"]}/cities/{codes["Jaipur"]}/', {'confirmCsr': True}), 200)
        if trial_codes(run, t) != {codes['Kota'], codes['Ajmer']}:
            raise AssertionError('the confirmed DELETE did not remove exactly one city')
        run.step('DELETE with confirmCsr in the JSON body: 200, the city is removed')
        before = expect_ok(a.call('GET', f'/trials/{t["id"]}/'), 200)
        before = before.get('trial', before)
        body = {k: before[k] for k in ('trialName', 'trialCode', 'season', 'trialType', 'tierType', 'scheduleType')
                if before.get(k)}
        body.setdefault('scheduleType', 'Tentative')
        body.update({'expectedUpdatedAt': before['updatedAt'], 'assignedCities': [], 'comment': 'x'})
        s, b = a.call('PUT', f'/trials/{t["id"]}/', body)
        want = in_use(f'1 grant ({ga["name"]})', several=True)
        if s != 409 or not isinstance(b, dict) or b.get('code') != 'csr_in_use' or b.get('detail') != want:
            raise AssertionError(f'PUT without confirmCsr: {s} {b}')
        after = expect_ok(a.call('GET', f'/trials/{t["id"]}/'), 200)
        after = after.get('trial', after)
        if after != before:
            raise AssertionError(f'the refused PUT wrote something: {after}')
        if sorted(grant_city_names(run, ga['id'])) != sorted([t['n']['Kota'], t['n']['Ajmer']]):
            raise AssertionError('the refused PUT changed the grant')
        run.step('PUT dropping two used cities: 409 csr_in_use ("These cities are ..."), nothing written')
        saved = expect_ok(a.call('PUT', f'/trials/{t["id"]}/', {**body, 'confirmCsr': True}), 200)
        saved = saved.get('trial', saved)
        if trial_codes(run, t) or saved.get('comment') != 'x' or grant_city_names(run, ga['id']):
            raise AssertionError(f'confirmed PUT: {saved}')
        run.step('The same PUT with confirmCsr: 200, cities dropped, the grant has none')
