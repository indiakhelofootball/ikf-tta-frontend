"""Automated grant cases G-01 to G-65 (cases/md/grants.md, sections A-D).

Fixture map (inventory name -> this stack):
- FUND-A "Acme Foundation" -> "Alpha Steel Limited"; FUND-B "Bharat Trust" -> "Beta Capital".
- TTA project "IKF Trials" / "Season 6" -> "E2E Trials Project" / "Season 5", whose trials are
  E2E-TRL-001 (Jaipur, Ajmer) and E2E-TRL-002 (Udaipur, Kota).
- C9 (a city of another season) -> Bikaner, Season 6 (E2E-TRL-009).
- GA, GB, GC, GD and every other grant are created per case with unique() names.
"""

import functools
import json
import re
import time

from playwright.sync_api import TimeoutError as PlaywrightTimeout

from harness.browser import API, FE
from harness.runner import Api, auto as register

from .helpers import django_shell, expect_ok, funder_page, new_grant, unique, wait_text

ALPHA = 'Alpha Steel Limited'
BETA = 'Beta Capital'
PROJECT = 'E2E Trials Project'
NO_TRIALS = 'E2E CSR Projects'
NOT_ALLOWED = 'You do not have permission to perform this action on this module.'


EMPTY_LIST = json.dumps({'count': 0, 'next': None, 'previous': None, 'results': []})


# ---------------------------------------------------------------- shared-stack guard
# The stack is one SQLite file that several runs write to at once. A write that
# loses the race answers 500 "database is locked" and, under ATOMIC_REQUESTS,
# stores nothing. Only that answer is sent again; every other reply, any other
# 500 included, reaches the case untouched.

LOCK_TRIES = 12
_tokens = {}


class LockSafeApi:
    def __init__(self, api):
        self.api = api

    def call(self, method, path, data=None):
        for attempt in range(LOCK_TRIES):
            status, body = self.api.call(method, path, data)
            if status != 500 or 'OperationalError' not in str(body):
                break
            time.sleep(0.4 * (attempt + 1))
        return status, body


def resend_when_locked(route):
    if route.request.method in ('GET', 'OPTIONS'):
        route.fallback()
        return
    for attempt in range(LOCK_TRIES):
        response = route.fetch()
        if response.status != 500 or 'database is locked' not in response.text():
            break
        time.sleep(0.4 * (attempt + 1))
    route.fulfill(response=response)


class LockSafeRun:
    def __init__(self, run):
        self._run = run

    def __getattr__(self, name):
        return getattr(self._run, name)

    def api(self, role=None):
        if role is None:
            return LockSafeApi(Api())
        u = self.user(role)
        key = (self.seed['_stack']['db'], u['email'])
        if key not in _tokens:
            status, body = LockSafeApi(Api()).call(
                'POST', '/auth/login/', {'email': u['email'], 'password': u['password']})
            if status != 200:
                raise AssertionError(f'API login failed for {u["email"]}: {status} {str(body)[:300]}')
            _tokens[key] = body.get('token') or body['tokens']['access']
        return LockSafeApi(Api(_tokens[key]))

    def page(self, role=None, viewport=(1400, 900), path=None):
        if role:
            u = self.user(role)
            for attempt in range(4):
                try:
                    self.browser.staff_state(u['email'], u['password'])
                    break
                except PlaywrightTimeout:
                    if attempt == 3:
                        raise
        page = self._run.page(role, viewport=viewport)
        page.route(lambda url: url.startswith(API), resend_when_locked)
        if path:
            page.goto(FE + path)
            page.wait_for_load_state('networkidle', timeout=60000)
        return page


def auto(case_id):
    def wrap(fn):
        @functools.wraps(fn)
        def runner(run):
            return fn(LockSafeRun(run))
        return register(case_id)(runner)
    return wrap


class Hold:
    """Keeps matching requests waiting until release() or fail(), to see the loading state."""

    def __init__(self, page, pattern, method='GET'):
        self.open = False
        self.waiting = []
        self.method = method
        page.route(pattern, self._handle)

    def _handle(self, route):
        if self.open or route.request.method != self.method:
            route.fallback()
        else:
            self.waiting.append(route)

    def release(self):
        self.open = True
        for route in self.waiting:
            route.fallback()
        self.waiting = []

    def fail(self, detail):
        for route in self.waiting:
            route.fulfill(status=500, content_type='application/json', body=json.dumps({'detail': detail}))
        self.waiting = []


def answer(page, pattern, status, body):
    page.route(pattern, lambda route: route.fulfill(status=status, content_type='application/json', body=body))


# ---------------------------------------------------------------- data helpers

def shell(run, code):
    atomic = ('from django.db import transaction\nwith transaction.atomic():\n'
              f'    exec(compile({code!r}, "case", "exec"), {{}})')
    for attempt in range(LOCK_TRIES):
        try:
            out = django_shell(run.seed, atomic)
            break
        except RuntimeError as e:
            if 'database is locked' not in str(e) or attempt == LOCK_TRIES - 1:
                raise
            time.sleep(0.4 * (attempt + 1))
    for line in out.splitlines():
        if line.startswith('OUT='):
            return json.loads(line[4:])
    return None


def linked(run, name=None, cities=('jaipur',), amount='1000000', **extra):
    return new_grant(run, name=name, cities=cities, sanctionedAmount=amount,
                     description=extra.pop('description', ''), **extra)


def unlinked(run, name=None, funder='beta', amount='500000', **extra):
    body = dict(projectRefId=None, season='', cityIds=[], startDate=None, endDate=None,
                financialYear='', sanctionedAmount=amount)
    body.update(extra)
    return new_grant(run, name=name, funder=funder, **body)


def soft_delete(run, gid):
    expect_ok(run.api('super').call('DELETE', f'/csr/projects/{gid}/'), 204)


def get_grant(run, gid, role='super'):
    return run.api(role).call('GET', f'/csr/projects/{gid}/')


def grants_named(run, name):
    data = expect_ok(run.api('super').call('GET', '/csr/projects/?limit=1000'), 200)
    rows = data['results'] if isinstance(data, dict) else data
    return [g for g in rows if g['name'] == name]


def put_body(g, **over):
    body = {
        'name': g['name'], 'funderId': g['funderId'], 'sanctionedAmount': g['sanctionedAmount'],
        'status': g['status'], 'financialYear': g.get('financialYear') or '',
        'description': g.get('description') or '', 'startDate': g.get('startDate'),
        'endDate': g.get('endDate'), 'projectRefId': g.get('projectRefId'),
        'season': g.get('season') or '', 'cityIds': [c['id'] for c in g.get('cities') or []],
    }
    body.update(over)
    return body


def expect_error(status_body, code, key, text):
    status, body = status_body
    got = body.get(key) if isinstance(body, dict) else None
    got = got[0] if isinstance(got, list) else got
    if status != code or got != text:
        raise AssertionError(f'expected {code} {key}={text!r}, got {status}: {str(body)[:400]}')


def add_activities(run, gid, specs):
    rows = ', '.join(repr(s) for s in specs)
    code = f"""
import datetime, json
from csr.models import CSRActivity, CSRActivityType
specs = [{rows}]
past = datetime.date.today() - datetime.timedelta(days=10)
ids = []
for title, status, visible in specs:
    a = CSRActivity.objects.create(project_id={gid}, activity_type=CSRActivityType.objects.get(name='Workshop'),
        title=title, status=status, date=past, trial_city_id={run.seed['cities']['jaipur']},
        location='E2E Ground', visible_to_client=visible, delivery_mode='Self')
    ids.append(a.id)
print('OUT=' + json.dumps(ids))
"""
    return shell(run, code)


def add_reports(run, gid, specs):
    rows = ', '.join(repr(s) for s in specs)
    code = f"""
import datetime, json
from django.utils import timezone
from csr.models import CSRReport
ids = []
for i, (title, rtype, visible) in enumerate([{rows}]):
    r = CSRReport.objects.create(project_id={gid}, title=title, report_type=rtype,
        file_url='https://example.org/e2e.pdf', visible_to_client=visible)
    CSRReport.objects.filter(id=r.id).update(created_at=timezone.now() - datetime.timedelta(hours=10 - i))
    ids.append(r.id)
print('OUT=' + json.dumps(ids))
"""
    return shell(run, code)


def add_athlete(run, gid, name):
    return shell(run, f"""
import json
from csr.models import CSRAthlete
a = CSRAthlete.objects.create(project_id={gid}, full_name={name!r})
print('OUT=' + json.dumps(a.id))
""")


def manual_expense(run, gid, amount='5000', date='2026-05-01'):
    return expect_ok(run.api('super').call('POST', '/csr/expense-tags/', {
        'projectId': gid, 'manualAmount': amount, 'expenseDate': date, 'note': 'E2E manual'}), 201)


def new_person(run, name=None, designation='Programme Lead'):
    name = name or unique('Ravi Kumar')
    slug = re.sub(r'[^a-z0-9]+', '.', name.lower()).strip('.')
    return expect_ok(run.api('super').call('POST', '/csr/people/', {
        'name': name, 'designation': designation, 'email': f'{slug}@e2e.test', 'phone': '9876500001'}), 201)


def typed_contact(run, gid, name, contact_type='Client'):
    return expect_ok(run.api('super').call('POST', '/csr/contacts/', {
        'projectId': gid, 'contactType': contact_type, 'name': name, 'designation': 'CSR Head',
        'email': '', 'phone': ''}), 201)


# ---------------------------------------------------------------- page helpers

def toast(page, text, timeout=15000):
    page.locator('.MuiSnackbar-root').get_by_text(text, exact=True).first.wait_for(timeout=timeout)


def list_page(run, role, search=None, path='/csr/projects'):
    page = run.page(role, path=path)
    page.get_by_label('Search projects').wait_for()
    page.locator('.lh, .empty').first.wait_for()
    if search is not None:
        page.get_by_label('Search projects').fill(search)
    return page


def row(page, funder, name):
    return page.get_by_role('button', name=f'Show {funder}, {name}', exact=True)


def row_names(page):
    return page.locator('.md .lr .fn').all_text_contents()


def all_row_names(page):
    names = row_names(page)
    while True:
        nxt = page.get_by_role('button', name='Next', exact=True)
        if not nxt.count() or nxt.is_disabled():
            return names
        nxt.click()
        names += row_names(page)


def pane_facts(page):
    return dict(page.eval_on_selector_all(
        '.dtl .fc', 'els => els.map(e => [e.querySelector(".fl").textContent, e.querySelector(".fv").textContent])'))


def strip_facts(page):
    return dict(page.eval_on_selector_all(
        '.ovw-strip .ovf', 'els => els.map(e => [e.querySelector("dt").textContent, e.querySelector("dd").textContent])'))


def text_of(page, selector):
    return page.locator(selector).first.text_content().strip()


def tabs(page):
    return [t.strip() for t in page.get_by_role('tab').all_text_contents()]


def form_page(run, role, gid=None):
    path = f'/csr/projects/{gid}/edit' if gid else '/csr/projects/new'
    page = run.page(role)
    page.goto(FE + path)
    page.locator('#csr-name').wait_for()
    form_ready(page)
    return page


def form_ready(page):
    page.wait_for_function("() => { const e = document.querySelector('#csr-client'); return e && !e.disabled; }")


def pick(page, combo, typed, label):
    box = page.locator(combo)
    box.click()
    box.fill(typed)
    page.get_by_role('option').filter(has=page.locator('.cbx-label', has_text=re.compile(f'^{re.escape(label)}$'))).first.click()


def fill_required(page, name, funder=ALPHA, amount='250000'):
    page.locator('#csr-name').fill(name)
    pick(page, '#csr-client', funder.split()[0], funder)
    page.locator('#csr-amount').fill(amount)


def save(page):
    page.get_by_role('button', name='Save', exact=True).click()


def selected_label(page, selector):
    return page.eval_on_selector(selector, 'e => e.options[e.selectedIndex] ? e.options[e.selectedIndex].text : ""')


def option_labels(page, selector):
    return [t.strip() for t in page.locator(f'{selector} option').all_text_contents()]


def track(page, method, fragment):
    seen = []
    page.on('request', lambda r: seen.append(r.url) if r.method == method and fragment in r.url else None)
    return seen


def help_line(page, field_id):
    return page.locator(f'#{field_id}').locator('xpath=ancestor::div[contains(@class,"pform-field")][1]') \
        .locator('.pform-help').first


def city_count(run, season='Season 5', project=None):
    pid = project or run.seed['ids']['project']
    data = expect_ok(run.api('super').call(
        'GET', f'/csr/projects/city-options/?projectRefId={pid}&season={season.replace(" ", "%20")}'), 200)
    return len(data)


def detail_page(run, role, gid):
    page = run.page(role, path=f'/csr/{gid}')
    page.get_by_role('tab', name='Overview').wait_for()
    return page


def assert_eq(got, want, what):
    if got != want:
        raise AssertionError(f'{what}: expected {want!r}, got {got!r}')


# ================================================================ A. list and dashboard

@auto('G-01')
def g01_list_record_pane(run):
    tok = unique('G01')
    ga = linked(run, f'{tok} Khelo Girls', description='Girls football in Jaipur.')
    gb = unlinked(run, f'{tok} Unlinked Grant')
    page = list_page(run, 'viewer')
    wait_text(page, 'CSR Projects')
    page.get_by_role('heading', name='CSR Projects').wait_for()
    wait_text(page, 'Every grant IKF holds, and what has been promised against it.')
    page.get_by_label('Search projects').fill(tok)
    wait_text(page, 'All projects (2)')
    first = page.locator('.md .lr').first
    assert_eq(first.get_attribute('aria-current'), 'true', 'first row selected')
    run.step('Header, sub-line and "All projects (2)"; the first row is selected', page)

    r = row(page, ALPHA, ga['name'])
    assert_eq(r.locator('.nm').text_content(), ALPHA, 'row funder')
    assert_eq(r.locator('.fn').text_content(), ga['name'], 'row name')
    assert_eq(r.locator('.am').text_content(), '₹10,00,000', 'row amount')
    assert_eq(r.locator('.stt').text_content(), 'Active', 'row pill')
    r.click()
    assert_eq(text_of(page, '.dtl h3'), ALPHA, 'pane h3')
    assert_eq(text_of(page, '.dtl .sub'), f'{ga["name"]} · ₹10,00,000', 'pane sub-line')
    facts = pane_facts(page)
    want = {'TTA Project': PROJECT, 'Client / Funder': ALPHA, 'Sanctioned': '₹10,00,000', 'Season': 'Season 5',
            'Start Date': '01 Apr 2026', 'End Date': '31 Mar 2027', 'Contract': '—', 'Certificate': 'Live'}
    assert_eq(facts, want, 'GA facts')
    for head in ('About the project', 'Funder', 'Contract', 'Status'):
        page.locator('.dtl .blocks').get_by_text(head, exact=True).first.wait_for()
    wait_text(page, 'Girls football in Jaipur.')
    if not re.fullmatch(r'Created on \d\d \w{3,4} \d{4} · Updated on \d\d \w{3,4} \d{4}', text_of(page, '.dtl .stamp')):
        raise AssertionError(f'stamp: {text_of(page, ".dtl .stamp")!r}')
    run.step('GA pane: funder h3, name and amount, eight facts, blocks and the stamp', page)

    row(page, BETA, gb['name']).click()
    facts = pane_facts(page)
    assert_eq(facts.get('TTA Project'), 'Not linked yet', 'GB TTA Project')
    if 'Season' in facts:
        raise AssertionError('GB shows a Season fact')
    wait_text(page, 'No description recorded yet.')
    run.step('GB pane: "Not linked yet" and no Season fact', page)

    status, _ = run.api('tta_only').call('GET', '/csr/projects/')
    assert_eq(status, 403, 'GET /csr/projects/ without csr')
    run.step('API: GET /api/csr/projects/ without a csr grant is 403')


@auto('G-02')
def g02_editor_new_and_pencil(run):
    ga = linked(run, unique('G02 Khelo'))
    page = list_page(run, 'editor')
    page.get_by_role('button', name='New Project').click()
    page.wait_for_url('**/csr/projects/new')
    assert_eq(page.locator('.pform-crumb').text_content().replace(' ', ''), 'Projects/NewProject', 'crumb')
    run.step('New Project opens /csr/projects/new with breadcrumb "Projects / New Project"', page)
    page.go_back()
    page.get_by_label('Search projects').fill(ga['name'])
    row(page, ALPHA, ga['name']).click()
    page.get_by_role('button', name=f'Edit {ga["name"]}', exact=True).click()
    page.wait_for_url(f'**/csr/projects/{ga["id"]}/edit')
    page.locator('.pform-crumb-now').get_by_text('Edit Project', exact=True).wait_for()
    run.step('The pencil opens /csr/projects/<id>/edit with breadcrumb "Edit Project"', page)


@auto('G-03')
def g03_viewer_has_no_edit_controls(run):
    ga = linked(run, unique('G03 Khelo'))
    page = list_page(run, 'viewer', search=ga['name'])
    row(page, ALPHA, ga['name']).wait_for()
    assert_eq(page.get_by_role('button', name='New Project').count(), 0, 'New Project buttons')
    page.get_by_role('button', name=f'Open the full page for {ga["name"]}', exact=True).wait_for()
    assert_eq(page.get_by_role('button', name=f'Edit {ga["name"]}', exact=True).count(), 0, 'pencil')
    run.step('Viewer: no New Project, chevron only, no pencil', page)
    api = run.api('viewer')
    st, body = api.call('POST', '/csr/projects/', {'name': unique('G03 x'), 'funderId': run.seed['ids']['funder_alpha'],
                                                   'sanctionedAmount': '1'})
    assert_eq((st, body.get('detail')), (403, NOT_ALLOWED), 'viewer POST')
    st, body = api.call('PUT', f'/csr/projects/{ga["id"]}/', put_body(ga))
    assert_eq((st, body.get('detail')), (403, NOT_ALLOWED), 'viewer PUT')
    run.step('API: viewer POST and PUT are 403')


@auto('G-04')
def g04_search(run):
    tok = unique('G04')
    ga = linked(run, f'{tok} Khelo Girls')
    gb = unlinked(run, f'{tok} Unlinked Grant')
    page = list_page(run, 'viewer', search=tok)
    wait_text(page, 'All projects (2)')
    page.get_by_label('Search projects').fill(f'{tok} khelo GIRLS')
    wait_text(page, 'All projects (1)')
    row(page, ALPHA, ga['name']).wait_for()
    run.step('Grant-name search is case-insensitive and shows GA only', page)

    for q, hit, miss in (('beta capital', gb, ga), ('SEASON 5', ga, gb), ('e2e trials project', ga, gb)):
        box = page.get_by_label('Search projects')
        box.fill('')
        nxt = page.get_by_role('button', name='Next', exact=True)
        if nxt.count():
            nxt.click()
            assert page.locator('.pgr-status').text_content().startswith('Page 2 of ')
        box.fill(q)
        pager = page.locator('.pgr-status')
        if pager.count() and not pager.text_content().startswith('Page 1 of '):
            raise AssertionError(f'{q!r} kept the pager on {pager.text_content()!r}')
        names = all_row_names(page)
        assert_eq((hit['name'] in names, miss['name'] in names), (True, False), f'{q!r} lists (match, other)')
        run.step(f'Search {q!r} lists {hit["name"]} and not {miss["name"]}, from page 1', page)

    page.get_by_label('Search projects').fill(f'zzz-{tok}')
    wait_text(page, 'No projects match')
    wait_text(page, 'Clear the search or change the filter.')
    run.step('A search with no match shows "No projects match"', page)


@auto('G-05')
def g05_status_tabs(run):
    tok = unique('G05')
    ga = linked(run, f'{tok} Active')
    gc = linked(run, f'{tok} Closed')
    expect_ok(run.api('super').call('PATCH', f'/csr/projects/{gc["id"]}/', {'status': 'Closed'}), 200)
    page = list_page(run, 'viewer', search=tok)
    assert_eq([t.strip() for t in page.get_by_role('tablist', name='Status filter').get_by_role('tab').all_text_contents()],
              ['All', 'Active', 'Closed'], 'filter tabs')
    filt = page.get_by_role('tablist', name='Status filter')
    filt.get_by_role('tab', name='Active', exact=True).click()
    assert_eq(row_names(page), [ga['name']], 'Active list')
    run.step('Active lists GA only', page)
    filt.get_by_role('tab', name='Closed', exact=True).click()
    assert_eq(row_names(page), [gc['name']], 'Closed list')
    r = row(page, ALPHA, gc['name'])
    assert_eq(r.locator('.stt').text_content(), 'Closed', 'GC pill')
    r.click()
    assert_eq(pane_facts(page)['Certificate'], 'Frozen', 'GC certificate')
    run.step('Closed lists GC only, pill "Closed", Certificate "Frozen"', page)
    filt.get_by_role('tab', name='All', exact=True).click()
    assert_eq(sorted(row_names(page)), sorted([ga['name'], gc['name']]), 'All list')
    run.step('All lists both; the viewer sees exactly All / Active / Closed', page)


@auto('G-06')
def g06_sort_cycle(run):
    tok = unique('G06')
    b = linked(run, f'{tok} Bravo', amount='300000')
    a = linked(run, f'{tok} Alpha', amount='100000')
    c = linked(run, f'{tok} Charlie', amount='200000')
    page = list_page(run, 'viewer', search=tok)
    sort = page.locator('button.sort')
    assert_eq(sort.text_content(), 'Sort by: Latest ▾', 'sort label')
    assert_eq(row_names(page), [c['name'], a['name'], b['name']], 'Latest order')
    run.step('"Sort by: Latest ▾" lists the most recently updated first', page)
    sort.click()
    assert_eq(sort.text_content(), 'Sort by: Name ▾', 'sort label')
    assert_eq(row_names(page), [a['name'], b['name'], c['name']], 'Name order')
    run.step('"Sort by: Name ▾" lists A to Z', page)
    sort.click()
    assert_eq(sort.text_content(), 'Sort by: Amount ▾', 'sort label')
    assert_eq(row_names(page), [b['name'], c['name'], a['name']], 'Amount order')
    run.step('"Sort by: Amount ▾" lists the largest sanction first', page)
    sort.click()
    assert_eq(sort.text_content(), 'Sort by: Latest ▾', 'sort label')
    assert_eq(row_names(page), [c['name'], a['name'], b['name']], 'Latest order again')
    run.step('A third click returns to Latest', page)


@auto('G-07')
def g07_pager(run):
    tok = unique('G07')
    made = [linked(run, f'{tok} Grant {i}') for i in range(6)]
    page = list_page(run, 'viewer', search=tok)
    wait_text(page, 'All projects · showing 1-5 of 6')
    status = page.locator('.pgr-status')
    assert_eq(status.text_content(), 'Page 1 of 2', 'pager')
    prev = page.get_by_role('button', name='Previous', exact=True)
    nxt = page.get_by_role('button', name='Next', exact=True)
    assert prev.is_disabled() and not nxt.is_disabled()
    assert_eq(len(row_names(page)), 5, 'rows on page 1')
    run.step('Six grants: "showing 1-5 of 6", "Page 1 of 2", Previous disabled', page)
    nxt.click()
    assert_eq(status.text_content(), 'Page 2 of 2', 'pager')
    wait_text(page, 'All projects · showing 6 of 6')
    assert nxt.is_disabled() and not prev.is_disabled()
    run.step('Next: "Page 2 of 2", Next disabled', page)
    prev.click()
    assert_eq(status.text_content(), 'Page 1 of 2', 'pager')
    page.get_by_label('Search projects').fill(made[0]['name'])
    wait_text(page, 'All projects (1)')
    assert_eq(page.locator('nav.pager').count(), 0, 'pager on one page')
    run.step('With five or fewer grants the pager is not shown', page)


@auto('G-08')
def g08_empty_list(run):
    page = run.page('viewer')
    answer(page, re.compile(r'/api/csr/projects/(\?.*)?$'), 200, EMPTY_LIST)
    page.goto(FE + '/csr/projects')
    wait_text(page, 'No grants yet')
    wait_text(page, 'A CSR project records what a funder sanctioned and what IKF promised in return.')
    assert_eq(page.locator('.MuiSnackbar-root').count(), 0, 'error toast')
    run.step('With no live grants (list answered empty): "No grants yet"', page)


@auto('G-09')
def g09_select_row_and_open(run):
    tok = unique('G09')
    ga = linked(run, f'{tok} Khelo')
    gb = unlinked(run, f'{tok} Unlinked')
    page = list_page(run, 'viewer', search=tok)
    url = page.url
    row(page, BETA, gb['name']).click()
    assert_eq(text_of(page, '.dtl h3'), BETA, 'pane funder')
    assert_eq(page.url, url, 'url after row click')
    run.step('Clicking GB fills the pane without leaving the page', page)
    page.get_by_role('button', name=f'Open the full page for {gb["name"]}', exact=True).click()
    page.wait_for_url(f'**/csr/{gb["id"]}')
    page.get_by_text(gb['name'], exact=True).first.wait_for()
    run.step('The chevron opens /csr/<GB id>', page)
    assert ga


@auto('G-10')
def g10_deleted_filter_super_only(run):
    gd = linked(run, unique('G10 Deleted'))
    soft_delete(run, gd['id'])
    page = list_page(run, 'admin', search=gd['name'])
    filt = page.get_by_role('tablist', name='Status filter')
    assert_eq([t.strip() for t in filt.get_by_role('tab').all_text_contents()], ['All', 'Active', 'Closed'], 'admin tabs')
    wait_text(page, 'No projects match')
    run.step('Admin: All / Active / Closed only; GD is not listed', page)
    page = list_page(run, 'super')
    filt = page.get_by_role('tablist', name='Status filter')
    assert_eq([t.strip() for t in filt.get_by_role('tab').all_text_contents()],
              ['All', 'Active', 'Closed', 'Deleted'], 'super tabs')
    run.step('Super admin also sees "Deleted"', page)
    data = expect_ok(run.api('admin').call('GET', '/csr/projects/?deleted=true&limit=1000'), 200)
    ids = {g['id'] for g in data['results']}
    if gd['id'] in ids or run.seed['grants']['main'] not in ids:
        raise AssertionError('admin ?deleted=true did not return the live list')
    data = expect_ok(run.api('super').call('GET', '/csr/projects/?deleted=true&limit=1000'), 200)
    ids = {g['id'] for g in data['results']}
    if gd['id'] not in ids or run.seed['grants']['main'] in ids:
        raise AssertionError('super ?deleted=true is not the deleted list')
    run.step('API: ?deleted=true gives admin the live list, super admin the deleted one')


@auto('G-11')
def g11_super_restores(run):
    gd = linked(run, unique('G11 Restore'))
    typed_contact(run, gd['id'], unique('G11 Meera'))
    add_activities(run, gd['id'], [(unique('G11 Activity'), 'Completed', True)])
    add_reports(run, gd['id'], [(unique('G11 Report'), 'Quarterly Progress', True)])
    add_athlete(run, gd['id'], unique('G11 Athlete'))
    manual_expense(run, gd['id'])
    ref = unique('G11-WO')
    expect_ok(run.api('super').call('POST', '/csr/work-orders/', {
        'projectId': gd['id'], 'reference': ref, 'title': 'Agreement', 'amount': '1000'}), 201)
    soft_delete(run, gd['id'])
    page = list_page(run, 'super')
    page.get_by_role('tablist', name='Status filter').get_by_role('tab', name='Deleted', exact=True).click()
    page.get_by_label('Search projects').fill(gd['name'])
    r = row(page, ALPHA, gd['name'])
    r.wait_for()
    holder = page.locator('.lr-deleted').filter(has=r)
    holder.get_by_role('button', name=f'Restore {ALPHA}', exact=True).wait_for()
    assert_eq(page.get_by_role('button', name=f'Edit {gd["name"]}', exact=True).count(), 0, 'pencil in Deleted')
    assert_eq(page.get_by_role('button', name=f'Open the full page for {gd["name"]}', exact=True).count(), 0,
              'chevron in Deleted')
    run.step('Deleted lists GD with Restore; the pane has no pencil or chevron', page)
    holder.get_by_role('button', name=f'Restore {ALPHA}', exact=True).click()
    toast(page, f'{ALPHA} restored.')
    wait_text(page, 'No projects match')
    run.step(f'Toast "{ALPHA} restored." and GD leaves the Deleted list', page)
    page.get_by_role('tablist', name='Status filter').get_by_role('tab', name='All', exact=True).click()
    row(page, ALPHA, gd['name']).wait_for()
    run.step('GD is back under All', page)
    page = detail_page(run, 'super', gd['id'])
    for label in ('Contacts (1)', 'Activities (1)', 'Reports (1)', 'Athletes (1)'):
        page.get_by_role('tab', name=label, exact=True).wait_for()
    page.get_by_role('tab', name='Contracts', exact=True).click()
    wait_text(page, ref)
    run.step('Contacts, activities, reports, athletes and the contract are back', page)
    page.get_by_role('tab', name='Utilisation', exact=True).click()
    page.locator('.lrow', has_text='E2E manual').wait_for()
    run.step('The expense tag is back', page)


@auto('G-12')
def g12_empty_deleted_list(run):
    deleted = re.compile(r'/api/csr/projects/\?.*deleted=true')

    def click_deleted(page):
        page.get_by_role('tablist', name='Status filter').get_by_role('tab', name='Deleted', exact=True).click()
        wait_text(page, 'No deleted grants')
        wait_text(page, 'A grant deleted from its page is kept here until a super admin restores it.')

    page = run.page('super')
    answer(page, deleted, 200, EMPTY_LIST)
    page.goto(FE + '/csr/projects')
    page.locator('.lh').wait_for()
    page.wait_for_load_state('networkidle')
    click_deleted(page)
    run.step('With no deleted grants (list answered empty): "No deleted grants"', page)

    page = run.page('super')
    answer(page, deleted, 200, EMPTY_LIST)
    live = Hold(page, re.compile(r'/api/csr/projects/$'))
    page.goto(FE + '/csr/projects')
    click_deleted(page)
    run.step('"Deleted" clicked while the live list is still loading: "No deleted grants"', page)
    live.release()
    page.wait_for_load_state('networkidle')
    page.wait_for_timeout(1000)
    run.step('The live list has now answered', page)
    restores = page.get_by_role('button', name=re.compile('^Restore ')).count()
    if restores or not page.get_by_text('No deleted grants').count():
        raise AssertionError(
            f'the late live-list reply replaced the Deleted list: {restores} live grants shown with a Restore button')


@auto('G-13')
def g13_restore_delete_api_rules(run):
    gd = linked(run, unique('G13 Deleted'))
    ga = linked(run, unique('G13 Live'))
    soft_delete(run, gd['id'])
    admin = run.api('admin')
    st, body = admin.call('POST', f'/csr/projects/{gd["id"]}/restore/')
    assert_eq((st, body), (403, {'detail': 'Only a super admin can restore a grant.'}), 'admin restore')
    st, body = admin.call('DELETE', f'/csr/projects/{ga["id"]}/')
    assert_eq((st, body), (403, {'detail': 'Only a super admin can delete a grant.'}), 'admin delete')
    st, _ = run.api('super').call('POST', f'/csr/projects/{ga["id"]}/restore/')
    assert_eq(st, 404, 'super restore of a live grant')
    assert_eq(get_grant(run, gd['id'])[0], 404, 'GD still deleted')
    assert_eq(get_grant(run, ga['id'])[0], 200, 'GA still live')
    run.step('API: admin restore 403, admin delete 403, restore of a live grant 404')


@auto('G-14')
def g14_dashboard_quick_actions(run):
    targets = {'New Project': '/csr/projects/new', 'Projects': '/csr/projects', 'Reports': '/csr/reports',
               'Utilisation': '/csr/utilisation'}
    for role, want in (('editor', ['New Project', 'Projects', 'Reports', 'Utilisation']),
                       ('viewer', ['Projects', 'Reports', 'Utilisation'])):
        page = run.page(role, path='/csr')
        page.locator('.quick-grid .qa').first.wait_for()
        assert_eq([t.strip() for t in page.locator('.quick-grid .qa').all_text_contents()], want, f'{role} actions')
        assert_eq([t.strip() for t in page.locator('.stat-k').all_text_contents()],
                  ['Total Sanctioned', 'Utilised', 'Remaining', 'Not counted'], 'stat tiles')
        run.step(f'{role}: quick actions {want}', page)
        for label in want:
            page.locator('.quick-grid .qa', has_text=label).click()
            page.wait_for_url(f'**{targets[label]}')
            page.goto(FE + '/csr')
            page.locator('.quick-grid .qa').first.wait_for()
        run.step(f'{role}: each quick action opens its route', page)
    active = linked(run, unique('G14 Open'))
    closed = linked(run, unique('G14 Closed'), amount='700000')
    manual_expense(run, active['id'])
    manual_expense(run, closed['id'], amount='9000')
    closed = expect_ok(run.api('super').call('PATCH', f'/csr/projects/{closed["id"]}/', {'status': 'Closed'}), 200)

    def tiles(rows):
        page = run.page('viewer')
        answer(page, re.compile(r'/api/csr/projects/(\?.*)?$'), 200,
               json.dumps({'count': len(rows), 'next': None, 'previous': None, 'results': rows}))
        page.goto(FE + '/csr')
        page.locator('.stat-v').first.wait_for()
        return page, [t.strip() for t in page.locator('.stat-v').all_text_contents()]

    page, values = tiles([active, closed])
    assert_eq(values, ['₹10.00 L', '₹5,000', '₹9.95 L', '₹0'], 'tiles for one open and one closed grant')
    run.step('One open and one Closed grant: the tiles count the open one only', page)
    page, values = tiles([closed])
    assert_eq(values[:3], ['—', '—', '—'], 'money tiles')
    run.step('With no open grant the three money tiles read "—"', page)


@auto('G-15')
def g15_no_csr_and_funder_refused(run):
    page = run.page('tta_only')
    page.goto(FE + '/csr/projects')
    page.wait_for_url('**/unauthorized', timeout=20000)
    run.step('A user with no csr grant lands on /unauthorized', page)
    page = funder_page(run)
    page.goto(FE + '/csr/projects')
    page.wait_for_url(re.compile(r'/client$'), timeout=20000)
    page.get_by_role('heading', name=run.seed['grant_names']['main']).wait_for()
    assert_eq(page.get_by_text('CSR Projects').count(), 0, 'staff list shown to a funder')
    run.step('A funder is sent back to their own portal and never sees the staff list', page)
    assert_eq(run.api('tta_only').call('GET', '/csr/projects/')[0], 403, 'no-csr API')
    assert_eq(run.api('funder_alpha').call('GET', '/csr/projects/')[0], 403, 'funder API')
    run.step('API: GET /api/csr/projects/ is 403 for both')


# ================================================================ B. create and edit

@auto('G-16')
def g16_create_required_only(run):
    name = unique('G16 Test Grant')
    page = form_page(run, 'editor')
    fill_required(page, name)
    post = Hold(page, re.compile(r'/api/csr/projects/$'), method='POST')
    save(page)
    page.get_by_role('button', name='Saving…').wait_for()
    run.step('Save shows "Saving…" while the request is out', page)
    post.release()
    page.wait_for_url('**/csr/projects')
    toast(page, 'Project created.')
    run.step('Lands on /csr/projects with toast "Project created."', page)
    page.get_by_label('Search projects').fill(name)
    row(page, ALPHA, name).click()
    assert_eq(text_of(page, '.dtl .pill'), 'Active', 'status pill')
    facts = pane_facts(page)
    assert_eq((facts['Certificate'], facts['TTA Project']), ('Live', 'Not linked yet'), 'facts')
    run.step('Listed as Active, Certificate Live, TTA Project "Not linked yet"', page)


@auto('G-17')
def g17_required_fields(run):
    page = form_page(run, 'editor')
    posts = track(page, 'POST', '/api/csr/projects/')
    save(page)
    page.wait_for_timeout(500)
    assert_eq(help_line(page, 'csr-name').text_content(), 'Required', 'name error')
    assert_eq(page.locator('#csr-client-help').text_content(), 'Pick the funder.', 'funder error')
    assert_eq(page.locator('#csr-amount-help').text_content(), 'Enter an amount', 'amount error')
    assert_eq(posts, [], 'requests sent')
    if not page.url.endswith('/csr/projects/new'):
        raise AssertionError(f'left the form: {page.url}')
    run.step('Blank Save: "Required", "Pick the funder.", "Enter an amount"; nothing sent', page)
    api = run.api('editor')
    fid = run.seed['ids']['funder_alpha']
    expect_error(api.call('POST', '/csr/projects/', {'name': unique('G17'), 'sanctionedAmount': '1'}), 400,
                 'funderId', 'Pick the funder. Funders are added in Admin > CSR > Funder Organisations.')
    expect_error(api.call('POST', '/csr/projects/', {'name': unique('G17'), 'funderId': fid}), 400,
                 'sanctionedAmount', 'This field is required.')
    expect_error(api.call('POST', '/csr/projects/', {'funderId': fid, 'sanctionedAmount': '1'}), 400,
                 'name', 'This field is required.')
    run.step('API: missing funderId / sanctionedAmount / name are 400 with those messages')


@auto('G-18')
def g18_negative_amount(run):
    name = unique('G18 Negative')
    page = form_page(run, 'editor')
    posts = track(page, 'POST', '/api/csr/projects/')
    fill_required(page, name, amount='-1')
    save(page)
    page.wait_for_timeout(500)
    assert_eq(page.locator('#csr-amount-help').text_content(), "The sanctioned amount can't be negative.", 'amount')
    assert_eq(posts, [], 'requests sent')
    run.step('"The sanctioned amount can\'t be negative." and nothing saved', page)
    expect_error(run.api('editor').call('POST', '/csr/projects/', {
        'name': name, 'funderId': run.seed['ids']['funder_alpha'], 'sanctionedAmount': '-1'}),
        400, 'sanctionedAmount', "The sanctioned amount can't be negative.")
    g = new_grant(run, unique('G18 put'))
    expect_error(run.api('editor').call('PUT', f'/csr/projects/{g["id"]}/', put_body(g, sanctionedAmount='-1')),
                 400, 'sanctionedAmount', "The sanctioned amount can't be negative.")
    assert_eq(grants_named(run, name), [], 'grants saved')
    run.step('API: POST and PUT with a negative amount are 400')


@auto('G-19')
def g19_zero_asks_and_change_amount(run):
    name = unique('G19 Zero')
    page = form_page(run, 'editor')
    posts = track(page, 'POST', '/api/csr/projects/')
    fill_required(page, name, amount='0')
    save(page)
    dlg = page.get_by_role('dialog')
    dlg.get_by_text('Save a ₹0 grant?', exact=True).wait_for()
    dlg.get_by_text('The sanctioned amount is ₹0. Is that right?', exact=True).wait_for()
    dlg.get_by_role('button', name='Yes, save').wait_for()
    run.step('Dialog "Save a ₹0 grant?" with "Change amount" and "Yes, save"', page)
    dlg.get_by_role('button', name='Change amount').click()
    dlg.wait_for(state='hidden')
    page.wait_for_timeout(500)
    assert_eq(posts, [], 'requests sent')
    assert_eq(grants_named(run, name), [], 'grants saved')
    run.step('"Change amount" closes it and nothing is sent', page)


@auto('G-20')
def g20_zero_confirmed_not_asked_on_edit(run):
    name = unique('G20 Zero')
    page = form_page(run, 'editor')
    fill_required(page, name, amount='0')
    save(page)
    page.get_by_role('dialog').get_by_role('button', name='Yes, save').click()
    page.wait_for_url('**/csr/projects')
    toast(page, 'Project created.')
    run.step('"Yes, save" saves the ₹0 grant ("Project created.")', page)
    g = grants_named(run, name)[0]
    assert_eq(float(g['sanctionedAmount']), 0.0, 'stored amount')
    page = form_page(run, 'editor', g['id'])
    page.locator('#csr-desc').fill('Edited after a zero save.')
    save(page)
    page.wait_for_url('**/csr/projects')
    toast(page, 'Project updated.')
    assert_eq(page.get_by_text('Save a ₹0 grant?').count(), 0, 'zero dialog on edit')
    run.step('The edit saves straight away ("Project updated."), no ₹0 dialog', page)


@auto('G-21')
def g21_end_before_start(run):
    name = unique('G21 Dates')
    page = form_page(run, 'editor')
    posts = track(page, 'POST', '/api/csr/projects/')
    fill_required(page, name)
    page.locator('#csr-start').fill('2026-06-01')
    page.locator('#csr-end').fill('2026-05-01')
    assert_eq(page.locator('#csr-end-help').text_content(), 'End date must be on or after the start date.', 'end')
    run.step('The error shows as soon as both dates are set', page)
    save(page)
    page.wait_for_timeout(500)
    assert_eq(posts, [], 'requests sent')
    run.step('Save is refused', page)
    page.locator('#csr-end').fill('2026-06-01')
    assert_eq(page.locator('#csr-end-help').count(), 0, 'error after same day')
    save(page)
    page.wait_for_url('**/csr/projects')
    toast(page, 'Project created.')
    g = grants_named(run, name)[0]
    assert_eq((g['startDate'], g['endDate']), ('2026-06-01', '2026-06-01'), 'saved dates')
    run.step('Same-day start and end is accepted', page)
    expect_error(run.api('editor').call('PATCH', f'/csr/projects/{g["id"]}/', {'endDate': '2026-05-31'}),
                 400, 'endDate', 'End date must be on or after the start date.')
    run.step('API: a PATCH of the end date alone is judged against the stored start (400)')


@auto('G-22')
def g22_new_grant_cannot_start_closed(run):
    page = form_page(run, 'editor')
    assert_eq(option_labels(page, '#csr-status'), ['Active'], 'status options')
    run.step('The Status select offers "Active" only', page)
    expect_error(run.api('editor').call('POST', '/csr/projects/', {
        'name': unique('G22'), 'funderId': run.seed['ids']['funder_alpha'], 'sanctionedAmount': '1',
        'status': 'Closed'}), 400, 'status',
        'A new grant cannot start Closed. Create it, add its expenses, then close it.')
    run.step('API: POST with status Closed is 400 with that message')
    name = unique('G22 Form')
    fill_required(page, name)

    def send_closed(route):
        if route.request.method == 'POST':
            route.fallback(post_data=json.dumps({**route.request.post_data_json, 'status': 'Closed'}))
        else:
            route.fallback()

    page.route(re.compile(r'/api/csr/projects/$'), send_closed)
    save(page)
    page.locator('.pform-error').get_by_text('Not saved. Fix the field marked below.', exact=True).wait_for()
    assert_eq(page.locator('#csr-status-help').text_content(),
              'A new grant cannot start Closed. Create it, add its expenses, then close it.', 'status line')
    assert_eq(grants_named(run, name), [], 'grants saved')
    run.step('When that refusal reaches the form it shows under Status, with the top line', page)


@auto('G-23')
def g23_funder_picked_never_typed(run):
    page = form_page(run, 'editor')
    assert_eq(page.locator('#csr-client-help').text_content(),
              'Added in Admin > CSR > Funder Organisations, by an admin.', 'help')
    box = page.locator('#csr-client')
    box.click()
    box.fill('Nobody')
    page.locator('.cbx-empty').get_by_text('No funder matches.', exact=True).wait_for()
    assert_eq(page.locator('#csr-client-list [role=option]').count(), 0, 'options for Nobody')
    run.step('"Nobody": "No funder matches." and no way to add one', page)
    box.fill('Be')
    page.locator('#csr-client-list').get_by_role('option', name=BETA, exact=True).wait_for()
    run.step('"Be" offers "Beta Capital"', page)
    api = run.api('editor')
    fid = run.seed['ids']['funder_alpha']
    expect_error(api.call('POST', '/csr/projects/', {'name': unique('G23'), 'funderId': fid, 'sanctionedAmount': '1',
                                                     'clientName': 'Somebody Else'}), 400, 'clientName',
                 'The funder is picked from Admin > CSR > Funder Organisations; send funderId.')
    retired = shell(run, f"""
import json
from config.models import ConfigOption
o = ConfigOption.objects.create(category='csr_funder', value={unique('G23 Retired Funder')!r}, is_active=False)
print('OUT=' + json.dumps(o.id))
""")
    expect_error(api.call('POST', '/csr/projects/', {'name': unique('G23'), 'funderId': retired,
                                                     'sanctionedAmount': '1'}), 400, 'funderId',
                 'That funder has been removed from the catalog. Pick one that is still listed, or have it added back first.')
    run.step('API: a differing clientName and a retired funder are refused')


@auto('G-24')
def g24_funder_list_loading_or_failing(run):
    page = run.page('editor')
    funders = Hold(page, re.compile(r'/api/config/\?category=csr_funder'))
    page.goto(FE + '/csr/projects/new')
    page.locator('#csr-client-help').get_by_text('Loading funders…').wait_for()
    assert page.locator('#csr-client').is_disabled()
    assert page.get_by_role('button', name='Save', exact=True).is_disabled()
    run.step('Loading: "Loading funders…", funder box and Save disabled', page)
    funders.fail('E2E down')
    page.locator('#csr-client-help').get_by_text('Could not load the funders.').wait_for()
    page.locator('#csr-client-help').get_by_role('button', name='Retry').wait_for()
    assert page.get_by_role('button', name='Save', exact=True).is_disabled()
    run.step('Failed: "Could not load the funders." with Retry; Save stays disabled', page)
    funders.release()
    page.locator('#csr-client-help').get_by_role('button', name='Retry').click()
    form_ready(page)
    page.get_by_role('button', name='Save', exact=True).wait_for()
    assert not page.get_by_role('button', name='Save', exact=True).is_disabled()
    assert_eq(page.locator('#csr-client-help').text_content(),
              'Added in Admin > CSR > Funder Organisations, by an admin.', 'help after retry')
    run.step('Retry loads the list and Save is enabled again', page)


@auto('G-25')
def g25_failed_tta_lists_do_not_block(run):
    page = run.page('editor')
    for cat in ('project_name', 'season'):
        page.route(re.compile(rf'/api/config/\?category={cat}'),
                   lambda route: route.fulfill(status=500, content_type='application/json', body='{"detail": "x"}'))
    page.goto(FE + '/csr/projects/new')
    form_ready(page)
    page.locator('#csr-tta-help').get_by_text('Could not load the TTA projects.').wait_for()
    page.locator('#csr-tta-help').get_by_role('button', name='Retry').wait_for()
    page.locator('#csr-season-help').get_by_text('Could not load the seasons.').wait_for()
    page.locator('#csr-season-help').get_by_role('button', name='Retry').wait_for()
    assert page.locator('#csr-tta').is_disabled() and page.locator('#csr-season').is_disabled()
    run.step('Both TTA lists failed: messages with Retry, selects disabled', page)
    name = unique('G25 Unlinked')
    fill_required(page, name)
    save(page)
    page.wait_for_url('**/csr/projects')
    toast(page, 'Project created.')
    g = grants_named(run, name)[0]
    assert_eq((g['projectRefId'], g['season']), (None, ''), 'TTA link')
    run.step('Save still works and the grant has no TTA link', page)


@auto('G-26')
def g26_fy_follows_start(run):
    page = form_page(run, 'editor')
    page.locator('#csr-start').fill('2026-05-10')
    assert_eq(selected_label(page, '#csr-fy'), 'FY 2026-27', 'FY after 2026-05-10')
    page.locator('#csr-start').fill('2026-02-10')
    assert_eq(selected_label(page, '#csr-fy'), 'FY 2025-26', 'FY after 2026-02-10')
    run.step('The year follows the start date: FY 2026-27, then FY 2025-26', page)
    page.locator('#csr-fy').select_option(label='FY 2024-25')
    page.locator('#csr-start').fill('2026-08-01')
    assert_eq(selected_label(page, '#csr-fy'), 'FY 2024-25', 'picked FY kept')
    assert_eq(option_labels(page, '#csr-fy'), ['Not set', 'FY 2023-24', 'FY 2024-25', 'FY 2025-26', 'FY 2026-27',
                                               'FY 2027-28', 'FY 2028-29'], 'FY options')
    assert_eq(page.locator('#csr-fy-help').text_content(), 'The funder portal groups grants by this year.', 'help')
    run.step('A picked year stays; options are Not set + FY 2023-24 … FY 2028-29', page)
    old = new_grant(run, unique('G26 Old FY'), financialYear='2018-19')
    page = form_page(run, 'editor', old['id'])
    assert_eq(option_labels(page, '#csr-fy'), ['Not set', 'FY 2018-19', 'FY 2023-24', 'FY 2024-25', 'FY 2025-26',
                                               'FY 2026-27', 'FY 2027-28', 'FY 2028-29'], 'options with a stored year')
    run.step('A stored year outside the window is offered too', page)
    g = new_grant(run, unique('G26 FY'), financialYear='FY 2025-26')
    assert_eq(g['financialYear'], '2025-26', 'stored FY')
    expect_error(run.api('editor').call('POST', '/csr/projects/', {
        'name': unique('G26'), 'funderId': run.seed['ids']['funder_alpha'], 'sanctionedAmount': '1',
        'financialYear': '2025/26'}), 400, 'financialYear', 'Write the financial year as 2025-26.')
    run.step('API: "FY 2025-26" is stored as 2025-26; "2025/26" is 400')


@auto('G-27')
def g27_edit_without_fy(run):
    g = unlinked(run, unique('G27 No FY'), startDate='2026-04-05')
    assert_eq(g['financialYear'], '', 'stored FY')
    page = form_page(run, 'editor', g['id'])
    assert_eq(selected_label(page, '#csr-fy'), 'Not set', 'FY select')
    assert_eq(page.locator('#csr-fy-help').text_content(), 'Funder sees FY 2026-27 (from the start date)', 'help')
    run.step('"Not set" with "Funder sees FY 2026-27 (from the start date)"', page)
    page.locator('#csr-start').fill('2027-05-01')
    assert_eq(selected_label(page, '#csr-fy'), 'Not set', 'FY after start change on edit')
    run.step('Changing the start date on an edit does not fill the year', page)
    g2 = unlinked(run, unique('G27 FY'), startDate='2026-04-05', financialYear='FY 2025-26')
    page = form_page(run, 'editor', g2['id'])
    assert_eq(selected_label(page, '#csr-fy'), 'FY 2025-26', 'stored FY')
    if any('FY FY' in o for o in option_labels(page, '#csr-fy')):
        raise AssertionError('doubled FY in the options')
    run.step('A stored "FY 2025-26" loads as "FY 2025-26"', page)


@auto('G-28')
def g28_budget_heads(run):
    name = unique('G28 Budget')
    page = form_page(run, 'editor')
    wait_text(page, 'The budget heads the grant agreed, as the proposal states them. '
                    'The funder sees them beside what was spent.')
    add = page.get_by_role('button', name='Add a budget head')
    add.click()
    add.click()
    page.locator('#csr-bh-0').fill('Kits')
    page.locator('#csr-ba-0').fill('100000')
    page.locator('#csr-bh-1').fill('Coaching')
    page.locator('#csr-ba-1').fill('50000')
    wait_text(page, 'Total of the heads: ₹1,50,000')
    run.step('Two heads: "Total of the heads: ₹1,50,000"', page)
    page.get_by_role('button', name='Remove head 2').click()
    wait_text(page, 'Total of the heads: ₹1,00,000')
    run.step('Removing head 2: "Total of the heads: ₹1,00,000"', page)
    add.click()
    fill_required(page, name)
    save(page)
    page.wait_for_url('**/csr/projects')
    g = grants_named(run, name)[0]
    assert_eq([(r['head'], float(r['amount'])) for r in g['agreedBudget']], [('Kits', 100000.0)], 'stored heads')
    page = form_page(run, 'editor', g['id'])
    assert_eq(page.locator('#csr-bh-0').input_value(), 'Kits', 'head 1')
    assert_eq(float(page.locator('#csr-ba-0').input_value()), 100000.0, 'amount 1')
    assert_eq(page.locator('#csr-bh-1').count(), 0, 'second head')
    run.step('Saved with one head "Kits" 100000; the blank row was dropped', page)
    heads = [{'head': f'H{i}', 'amount': '1'} for i in range(31)]
    api = run.api('editor')
    st, body = api.call('PATCH', f'/csr/projects/{g["id"]}/', {'agreedBudget': heads})
    if st != 400 or 'agreedBudget' not in body:
        raise AssertionError(f'31 heads: {st} {str(body)[:300]}')
    expect_ok(api.call('PATCH', f'/csr/projects/{g["id"]}/', {'agreedBudget': heads[:30]}), 200)
    run.step('API: 30 heads are accepted, 31 are 400')


@auto('G-29')
def g29_budget_heads_server_only(run):
    name = unique('G29 Budget')
    page = form_page(run, 'editor')
    fill_required(page, name)
    page.get_by_role('button', name='Add a budget head').click()
    page.locator('#csr-ba-0').fill('5000')
    err = page.locator('.pform-error')
    for step_text, want in (
        (None, 'agreedBudget: Line 1: the budget head needs a name of up to 120 characters.'),
        ('blank', 'agreedBudget: Line 1: the amount must be a number.'),
        ('-5', "agreedBudget: Line 1: the amount can't be negative."),
    ):
        if step_text == 'blank':
            page.locator('#csr-bh-0').fill('Kits')
            page.locator('#csr-ba-0').fill('')
        elif step_text:
            page.locator('#csr-ba-0').fill(step_text)
        save(page)
        err.get_by_text(want, exact=True).wait_for()
        assert_eq(page.locator('.pform-help.bad').count(), 0, 'fields marked')
        run.step(f'Red line: {want}', page)
    assert_eq(page.locator('#csr-name').input_value(), name, 'name kept')
    assert_eq(page.locator('#csr-bh-0').input_value(), 'Kits', 'head kept')
    assert_eq(grants_named(run, name), [], 'grants saved')
    run.step('Nothing saved; the form keeps the typing')


@auto('G-30')
def g30_held_back_switch(run):
    g = linked(run, unique('G30 Switch'))
    title, always = unique('G30 Cancelled'), unique('G30 Completed')
    add_activities(run, g['id'], [(title, 'Cancelled', True), (always, 'Completed', True)])

    def preview_shows(expected):
        prev = run.page('editor', path=f'/csr/{g["id"]}/funder-preview')
        # Overview's "From the field" lists delivered activities only; every activity
        # the funder may see is on the Activities tab.
        prev.get_by_role('tab', name=re.compile(r'^Activities')).click()
        panel = prev.locator('#cpanel-activities')
        wait_text(panel, always)
        assert_eq(panel.get_by_text(title).count() > 0, expected, 'cancelled activity on Preview as funder')
        run.step(f'Preview as funder {"shows" if expected else "hides"} the cancelled activity', prev)

    page = form_page(run, 'editor')
    sw = page.get_by_role('switch', name='Show cancelled and overdue activities to the funder')
    assert not sw.is_checked()
    wait_text(page, 'Off: the funder does not see cancelled activities, or planned ones whose date has passed. '
                    'On: they see them, labelled with their status.')
    run.step('A new grant starts with the switch Off', page)
    page = detail_page(run, 'editor', g['id'])
    page.get_by_role('tab', name='Activities (2)').click()
    page.locator('.lrow', has_text=title).get_by_text('Not visible to funder', exact=True).wait_for()
    view = expect_ok(run.api('editor').call('GET', f'/csr/projects/{g["id"]}/funder-view/'), 200)
    if any(a.get('title') == title for a in view['activities']):
        raise AssertionError('funder view shows the cancelled activity while Off')
    run.step('Off: the Cancelled row reads "Not visible to funder"', page)
    preview_shows(False)
    page = form_page(run, 'editor', g['id'])
    sw = page.get_by_role('switch', name='Show cancelled and overdue activities to the funder')
    assert not sw.is_checked()
    sw.check()
    save(page)
    page.wait_for_url('**/csr/projects')
    toast(page, 'Project updated.')
    page = detail_page(run, 'editor', g['id'])
    page.get_by_role('tab', name='Activities (2)').click()
    page.locator('.lrow', has_text=title).get_by_text('Visible to funder', exact=True).wait_for()
    view = expect_ok(run.api('editor').call('GET', f'/csr/projects/{g["id"]}/funder-view/'), 200)
    if not any(a.get('title') == title for a in view['activities']):
        raise AssertionError('funder view hides the cancelled activity while On')
    run.step('On: the row reads "Visible to funder"', page)
    preview_shows(True)


@auto('G-31')
def g31_city_picker(run):
    n = city_count(run)
    page = form_page(run, 'editor')
    assert_eq(page.get_by_text('Cities this grant funds').count(), 0, 'picker with None')
    cities = Hold(page, re.compile(r'/api/csr/projects/city-options/'))
    page.locator('#csr-tta').select_option(label=PROJECT)
    page.get_by_text('Loading cities…').wait_for()
    run.step('Linking a project shows "Cities this grant funds *" with "Loading cities…"', page)
    cities.release()
    page.locator('#csr-season').select_option('Season 5')
    want = ['Ajmer, Rajasthan (E2E-TRL-001)', 'Jaipur, Rajasthan (E2E-TRL-001)',
            'Kota, Rajasthan (E2E-TRL-002)', 'Udaipur, Rajasthan (E2E-TRL-002)']
    group = page.get_by_role('group', name='Cities this grant funds')
    for label in want:
        group.get_by_label(label, exact=True).wait_for()
    wait_text(page, f'0 of {n} selected')
    wait_text(page, 'Only these cities are shown to the funder, and an activity picks its city from them.')
    run.step(f'Season 5: the four seeded cities with trial codes and "0 of {n} selected"', page)
    opts = expect_ok(run.api('super').call(
        'GET', f'/csr/projects/city-options/?projectRefId={run.seed["ids"]["project"]}&season=Season%205'), 200)
    show_trial = len({c['trialId'] for c in opts}) > 1

    def picker_label(c):
        where = f'{c["cityName"]}, {c["state"]}' if c['state'] else c['cityName']
        return f'{where} ({c["trialCode"]})' if show_trial else where
    kot = [picker_label(c) for c in opts if 'kot' in picker_label(c).lower()]
    if 'Kota, Rajasthan (E2E-TRL-002)' not in kot:
        raise AssertionError(f'seeded Kota missing from city-options: {kot}')
    page.get_by_placeholder('Search cities').fill('kot')
    assert_eq([t.strip() for t in group.locator('label').all_text_contents()], kot, 'kot')
    run.step(f'"kot" leaves exactly the offered cities with "kot", in server order: {kot}', page)
    page.get_by_placeholder('Search cities').fill('xyz')
    wait_text(page, 'No city matches “xyz”.')
    run.step('"xyz": "No city matches “xyz”."', page)
    page.get_by_placeholder('Search cities').fill('')
    page.locator('#csr-season').select_option('')
    group.get_by_label('Bikaner, Rajasthan (E2E-TRL-009)', exact=True).wait_for()
    group.get_by_label('Jaipur, Rajasthan (E2E-TRL-001)', exact=True).wait_for()
    run.step('Season "None" lists every season\'s cities (Bikaner of Season 6 too)', page)
    page.locator('#csr-tta').select_option('')
    page.get_by_text('Cities this grant funds').first.wait_for(state='detached')
    run.step('TTA project "None" hides the picker', page)


@auto('G-32')
def g32_linked_needs_a_city(run):
    name = unique('G32 Linked')
    page = form_page(run, 'editor')
    posts = track(page, 'POST', '/api/csr/projects/')
    fill_required(page, name)
    page.locator('#csr-tta').select_option(label=PROJECT)
    page.locator('#csr-season').select_option('Season 5')
    group = page.get_by_role('group', name='Cities this grant funds')
    group.get_by_label('Jaipur, Rajasthan (E2E-TRL-001)', exact=True).wait_for()
    save(page)
    page.locator('#csr-cities-help.bad').get_by_text('Pick the cities this grant funds.', exact=True).wait_for()
    assert_eq(posts, [], 'requests sent')
    run.step('No city ticked: "Pick the cities this grant funds." and no save', page)
    group.get_by_label('Jaipur, Rajasthan (E2E-TRL-001)', exact=True).check()
    assert_eq(page.locator('#csr-cities-help').text_content(),
              'Only these cities are shown to the funder, and an activity picks its city from them.', 'help')
    step = page.locator('.pform-step', has_text='TTA link')
    assert_eq(step.locator('.pform-step-hint').text_content(), f'{PROJECT} · 1 city', 'rail TTA link')
    run.step(f'Ticking Jaipur clears it; rail reads "{PROJECT} · 1 city"', page)
    save(page)
    page.wait_for_url('**/csr/projects')
    toast(page, 'Project created.')
    g = grants_named(run, name)[0]
    assert_eq([c['cityName'] for c in g['cities']], ['Jaipur'], 'saved cities')
    run.step('Saved with Jaipur ("Project created.")', page)
    expect_error(run.api('editor').call('POST', '/csr/projects/', {
        'name': unique('G32'), 'funderId': run.seed['ids']['funder_alpha'], 'sanctionedAmount': '1',
        'projectRefId': run.seed['ids']['project'], 'season': 'Season 5', 'cityIds': []}),
        400, 'cityIds', 'Pick the cities this grant funds.')
    run.step('API: a linked POST with no cities is 400')


@auto('G-33')
def g33_no_trial_cities_do_not_block(run):
    name = unique('G33 No trials')
    page = form_page(run, 'editor')
    fill_required(page, name)
    page.locator('#csr-tta').select_option(label=NO_TRIALS)
    page.locator('#csr-season').select_option('Season 5')
    wait_text(page, 'This TTA project and season has no trial cities yet. Add them in TTA first, then pick them here.')
    run.step('A pair with no trials says so', page)
    save(page)
    page.wait_for_url('**/csr/projects')
    toast(page, 'Project created.')
    g = grants_named(run, name)[0]
    assert_eq((g['projectRefId'], g['cities']), (run.seed['ids']['project_no_trials'], []), 'saved link')
    run.step('Save succeeds with no cities', page)


@auto('G-34')
def g34_changing_season_clears_cities(run):
    page = form_page(run, 'editor')
    page.locator('#csr-tta').select_option(label=PROJECT)
    page.locator('#csr-season').select_option('Season 5')
    group = page.get_by_role('group', name='Cities this grant funds')
    group.get_by_label('Jaipur, Rajasthan (E2E-TRL-001)', exact=True).check()
    run.step('Season 5 with Jaipur ticked', page)
    page.locator('#csr-season').select_option('Season 6')
    group.get_by_label('Bikaner, Rajasthan', exact=True).wait_for()
    wait_text(page, f'0 of {city_count(run, "Season 6")} selected')
    assert_eq(group.get_by_text('Jaipur').count(), 0, 'Jaipur listed')
    run.step('Season 6: Bikaner offered, "0 of 1 selected", Jaipur gone', page)
    g = linked(run, unique('G34 API'))
    expect_error(run.api('editor').call('PUT', f'/csr/projects/{g["id"]}/', put_body(g, season='Season 6')),
                 400, 'cityIds', "Not a city of this grant's TTA project and season: Jaipur.")
    run.step('API: changing the season re-checks the held Jaipur (400)')


@auto('G-35')
def g35_city_outside_refused(run):
    g = linked(run, unique('G35'))
    c = run.seed['cities']
    st, body = run.api('editor').call('PUT', f'/csr/projects/{g["id"]}/', put_body(g, cityIds=[c['jaipur'], c['bikaner']]))
    assert_eq((st, body), (400, {'cityIds': ["Not a city of this grant's TTA project and season: Bikaner."]}), 'PUT')
    after = expect_ok(get_grant(run, g['id']), 200)
    assert_eq([x['id'] for x in after['cities']], [c['jaipur']], 'cities unchanged')
    run.step('API: a city of another season is 400 and the grant is unchanged')


@auto('G-36')
def g36_city_picker_fails(run):
    name = unique('G36')
    page = form_page(run, 'editor')
    page.route(re.compile(r'/api/csr/projects/city-options/'),
               lambda route: route.fulfill(status=500, content_type='application/json',
                                           body='{"detail": "E2E city outage"}'))
    fill_required(page, name)
    page.locator('#csr-tta').select_option(label=PROJECT)
    page.locator('#csr-season').select_option('Season 5')
    wait_text(page, 'Could not load the cities: E2E city outage')
    page.locator('.pform-help.bad', has_text='Could not load the cities').get_by_role('button', name='Retry').wait_for()
    run.step('"Could not load the cities: <reason>" with Retry', page)
    save(page)
    page.locator('.pform-error').get_by_text('cityIds: Pick the cities this grant funds.', exact=True).wait_for()
    assert page.url.endswith('/csr/projects/new')
    assert_eq(grants_named(run, name), [], 'grants saved')
    run.step('Save is attempted and the server line "cityIds: Pick the cities this grant funds." shows', page)


@auto('G-37')
def g37_unknown_season(run):
    g = linked(run, unique('G37'))
    expect_error(run.api('editor').call('PUT', f'/csr/projects/{g["id"]}/', put_body(g, season='Banana Season 99')),
                 400, 'season', '"Banana Season 99" is not a season in TTA. Pick one from the Admin season list.')
    run.step('API: an unknown season is 400 with that message')
    stored = unique('G37 Season')
    g2 = new_grant(run, unique('G37 Stored'), projectRefId=run.seed['ids']['project_no_trials'], cityIds=[])
    for season in ('Season 2', 'Season 6'):
        expect_ok(run.api('editor').call('PATCH', f'/csr/projects/{g2["id"]}/', {'season': season}), 200)
    shell(run, f"from csr.models import CSRProject; CSRProject.objects.filter(id={g2['id']}).update(season={stored!r})")
    expect_ok(run.api('editor').call('PATCH', f'/csr/projects/{g2["id"]}/', {'season': stored}), 200)
    run.step('API: a legacy season, an Admin season and the season already stored are accepted')


@auto('G-38')
def g38_edit_loads_and_saves(run):
    g = linked(run, unique('G38 Edit'), description='Before the edit.')
    n = city_count(run)
    page = run.page('editor')
    grant = Hold(page, re.compile(rf'/api/csr/projects/{g["id"]}/$'))
    page.goto(FE + f'/csr/projects/{g["id"]}/edit')
    wait_text(page, 'Loading grant…')
    run.step('"Loading grant…" while the grant is read', page)
    grant.release()
    page.locator('#csr-name').wait_for()
    form_ready(page)
    assert_eq(page.locator('#csr-name').input_value(), g['name'], 'name')
    assert_eq(page.locator('#csr-client').input_value(), ALPHA, 'funder')
    assert_eq(float(page.locator('#csr-amount').input_value()), 1000000.0, 'amount')
    assert_eq((page.locator('#csr-start').input_value(), page.locator('#csr-end').input_value()),
              ('2026-04-01', '2027-03-31'), 'dates')
    assert_eq(selected_label(page, '#csr-status'), 'Active', 'status')
    assert_eq(selected_label(page, '#csr-tta'), PROJECT, 'TTA project')
    assert_eq(selected_label(page, '#csr-season'), 'Season 5', 'season')
    group = page.get_by_role('group', name='Cities this grant funds')
    assert group.get_by_label('Jaipur, Rajasthan (E2E-TRL-001)', exact=True).is_checked()
    wait_text(page, f'1 of {n} selected')
    assert_eq(page.locator('.pform-crumb').text_content().replace(' ', ''), 'Projects/EditProject', 'crumb')
    run.step(f'Form filled from the grant; Jaipur ticked, "1 of {n} selected"', page)
    page.locator('#csr-desc').fill('After the edit.')
    save(page)
    page.wait_for_url('**/csr/projects')
    toast(page, 'Project updated.')
    assert_eq(expect_ok(get_grant(run, g['id']), 200)['description'], 'After the edit.', 'saved description')
    run.step('Save goes to /csr/projects with "Project updated."', page)


@auto('G-39')
def g39_edit_missing_grant(run):
    gd = linked(run, unique('G39 Deleted'))
    soft_delete(run, gd['id'])
    for ref in ('999999', str(gd['id'])):
        page = run.page('editor', path=f'/csr/projects/{ref}/edit')
        wait_text(page, 'Grant not found')
        wait_text(page, f'No CSR project could be loaded for reference {ref}. It may have been deleted, '
                        'or you may not have access to it.')
        assert_eq(page.locator('#csr-name').count(), 0, 'form offered')
        run.step(f'/csr/projects/{ref}/edit: "Grant not found", no form', page)
        assert_eq(run.api('editor').call('GET', f'/csr/projects/{ref}/')[0], 404, f'GET {ref}')
    page.get_by_role('button', name='Back to projects').click()
    page.wait_for_url('**/csr/projects')
    run.step('"Back to projects" leads to /csr/projects; API GET is 404 for both', page)


@auto('G-40')
def g40_viewer_no_edit_page(run):
    g = linked(run, unique('G40'))
    page = run.page('viewer', path='/csr/projects')
    for path in ('/csr/projects/new', f'/csr/projects/{g["id"]}/edit'):
        page.goto(FE + path)
        wait_text(page, 'You can view CSR, but not change it')
        wait_text(page, 'Ask an admin for edit access to make this change.')
        page.locator('button.header-back').wait_for()
        run.step(f'{path}: the no-edit page', page)
    page.locator('.empty').get_by_role('button', name='Go back').click()
    page.wait_for_url('**/csr/projects/new')
    run.step('"Go back" returns to the previous page', page)


@auto('G-41')
def g41_closing_freezes_v1(run):
    g = linked(run, unique('G41 Close'))
    manual_expense(run, g['id'])
    page = form_page(run, 'editor', g['id'])
    page.locator('#csr-status').select_option('Closed')
    save(page)
    page.wait_for_url('**/csr/projects')
    toast(page, 'Project updated.')
    page.get_by_label('Search projects').fill(g['name'])
    row(page, ALPHA, g['name']).click()
    assert_eq(text_of(page, '.dtl .pill'), 'Closed', 'pill')
    assert_eq(pane_facts(page)['Certificate'], 'Frozen', 'certificate fact')
    run.step('The CSR editor closed it: list pill "Closed", Certificate "Frozen"', page)
    page = detail_page(run, 'finance', g['id'])
    pill = page.locator('.ovw-strip .ovf', has_text='Certificate').locator('.pill')
    assert_eq(pill.text_content(), 'Frozen · v1', 'overview pill')
    if not re.fullmatch(r'Figures were locked on .+ and no longer change\.', pill.get_attribute('title') or ''):
        raise AssertionError(f'pill title: {pill.get_attribute("title")!r}')
    assert_eq(pill.locator('svg.ovf-lock').count(), 1, 'lock icon')
    run.step('Overview pill "Frozen · v1" with lock and "Figures were locked on …"', page)
    page.get_by_role('tab', name='Utilisation').click()
    page.locator('.MuiChip-label', has_text='Frozen · v1').wait_for()
    wait_text(page, 'This grant is Closed. Reopen it to change its expenses.')
    page.get_by_role('button', name='Download Frozen Certificate').wait_for()
    assert_eq(page.get_by_role('button', name='Tag Expense').count(), 0, 'Tag Expense')
    run.step('Utilisation (CSR editor): chip "Frozen · v1", caption, Download, no Tag Expense', page)


@auto('G-42')
def g42_reopen_then_v2(run):
    g = linked(run, unique('G42 Reopen'))
    manual_expense(run, g['id'])
    expect_ok(run.api('super').call('PATCH', f'/csr/projects/{g["id"]}/', {'status': 'Closed'}), 200)
    cert = expect_ok(run.api('editor').call('GET', f'/csr/projects/{g["id"]}/funder-view/'), 200)['certificate']
    assert_eq(cert.get('available'), True, 'funder certificate while Closed')
    page = form_page(run, 'editor', g['id'])
    page.locator('#csr-status').select_option('Active')
    save(page)
    page.wait_for_url('**/csr/projects')
    toast(page, 'Project updated.')
    page = detail_page(run, 'finance', g['id'])
    page.get_by_role('tab', name='Utilisation').click()
    page.locator('.MuiChip-label', has_text=re.compile('^Live$')).wait_for()
    wait_text(page, re.compile(r'Reopened: figures are live again\. Last frozen as v1 on .+; closing again issues v2\.'))
    page.get_by_role('button', name='Tag Expense').wait_for()
    page.get_by_role('button', name='Generate Certificate').wait_for()
    run.step('Reopened: chip "Live", the reopened line, Tag Expense and Generate Certificate', page)
    cert = expect_ok(run.api('editor').call('GET', f'/csr/projects/{g["id"]}/funder-view/'), 200)['certificate']
    assert_eq(cert.get('available'), False, 'funder certificate after reopen')
    run.step('The funder view no longer carries a certificate')
    page = form_page(run, 'editor', g['id'])
    page.locator('#csr-status').select_option('Closed')
    save(page)
    page.wait_for_url('**/csr/projects')
    page = detail_page(run, 'finance', g['id'])
    page.get_by_role('tab', name='Utilisation').click()
    page.locator('.MuiChip-label', has_text='Frozen · v2').wait_for()
    run.step('Closed again: chip "Frozen · v2"', page)


@auto('G-43')
def g43_stale_city(run):
    tag = unique('G43').split(' ')[1].replace('-', '')
    city = f'Stalepur{tag}'
    made = shell(run, f"""
import json
from config.models import ConfigOption
from trials.models import Trial, TrialCity
p = ConfigOption.objects.create(category='project_name', value='E2E G43 Project {tag}')
t = Trial.objects.create(trial_name='E2E G43 Trial {tag}', trial_code='E2E-G43-{tag}', season='Season 5', trial_type=p.value)
c = TrialCity.objects.create(trial=t, city_code='E2E-G43-C-{tag}', city_name={city!r}, state='Rajasthan', assigned_by='e2e')
print('OUT=' + json.dumps([p.id, t.id, c.id]))
""")
    pid, tid, cid = made
    g = new_grant(run, unique('G43 Stale'), projectRefId=pid, cityIds=[cid])
    shell(run, f"from trials.models import Trial; Trial.objects.filter(id={tid}).update(season='Season 1')")
    page = detail_page(run, 'editor', g['id'])
    wait_text(page, f'Cities this grant funds: {city} (no longer in this project/season)')
    run.step('Overview: the held city is marked "(no longer in this project/season)"', page)
    page = form_page(run, 'editor', g['id'])
    box = page.get_by_role('group', name='Cities this grant funds').get_by_label(
        f'{city}, Rajasthan (no longer in this project/season)', exact=True)
    assert box.is_checked()
    run.step('Edit: listed, ticked and labelled stale', page)
    page.locator('#csr-season').select_option('Season 6')
    wait_text(page, 'This TTA project and season has no trial cities yet.')
    assert_eq(page.get_by_text(city).count(), 0, 'stale city after a season change')
    run.step("Changing the grant's own season drops it from the list", page)
    page = form_page(run, 'editor', g['id'])
    box = page.get_by_role('group', name='Cities this grant funds').get_by_label(
        f'{city}, Rajasthan (no longer in this project/season)', exact=True)
    box.wait_for()
    assert box.is_checked()
    save(page)
    page.wait_for_url('**/csr/projects')
    toast(page, 'Project updated.')
    assert_eq([c['id'] for c in expect_ok(get_grant(run, g['id']), 200)['cities']], [cid], 'kept')
    run.step('Save succeeds and keeps it', page)
    page = form_page(run, 'editor', g['id'])
    page.get_by_role('group', name='Cities this grant funds').get_by_label(
        f'{city}, Rajasthan (no longer in this project/season)', exact=True).uncheck()
    save(page)
    page.wait_for_url('**/csr/projects')
    page = form_page(run, 'editor', g['id'])
    wait_text(page, 'This TTA project and season has no trial cities yet.')
    assert_eq(page.get_by_text(city).count(), 0, 'stale city after untick')
    run.step('After saving without it the city is no longer listed', page)
    after = expect_ok(get_grant(run, g['id']), 200)
    expect_error(run.api('editor').call('PUT', f'/csr/projects/{g["id"]}/', put_body(after, cityIds=[cid])),
                 400, 'cityIds', f"Not a city of this grant's TTA project and season: {city}.")
    run.step('API: re-adding the dropped stale city is 400')


@auto('G-44')
def g44_retired_funder_still_shows(run):
    fname = unique('G44 Funder')
    fid = shell(run, f"""
import json
from config.models import ConfigOption
o = ConfigOption.objects.create(category='csr_funder', value={fname!r})
print('OUT=' + json.dumps(o.id))
""")
    g = new_grant(run, unique('G44 Grant'), cityIds=[run.seed['cities']['jaipur']])
    g = expect_ok(run.api('super').call('PATCH', f'/csr/projects/{g["id"]}/', {'funderId': fid}), 200)
    shell(run, f"from config.models import ConfigOption; ConfigOption.objects.filter(id={fid}).update(is_active=False)")
    page = form_page(run, 'editor', g['id'])
    assert_eq(page.locator('#csr-client').input_value(), fname, 'funder box')
    save(page)
    page.wait_for_url('**/csr/projects')
    toast(page, 'Project updated.')
    run.step('Edit shows the retired funder and saves ("Project updated.")', page)
    page = form_page(run, 'editor')
    box = page.locator('#csr-client')
    box.click()
    box.fill(fname)
    page.locator('.cbx-empty').get_by_text('No funder matches.', exact=True).wait_for()
    run.step('A new grant does not offer it', page)


@auto('G-45')
def g45_failed_save_keeps_form(run):
    name = unique('G45')
    for mode in ('500', 'network'):
        page = form_page(run, 'editor')
        fill_required(page, name)
        page.locator('#csr-desc').fill('Kept after a failure.')

        def handler(route):
            if route.request.method != 'POST':
                return route.fallback()
            if mode == '500':
                return route.fulfill(status=500, content_type='text/html', body='<h1>Server Error</h1>')
            return route.abort()

        page.route(re.compile(r'/api/csr/projects/$'), handler)
        save(page)
        err = page.locator('.pform-error')
        err.wait_for()
        text = err.text_content()
        if mode == '500' and not text.startswith('Server error (500)'):
            raise AssertionError(f'500 line: {text!r}')
        if not text.strip():
            raise AssertionError('empty error line')
        assert page.url.endswith('/csr/projects/new')
        assert_eq(page.locator('#csr-name').input_value(), name, 'name kept')
        assert_eq(page.locator('#csr-desc').input_value(), 'Kept after a failure.', 'description kept')
        assert not page.get_by_role('button', name='Save', exact=True).is_disabled()
        run.step(f'{mode}: the page stays, typing kept, red line "{text[:60]}…", Save enabled', page)
    assert_eq(grants_named(run, name), [], 'grants saved')


@auto('G-46')
def g46_progress_rail(run):
    page = form_page(run, 'editor')
    rail = page.get_by_role('complementary', name='Setup progress')
    rail.get_by_text('Setup progress', exact=True).wait_for()

    def hints():
        return [(s.locator('.pform-step-label').text_content(), s.locator('.pform-step-hint').text_content())
                for s in rail.locator('.pform-step').all()]

    def ring(pc, note):
        assert_eq(rail.locator('.pform-ring-pc').text_content(), f'{pc}% complete', 'ring')
        assert_eq(rail.locator('.pform-ring-note').text_content(), note, 'note')

    pending = 'A complete grant links faster to funders and reports.'
    assert_eq(hints(), [('Project details', 'Name & description'), ('Funder & grant', 'Who pays, and how much'),
                        ('Term & status', 'When it runs'), ('TTA link', 'Optional')], 'steps')
    ring(0, pending)
    run.step('Four steps with their hints; "0% complete"', page)
    page.locator('#csr-name').fill('G46 Rail')
    ring(20, pending)
    pick(page, '#csr-client', 'Alpha', ALPHA)
    ring(40, pending)
    page.locator('#csr-amount').fill('1200000')
    ring(60, pending)
    assert_eq(hints()[1][1], f'₹12,00,000 · {ALPHA}', 'funder step summary')
    page.locator('#csr-start').fill('2026-04-01')
    ring(80, pending)
    page.locator('#csr-end').fill('2027-03-31')
    ring(100, 'Everything a funder report needs is recorded.')
    assert_eq(hints()[2][1], '2026-04-01 → 2027-03-31', 'term step summary')
    assert_eq(rail.locator('.pform-step.done').count(), 3, 'ticked steps')
    run.step('20 → 100% in steps of 20; summaries "₹12,00,000 · …" and "2026-04-01 → 2027-03-31"', page)
    page.locator('#csr-amount').fill('-5')
    ring(80, pending)
    page.locator('#csr-amount').fill('')
    page.locator('#csr-amount').press('e')
    ring(80, pending)
    run.step('A negative or non-numeric amount does not count (80%)', page)


@auto('G-47')
def g47_cancel_and_breadcrumb(run):
    g = linked(run, unique('G47'))
    name = unique('G47 Never')
    page = form_page(run, 'editor')
    page.locator('#csr-name').fill(name)
    page.get_by_role('button', name='Cancel').click()
    page.wait_for_url('**/csr/projects')
    assert_eq(grants_named(run, name), [], 'created')
    run.step('Cancel on a new grant goes to /csr/projects; nothing created', page)
    page = detail_page(run, 'editor', g['id'])
    page.get_by_role('button', name='Edit grant').click()
    page.locator('#csr-name').wait_for()
    form_ready(page)
    page.locator('#csr-name').fill(name)
    page.get_by_role('button', name='Cancel').click()
    page.wait_for_url(f'**/csr/{g["id"]}')
    assert_eq(expect_ok(get_grant(run, g['id']), 200)['name'], g['name'], 'name')
    run.step('Cancel from "Edit grant" returns to the grant, unchanged', page)
    page.get_by_role('button', name='Edit grant').click()
    page.locator('#csr-name').wait_for()
    page.locator('.pform-crumb').get_by_role('button', name='Projects').click()
    page.wait_for_url(f'**/csr/{g["id"]}')
    run.step('The breadcrumb "Projects" also returns to the grant', page)


@auto('G-48')
def g48_api_refusals(run):
    g = linked(run, unique('G48'))
    api = run.api('viewer')
    for method, path, body in (('PUT', f'/csr/projects/{g["id"]}/', put_body(g)),
                               ('POST', '/csr/projects/', put_body(g, name=unique('G48 new')))):
        st, data = api.call(method, path, body)
        assert_eq((st, data), (403, {'detail': NOT_ALLOWED}), f'viewer {method}')
    run.step('API: viewer PUT and POST are 403 with the module message')
    st, data = run.api('editor').call('PUT', f'/csr/projects/{g["id"]}/', put_body(g, workOrderId=1))
    msg = (data or {}).get('workOrderId', [''])[0] if isinstance(data, dict) else ''
    if st != 400 or not msg.startswith('A CSR grant no longer links to a TTA work order.'):
        raise AssertionError(f'workOrderId: {st} {data}')
    run.step('API: editor PUT with workOrderId is 400 "A CSR grant no longer links to a TTA work order. …"')


# ================================================================ C. contacts

def contacts_tab(page, count):
    page.get_by_role('tab', name=f'Contacts ({count})', exact=True).click()


def contact_row(page, name):
    return page.locator('.lrow', has=page.locator('.t1', has_text=re.compile(f'^{re.escape(name)}$')))


def row_cells(row_loc):
    return [t.strip() for t in row_loc.locator(':scope > span').all_text_contents()]


@auto('G-49')
def g49_add_ikf_rep(run):
    person = new_person(run)
    g = linked(run, unique('G49'))
    page = detail_page(run, 'editor', g['id'])
    contacts_tab(page, 0)
    page.get_by_role('button', name='Add Contact').click()
    page.wait_for_url(f'**/csr/contacts/new?project={g["id"]}')
    assert_eq(page.locator('.pform-crumb').text_content().replace(' ', ''), 'Grant/NewContact', 'crumb')
    page.locator('#c-type').select_option('IKF')
    pick(page, '#c-person', person['name'], person['name'])
    wait_text(page, 'From CSR > Contacts. Changing them there updates every grant.')
    for fid, val in (('c-designation', 'Programme Lead'), ('c-email', person['email']), ('c-phone', '9876500001')):
        loc = page.locator(f'#{fid}')
        assert_eq((loc.input_value(), loc.get_attribute('readonly') is not None), (val, True), fid)
    run.step('Breadcrumb "Grant / New Contact"; picked person shows read-only details', page)
    save(page)
    page.wait_for_url(f'**/csr/{g["id"]}')
    toast(page, 'Contact added.')
    r = contact_row(page, person['name'])
    assert_eq(row_cells(r)[:5], ['9876500001', person['name'], 'Programme Lead', 'IKF', person['email']], 'row')
    run.step('Back on the Contacts tab: "Contact added." and the row', page)


@auto('G-50')
def g50_add_client_rep(run):
    g = linked(run, unique('G50'))
    name = unique('G50 Meera Shah')
    page = run.page('editor', path=f'/csr/contacts/new?project={g["id"]}')
    page.locator('#c-type').select_option('Client')
    assert_eq(page.locator('#c-person').count(), 0, 'person picker')
    wait_text(page, 'Typed for this grant only.')
    page.locator('#c-name').fill(name)
    page.locator('#c-designation').fill('CSR Head')
    page.locator('#c-email').fill('meera@e2e.test')
    page.locator('#c-phone').fill('9000000001')
    run.step('Client representative: no Person picker, "Typed for this grant only."', page)
    save(page)
    page.wait_for_url(f'**/csr/{g["id"]}')
    toast(page, 'Contact added.')
    assert_eq(row_cells(contact_row(page, name))[:5], ['9000000001', name, 'CSR Head', 'Client', 'meera@e2e.test'], 'row')
    people = expect_ok(run.api('super').call('GET', '/csr/people/?limit=1000'), 200)
    if any(p['name'] == name for p in people['results']):
        raise AssertionError('typed client was added to CSR > Contacts')
    run.step('Row type "Client"; the person is not on CSR > Contacts', page)


@auto('G-51')
def g51_partner_rep(run):
    vname = unique('G51 A1 Classes')
    plain = unique('G51 Not Partner')
    vid, plain_id = shell(run, f"""
import json
from config.models import ConfigOption
a = ConfigOption.objects.create(category='vendor_name', value={vname!r})
b = ConfigOption.objects.create(category='vendor_name', value={plain!r})
print('OUT=' + json.dumps([a.id, b.id]))
""")
    expect_ok(run.api('super').call('POST', '/csr/partner-records/', {
        'vendorNameId': vid, 'partnerCategoryIds': [run.seed['ids']['partner_category']]}), 201)
    g = linked(run, unique('G51'))
    name = unique('G51 Partner Person')
    page = run.page('editor', path=f'/csr/contacts/new?project={g["id"]}')
    page.locator('#c-type').select_option('Vendor')
    page.locator('#c-name').fill(name)
    page.locator('#c-partner').select_option(label=vname)
    wait_text(page, 'Partner type: Life Skill Development (set on the partner)')
    run.step('Partner organisation picked; "Partner type: … (set on the partner)"', page)
    save(page)
    page.wait_for_url(f'**/csr/{g["id"]}')
    toast(page, 'Contact added.')
    assert_eq(row_cells(contact_row(page, name))[3], f'Partner · {vname} · Life Skill Development', 'type cell')
    run.step('Row type "Partner · <organisation> · <type>"', page)
    contact_row(page, name).get_by_role('button', name=f'Edit contact {name}', exact=True).click()
    page.locator('#c-type').wait_for()
    page.locator('#c-partner').wait_for()
    page.locator('#c-type').select_option('Client')
    assert_eq(page.locator('#c-partner').count(), 0, 'partner field')
    save(page)
    page.wait_for_url(f'**/csr/{g["id"]}')
    toast(page, 'Contact updated.')
    assert_eq(row_cells(contact_row(page, name))[3], 'Client', 'type cell after switch')
    run.step('Switched to Client: the organisation is hidden and cleared; row "Client"', page)
    api = run.api('editor')
    st, data = api.call('POST', '/csr/contacts/', {'projectId': g['id'], 'contactType': 'Client', 'name': 'x',
                                                    'partnerId': vid})
    if st != 400 or not str(data.get('partnerId', [''])[0]).startswith(
            'A partner organisation applies only to a partner representative.'):
        raise AssertionError(f'partner on client: {st} {data}')
    expect_error(api.call('POST', '/csr/contacts/', {'projectId': g['id'], 'contactType': 'Vendor', 'name': 'x',
                                                      'partnerId': plain_id}), 400, 'partnerId',
                 'This vendor is not a CSR partner. Add it on the CSR Partners page first.')
    run.step('API: an organisation on a client contact, and a non-partner vendor name, are 400')


@auto('G-52')
def g52_contact_validation(run):
    g = linked(run, unique('G52'))
    page = run.page('editor', path=f'/csr/contacts/new?project={g["id"]}')
    posts = track(page, 'POST', '/api/csr/contacts/')
    save(page)
    assert_eq(page.locator('#c-person-help').text_content(), 'Pick a person', 'person error')
    run.step('Type "—", no person: "Pick a person"', page)
    page.locator('#c-type').select_option('Client')
    save(page)
    assert_eq(page.locator('#c-name-help').text_content(), 'Enter the name.', 'name error')
    assert_eq(posts, [], 'requests sent')
    run.step('Client, no name: "Enter the name."; nothing sent', page)
    api = run.api('editor')
    expect_error(api.call('POST', '/csr/contacts/', {'projectId': g['id'], 'contactType': 'IKF'}), 400, 'personId',
                 'Pick a person from CSR > Contacts.')
    expect_error(api.call('POST', '/csr/contacts/', {'projectId': g['id'], 'contactType': 'Client', 'name': ''}),
                 400, 'name', 'Enter the name.')
    run.step('API: the same two refusals')


@auto('G-53')
def g53_same_person_twice(run):
    person = new_person(run)
    g = linked(run, unique('G53'))
    expect_ok(run.api('super').call('POST', '/csr/contacts/', {'projectId': g['id'], 'contactType': 'IKF',
                                                               'personId': person['id']}), 201)
    page = run.page('editor', path=f'/csr/contacts/new?project={g["id"]}')
    page.locator('#c-type').select_option('IKF')
    pick(page, '#c-person', person['name'], person['name'])
    save(page)
    page.locator('#c-person-help').get_by_text(
        f'{person["name"]} is already a contact of this type on this grant.', exact=True).wait_for()
    assert '/csr/contacts/new' in page.url
    run.step('The page stays with the duplicate message under Person', page)


@auto('G-54')
def g54_delete_contact(run):
    person = new_person(run)
    g = linked(run, unique('G54'))
    typed_name = unique('G54 Typed')
    typed = typed_contact(run, g['id'], typed_name)
    expect_ok(run.api('super').call('POST', '/csr/contacts/', {'projectId': g['id'], 'contactType': 'IKF',
                                                               'personId': person['id']}), 201)
    page = detail_page(run, 'editor', g['id'])
    contacts_tab(page, 2)
    page.get_by_role('button', name=f'Delete contact {typed_name}', exact=True).click()
    dlg = page.get_by_role('dialog')
    dlg.get_by_text('Delete contact', exact=True).wait_for()
    dlg.get_by_text(f'Delete contact "{typed_name}"?', exact=True).wait_for()
    dlg.get_by_role('button', name='Cancel').wait_for()
    run.step('Dialog "Delete contact" with the name, Cancel / Delete', page)
    out = Hold(page, re.compile(r'/api/csr/contacts/\d+/$'), method='DELETE')
    dlg.get_by_role('button', name='Delete', exact=True).click()
    dlg.get_by_role('button', name='Working…').wait_for()
    run.step('"Working…" while the delete is out', page)
    out.release()
    toast(page, 'Contact deleted.')
    page.get_by_role('tab', name='Contacts (1)', exact=True).wait_for()
    run.step('"Contact deleted." and the count drops to 1', page)
    gone = shell(run, f"import json; from csr.models import CSRPerson; "
                      f"print('OUT=' + json.dumps(CSRPerson.objects.filter(id={typed['personId']}).exists()))")
    assert_eq(gone, False, 'typed person kept')
    page.get_by_role('button', name=f'Delete contact {person["name"]}', exact=True).click()
    page.get_by_role('dialog').get_by_role('button', name='Delete', exact=True).click()
    page.get_by_role('tab', name='Contacts (0)', exact=True).wait_for()
    assert_eq(expect_ok(run.api('super').call('GET', f'/csr/people/{person["id"]}/'), 200)['name'], person['name'],
              'listed person')
    run.step('A typed person goes with the contact; a CSR > Contacts person stays', page)


@auto('G-55')
def g55_viewer_contacts_read_only(run):
    g = linked(run, unique('G55'))
    name = unique('G55 Typed')
    typed_contact(run, g['id'], name)
    page = detail_page(run, 'viewer', g['id'])
    contacts_tab(page, 1)
    assert_eq([t.strip() for t in page.locator('.lgrid--contacts.lgrid-head span').all_text_contents()],
              ['Phone', 'Contact', 'Role', 'Type', 'Email', 'Manage'], 'columns')
    assert_eq(page.get_by_role('button', name='Add Contact').count(), 0, 'Add Contact')
    assert_eq(page.get_by_role('button', name=re.compile('^(Edit|Delete) contact')).count(), 0, 'pencil/bin')
    r = contact_row(page, name)
    assert_eq(r.get_attribute('role'), None, 'row role')
    url = page.url
    r.click()
    page.wait_for_timeout(400)
    assert_eq(page.url, url, 'url after row click')
    wait_text(page, 'Showing 1 of 1 contact on this grant')
    run.step('Viewer: columns, no Add Contact / pencil / bin, the row does nothing', page)
    g2 = linked(run, unique('G55 Empty'))
    page = detail_page(run, 'viewer', g2['id'])
    contacts_tab(page, 0)
    wait_text(page, 'No contacts yet')
    run.step('With none: "No contacts yet"', page)
    st, data = run.api('viewer').call('POST', '/csr/contacts/', {'projectId': g['id'], 'contactType': 'Client', 'name': 'x'})
    assert_eq(st, 403, 'viewer contact POST')
    run.step('API: viewer contact write is 403')


# ================================================================ D. detail page

@auto('G-56')
def g56_header_and_tabs_by_role(run):
    g = linked(run, unique('G56'))
    base = ['Overview', 'Contacts (0)', 'Activities (0)', 'Reports (0)', 'Contracts', 'Athletes (0)', 'Utilisation']
    expect = {
        'super': (base + ['Funder'], True, True),
        'admin': (base + ['Funder'], True, False),
        'editor': (base, True, False),
        'viewer': (base, False, False),
    }
    for role, (want_tabs, edit, delete) in expect.items():
        page = detail_page(run, role, g['id'])
        page.get_by_role('button', name='All Projects').wait_for()
        page.locator('.MuiTypography-overline').get_by_text(f'{PROJECT} · Season 5', exact=True).wait_for()
        page.locator('h5', has_text=ALPHA).wait_for()
        page.get_by_text(g['name'], exact=True).wait_for()
        page.get_by_role('button', name='Preview as funder').wait_for()
        assert_eq(tabs(page), want_tabs, f'{role} tabs')
        assert_eq(page.get_by_role('button', name='Edit grant').count(), int(edit), f'{role} Edit grant')
        assert_eq(page.get_by_role('button', name='Delete grant').count(), int(delete), f'{role} Delete grant')
        run.step(f'{role}: tabs {want_tabs[-1]} last, Edit grant {edit}, Delete grant {delete}', page)


@auto('G-57')
def g57_overview_strip(run):
    tok = unique('G57')
    ga = linked(run, f'{tok} Khelo', description='Coaching girls across Jaipur.')
    gb = unlinked(run, f'{tok} Unlinked')
    page = detail_page(run, 'viewer', ga['id'])
    facts = strip_facts(page)
    assert_eq(facts, {'TTA Project': f'{PROJECT} · Season 5', 'Client / Funder': ALPHA, 'Sanctioned': '₹10,00,000',
                      'Status': 'Active', 'Start': '01 Apr 2026', 'End': '31 Mar 2027', 'Certificate': 'Live'}, 'GA')
    cert = page.locator('.ovw-strip .ovf', has_text='Certificate').locator('.pill')
    assert_eq(cert.get_attribute('title'), 'Figures update as expenses are tagged and payments complete.', 'title')
    page.locator('.ovw-desc h3', has_text='Description').wait_for()
    wait_text(page, 'Coaching girls across Jaipur.')
    run.step('GA strip: seven facts, Live pill with its hover text, Description', page)
    page = detail_page(run, 'viewer', gb['id'])
    facts = strip_facts(page)
    assert_eq((facts['TTA Project'], facts['Start'], facts['End']), ('Not linked yet', '—', '—'), 'GB')
    assert_eq(page.locator('.ovw-desc').count(), 0, 'GB description')
    run.step('GB strip: "Not linked yet", dashes, no Description', page)


@auto('G-58')
def g58_overview_trials(run):
    ga = linked(run, unique('G58 Linked'))
    page = detail_page(run, 'viewer', ga['id'])
    page.get_by_role('heading', name='Following trials will be conducted on this project').wait_for()
    wait_text(page, 'Cities this grant funds: Jaipur')
    page.locator('.lgrid--trials.lrow').first.wait_for()
    assert_eq([t.strip() for t in page.locator('.lgrid--trials.lgrid-head span').all_text_contents()],
              ['Code', 'Trial', 'Cities', 'Season', 'Dates', 'Status'], 'columns')
    rows = {r.locator('span').first.text_content(): r.locator('span').nth(2).text_content()
            for r in page.locator('.lgrid--trials.lrow').all()}
    assert_eq((rows.get('E2E-TRL-001'), rows.get('E2E-TRL-002')), ('1 of 2 cities', '0 of 2 cities'), 'city counts')
    wait_text(page, f'Showing {len(rows)} of {len(rows)} trials on this project')
    run.step('GA: heading, cities note, E2E-TRL-001 "1 of 2 cities", E2E-TRL-002 "0 of 2 cities"', page)

    blank = linked(run, unique('G58 No season'), season='')
    page = detail_page(run, 'viewer', blank['id'])
    wait_text(page, f'This grant has no season set, so trials from every season of {PROJECT} are listed.')
    page.locator('.lgrid--trials.lrow', has_text='E2E-TRL-009').wait_for()
    run.step('Blank season: the every-season note and Season 6 trials too', page)

    gb = unlinked(run, unique('G58 Unlinked'))
    page = run.page('viewer')
    trial_calls = track(page, 'GET', f'/csr/projects/{gb["id"]}/trials/')
    page.goto(FE + f'/csr/{gb["id"]}')
    wait_text(page, 'Link this grant to a TTA project to list its trials')
    assert_eq(trial_calls, [], 'trials request for an unlinked grant')
    run.step('Unlinked: "Link this grant to a TTA project to list its trials", no request', page)

    none = new_grant(run, unique('G58 No trials'), projectRefId=run.seed['ids']['project_no_trials'], cityIds=[])
    page = detail_page(run, 'viewer', none['id'])
    wait_text(page, f'No trials found for {NO_TRIALS} · Season 5')
    wait_text(page, 'No cities recorded for this grant.')
    run.step('No trials: "No trials found for …" and "No cities recorded for this grant."', page)

    ended = linked(run, unique('G58 Ended'), startDate='2025-04-01', endDate='2026-03-31', financialYear='2025-26')
    page = detail_page(run, 'viewer', ended['id'])
    page.get_by_role('heading', name='Trials conducted on this project').wait_for()
    run.step('End date passed: "Trials conducted on this project"', page)

    page = run.page('viewer')
    trials = Hold(page, re.compile(rf'/api/csr/projects/{ga["id"]}/trials/'))
    page.goto(FE + f'/csr/{ga["id"]}')
    wait_text(page, 'Loading trials…')
    run.step('While loading: "Loading trials…"', page)
    trials.fail('E2E trials down')
    wait_text(page, 'Could not load the trials for this grant: E2E trials down')
    page.get_by_role('alert').filter(has_text='Could not load the trials').get_by_role('button', name='Retry').wait_for()
    assert_eq(page.get_by_text('No trials found').count(), 0, 'no-trials text on failure')
    run.step('A failed load: "Could not load the trials for this grant: <reason>" with Retry', page)


@auto('G-59')
def g59_not_found_and_failure(run):
    page = run.page('viewer', path='/csr/999999')
    wait_text(page, 'Project not found.')
    assert_eq(page.get_by_role('button', name='Retry').count(), 0, 'Retry')
    page.get_by_role('button', name='Back', exact=True).click()
    page.wait_for_url(re.compile(r'/csr$'))
    run.step('/csr/999999: "Project not found." and Back to /csr, no Retry', page)
    g = linked(run, unique('G59'))
    page = run.page('viewer')
    pat = re.compile(rf'/api/csr/projects/{g["id"]}/$')
    page.route(pat, lambda route: route.fulfill(status=500, content_type='application/json', body='{"detail": "x"}'))
    page.goto(FE + f'/csr/{g["id"]}')
    wait_text(page, 'Could not load this grant.')
    page.get_by_role('button', name='Back', exact=True).wait_for()
    run.step('A 500: "Could not load this grant." with Retry and Back', page)
    page.unroute(pat)
    page.get_by_role('button', name='Retry').click()
    page.get_by_role('tab', name='Overview').wait_for()
    page.get_by_text(g['name'], exact=True).wait_for()
    run.step('Retry reloads the grant', page)
    gd = linked(run, unique('G59 Deleted'))
    soft_delete(run, gd['id'])
    for role in ('viewer', 'super'):
        page = run.page(role, path=f'/csr/{gd["id"]}')
        wait_text(page, 'Project not found.')
        run.step(f'{role}: a soft-deleted grant reads "Project not found."', page)


@auto('G-60')
def g60_one_failed_list(run):
    g = linked(run, unique('G60'))
    lists = {'activities': 'Activities', 'reports': 'Reports', 'contacts': 'Contacts', 'athletes': 'Athletes'}
    for kind, label in lists.items():
        page = run.page('viewer')
        answer(page, re.compile(rf'/api/csr/{kind}/\?.*project={g["id"]}(&|$)'), 500, '{"detail": "x"}')
        page.goto(FE + f'/csr/{g["id"]}')
        page.get_by_role('tab', name='Overview').wait_for()
        page.get_by_text(g['name'], exact=True).wait_for()
        want = {f'{other} (0)' for k, other in lists.items() if k != kind} | {label}
        assert_eq({t for t in tabs(page) if t.split(' (')[0] in lists.values()}, want, f'tabs with {kind} failed')
        page.get_by_role('tab', name=label, exact=True).click()
        page.get_by_role('alert').filter(has_text=f'Could not load {kind}.').get_by_role('button', name='Retry').wait_for()
        run.step(f'{label} failed: the grant loads, tab "{label}" has no count, "Could not load {kind}." + Retry', page)
    page = detail_page(run, 'viewer', g['id'])
    page.get_by_role('tab', name='Activities (0)', exact=True).click()
    wait_text(page, 'No activities yet')
    run.step('Loaded empty: "Activities (0)" and "No activities yet"', page)


@auto('G-61')
def g61_edit_round_trip(run):
    g = linked(run, unique('G61'), description='Before.')
    page = detail_page(run, 'editor', g['id'])
    page.get_by_role('button', name='Edit grant').click()
    page.wait_for_url(f'**/csr/projects/{g["id"]}/edit')
    page.locator('#csr-desc').wait_for()
    form_ready(page)
    page.locator('#csr-desc').fill('After the round trip.')
    save(page)
    page.wait_for_url(f'**/csr/{g["id"]}')
    toast(page, 'Project updated.')
    page.locator('.ovw-desc').get_by_text('After the round trip.', exact=True).wait_for()
    run.step('Save returns to /csr/<id> with "Project updated." and the new description', page)


@auto('G-62')
def g62_super_deletes(run):
    g = linked(run, unique('G62 Delete'), amount='9000000000')
    add_activities(run, g['id'], [(unique('G62 Act'), 'Completed', True), (unique('G62 Act'), 'Completed', True)])
    add_reports(run, g['id'], [(unique('G62 Report'), 'Quarterly Progress', True)])
    manual_expense(run, g['id'])
    add_athlete(run, g['id'], unique('G62 Athlete'))
    email = f'g62.{g["id"]}@e2e.test'
    password = run.user('funder_alpha')['password']
    expect_ok(run.api('super').call('POST', '/csr/clients/', {
        'projectId': g['id'], 'email': email, 'password': password, 'firstName': 'G62', 'lastName': 'Funder'}), 201)
    login = expect_ok(run.api().call('POST', '/auth/login/', {'email': email, 'password': password}), 200)
    funder = LockSafeApi(Api(login.get('token') or login['tokens']['access']))

    def check_elsewhere(expected):
        page = run.page('super')
        page.goto(FE + '/csr/utilisation')
        page.get_by_label('Search grants').fill(g['name'], timeout=90000)
        page.get_by_text(g['name']).or_(page.get_by_text('Clear the search.')).first.wait_for(timeout=90000)
        assert_eq(page.get_by_text(g['name']).count() > 0, expected, 'on Work Utilisation')
        run.step(f'Work Utilisation lists the grant: {expected}', page)
        page = run.page('super')
        page.goto(FE + '/csr')
        page.locator('.pairlbl').first.wait_for(timeout=90000)
        assert_eq(g['name'] in page.locator('.pairlbl').all_text_contents(), expected, 'on the dashboard')
        run.step(f'Dashboard charts the grant: {expected}', page)
        status, body = funder.call('GET', '/client/project/')
        ids = [p['id'] for p in body] if status == 200 else []
        assert_eq(g['id'] in ids, expected, f'on the funder portal ({status})')
        run.step(f'Funder portal serves the grant: {expected} (HTTP {status})')

    check_elsewhere(True)
    page = detail_page(run, 'super', g['id'])
    page.get_by_role('tab', name='Activities (2)').wait_for()
    page.wait_for_load_state('networkidle')
    page.get_by_role('button', name='Delete grant').click()
    dlg = page.get_by_role('dialog')
    dlg.get_by_text('Delete grant', exact=True).first.wait_for()
    dlg.get_by_text(f'{ALPHA} leaves every list, for staff and the funder. These stay attached to it and are hidden '
                    'with it:', exact=True).wait_for()
    assert_eq([t.strip() for t in dlg.locator('ul.csr-delete-list li').all_text_contents()],
              ['2 activities', '1 report', '1 expense line', 'its contracts', '0 contacts', '1 athlete'], 'bullets')
    dlg.get_by_text('Nothing is lost; a super admin can restore it from Projects > Deleted.', exact=True).wait_for()
    dlg.get_by_role('button', name='Cancel').wait_for()
    run.step('Dialog lists what is hidden with it', page)
    dlg.get_by_role('button', name='Delete grant').click()
    page.wait_for_url('**/csr/projects')
    toast(page, 'Grant deleted. It is in Projects > Deleted.')
    page.get_by_label('Search projects').fill(g['name'])
    wait_text(page, 'No projects match')
    run.step('"Grant deleted. It is in Projects > Deleted." and gone from Projects', page)
    page.get_by_role('tablist', name='Status filter').get_by_role('tab', name='Deleted', exact=True).click()
    row(page, ALPHA, g['name']).wait_for()
    run.step('It appears under Deleted', page)
    check_elsewhere(False)
    assert_eq(get_grant(run, g['id'])[0], 404, 'GET after delete')


@auto('G-63')
def g63_delete_refused_with_tagged_payment(run):
    g = linked(run, unique('G63'))
    no = unique('PR-G63').replace(' ', '-')
    pid = shell(run, f"""
import datetime, json
from decimal import Decimal
from payments.models import PaymentRequest
src = PaymentRequest.objects.get(id={run.seed['payments']['done_id']})
p = PaymentRequest.objects.create(request_number={no!r}, vendor=src.vendor, work_order=src.work_order,
    gross_amount=Decimal('1000'), status='Payment Done', invoice_date=datetime.date.today())
print('OUT=' + json.dumps(p.id))
""")
    expect_ok(run.api('super').call('POST', '/csr/expense-tags/', {'projectId': g['id'], 'paymentId': pid}), 201)
    page = detail_page(run, 'super', g['id'])
    page.get_by_role('button', name='Delete grant').click()
    page.get_by_role('dialog').get_by_role('button', name='Delete grant').click()
    toast(page, "This grant has 1 tagged TTA payment. Untag them on the grant's Utilisation tab first.")
    assert page.url.endswith(f'/csr/{g["id"]}')
    assert_eq(get_grant(run, g['id'])[0], 200, 'grant still live')
    run.step('Error toast names the 1 tagged payment; the page stays', page)
    second = shell(run, f"""
import datetime, json
from decimal import Decimal
from payments.models import PaymentRequest
src = PaymentRequest.objects.get(id={pid})
p = PaymentRequest.objects.create(request_number={no + '-B'!r}, vendor=src.vendor, work_order=src.work_order,
    gross_amount=Decimal('1000'), status='Payment Done', invoice_date=datetime.date.today())
print('OUT=' + json.dumps(p.id))
""")
    expect_ok(run.api('super').call('POST', '/csr/expense-tags/', {'projectId': g['id'], 'paymentId': second}), 201)
    st, body = run.api('super').call('DELETE', f'/csr/projects/{g["id"]}/')
    assert_eq((st, body), (409, {'detail': "This grant has 2 tagged TTA payments. Untag them on the grant's Utilisation tab first."}),
              'two tagged payments')
    run.step('API: 409, and "payments" for two')


@auto('G-64')
def g64_activities_visibility(run):
    g = linked(run, unique('G64'))
    t_done, t_cancel, t_hidden = unique('G64 Done'), unique('G64 Cancelled'), unique('G64 Hidden')
    add_activities(run, g['id'], [(t_done, 'Completed', True), (t_cancel, 'Cancelled', True),
                                  (t_hidden, 'Completed', False)])
    page = detail_page(run, 'viewer', g['id'])
    page.get_by_role('tab', name='Activities (3)', exact=True).click()
    assert_eq([t.strip() for t in page.locator('.lgrid--gacts.lgrid-head span').all_text_contents()],
              ['When', 'Activity', 'Location', 'Type', 'Status'], 'columns')
    for title, want in ((t_done, 'Visible to funder'), (t_cancel, 'Not visible to funder'),
                        (t_hidden, 'Not visible to funder')):
        assert_eq(page.locator('.lrow', has_text=title).locator('.setrow-c .t2').text_content(), want, title)
    assert_eq(page.get_by_role('button', name='Add Activity').count(), 0, 'Add Activity')
    assert_eq(page.get_by_role('button', name=re.compile('^(Edit|Delete) activity')).count(), 0, 'row buttons')
    page.get_by_role('button', name=f'Show details for activity {t_done}').first.click()
    page.locator('.ldetail .dk', has_text='Location').wait_for()
    run.step('Viewer: visibility per row, no Add Activity or row buttons; a click opens details', page)
    page = detail_page(run, 'editor', g['id'])
    page.get_by_role('tab', name='Activities (3)', exact=True).click()
    page.get_by_role('button', name='Add Activity').wait_for()
    page.get_by_role('button', name=f'Edit activity {t_done}', exact=True).last.wait_for()
    page.get_by_role('button', name=f'Delete activity {t_done}', exact=True).wait_for()
    run.step('Editor: Add Activity and row edit / delete', page)


@auto('G-65')
def g65_reports_tab(run):
    g = linked(run, unique('G65'))
    first, second = unique('G65 Alpha Report'), unique('G65 Zulu Report')
    add_reports(run, g['id'], [(first, 'Quarterly Progress', True), (second, 'Internal Review', False)])
    page = detail_page(run, 'viewer', g['id'])
    page.get_by_role('tab', name='Reports (2)', exact=True).click()
    assert_eq([t.strip() for t in page.locator('.lgrid--greports.lgrid-head span').all_text_contents()],
              ['Added', 'Report', 'Type', 'Activity', 'Funder'], 'columns')

    def order():
        return [t.strip() for t in page.locator('.lgrid--greports.lrow .t1').all_text_contents()]

    def pill(title):
        return page.locator('.lgrid--greports.lrow', has_text=title).locator('.pill').text_content()

    assert_eq((pill(first), pill(second)), ('Visible', 'Not visible'), 'pills')
    assert_eq(order(), [second, first], 'newest first')
    run.step('Columns, pills "Visible" / "Not visible", newest first', page)
    sort = page.get_by_label('Sort reports')
    sort.select_option('oldest')
    assert_eq(order(), [first, second], 'oldest first')
    sort.select_option('name-desc')
    assert_eq(order(), [second, first], 'name Z-A')
    run.step('The sort select changes the order', page)
    assert_eq(page.get_by_role('button', name='Add Report').count(), 0, 'Add Report')
    assert_eq(page.get_by_role('button', name=re.compile('^(Edit|Delete) report')).count(), 0, 'row buttons')
    run.step('Viewer: no Add Report, pencil or bin', page)
