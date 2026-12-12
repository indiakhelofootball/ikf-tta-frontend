"""Automated funder-side cases F-53 to F-103 and F-105 to F-108: the portal, isolation,
staff preview, 390 px, and the 12 Dec 2026 fixes.

Every case that needs data builds its own grant (unique name) and, where a funder
signs in, its own funder login on that grant. The seeded grants and logins are
only read.
"""

import datetime
import json
import re
import struct
import time
import urllib.error
import urllib.request
import uuid
import zlib

from playwright.sync_api import Error as PlaywrightError

from harness.browser import API, FE
from harness.runner import Api, auto

from .helpers import assert_no_text, django_shell, expect_ok, new_grant, unique, wait_text

PW = 'E2e-Pass-2026'
MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
NOT_FOUND = {'detail': 'Not found.'}
MODULE_REFUSAL = 'You do not have permission to perform this action on this module.'
SIDEBAR = 'aside.sidebar'
COULDNT_LOAD = 'We couldn’t load your grant just now.'


# ---------------------------------------------------------------- data setup

# Several runs may share one SQLite file. A write that meets another run's lock is
# answered 500 OperationalError and rolled back whole (ATOMIC_REQUESTS), so it is
# safe to send again. Nothing else is retried, and each retry is in the report.
LOCK_TRIES = 12


def _locked(value):
    return 'OperationalError' in str(value)


def _unlocked(run, what, fn):
    for attempt in range(LOCK_TRIES):
        try:
            return fn()
        except AssertionError as e:
            if not _locked(e) or attempt == LOCK_TRIES - 1:
                raise
            run.step(f'(local stack: SQLite was locked by another run, sent again: {what})')
            time.sleep(0.5 + attempt * 0.3)


class _PatientApi:
    def __init__(self, run, email, password):
        self.run = run
        self.api = _unlocked(run, f'sign in {email}', lambda: Api.login(email, password))
        self.token = self.api.token

    def call(self, method, path, data=None):
        def send():
            status, body = self.api.call(method, path, data)
            if status == 500 and _locked(body):
                raise AssertionError(f'{method} {path}: {str(body)[:300]}')
            return status, body
        return _unlocked(self.run, f'{method} {path}', send)


def _role_api(run, role):
    cache = run.__dict__.setdefault('_f2_apis', {})
    if role not in cache:
        u = run.user(role)
        cache[role] = _PatientApi(run, u['email'], u['password'])
    return cache[role]


def _super(run):
    return _role_api(run, 'super')


def _today():
    return datetime.date.today()


def _d(days):
    return (_today() + datetime.timedelta(days=days)).isoformat()


def _fmt(iso):
    d = datetime.date.fromisoformat(iso)
    return f'{d.day} {MON[d.month - 1]} {d.year}'


def _grant(run, label, **extra):
    name = unique(f'E2E {label}')
    return _unlocked(run, f'create {name}', lambda: new_grant(run, name=name, **extra))


def _close(run, gid):
    expect_ok(_super(run).call('PATCH', f'/csr/projects/{gid}/', {'status': 'Closed'}), 200)


def _onboard(run, gid):
    email = f'f2.{uuid.uuid4().hex[:12]}@e2e.test'
    body = expect_ok(_super(run).call('POST', '/csr/clients/', {
        'projectId': gid, 'email': email, 'password': PW, 'firstName': 'Case', 'lastName': 'Funder',
    }), 201)
    row = body['clientUser']
    return {'email': email, 'password': PW, 'portalPath': row['portalPath'],
            'clientUserId': row['id'], 'userId': row['userId']}


def _years(run, cid, ids):
    return expect_ok(_super(run).call('PATCH', f'/csr/clients/{cid}/years/', {'extraProjectIds': ids}), 200)


def _activity(run, gid, title, status='Completed', start=None, end=None, kind='trial', visible=True,
              city='jaipur', location='Sawai Mansingh Stadium', description='', **extra):
    body = {
        'projectId': gid, 'activityTypeId': run.seed['ids'][f'type_{kind}'], 'title': title, 'status': status,
        'date': start, 'startDate': start, 'endDate': end,
        'trialCityId': run.seed['cities'][city] if city else None,
        'location': location, 'visibleToClient': visible, 'description': description, 'deliveryMode': 'Self',
    }
    body.update(extra)
    return expect_ok(_super(run).call('POST', '/csr/activities/', body), 201)


def _report(run, gid, title, visible=True, file_url='', report_type='Quarterly Progress',
            document_date='30 September 2026', file_name=''):
    if title.strip() and file_url.strip():
        return expect_ok(_super(run).call('POST', '/csr/reports/', {
            'projectId': gid, 'title': title, 'reportType': report_type, 'documentDate': document_date,
            'fileUrl': file_url, 'fileName': file_name, 'visibleToClient': visible,
        }), 201)
    # Since 12 Dec 2026 the API refuses a report with no name, or with neither a
    # file nor a link. Rows like that remain from before, so they are written
    # directly; a row that gets its upload next starts the same way.
    out = _shell(run, f"""
from csr.models import CSRReport
r = CSRReport.objects.create(project_id={gid}, title={title!r}, report_type={report_type!r},
    document_date={document_date!r}, file_url={file_url!r}, file_name={file_name!r}, visible_to_client={visible!r})
print('OUT=%d' % r.id)
""")
    m = re.search(r'OUT=(\d+)', out)
    if not m:
        raise AssertionError(f'shell printed no OUT= line:\n{out[-800:]}')
    return {'id': int(m.group(1)), 'title': title}


def _work_order(run, gid):
    return expect_ok(_super(run).call('POST', '/csr/work-orders/', {
        'projectId': gid, 'reference': unique('WO-F2'), 'title': unique('F2 Contract Title'), 'amount': '777000',
    }), 201)


def _deliverable(run, wo_id, title, target=None, done=None, status='Pending', due=None, visible=True):
    return expect_ok(_super(run).call('POST', '/csr/deliverables/', {
        'workOrderId': wo_id, 'title': title, 'targetCount': target, 'completedCount': done,
        'status': status, 'dueDate': due, 'visibleToClient': visible,
    }), 201)


def _athlete(run, gid, name, status='Participated', category='U17', position='Forward', **extra):
    body = {'projectId': gid, 'fullName': name, 'status': status, 'category': category, 'position': position}
    body.update(extra)
    return expect_ok(_super(run).call('POST', '/csr/athletes/', body), 201)


def _png(n):
    w = h = 8
    rgb = bytes([(n * 53) % 256, (n * 97) % 256, (n * 151) % 256])
    raw = b''.join(b'\x00' + rgb * w for _ in range(h))

    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xFFFFFFFF)

    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))




def _upload(api, path, name, data, ctype, field='file'):
    return _unlocked(api.run, f'upload {path}', lambda: _send_file(api, path, name, data, ctype, field))


def _send_file(api, path, name, data, ctype, field):
    boundary = uuid.uuid4().hex
    body = (f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; filename="{name}"\r\n'
            f'Content-Type: {ctype}\r\n\r\n').encode() + data + f'\r\n--{boundary}--\r\n'.encode()
    req = urllib.request.Request(API + path, data=body, method='POST')
    req.add_header('Content-Type', f'multipart/form-data; boundary={boundary}')
    req.add_header('Authorization', f'Bearer {api.token}')
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as e:
        raise AssertionError(f'upload {path} failed: {e.code} {e.read()[:600]}')


_photo_n = iter(range(1, 100000))


def _photos(run, activity_id, count):
    rows = None
    for _ in range(count):
        rows = _upload(_super(run), f'/csr/activities/{activity_id}/photos/', 'field.png', _png(next(_photo_n)), 'image/png')
    return rows


# A PNG rather than a PDF: the portal opens both in a new tab, and headless Chromium can show only the PNG.
def _report_file(run, report_id):
    return _upload(_super(run), f'/csr/reports/{report_id}/file/', 'report.png', _png(11), 'image/png')


def _branding(run, gid):
    rows = expect_ok(_super(run).call('GET', '/csr/branding/'), 200)
    rows = rows if isinstance(rows, list) else rows.get('results', [])
    found = [b for b in rows if b['projectId'] == gid]
    if not found:
        raise AssertionError(f'no branding row for grant {gid}')
    return found[0]


def _logo(run, branding_id):
    return _upload(_super(run), f'/csr/branding/{branding_id}/image/logo/', 'logo.png', _png(7), 'image/png')


def _shell(run, code):
    return django_shell(run.seed, code)


# ---------------------------------------------------------------- browser

def _sign_in(run, u, viewport=(1400, 900), before=None):
    page = run.page(viewport=viewport)
    if before:
        before(page)
    page.goto(FE + u['portalPath'])
    page.get_by_placeholder('Email address').fill(u['email'])
    page.get_by_placeholder('Password').fill(u['password'])
    _submit(run, page, page.get_by_role('button', name='Sign In'))
    page.wait_for_url(lambda url: '/login' not in url, timeout=20000)
    page.wait_for_load_state('networkidle')
    return page


def _submit(run, page, button):
    def press():
        with page.expect_response(lambda r: '/auth/login/' in r.url and r.request.method == 'POST') as got:
            button.click()
        if got.value.status == 500:
            raise AssertionError(got.value.text()[:300])
    _unlocked(run, 'sign-in form', press)


def _alpha_page(run, viewport=(1400, 900), before=None):
    return _sign_in(run, run.user('funder_alpha'), viewport, before)


def _ready(page):
    page.locator('h1.cgrant').wait_for(timeout=20000)
    page.locator('.cloading').first.wait_for(state='detached', timeout=20000)


def _tab(page, prefix):
    page.get_by_role('tab', name=re.compile('^' + re.escape(prefix))).click()
    _selected(page, prefix)


def _selected(page, prefix):
    page.get_by_role('tab', name=re.compile('^' + re.escape(prefix)), selected=True).wait_for()


def _tab_names(page):
    return [t.strip() for t in page.get_by_role('tab').all_text_contents()]


def _panel(page, key):
    return page.locator(f'#cpanel-{key}')


def _texts(loc):
    return [t.strip() for t in loc.all_text_contents()]


def _words(loc):
    """Text as read on screen: text of separate elements is joined with a space."""
    return loc.evaluate(r"""(root) => {
        const runs = [];
        const walk = (el) => {
            let run = '';
            el.childNodes.forEach((n) => {
                if (n.nodeType === 3) { run += n.nodeValue; return; }
                if (n.nodeType !== 1) return;
                runs.push(run); run = ''; walk(n);
            });
            runs.push(run);
        };
        walk(root);
        return runs.map((r) => r.trim()).filter(Boolean).join(' ').replace(/\s+/g, ' ');
    }""")


def _eq(actual, expected, what):
    if actual != expected:
        raise AssertionError(f'{what}: expected {expected!r}, got {actual!r}')


def _has(container, text, what=None):
    if text not in container:
        raise AssertionError(f'{what or "text"}: expected to contain {text!r}, got {container[:600]!r}')


def _lacks(container, text, what=None):
    if text in container:
        raise AssertionError(f'{what or "text"}: did not expect {text!r} in {container[:600]!r}')


def _requests(page, needle):
    seen = []
    page.on('request', lambda r: seen.append(r.url) if needle in r.url else None)
    return seen


class _Hold:
    """Keeps matching requests waiting until release(), so an in-between state can be read."""

    def __init__(self, page, pattern):
        self.waiting, self.open = [], False
        page.route(pattern, lambda route: route.continue_() if self.open else self.waiting.append(route))

    def release(self):
        self.open = True
        for route in self.waiting:
            try:
                route.continue_()
            except PlaywrightError:
                pass  # the page dropped this request itself, e.g. by changing tab


def _refocus(page, advance_ms):
    """Fire the portal's focus re-check as if the tab had been away for advance_ms."""
    page.evaluate("""(ms) => {
        if (!window.__f2RealNow) { window.__f2RealNow = Date.now.bind(Date); window.__f2Off = 0; }
        window.__f2Off += ms;
        Date.now = () => window.__f2RealNow() + window.__f2Off;
        window.dispatchEvent(new Event('focus'));
    }""", advance_ms)


def _api_404(api, path):
    status, body = api.call('GET', path)
    if status != 404 or body != NOT_FOUND:
        raise AssertionError(f'GET {path}: expected 404 {NOT_FOUND}, got {status} {body}')


def _client_api(run, u):
    return _PatientApi(run, u['email'], u['password'])


# =============================================================== C. Funder portal

@auto('F-53')
def portal_header_title_tabs(run):
    g = _grant(run, 'F53 Grant')
    _activity(run, g['id'], unique('F53 Delivered'), 'Completed', '2026-06-10')
    u = _onboard(run, g['id'])
    b = _branding(run, g['id'])
    expect_ok(_super(run).call('PATCH', f'/csr/branding/{b["id"]}/', {'primaryColor': '#1F6F43'}), 200)
    _logo(run, b['id'])
    funder = run.seed['funders']['alpha']

    page = _sign_in(run, u)
    _ready(page)
    bar = page.locator('header.cbar')
    logo = bar.locator('img.cbar-logo')
    logo.wait_for()
    if not page.evaluate('(img) => img.complete && img.naturalWidth > 0', logo.element_handle()):
        raise AssertionError('header logo did not load')
    _eq(bar.locator('.cbar-name').text_content().strip(), funder, 'header name')
    for text in ('Delivered by India Khelo Football', 'Change password', 'Sign out'):
        bar.get_by_text(text, exact=True).wait_for(state='visible')
    eyebrow = page.locator('.ceyebrow').text_content().strip()
    if not re.fullmatch(rf'Programme report for {re.escape(funder)} · Updated \d{{1,2}}:\d{{2}} (am|pm)', eyebrow):
        raise AssertionError(f'eyebrow reads {eyebrow!r}')
    _eq(page.locator('h1.cgrant').text_content().strip(), g['name'], 'h1')
    _eq(page.title(), f'{funder} · CSR Portal', 'tab title')
    _eq(_tab_names(page), ['Overview', 'Activities (1 delivered · 0 upcoming)', 'Athletes (0)', 'Reports (0)',
                           'Deliverables (0)', 'Certificate'], 'tabs')
    _selected(page, 'Overview')
    run.step('Header: logo, funder name, IKF mark, Change password, Sign out; eyebrow, h1, title, six tabs, Overview selected', page)


@auto('F-54')
def tabs_hash_and_keys(run):
    page = _alpha_page(run)
    _ready(page)
    _tab(page, 'Reports')
    if not page.url.endswith('/client#reports'):
        raise AssertionError(f'url after Reports: {page.url}')
    page.reload()
    _ready(page)
    _selected(page, 'Reports')
    if not page.url.endswith('/client#reports'):
        raise AssertionError(f'url after reload: {page.url}')
    run.step('Reports kept in the hash and still selected after reload', page)
    page.go_back()
    _selected(page, 'Overview')
    run.step('Browser Back returns to the Overview tab', page)

    page.get_by_role('tab', name='Overview').focus()
    for key, want, frag in (('ArrowRight', 'Activities', 'activities'), ('ArrowLeft', 'Overview', 'project'),
                            ('ArrowLeft', 'Certificate', 'certificate'), ('ArrowRight', 'Overview', 'project'),
                            ('End', 'Certificate', 'certificate'), ('Home', 'Overview', 'project')):
        page.keyboard.press(key)
        _selected(page, want)
        if not page.url.endswith('#' + frag):
            raise AssertionError(f'after {key}: url {page.url}')
        focused = page.evaluate('document.activeElement && document.activeElement.textContent')
        if not focused.startswith(want):
            raise AssertionError(f'after {key}: focus is on {focused!r}')
    run.step('ArrowRight/ArrowLeft wrap, Home and End move selection and focus', page)

    page.goto(FE + '/client#foo')
    page.reload()
    _ready(page)
    _selected(page, 'Overview')
    run.step('Unknown hash #foo opens Overview', page)


@auto('F-55')
def overview_grant_statement(run):
    funder = run.seed['funders']['alpha']
    note = unique('F55 internal operator note')
    g = _grant(run, 'F55 Running', cities=('jaipur', 'ajmer'), sanctionedAmount='921000',
               fundsReceivedOn='2026-05-15', description=note)
    _activity(run, g['id'], unique('F55 Done'), 'Completed', '2026-06-10')
    u = _onboard(run, g['id'])
    page = _sign_in(run, u)
    _ready(page)
    state = page.locator('.cstate')
    _eq(state.locator('.cstate-k').text_content().strip(), 'Grant', 'label')
    _eq(state.locator('.cstate-amt').text_content().strip(), '₹9,21,000', 'amount')
    _eq(' '.join(state.locator('.cstate-who').text_content().split()),
        f'Funded by {funder}, delivered by India Khelo Football in Ajmer, Jaipur.', 'who line')
    start = datetime.date(2026, 4, 1)
    day = (_today() - start).days + 1
    facts = dict(zip(_texts(state.locator('dt')), _texts(state.locator('dd'))))
    _eq(facts, {'Period': '1 Apr 2026 – 31 Mar 2027', 'Progress': f'Day {day} of 365',
                'Funds received': '15 May 2026', 'Status': 'Active'}, 'facts')
    assert_no_text(page, note)
    run.step('Running grant: amount, who/where line with two cities, Period, Progress, Funds received, Status', page)
    cities = expect_ok(_client_api(run, u).call('GET', '/client/project/'), 200)[0]['cities']
    _eq(cities, [{'name': 'Ajmer', 'state': 'Rajasthan'}, {'name': 'Jaipur', 'state': 'Rajasthan'}],
        'API cities (only the grant\'s own)')

    ended = _grant(run, 'F55 Ended', cities=('jaipur',), financialYear='2025-26',
                   startDate='2025-04-01', endDate='2026-03-31')
    _close(run, ended['id'])
    u2 = _onboard(run, ended['id'])
    page2 = _sign_in(run, u2)
    _ready(page2)
    state2 = page2.locator('.cstate')
    _eq(' '.join(state2.locator('.cstate-who').text_content().split()),
        f'Funded by {funder}, delivered by India Khelo Football in Jaipur, Rajasthan.', 'one-city line')
    facts2 = dict(zip(_texts(state2.locator('dt')), _texts(state2.locator('dd'))))
    _eq(facts2, {'Period': '1 Apr 2025 – 31 Mar 2026', 'Duration': '12 months', 'Status': 'Closed'}, 'ended facts')
    run.step('Ended, closed grant: one city with state, Duration instead of Progress, no Funds received', page2)

    bare = _grant(run, 'F55 Undated', cities=(), projectRefId=run.seed['ids']['project_no_trials'],
                  startDate=None, endDate=None)
    u3 = _onboard(run, bare['id'])
    page3 = _sign_in(run, u3)
    _ready(page3)
    state3 = page3.locator('.cstate')
    _eq(' '.join(state3.locator('.cstate-who').text_content().split()),
        f'Funded by {funder}, delivered by India Khelo Football.', 'no-city line')
    facts3 = dict(zip(_texts(state3.locator('dt')), _texts(state3.locator('dd'))))
    _eq(facts3, {'Period': 'Not set', 'Status': 'Active'}, 'undated facts')
    run.step('No cities: no "in ..." part; no dates: Period "Not set"', page3)


@auto('F-56')
def overview_delivered_targets(run):
    g = _grant(run, 'F56 Grant')
    wo = _work_order(run, g['id'])
    a = _deliverable(run, wo['id'], unique('F56 Players trained'), 300, 318, 'Completed')
    b = _deliverable(run, wo['id'], unique('F56 Coaches certified'), 50, 20, 'In Progress')
    c = _deliverable(run, wo['id'], unique('F56 Grounds built'), 10, 0, 'Pending')
    d = _deliverable(run, wo['id'], unique('F56 Kits handed over'), 5, None, 'Pending')
    u = _onboard(run, g['id'])
    page = _sign_in(run, u)
    _ready(page)

    def tile(item):
        return page.locator('li.cout').filter(has=page.locator('.cout-t', has_text=item['title']))

    for item, fig, tag, pct in ((a, '318', 'Target met', '100'), (b, '20', '40% of target', '40'),
                                (c, '0', 'Not started', '0')):
        t = tile(item)
        _eq(t.locator('.cout-n').text_content().strip(), fig, f'{item["title"]} figure')
        _eq(t.locator('.cout-m span').first.text_content().strip(), f'Target {item["targetCount"]}', 'target')
        _eq(t.locator('.ctag').text_content().strip(), tag, f'{item["title"]} tag')
        _eq(t.get_by_role('progressbar').get_attribute('aria-valuenow'), pct, f'{item["title"]} bar')
    if page.get_by_text(re.compile('exceeded', re.I)).count():
        raise AssertionError('"exceeded" shown')
    miss = page.locator('li.cmiss').filter(has_text=d['title'])
    _eq(miss.locator('.cmiss-s').text_content().strip(), 'Target 5', 'missed target')
    _eq(miss.locator('.ctag').text_content().strip(), 'No result recorded yet', 'missed tag')
    if page.locator('li.cout').filter(has_text=d['title']).count():
        raise AssertionError('no-result deliverable drawn as a tile')
    assert_no_text(page, '338')
    run.step('Tiles: 318 Target met (bar full), 20 at 40%, 0 Not started; no-result listed apart; no total', page)


@auto('F-57')
def overview_all_missed_not_delivered(run):
    g = _grant(run, 'F57 Grant')
    wo = _work_order(run, g['id'])
    got = _deliverable(run, wo['id'], unique('F57 Sessions run'), 40, 40, 'Completed')
    m1 = _deliverable(run, wo['id'], unique('F57 Camps held'), 6, None, 'Not Delivered')
    m2 = _deliverable(run, wo['id'], unique('F57 Scholarships'), 3, None, 'Not Delivered')
    _close(run, g['id'])
    u = _onboard(run, g['id'])
    page = _sign_in(run, u)
    _ready(page)
    section = page.locator('section[aria-labelledby="cp-delivered"]')
    sub = section.locator('h3.csub')
    _eq(sub.text_content().strip(), 'Not delivered', 'sub-heading')
    rows = section.locator('ul.cmisses > li')
    _eq(rows.count(), 2, 'missed rows')
    for item, target in ((m1, 'Target 6'), (m2, 'Target 3')):
        row = rows.filter(has_text=item['title'])
        _eq(row.locator('.cmiss-s').text_content().strip(), target, 'row target')
        _eq(row.locator('.ctag').count(), 0, 'per-row tag')
    if page.evaluate('''() => { const h = document.querySelector('section[aria-labelledby="cp-delivered"] h3.csub');
        const ul = document.querySelector('section[aria-labelledby="cp-delivered"] ul.cmisses');
        return !!(h.compareDocumentPosition(ul) & Node.DOCUMENT_POSITION_FOLLOWING); }''') is not True:
        raise AssertionError('"Not delivered" is not above the list')
    assert_no_text(page, 'No result recorded yet')
    section.locator('li.cout').filter(has_text=got['title']).wait_for()
    run.step('Closed grant, all missed targets Not Delivered: one "Not delivered" heading, rows without tags', page)


@auto('F-58')
def overview_no_deliverables_sentences(run):
    open_tail = ' The targets this grant commits to will be set out here, each against what has been delivered.'
    cases = []
    one = _grant(run, 'F58 Open One')
    _activity(run, one['id'], unique('F58 One'), 'Completed', '2026-06-10')
    cases.append((one, '1 activity has taken place so far.' + open_tail))
    two = _grant(run, 'F58 Open Two')
    for _ in range(2):
        _activity(run, two['id'], unique('F58 Two'), 'Completed', '2026-06-10')
    cases.append((two, '2 activities have taken place so far.' + open_tail))
    closed_n = _grant(run, 'F58 Closed Two')
    for _ in range(2):
        _activity(run, closed_n['id'], unique('F58 Closed'), 'Completed', '2026-06-10')
    _close(run, closed_n['id'])
    cases.append((closed_n, '2 activities took place under this grant.'))
    closed_0 = _grant(run, 'F58 Closed None')
    _close(run, closed_0['id'])
    cases.append((closed_0, 'This grant has closed. Nothing was recorded against it.'))
    open_0 = _grant(run, 'F58 Open None')
    cases.append((open_0, 'Nothing has been recorded against this grant yet. '
                          'Activities and delivery progress appear here as they happen.'))
    for g, sentence in cases:
        page = _sign_in(run, _onboard(run, g['id']))
        _ready(page)
        lede = page.locator('section[aria-labelledby="cp-delivered"] p.clede').text_content().strip()
        _eq(lede, sentence, g['name'])
        run.step(f'{g["name"]}: "{sentence[:60]}..."', page)


@auto('F-59')
def overview_where_and_when(run):
    g = _grant(run, 'F59 Grant', cities=('jaipur', 'ajmer'))
    _activity(run, g['id'], unique('F59 June Jaipur'), 'Completed', '2026-06-10', city='jaipur')
    _activity(run, g['id'], unique('F59 Aug Jaipur'), 'Completed', '2026-08-05', city='jaipur')
    _activity(run, g['id'], unique('F59 Aug Ajmer'), 'Completed', '2026-08-20', city='ajmer')
    _activity(run, g['id'], unique('F59 Planned Ajmer'), 'Planned', '2027-01-15', city='ajmer')
    u = _onboard(run, g['id'])
    page = _sign_in(run, u)
    _ready(page)
    page.get_by_role('heading', name='Where and when').wait_for()
    months = page.get_by_role('list', name='Activities by month').locator('li')
    got = [f'{m.locator(".cmo-m").text_content()} {m.locator(".cmo-c").text_content()}' for m in months.all()]
    _eq(got, ['Jun 2026 1 held', 'Aug 2026 2 held', 'Jan 2027 Ahead', 'Feb 2027 Ahead', 'Mar 2027 Ahead'],
        'months (planned Jan activity not counted)')
    places = page.get_by_role('list', name='Places reached').locator('li')
    got = [(p.locator('.cplace-n').text_content(), p.locator('.cplace-s').text_content()) for p in places.all()]
    _eq(got, [('Jaipur', '2 activities · latest 5 Aug 2026'), ('Ajmer', '1 activity · latest 20 Aug 2026')], 'places')
    run.step('Where and when: only months with activity or ahead; places most visited first', page)
    months.filter(has_text='Aug 2026').get_by_role('button').click()
    _selected(page, 'Activities')
    showing = page.locator('.cacts-showing')
    _eq(_words(showing), 'August 2026 2 activities Show all months', 'month view')
    run.step('Clicking Aug 2026 opens Activities filtered to August 2026', page)

    ended = _grant(run, 'F59 Ended Empty', financialYear='2025-26', startDate='2025-04-01', endDate='2026-03-31')
    page2 = _sign_in(run, _onboard(run, ended['id']))
    _ready(page2)
    _eq(page2.get_by_role('heading', name='Where and when').count(), 0, 'section on a grant with nothing dated')
    run.step('Ended grant with no activity: no "Where and when" section', page2)


def _field_section(page):
    return page.locator('section[aria-labelledby="cp-field"]')


@auto('F-60')
def overview_field_photos(run):
    g = _grant(run, 'F60 Grant')
    plan = [('2026-04-10', 1), ('2026-05-10', 1), ('2026-06-10', 1), ('2026-07-10', 1),
            ('2026-08-10', 7), ('2026-09-10', 1), ('2026-10-10', 1), ('2026-11-10', 2)]
    acts = []
    for day, n in plan:
        a = _activity(run, g['id'], unique(f'F60 {day}'), 'Completed', day)
        a['photoRows'] = _photos(run, a['id'], n)
        acts.append(a)
    hidden = _activity(run, g['id'], unique('F60 Hidden'), 'Completed', '2026-11-20', visible=False)
    _photos(run, hidden['id'], 1)
    planned = _activity(run, g['id'], unique('F60 Planned'), 'Planned', _d(20))
    _photos(run, planned['id'], 1)
    broken = acts[7]['photoRows'][1]['id']
    u = _onboard(run, g['id'])

    def fail_one(page):
        page.route(re.compile(rf'/api/client/activities/{acts[7]["id"]}/photos/{broken}/'),
                   lambda route: route.fulfill(status=500, body='no'))

    page = _sign_in(run, u, before=fail_one)
    _ready(page)
    sec = _field_section(page)
    sec.get_by_role('heading', name='From the field').wait_for()
    sec.locator('img').first.wait_for()
    page.wait_for_function('''() => document.querySelectorAll('section[aria-labelledby="cp-field"] img').length >= 9''')
    page.wait_for_timeout(800)
    _eq(_texts(sec.locator('h3.csub')), ['June 2026', 'July 2026', 'August 2026', 'September 2026',
                                         'October 2026', 'November 2026'], 'month headings')
    for a, (day, n) in zip(acts, plan):
        group = sec.locator('.cfield-a').filter(has=page.locator('.cfield-t', has_text=a['title']))
        if day < '2026-06-01':
            _eq(group.count(), 0, f'{a["title"]} (older than the 6 latest)')
            continue
        _eq(group.locator('.cfield-s').text_content().strip(), f'{_fmt(day)} · {n} photos', 'group line')
        shown = 1 if a is acts[7] else min(n, 4)
        alts = [i.get_attribute('alt') for i in group.locator('ul.cgrid img').all()]
        _eq(alts, [f'{a["title"]}, {k} of {n}' for k in range(1, shown + 1)], f'{a["title"]} photos')
    _eq(sec.locator('img').count(), sec.locator('ul.cgrid img').count(), 'images outside the month grids')
    for t in (hidden['title'], planned['title']):
        _eq(sec.get_by_text(t).count(), 0, f'{t} in From the field')
    run.step('Six latest activities with photos, max 4 each, by month oldest first; failed photo left out', page)
    api = _client_api(run, u)
    listed = {a['id']: a for a in expect_ok(api.call('GET', '/client/activities/'), 200)}
    _eq(hidden['id'] in listed, False, 'hidden activity in funder list')
    _eq(listed[planned['id']]['photos'], [], 'planned activity photos in funder list')

    seven = acts[4]
    sec.get_by_role('button', name='See all 7 photos').click()
    _selected(page, 'Activities')
    card = _panel(page, 'activities').locator('li.cact').filter(has_text=seven['title'])
    page.wait_for_function('(t) => [...document.querySelectorAll("li.cact")].some(li => li.textContent.includes(t) && li.querySelectorAll("img").length === 7)', arg=seven['title'])
    card.get_by_role('button', name='Show fewer photos').wait_for()
    run.step('"See all 7 photos" opens Activities with that card expanded to 7 photos', page)
    _tab(page, 'Overview')
    _field_section(page).get_by_role('button', name='All activities (8 delivered · 1 upcoming)').click()
    _selected(page, 'Activities')
    run.step('"All activities (8 delivered · 1 upcoming)" opens the Activities tab', page)


@auto('F-61')
def overview_field_without_photos(run):
    g = _grant(run, 'F61 Grant')
    spans = [('2026-05-04', '2026-05-06'), ('2026-06-01', '2026-06-03'), ('2026-08-01', '2026-08-03'),
             ('2026-09-14', '2026-09-16')]
    acts = [_activity(run, g['id'], unique('F61 Activity'), 'Completed', s, e, kind=k)
            for (s, e), k in zip(spans, ('trial', 'workshop', 'trial', 'workshop'))]
    page = _sign_in(run, _onboard(run, g['id']))
    _ready(page)
    sec = _field_section(page)
    sec.get_by_role('heading', name='From the field').wait_for()
    items = sec.locator('li.citem')
    got = [(i.locator('.citem-t').text_content(), i.locator('.citem-s').text_content()) for i in items.all()]
    want = [(acts[i]['title'], f'{k} · Jaipur, Sawai Mansingh Stadium · {_fmt(spans[i][0])} – {_fmt(spans[i][1])}')
            for i, k in ((3, 'Workshop'), (2, 'Trial'), (1, 'Workshop'))]
    _eq(got, want, 'three latest delivered')
    _eq(sec.locator('img').count(), 0, 'photos')
    sec.get_by_role('button', name='All activities (4 delivered · 0 upcoming)').wait_for()
    run.step('No photos: three latest delivered as title + type · place · date range; All activities button', page)

    few = _grant(run, 'F61 Few')
    for s, e in spans[:2]:
        _activity(run, few['id'], unique('F61 Few'), 'Completed', s, e)
    page2 = _sign_in(run, _onboard(run, few['id']))
    _ready(page2)
    _field_section(page2).locator('li.citem').nth(1).wait_for()
    _eq(_field_section(page2).get_by_role('button', name=re.compile('^All activities')).count(), 0,
        'All activities button with nothing more to show')
    run.step('Two activities, both shown: no "All activities" button', page2)


@auto('F-62')
def overview_latest_reports_footer(run):
    g = _grant(run, 'F62 Grant')
    url = 'https://example.org/f62.pdf'
    _report(run, g['id'], unique('F62 September'), file_url=url, document_date='30 September 2026')
    oct_ = _report(run, g['id'], unique('F62 October'), file_url=url, document_date='31 October 2026')
    _report(run, g['id'], '', file_url=url, document_date='November 2026', report_type='Field Notes')
    _report(run, g['id'], unique('F62 Year'), file_url=url, document_date='FY 2025-26')
    _report(run, g['id'], '', file_url=url, document_date='', report_type='Photo Log', file_name='f62-notes.pdf')
    page = _sign_in(run, _onboard(run, g['id']))
    _ready(page)
    sec = page.locator('section[aria-labelledby="cp-reports"]')
    sec.get_by_role('heading', name='Latest reports').wait_for()
    items = sec.locator('li.citem')
    got = [(i.locator('.citem-t').text_content(), (i.locator('.citem-s').text_content() if i.locator('.citem-s').count() else ''))
           for i in items.all()]
    _eq(got, [('f62-notes.pdf', 'Photo Log'), ('Report', 'Field Notes · November 2026'),
              (oct_['title'], 'Quarterly Progress · 31 October 2026')], 'three latest reports')
    for name in ('f62-notes.pdf', 'Report', oct_['title']):
        link = sec.get_by_role('link', name=f'Open {name}')
        _eq(link.text_content().strip(), 'Open', 'open link')
        _eq(link.get_attribute('href'), url, 'open href')
    footer = page.locator('footer.csign')
    _has(footer.text_content(), 'Delivered by India Khelo Football', 'footer')
    _has(footer.text_content(), f'Prepared for {run.seed["funders"]["alpha"]}', 'footer')
    run.step('Latest reports: 3 most recent by document date (else upload date); footer', page)
    sec.get_by_role('button', name='All 5 reports').click()
    _selected(page, 'Reports (5)')
    run.step('"All 5 reports" opens the Reports tab', page)


def _visibility_grant(run, label):
    g = _grant(run, label, cities=('jaipur', 'ajmer'))
    ids = {
        'C1': _activity(run, g['id'], unique(f'{label} C1 Completed'), 'Completed', '2026-06-10'),
        'C2': _activity(run, g['id'], unique(f'{label} C2 Hidden'), 'Completed', '2026-06-12', kind='workshop', visible=False),
        'P1': _activity(run, g['id'], unique(f'{label} P1 Future'), 'Planned', _d(20), city='ajmer'),
        'P2': _activity(run, g['id'], unique(f'{label} P2 Overdue'), 'Planned', _d(-10), kind='training'),
        'X1': _activity(run, g['id'], unique(f'{label} X1 Cancelled'), 'Cancelled', '2026-07-01', kind='workshop'),
    }
    return g, ids


def _act_card(page, title):
    return _panel(page, 'activities').locator('li.cact').filter(has=page.locator('.cact-t', has_text=title))


@auto('F-63')
def activities_only_switched_on(run):
    g, a = _visibility_grant(run, 'F63')
    u = _onboard(run, g['id'])
    page = _sign_in(run, u)
    _ready(page)
    _tab(page, 'Activities (1 delivered · 1 upcoming)')
    panel = _panel(page, 'activities')
    _eq(_texts(panel.locator('h2.csec')), ['Upcoming', 'Delivered'], 'sections')
    _eq(_act_card(page, a['P1']['title']).locator('.cpill').text_content(), 'Planned', 'P1 pill')
    _eq(_act_card(page, a['C1']['title']).locator('.cpill').count(), 0, 'C1 pill')
    for k in ('C2', 'P2', 'X1'):
        _eq(panel.get_by_text(a[k]['title']).count(), 0, f'{k} shown')
    _eq(' '.join(panel.locator('.cacts-sum').text_content().split()),
        '1 activity delivered, 1 upcoming · April 2026 to March 2027 · Ajmer, Jaipur', 'summary')
    run.step('Upcoming P1 (Planned) then Delivered C1; hidden, overdue and cancelled absent', page)
    listed = {x['id'] for x in expect_ok(_client_api(run, u).call('GET', '/client/activities/'), 200)}
    _eq(listed, {a['C1']['id'], a['P1']['id']}, 'API /client/activities/')
    run.step('API returns only C1 and P1')


@auto('F-64')
def activities_switch_on(run):
    g, a = _visibility_grant(run, 'F64')
    for k in ('P2', 'X1'):
        _photos(run, a[k]['id'], 1)
    u = _onboard(run, g['id'])
    staff = run.page('admin', path=f'/csr/projects/{g["id"]}/edit')
    switch = staff.get_by_role('switch', name='Show cancelled and overdue activities to the funder')
    switch.wait_for()
    if switch.is_checked():
        raise AssertionError('switch already on for a new grant')
    switch.check()
    staff.get_by_role('button', name='Save', exact=True).click()
    staff.wait_for_url(lambda url: '/edit' not in url, timeout=20000)
    run.step('Admin ticks "Show cancelled and overdue activities to the funder" and saves', staff)
    _eq(expect_ok(_super(run).call('GET', f'/csr/projects/{g["id"]}/'), 200)['showHeldBackToFunder'], True, 'stored switch')

    page = _sign_in(run, u)
    _ready(page)
    _tab(page, 'Activities (1 delivered · 1 upcoming · 1 awaiting update · 1 cancelled)')
    panel = _panel(page, 'activities')
    _eq(_texts(panel.locator('h2.csec')), ['Upcoming', 'Awaiting update', 'Delivered', 'Cancelled'], 'sections')
    sec = lambda name: panel.locator('section.cacts').filter(has=page.get_by_role('heading', name=name))  # noqa: E731
    _eq(_texts(sec('Awaiting update').locator('.cact-t')), [a['P2']['title']], 'awaiting')
    _eq(_texts(sec('Cancelled').locator('.cact-t')), [a['X1']['title']], 'cancelled')
    _eq(_act_card(page, a['P2']['title']).locator('.cpill').text_content(), 'Planned', 'P2 pill')
    _eq(_act_card(page, a['X1']['title']).locator('.cpill').text_content(), 'Cancelled', 'X1 pill')
    _eq(panel.get_by_text(a['C2']['title']).count(), 0, 'C2 shown')
    for k in ('P2', 'X1'):
        _eq(_act_card(page, a[k]['title']).locator('img').count(), 0, f'{k} photos')
    run.step('Switch on: Upcoming, Awaiting update, Delivered, Cancelled; hidden C2 still absent; no photos', page)
    listed = {x['id']: x for x in expect_ok(_client_api(run, u).call('GET', '/client/activities/'), 200)}
    _eq(set(listed), {a[k]['id'] for k in ('C1', 'P1', 'P2', 'X1')}, 'API list')
    _eq([listed[a[k]['id']]['photos'] for k in ('P2', 'X1')], [[], []], 'API photos for P2/X1')


@auto('F-65')
def activities_empty(run):
    for label, closed, text in (
        ('F65 Open', False, 'Nothing published yet. Trials, workshops and training sessions under this grant '
                            'appear here, both those coming up and those delivered.'),
        ('F65 Closed', True, 'No activities were published under this grant.'),
    ):
        g = _grant(run, label)
        if closed:
            _close(run, g['id'])
        page = _sign_in(run, _onboard(run, g['id']))
        _ready(page)
        _tab(page, 'Activities (0 delivered · 0 upcoming)')
        _eq(_panel(page, 'activities').locator('.cempty').text_content().strip(), text, label)
        run.step(f'{label}: empty Activities text', page)


@auto('F-66')
def activities_order_month_kind(run):
    g = _grant(run, 'F66 Grant')
    jun = _activity(run, g['id'], unique('F66 June Trial'), 'Completed', '2026-06-10')
    aug_t = _activity(run, g['id'], unique('F66 Aug Trial'), 'Completed', '2026-08-05')
    aug_w = _activity(run, g['id'], unique('F66 Aug Workshop'), 'Completed', '2026-08-20', kind='workshop')
    _activity(run, g['id'], unique('F66 Sep-Oct Workshop'), 'Completed', '2026-09-15', '2026-10-20', kind='workshop')
    page = _sign_in(run, _onboard(run, g['id']))
    _ready(page)
    _tab(page, 'Activities')
    panel = _panel(page, 'activities')
    _eq(panel.get_by_role('button', name='Newest first').get_attribute('aria-pressed'), 'true', 'default order')
    first_newest = panel.locator('.cact-t').first.text_content()
    if 'Sep-Oct' not in first_newest:
        raise AssertionError(f'newest first card: {first_newest}')
    panel.get_by_role('button', name='Oldest first').click()
    page.reload()
    _ready(page)
    _selected(page, 'Activities')
    _eq(panel.get_by_role('button', name='Oldest first').get_attribute('aria-pressed'), 'true', 'order after reload')
    _eq(panel.locator('.cact-t').first.text_content(), jun['title'], 'oldest first card')
    run.step('"Oldest first" remembered across reload (default was Newest first)', page)

    months = panel.get_by_role('group', name='Month')
    btns = months.get_by_role('button')
    _eq(btns.first.text_content(), 'All4', 'All button')
    labels = {b.text_content(): b.is_disabled() for b in btns.all()[1:]}
    for want, disabled in (('Apr 2026None', True), ('Jun 20261', False), ('Aug 20262', False),
                           ('Sep 20261', False), ('Oct 20261 ongoing', False), ('Mar 2027None', True)):
        if labels.get(want) is not disabled:
            raise AssertionError(f'month button {want!r} (disabled={disabled}) not found in {labels}')
    run.step('Month buttons: All4, counts, None disabled, "1 ongoing" for running work', page)
    months.get_by_role('button', name=re.compile('^Aug 2026')).click()
    _eq(_words(panel.locator('.cacts-showing')),
        'August 2026 2 activities Show all months', 'picked month')
    kinds = panel.get_by_role('group', name='Kind of activity')
    _eq(_texts(kinds.get_by_role('button')), ['All kinds', 'Trial', 'Workshop'], 'kinds')
    kinds.get_by_role('button', name='Workshop').click()
    _eq(_texts(panel.locator('.cact-t')), [aug_w['title']], 'August workshops')
    run.step('August 2026 picked, then kind Workshop', page)

    expect_ok(_super(run).call('PATCH', f'/csr/activities/{aug_w["id"]}/', {'visibleToClient': False}), 200)
    _refocus(page, 31000)
    nothing = panel.locator('.cacts-none')
    nothing.wait_for()
    _eq(_words(nothing), 'Nothing of this kind in August 2026. Show everything', 'empty combination')
    run.step('Workshop hidden by staff, page re-checked: "Nothing of this kind in August 2026."', page)
    nothing.get_by_role('button', name='Show everything').click()
    _eq(panel.locator('.cacts-showing').count(), 0, 'month after Show everything')
    _eq(panel.locator('.cact-t').count(), 3, 'cards after Show everything')
    months.get_by_role('button', name=re.compile('^Jun 2026')).click()
    _eq(panel.get_by_role('group', name='Kind of activity').count(), 0, 'kind filter with one kind')
    panel.get_by_role('button', name='Show all months').click()
    _eq(panel.locator('.cact-t').count(), 3, 'cards after Show all months')
    _eq(aug_t['title'] in _texts(panel.locator('.cact-t')), True, 'Aug trial listed')
    run.step('"Show everything" and "Show all months" restore the list; one kind in June hides the kind filter', page)


@auto('F-67')
def activity_card_content(run):
    g = _grant(run, 'F67 Grant')
    desc = ('The coaching block ran through the monsoon with three sessions a week for every age group, '
            'and the coaches kept a shared log of attendance, drills and match minutes for each player. '
            'The full write-up is at https://example.org/reports/f67?utm=x for anyone who wants the detail, '
            'together with the session plans and the end of block assessment sheets.')
    partner = unique('F67 Academy')
    vn = expect_ok(_super(run).call('POST', '/config/', {'category': 'vendor_name', 'value': partner}), 201)
    expect_ok(_super(run).call('POST', '/csr/partner-records/', {
        'vendorNameId': vn['id'], 'partnerCategoryId': run.seed['ids']['partner_category']}), 201)
    span = _activity(run, g['id'], unique('F67 Monsoon Coaching Block'), 'Completed', '2026-06-05', '2026-08-20',
                     kind='workshop', description=desc, deliveryMode='Partner', partnerId=vn['id'])
    undated = _activity(run, g['id'], unique('F67 Undated Session'), 'Completed', None, city=None, location='')
    u = _onboard(run, g['id'])
    page = _sign_in(run, u)
    _ready(page)
    _tab(page, 'Activities')
    page.get_by_role('button', name='Oldest first').click()
    card = _act_card(page, span['title'])
    _eq(card.locator('.cact-day').text_content(), 'Jun–Aug', 'date block top')
    _eq(card.locator('.cact-mon').text_content(), '2026', 'date block bottom')
    _eq(card.locator('.ctype').text_content(), 'Workshop', 'type')
    _eq(card.locator('.cact-place').text_content(), 'Jaipur, Sawai Mansingh Stadium', 'place')
    _eq(card.locator('.cact-runs').text_content(), 'Runs 3 months', 'runs')
    text = card.locator('.cact-text')
    if 'cclamp' not in (text.get_attribute('class') or ''):
        raise AssertionError('description not clamped')
    link = text.get_by_role('link')
    _eq(link.text_content(), 'example.org/reports/f67', 'link label')
    _eq(link.get_attribute('target'), '_blank', 'link target')
    card.get_by_role('button', name='Read more').click()
    card.get_by_role('button', name='Show less').wait_for()
    if 'cclamp' in (text.get_attribute('class') or ''):
        raise AssertionError('still clamped after Read more')
    run.step('Card: Jun–Aug 2026 block, type, place, "Runs 3 months", link, Read more -> Show less', page)
    card.get_by_role('button', name='Show less').click()
    card.get_by_role('button', name='Read more').wait_for()
    _eq(_act_card(page, undated['title']).locator('.cact-mon').text_content(), 'No date', 'undated block')
    panel = _panel(page, 'activities')
    rails = [(m.locator('.cmonth-h').text_content(), m.locator('.cmonth-c').text_content(),
              _words(m.locator('.ccont')) if m.locator('.ccont').count() else '')
             for m in panel.locator('.cmonth').all()]
    _eq(rails[:3], [('June 2026', '1 activity', ''), ('July 2026', 'Ongoing', f'Continuing {span["title"]}'),
                    ('August 2026', 'Ongoing', f'Continuing {span["title"]}')], 'month rails')
    body = panel.text_content()
    for word in (partner, 'Delivered by', 'Self', 'Partner', 'partner'):
        _lacks(body, word, 'activities panel')
    run.step('Month rail with "Ongoing" and "Continuing"; undated card "No date"; no delivery mode or partner', page)
    row = next(x for x in expect_ok(_client_api(run, u).call('GET', '/client/activities/'), 200) if x['id'] == span['id'])
    for key in row:
        if 'partner' in key.lower() or 'delivery' in key.lower():
            raise AssertionError(f'funder API carries {key}')
    _lacks(json.dumps(row), partner, 'funder API row')


@auto('F-68')
def activity_card_photos(run):
    g = _grant(run, 'F68 Grant')
    three = _activity(run, g['id'], unique('F68 Three Photos'), 'Completed', '2026-06-10')
    _photos(run, three['id'], 3)
    eight = _activity(run, g['id'], unique('F68 Eight Photos'), 'Completed', '2026-07-10')
    _photos(run, eight['id'], 8)
    planned = _activity(run, g['id'], unique('F68 Planned'), 'Planned', _d(20))
    ppid = _photos(run, planned['id'], 1)[0]['id']
    u = _onboard(run, g['id'])
    planned_reqs = []
    page = _sign_in(run, u, before=lambda p: planned_reqs.append(
        _requests(p, f'/api/client/activities/{planned["id"]}/photos')))
    hold = _Hold(page, re.compile(rf'/api/client/activities/{three["id"]}/photos/'))
    _ready(page)
    _tab(page, 'Activities')
    card3 = _act_card(page, three['title'])
    card3.get_by_text('Loading photos…').wait_for()
    run.step('"Loading photos…" while the photos are fetched', page)
    hold.release()
    card3.locator('img').nth(2).wait_for()
    _eq([i.get_attribute('alt') for i in card3.locator('img').all()],
        [f'{three["title"]}, {k} of 3' for k in (1, 2, 3)], 'three photos')
    _eq(card3.get_by_role('button', name=re.compile('See all')).count(), 0, 'See all on a 3-photo card')
    for a in card3.locator('ul.cgallery a').all():
        _eq(a.get_attribute('target'), '_blank', 'photo link target')
    card8 = _act_card(page, eight['title'])
    card8.locator('img').nth(3).wait_for()
    _eq(card8.locator('img').count(), 4, '8-photo card first')
    card8.get_by_role('button', name='See all 8 photos').click()
    page.wait_for_function('(t) => [...document.querySelectorAll("li.cact")].some(li => li.textContent.includes(t) && li.querySelectorAll("img").length === 8)', arg=eight['title'])
    _eq([i.get_attribute('alt') for i in card8.locator('img').all()],
        [f'{eight["title"]}, {k} of 8' for k in range(1, 9)], 'eight photos')
    run.step('8-photo card: 4, then all 8 after "See all 8 photos"', page)
    card8.get_by_role('button', name='Show fewer photos').click()
    page.wait_for_function('(t) => [...document.querySelectorAll("li.cact")].some(li => li.textContent.includes(t) && li.querySelectorAll("img").length === 4)', arg=eight['title'])
    _eq(_act_card(page, planned['title']).locator('img').count(), 0, 'planned card photos')
    _eq(planned_reqs[0], [], 'photo requests for the planned activity')
    run.step('"Show fewer photos" back to 4; planned activity: no photos, no photo request', page)
    _api_404(_client_api(run, u), f'/client/activities/{planned["id"]}/photos/{ppid}/')


ATHLETE_STATUSES = ['Shortlisted'] * 5 + ['Scholarship Awarded'] * 2 + ['National Finals'] + ['Participated'] * 22


@auto('F-69')
def athletes_tab(run):
    g = _grant(run, 'F69 Grant')
    tag = uuid.uuid4().hex[:5]
    for i, st in enumerate(ATHLETE_STATUSES):
        _athlete(run, g['id'], f'F69 Player {tag} {i:02d}', st, 'U17' if i % 2 == 0 else 'U19',
                 '' if i == 0 else 'Midfielder', dob='2010-05-0%d' % (1 + i % 9), city='Bhilwara')
    u = _onboard(run, g['id'])
    page = _sign_in(run, u)
    _ready(page)
    _tab(page, 'Athletes (30)')
    panel = _panel(page, 'athletes')
    _eq(panel.locator('h2.ctitle').text_content(), 'Athletes Scouted (30)', 'heading')
    _eq(panel.locator('.chead .crow-s').text_content(), '30 athletes · 5 shortlisted · U17 15 · U19 15', 'summary')
    _eq(panel.get_by_role('searchbox').get_attribute('placeholder'), 'Search by name, position, category, status…', 'placeholder')
    pills = panel.get_by_role('group', name='Filter by status').get_by_role('button')
    _eq(_texts(pills), ['Shortlisted (5)', 'All (30)', 'Participated (22)', 'Scholarship Awarded (2)',
                        'National Finals (1)', 'U17 (15)', 'U19 (15)'], 'pills')
    _eq(pills.first.get_attribute('aria-pressed'), 'true', 'Shortlisted selected')
    _eq(_texts(panel.locator('thead th')), ['Athlete Name', 'Position', 'Category', 'Status'], 'columns')
    rows = panel.locator('tbody tr')
    _eq(rows.count(), 5, 'shortlisted rows')
    first = [c.strip() for c in rows.first.locator('td').all_text_contents()]
    _eq(first, [f'F69 Player {tag} 00', '—', 'U17', 'Shortlisted'], 'row with no position')
    run.step('Athletes: heading, summary, pills with Shortlisted (5) selected, 5 rows', page)
    pills.filter(has_text='All (30)').click()
    _eq(rows.count(), 25, 'first page of All')
    panel.get_by_role('button', name='Show 5 more').click()
    _eq(rows.count(), 30, 'all rows')
    panel.get_by_role('searchbox').fill('u17')
    _eq(rows.count(), 15, 'search u17')
    run.step('All (30): 25 rows, "Show 5 more" -> 30; search u17 -> 15', page)
    panel.get_by_role('searchbox').fill('zzz')
    panel.get_by_text('No athletes match your search or filter.').wait_for()
    body = panel.text_content()
    for leak in ('Bhilwara', '2010-05', 'May 2010'):
        _lacks(body, leak, 'athletes panel')
    run.step('Search zzz: no-match text; no date of birth or city anywhere', page)
    row = expect_ok(_client_api(run, u).call('GET', '/client/athletes/'), 200)[0]
    _eq(sorted(row), ['category', 'fullName', 'id', 'position', 'status'], 'API athlete fields')


@auto('F-70')
def athletes_empty(run):
    for label, closed, text in (
        ('F70 Open', False, 'No athletes recorded yet. Players scouted during trials and talent hunts will be profiled here.'),
        ('F70 Closed', True, 'No athletes were scouted or registered under this grant.'),
    ):
        g = _grant(run, label)
        if closed:
            _close(run, g['id'])
        page = _sign_in(run, _onboard(run, g['id']))
        _ready(page)
        _tab(page, 'Athletes (0)')
        panel = _panel(page, 'athletes')
        _eq(panel.locator('.chead .crow-s').text_content(), f'Players scouted under {g["name"]}', 'subtitle')
        _eq(panel.locator('.cempty').text_content().strip(), text, label)
        run.step(f'{label}: subtitle and empty text', page)
    g = _grant(run, 'F70 None Shortlisted')
    for i in range(2):
        _athlete(run, g['id'], unique('F70 Player'), 'Participated')
    page = _sign_in(run, _onboard(run, g['id']))
    _ready(page)
    _tab(page, 'Athletes (2)')
    pills = _panel(page, 'athletes').get_by_role('group', name='Filter by status').get_by_role('button')
    _eq(_texts(pills), ['All (2)', 'Participated (2)', 'U17 (2)'], 'pills with nobody shortlisted')
    _eq(pills.first.get_attribute('aria-pressed'), 'true', 'All selected by default')
    run.step('Nobody shortlisted: default filter is All', page)


@auto('F-71')
def reports_tab_visible_only(run):
    g = _grant(run, 'F71 Grant')
    r1 = _report(run, g['id'], unique('F71 R1 Uploaded'), document_date='30 June 2026')
    _report_file(run, r1['id'])
    r2 = _report(run, g['id'], unique('F71 R2 Link'), file_url='https://example.org/f71.pdf',
                 report_type='Field Notes', document_date='31 July 2026')
    r3 = _report(run, g['id'], unique('F71 R3 Nothing'), report_type='Photo Log', document_date='August 2026')
    r4 = _report(run, g['id'], unique('F71 R4 Hidden'), file_url='https://example.org/f71h.pdf', visible=False)
    u = _onboard(run, g['id'])
    page = _sign_in(run, u)
    _ready(page)
    _tab(page, 'Reports (3)')
    panel = _panel(page, 'reports')
    rows = panel.locator('li.crow')
    got = [(r.locator('.crow-t').text_content(), r.locator('.crow-main .crow-s').text_content()) for r in rows.all()]
    _eq(got, [(r1['title'], 'Quarterly Progress · 30 June 2026'), (r2['title'], 'Field Notes · 31 July 2026'),
              (r3['title'], 'Photo Log · August 2026')], 'reports')
    _eq(panel.get_by_text(r4['title']).count(), 0, 'R4 shown')
    link = panel.get_by_role('link', name=f'Open {r2["title"]}')
    _eq((link.get_attribute('href'), link.get_attribute('target')), ('https://example.org/f71.pdf', '_blank'), 'R2 link')
    _eq(rows.filter(has_text=r3['title']).locator('.crow-end').text_content().strip(), 'File not attached yet', 'R3')
    run.step('R1, R2, R3 listed with type · date; R4 absent; R2 links out in a new tab; R3 not attached', page)
    hold = _Hold(page, re.compile(rf'/api/client/reports/{r1["id"]}/file/'))
    btn = panel.get_by_role('button', name=f'Open {r1["title"]}')
    btn.click()
    page.wait_for_function('(t) => [...document.querySelectorAll("button")].some(b => b.getAttribute("aria-label") === "Open " + t && b.textContent === "Opening…")', arg=r1['title'])
    run.step('R1 "Open" -> "Opening…" while the file loads', page)
    with page.context.expect_page() as popup:
        hold.release()
    opened = popup.value
    opened.locator('img').wait_for()
    if not opened.url.startswith('blob:'):
        raise AssertionError(f'opened {opened.url}')
    _eq(opened.evaluate('document.images[0].naturalWidth'), 8, 'width of the opened picture')
    _eq(btn.text_content(), 'Open', 'button after opening')
    run.step('R1 file opened in a new tab')
    listed = [x['id'] for x in expect_ok(_client_api(run, u).call('GET', '/client/reports/'), 200)]
    _eq(sorted(listed), sorted([r1['id'], r2['id'], r3['id']]), 'API reports')


@auto('F-72')
def report_file_fails(run):
    g = _grant(run, 'F72 Grant')
    r1 = _report(run, g['id'], unique('F72 R1 Uploaded'))
    _report_file(run, r1['id'])

    def fail(page):
        page.route(re.compile(rf'/api/client/reports/{r1["id"]}/file/'), lambda route: route.fulfill(status=500, body='x'))

    page = _sign_in(run, _onboard(run, g['id']), before=fail)
    _ready(page)
    _tab(page, 'Reports (1)')
    row = _panel(page, 'reports').locator('li.crow').filter(has_text=r1['title'])
    row.get_by_role('button', name=f'Open {r1["title"]}').click()
    _eq(row.get_by_role('alert').text_content(), 'The file could not be opened. Please try again.', 'error')
    run.step('File request fails: the row says the file could not be opened', page)


@auto('F-73')
def reports_empty(run):
    for label, closed, text in (
        ('F73 Open', False, 'No reports released yet. The India Khelo Football team publishes a report for an activity '
                            'once it is written; you will see it here as soon as it is released.'),
        ('F73 Closed', True, 'No reports were released under this grant.'),
    ):
        g = _grant(run, label)
        if closed:
            _close(run, g['id'])
        page = _sign_in(run, _onboard(run, g['id']))
        _ready(page)
        _tab(page, 'Reports (0)')
        _eq(_panel(page, 'reports').locator('.cempty').text_content().strip(), text, label)
        run.step(f'{label}: empty Reports text', page)


@auto('F-74')
def deliverables_tab(run):
    g = _grant(run, 'F74 Grant')
    wo = _work_order(run, g['id'])
    d1 = _deliverable(run, wo['id'], unique('F74 D1 Players'), 10, 3, 'In Progress', '2026-10-08')
    d2 = _deliverable(run, wo['id'], unique('F74 D2 Hidden'), 4, 1, 'In Progress', '2026-10-09', visible=False)
    d3 = _deliverable(run, wo['id'], unique('F74 D3 Pending'), 7, None, 'Pending')
    d4 = _deliverable(run, wo['id'], unique('F74 D4 Missed'), 9, None, 'Not Delivered')
    u = _onboard(run, g['id'])
    page = _sign_in(run, u)
    _ready(page)
    _tab(page, 'Deliverables (3)')
    panel = _panel(page, 'deliverables')
    _eq(_texts(panel.locator('h3.csub')), ['Due October 2026', 'No due date'], 'groups')
    row1 = panel.locator('li.crow').filter(has_text=d1['title'])
    _eq(row1.locator('.crow-main .crow-s').text_content(), 'Due 8 Oct 2026', 'D1 due')
    _eq(' '.join(row1.locator('.crow-end > div').first.text_content().split()), '3 of 10', 'D1 figure')
    _eq(row1.locator('.cpill').text_content(), 'In Progress', 'D1 pill')
    _eq(row1.get_by_role('progressbar').get_attribute('aria-valuenow'), '30', 'D1 bar')
    row3 = panel.locator('li.crow').filter(has_text=d3['title'])
    _eq(row3.locator('.crow-end .crow-s').text_content(), 'No result recorded yet', 'D3 note')
    _eq(row3.locator('.cpill').text_content(), 'Pending', 'D3 pill')
    row4 = panel.locator('li.crow').filter(has_text=d4['title'])
    _eq(row4.locator('.cpill').text_content(), 'Not Delivered', 'D4 pill')
    _eq(row4.locator('.crow-end .crow-s').count(), 0, 'D4 "Not delivered" line')
    body = panel.text_content()
    for hidden in (d2['title'], wo['reference'], wo['title'], '7,77,000'):
        _lacks(body, hidden, 'deliverables panel')
    run.step('Deliverables (3): due-month groups, D1 3 of 10 at 30%, D3 no result, D4 pill only; D2 and contract absent', page)
    rows = expect_ok(_client_api(run, u).call('GET', '/client/deliverables/'), 200)
    _eq(sorted(r['id'] for r in rows), sorted([d1['id'], d3['id'], d4['id']]), 'API list')
    _eq(sorted(rows[0]), ['completedCount', 'dueDate', 'id', 'status', 'targetCount', 'title'], 'API fields')


@auto('F-75')
def hidden_deliverable_direct_link(run):
    api = _role_api(run, 'funder_alpha')
    hid = run.seed['deliverables']['hidden_id']
    _api_404(api, f'/client/deliverables/{hid}/')
    rows = expect_ok(api.call('GET', '/client/deliverables/'), 200)
    for r in rows:
        for key in r:
            if 'visib' in key.lower() or 'client' in key.lower():
                raise AssertionError(f'list carries {key}')
    _eq(hid in [r['id'] for r in rows], False, 'hidden in list')
    run.step('GET /client/deliverables/<hidden>/ is 404 Not found; the list has no visibility flag')
    page = _alpha_page(run)
    _ready(page)
    _tab(page, 'Deliverables')
    _panel(page, 'deliverables').get_by_text(run.seed['deliverables']['visible']).wait_for()
    _eq(_panel(page, 'deliverables').get_by_text(run.seed['deliverables']['hidden']).count(), 0, 'hidden on screen')
    run.step('Screen: the visible deliverable is listed, the hidden one is not', page)


@auto('F-76')
def deliverables_empty(run):
    for label, closed, text in (
        ('F76 Open', False, 'No deliverables recorded yet. What this grant promises, and how much of it has been '
                            'delivered, will be tracked here.'),
        ('F76 Closed', True, 'No deliverables were recorded under this grant.'),
    ):
        g = _grant(run, label)
        if closed:
            _close(run, g['id'])
        page = _sign_in(run, _onboard(run, g['id']))
        _ready(page)
        _tab(page, 'Deliverables (0)')
        _eq(_panel(page, 'deliverables').locator('.cempty').text_content().strip(), text, label)
        run.step(f'{label}: empty Deliverables text', page)


@auto('F-77')
def certificate_before_close(run):
    page = _alpha_page(run)
    _ready(page)
    _tab(page, 'Certificate')
    panel = _panel(page, 'certificate')
    want = ('Your utilisation certificate is issued when this grant closes, on 31 Mar 2027. Until then expenses are '
            'still being allocated against your contribution, so the figures would keep changing after you filed '
            'them. The grant is currently Active.')
    panel.get_by_text(want).wait_for()
    _eq(panel.get_by_role('button', name='Download PDF').count(), 0, 'Download PDF')
    run.step('Active grant: certificate issued when the grant closes; no Download PDF', page)
    body = expect_ok(_role_api(run, 'funder_alpha').call('GET', '/client/certificate/'), 200)
    _eq(body, {'available': False, 'reason': 'not_closed', 'projectStatus': 'Active', 'endDate': '2027-03-31'}, 'API')


def _cert_grant(run, label, budget, lines, cert_type=''):
    extra = {'agreedBudget': budget} if budget else {}
    if cert_type:
        extra['utilisationType'] = cert_type
    g = _grant(run, label, **extra)
    for note, amount, day in lines:
        expect_ok(_super(run).call('POST', '/csr/expense-tags/', {
            'projectId': g['id'], 'manualAmount': amount, 'note': note, 'expenseDate': day}), 201)
    _close(run, g['id'])
    return g


@auto('F-78')
def certificate_after_close(run):
    n1, n2 = unique('F78 Coaching fees'), unique('F78 Football kit')
    g = _cert_grant(run, 'F78 Budget', [{'head': 'Coaching', 'amount': '200000'}, {'head': 'Kit', 'amount': '100000'}],
                    [(n1, '45000', '2026-06-15'), (n2, '20000', '2026-07-20')], cert_type='Final')
    u = _onboard(run, g['id'])
    page = _sign_in(run, u)
    _ready(page)
    _tab(page, 'Certificate')
    panel = _panel(page, 'certificate')
    budget = panel.locator('section.cbudget')
    budget.get_by_role('heading', name='Agreed budget').wait_for()
    budget.get_by_text('As set out when the grant was agreed.').wait_for()
    rows = [(r.locator('.crow-t').text_content(), r.locator('.crow-end').text_content()) for r in budget.locator('li.crow').all()]
    _eq(rows, [('Coaching', '₹2,00,000'), ('Kit', '₹1,00,000'), ('Total', '₹3,00,000')], 'agreed budget')
    cert = panel.locator('section[aria-labelledby="cp-cert"]')
    _eq(cert.locator('h2').text_content(), 'Utilisation Certificate', 'certificate heading')
    _eq(' '.join(cert.locator('.chead .crow-s').text_content().split()),
        f'Version 1 · figures fixed on {_fmt(_today().isoformat())}', 'version line')
    facts = dict(zip(_texts(cert.locator('dt')), _texts(cert.locator('dd'))))
    _eq(facts, {'Certificate type': 'Final', 'Contribution': '₹3,00,000', 'Total utilised': '₹65,000',
                'Period': '1 Apr 2026 – 31 Mar 2027'}, 'facts')
    _eq(cert.locator('h3.csub').text_content(), 'Spent', 'Spent heading')
    lines = [(r.locator('.crow-t').text_content(), r.locator('.crow-main .crow-s').text_content(),
              r.locator('.crow-end').text_content()) for r in cert.locator('ul.clines li.crow').all()]
    _eq(sorted(lines), sorted([(n1, '15 Jun 2026', '₹45,000'), (n2, '20 Jul 2026', '₹20,000')]), 'lines with their own dates')
    for word in ('Manual', 'Payment', 'Vendor'):
        _lacks(cert.text_content(), word, 'certificate')
    run.step('Closed grant: agreed budget, certificate version, facts, Spent lines with dates; no source/status/vendor', page)
    with page.expect_download() as dl:
        cert.get_by_role('button', name='Download PDF').click()
    if not dl.value.suggested_filename.lower().endswith('.pdf'):
        raise AssertionError(f'download {dl.value.suggested_filename}')
    run.step(f'Download PDF saved {dl.value.suggested_filename}')
    body = expect_ok(_client_api(run, u).call('GET', '/client/certificate/'), 200)
    _eq([sorted(x) for x in body['lineItems']], [['amount', 'date', 'note']] * 2, 'API line fields')

    m1, m2 = unique('F78 Shared one'), unique('F78 Shared two')
    g2 = _cert_grant(run, 'F78 Shared Date', None, [(m1, '1000', '2026-08-01'), (m2, '2500', '2026-08-01')])
    page2 = _sign_in(run, _onboard(run, g2['id']))
    _ready(page2)
    _tab(page2, 'Certificate')
    cert2 = _panel(page2, 'certificate').locator('section[aria-labelledby="cp-cert"]')
    cert2.get_by_text('Spent up to 1 Aug 2026').wait_for()
    _eq(cert2.locator('ul.clines .crow-main .crow-s').count(), 0, 'per-line dates under a shared date')
    _eq(cert2.locator('h3.csub').count(), 0, 'Spent heading without a budget')
    _eq(_panel(page2, 'certificate').locator('section.cbudget').count(), 0, 'budget section')
    _eq(cert2.locator('dt').filter(has_text='Certificate type').count(), 0, 'Certificate type without a type')
    run.step('One shared date: "Spent up to 1 Aug 2026" once; no budget -> no Agreed budget, no Spent heading', page2)

    g3 = _cert_grant(run, 'F78 No Lines', None, [])
    page3 = _sign_in(run, _onboard(run, g3['id']))
    _ready(page3)
    _tab(page3, 'Certificate')
    _panel(page3, 'certificate').get_by_text('No expenses are recorded against this grant.').wait_for()
    run.step('No lines: "No expenses are recorded against this grant."', page3)


@auto('F-79')
def certificate_load_failure(run):
    fail = {'on': True}

    def route_cert(page):
        page.route(re.compile(r'/api/client/certificate/'),
                   lambda route: route.fulfill(status=500, body='x') if fail['on'] else route.continue_())

    page = _sign_in(run, run.user('funder_alpha'), before=route_cert)
    _ready(page)
    _tab(page, 'Certificate')
    panel = _panel(page, 'certificate')
    alert = panel.get_by_role('alert')
    _eq(_words(alert),
        'The certificate could not be loaded just now. This is usually brief. Try again', 'failure')
    run.step('Certificate request fails: "could not be loaded just now" with Try again', page)
    _tab(page, 'Reports')
    _panel(page, 'reports').get_by_text(run.seed['reports']['visible']).wait_for()
    run.step('Rest of the portal still works (Reports tab)', page)
    _tab(page, 'Certificate')
    fail['on'] = False
    seen = _requests(page, '/api/')
    panel.get_by_role('button', name='Try again').click()
    panel.get_by_text(re.compile('^Your utilisation certificate is issued when this grant closes')).wait_for()
    page.wait_for_load_state('networkidle')
    client_calls = [u for u in seen if '/api/client/' in u]
    if not client_calls or any('/api/client/certificate/' not in x for x in client_calls):
        raise AssertionError(f'retry fetched {client_calls}')
    run.step('Try again re-fetches only the certificate', page)


@auto('F-80')
def portal_load_failure(run):
    fail = {'on': True}

    def route_project(page):
        page.route(re.compile(r'/api/client/project/'),
                   lambda route: route.fulfill(status=500, content_type='application/json',
                                               body='{"detail": "Internal Server Error boom"}')
                   if fail['on'] else route.continue_())

    page = _sign_in(run, run.user('funder_alpha'), before=route_project)
    alert = page.locator('main').get_by_role('alert')
    alert.wait_for()
    _eq(_words(alert),
        f'{COULDNT_LOAD} This is usually brief. Try again in a moment. Retry', 'failure panel')
    for raw in ('Internal Server Error', 'boom', '500'):
        assert_no_text(page, raw)
    run.step('Portal load fails: friendly message and Retry, no raw error text', page)
    fail['on'] = False
    alert.get_by_role('button', name='Retry').click()
    _ready(page)
    _eq(page.locator('h1.cgrant').text_content(), run.seed['grant_names']['main'], 'h1 after retry')
    run.step('Retry loads the grant', page)


@auto('F-81')
def no_grant_linked(run):
    g = _grant(run, 'F81 Deleted')
    u = _onboard(run, g['id'])
    expect_ok(_super(run).call('DELETE', f'/csr/projects/{g["id"]}/'), 204)
    page = _sign_in(run, u)
    panel = page.locator('main .cempty')
    panel.wait_for()
    _eq(_words(panel),
        'No grant is linked to your account yet. Ask your India Khelo Football programme contact to link it.', 'empty')
    run.step('Own grant deleted: "No grant is linked to your account yet."', page)
    api = _client_api(run, u)
    _eq(expect_ok(api.call('GET', '/client/project/'), 200), [], 'API project list')
    _eq(expect_ok(api.call('GET', '/client/activities/'), 200), [], 'API activities')
    _eq(expect_ok(api.call('GET', '/client/certificate/'), 200), {'available': False, 'reason': 'no_project'}, 'API certificate')

    email = f'f2.nolink.{uuid.uuid4().hex[:10]}@e2e.test'
    _shell(run, "from django.contrib.auth import get_user_model\n"
                f"get_user_model().objects.create_user(email={email!r}, password={PW!r}, role='CSR_CLIENT', "
                "first_name='No', last_name='Link')\n")
    nolink = {'email': email, 'password': PW, 'portalPath': run.user('funder_alpha')['portalPath']}
    page2 = _sign_in(run, nolink)
    panel2 = page2.locator('main .cempty')
    panel2.wait_for()
    _eq(_words(panel2),
        'No grant is linked to your account yet. Ask your India Khelo Football programme contact to link it.', 'empty')
    run.step('Funder login with no grant link: same friendly empty state', page2)
    status, body = _PatientApi(run, email, PW).call('GET', '/client/project/')
    _eq((status, body), (403, {'detail': 'CSR client access required.', 'code': 'no_project'}), 'API no link')


@auto('F-82')
def refocus_refresh(run):
    own = _grant(run, 'F82 Own')
    _activity(run, own['id'], unique('F82 Own Done'), 'Completed', '2026-06-10')
    prev = _grant(run, 'F82 Earlier', financialYear='2025-26', startDate='2025-04-01', endDate='2026-03-31',
                  sanctionedAmount='111000')
    u = _onboard(run, own['id'])
    _years(run, u['clientUserId'], [prev['id']])
    page = _sign_in(run, u)
    _ready(page)
    page.get_by_role('button', name='FY 2025-26').click()
    page.locator('h1.cgrant', has_text=prev['name']).wait_for()
    amount = page.locator('.cstate-amt')
    _eq(amount.text_content(), '₹1,11,000', 'amount before')
    page.wait_for_load_state('networkidle')
    page.evaluate('''() => { window.__f2Loading = false;
        new MutationObserver(() => { if (document.querySelector('.cloading, [role=alert]')) window.__f2Loading = true; })
          .observe(document.body, { childList: true, subtree: true }); }''')
    expect_ok(_super(run).call('PATCH', f'/csr/projects/{prev["id"]}/', {'sanctionedAmount': '222000'}), 200)
    seen = _requests(page, '/api/client/')
    _refocus(page, 5000)
    page.wait_for_timeout(1500)
    _eq(seen, [], 'requests on a refocus within 30 s')
    _eq(amount.text_content(), '₹1,11,000', 'amount after an early refocus')
    run.step('Refocus within 30 s does nothing', page)
    _refocus(page, 31000)
    page.wait_for_function("() => document.querySelector('.cstate-amt').textContent === '₹2,22,000'")
    _eq(page.locator('h1.cgrant').text_content(), prev['name'], 'year after refresh')
    _eq(page.evaluate('window.__f2Loading'), False, 'spinner or failure shown during refresh')
    run.step('Refocus after 30 s: amount updated in place, still on FY 2025-26, no spinner', page)
    page.route(re.compile(r'/api/client/'), lambda route: route.fulfill(status=500, body='x'))
    expect_ok(_super(run).call('PATCH', f'/csr/projects/{prev["id"]}/', {'sanctionedAmount': '333000'}), 200)
    _refocus(page, 31000)
    page.wait_for_timeout(2000)
    _eq(amount.text_content(), '₹2,22,000', 'amount after a failed re-check')
    _eq(page.evaluate('window.__f2Loading'), False, 'failure shown after a failed re-check')
    _eq(page.locator('h1.cgrant').text_content(), prev['name'], 'year after a failed re-check')
    run.step('A failed quiet re-check leaves the page as it was', page)


@auto('F-83')
def other_years_switching(run):
    own = _grant(run, 'F83 Own 2026-27')
    _activity(run, own['id'], unique('F83 Own Done'), 'Completed', '2026-06-10')
    sib = _grant(run, 'F83 Sibling 2026-27', cities=('bikaner',), season='Season 6')
    prev = _grant(run, 'F83 Earlier 2025-26', financialYear='2025-26', startDate='2025-04-01', endDate='2026-03-31')
    for _ in range(2):
        _report(run, prev['id'], unique('F83 Earlier report'), file_url='https://example.org/f83.pdf')
    _close(run, prev['id'])
    older = _grant(run, 'F83 Older 2024-25', financialYear='2024-25', startDate='2024-04-01', endDate='2025-03-31')
    oldest = _grant(run, 'F83 Oldest 2023-24', financialYear='2023-24', startDate='2023-04-01', endDate='2024-03-31')
    u = _onboard(run, own['id'])
    ob = _branding(run, own['id'])
    expect_ok(_super(run).call('PATCH', f'/csr/branding/{ob["id"]}/', {'primaryColor': '#1F6F43'}), 200)
    expect_ok(_super(run).call('POST', '/csr/branding/', {
        'projectId': prev['id'], 'slug': f'f83-{uuid.uuid4().hex[:8]}', 'isActive': True, 'primaryColor': '#8A2BE2'}), 201)
    _years(run, u['clientUserId'], [sib['id'], prev['id'], older['id'], oldest['id']])

    page = _sign_in(run, u)
    _ready(page)
    bar = page.get_by_role('tablist', name='Financial Year')
    _eq(_texts(bar.get_by_role('button')), ['FY 2026-27', 'FY 2025-26', 'FY 2024-25', 'Past Years ▾'], 'pills')
    _eq(bar.get_by_role('button', name='FY 2026-27').get_attribute('aria-selected'), 'true', 'own year selected')
    chips = page.get_by_role('group', name='Projects in this Financial Year').get_by_role('button')
    _eq(sorted(_texts(chips)), sorted([f'Season 5: {own["name"]}', f'Season 6: {sib["name"]}']), 'chips')
    own_style = page.locator('.cportal').get_attribute('style')
    run.step('Pills FY 2026-27 (selected), FY 2025-26, FY 2024-25, Past Years; two grants in one FY as chips', page)

    _tab(page, 'Athletes')
    _panel(page, 'athletes').get_by_role('searchbox').fill('zzz')
    bar.get_by_role('button', name='FY 2025-26').click()
    page.locator('h1.cgrant', has_text=prev['name']).wait_for()
    _ready(page)
    _eq(bar.get_by_role('button', name='FY 2025-26').get_attribute('aria-selected'), 'true', 'earlier year selected')
    _eq(_tab_names(page)[3], 'Reports (2)', 'earlier year reports count')
    _eq(_panel(page, 'athletes').get_by_role('searchbox').input_value(), '', 'athlete search after switching')
    prev_style = page.locator('.cportal').get_attribute('style')
    if prev_style == own_style:
        raise AssertionError('earlier year with its own branding kept the own grant look')
    _tab(page, 'Certificate')
    _panel(page, 'certificate').get_by_role('heading', name='Utilisation Certificate').wait_for()
    run.step('FY 2025-26: h1, Reports (2), closed certificate, its own branding; athlete search cleared', page)

    bar.get_by_role('button', name='FY 2024-25').click()
    page.locator('h1.cgrant', has_text=older['name']).wait_for()
    _eq(page.locator('.cportal').get_attribute('style'), own_style, 'earlier year without branding')
    run.step('FY 2024-25 has no branding: header keeps the own grant look', page)
    bar.get_by_role('button', name='Past Years ▾').click()
    item = page.get_by_role('menuitem', name='FY 2023-24 (1 project)')
    item.click()
    page.locator('h1.cgrant', has_text=oldest['name']).wait_for()
    _eq(bar.get_by_role('button').last.text_content(), 'FY 2023-24', 'past-years pill when selected')
    run.step('Past Years menu lists "FY 2023-24 (1 project)" and opens it', page)
    bar.get_by_role('button', name='FY 2026-27').click()
    page.locator('h1.cgrant', has_text=own['name']).wait_for()
    _ready(page)
    _eq(_tab_names(page)[1], 'Activities (1 delivered · 0 upcoming)', 'own year activities')
    run.step('Back to FY 2026-27', page)
    api = _client_api(run, u)
    expect_ok(api.call('GET', f'/client/activities/?project_id={prev["id"]}'), 200)
    _api_404(api, f'/client/activities/?project_id={run.seed["grants"]["beta"]}')


@auto('F-84')
def own_grant_empty_opens_earlier_year(run):
    own = _grant(run, 'F84 Own Empty')
    prev = _grant(run, 'F84 Earlier', financialYear='2025-26', startDate='2025-04-01', endDate='2026-03-31')
    u = _onboard(run, own['id'])
    _years(run, u['clientUserId'], [prev['id']])
    page = _sign_in(run, u)
    page.locator('h1.cgrant', has_text=prev['name']).wait_for()
    _ready(page)
    _eq(page.locator('h1.cgrant').text_content(), prev['name'], 'h1')
    run.step('Own grant has nothing yet: the portal opens on the earlier year', page)

    own2 = _grant(run, 'F84 Own Busy')
    _activity(run, own2['id'], unique('F84 Done'), 'Completed', '2026-06-10')
    prev2 = _grant(run, 'F84 Earlier Two', financialYear='2025-26', startDate='2025-04-01', endDate='2026-03-31')
    u2 = _onboard(run, own2['id'])
    _years(run, u2['clientUserId'], [prev2['id']])
    page2 = _sign_in(run, u2)
    _ready(page2)
    page2.wait_for_timeout(1500)
    _eq(page2.locator('h1.cgrant').text_content(), own2['name'], 'h1 with something delivered')
    run.step('Own grant with something delivered: stays on the own grant', page2)


@auto('F-85')
def year_taken_away(run):
    own = _grant(run, 'F85 Own')
    _activity(run, own['id'], unique('F85 Done'), 'Completed', '2026-06-10')
    prev = _grant(run, 'F85 Earlier', financialYear='2025-26', startDate='2025-04-01', endDate='2026-03-31')
    u = _onboard(run, own['id'])
    _years(run, u['clientUserId'], [prev['id']])
    page = _sign_in(run, u)
    _ready(page)
    page.get_by_role('button', name='FY 2025-26').click()
    page.locator('h1.cgrant', has_text=prev['name']).wait_for()
    _ready(page)
    run.step('Funder is viewing the earlier year', page)
    _years(run, u['clientUserId'], [])
    _api_404(_client_api(run, u), f'/client/activities/?project_id={prev["id"]}')
    _refocus(page, 31000)
    page.locator('h1.cgrant', has_text=own['name']).wait_for()
    _ready(page)
    _eq(page.get_by_role('alert').count(), 0, 'failure panel')
    _eq(page.get_by_role('button', name='FY 2025-26').count(), 0, 'taken-away year still offered')
    run.step('After the year is taken away and the tab refocuses: back on the own grant, no failure panel', page)


# =============================================================== D. Isolation

@auto('F-86')
def project_id_other_funder_refused(run):
    api = _role_api(run, 'funder_alpha')
    z = run.seed['grants']['beta']
    for ep in ('activities', 'reports', 'deliverables', 'athletes', 'certificate', 'my-branding'):
        for pid in (z, 'abc', 987654):
            _api_404(api, f'/client/{ep}/?project_id={pid}')
    run.step('Every /api/client/ list with ?project_id= of another funder, abc or a missing id: 404 Not found')
    own = expect_ok(api.call('GET', '/client/project/'), 200)
    asked = expect_ok(api.call('GET', f'/client/project/?project_id={z}'), 200)
    _eq([p['id'] for p in asked], [p['id'] for p in own], 'project list with ?project_id=Z')
    if z in [p['id'] for p in asked] or run.seed['grants']['main'] not in [p['id'] for p in asked]:
        raise AssertionError(f'project list {asked}')
    run.step('/client/project/?project_id=Z returns only the login\'s own grants')
    page = _alpha_page(run)
    _ready(page)
    for name in (run.seed['grant_names']['beta'], run.seed['funders']['beta']):
        assert_no_text(page, name)
    run.step('Screen: nothing of the other funder in the portal', page)


@auto('F-87')
def address_bar_project_id_ignored(run):
    z = run.seed['grants']['beta']
    page = _alpha_page(run)
    _ready(page)
    seen = _requests(page, '/api/')
    page.goto(FE + f'/client?project_id={z}')
    _ready(page)
    page.wait_for_load_state('networkidle')
    _eq(page.locator('h1.cgrant').text_content(), run.seed['grant_names']['main'], 'h1')
    asked = [u for u in seen if f'project_id={z}' in u]
    _eq(asked, [], 'requests naming the other grant')
    if not any('/api/client/' in u for u in seen):
        raise AssertionError('the portal made no requests after the reload')
    assert_no_text(page, run.seed['grant_names']['beta'])
    run.step('/client?project_id=<Z> shows the own grant; no request names Z', page)


@auto('F-88')
def direct_ids_hidden_or_foreign(run):
    g = _grant(run, 'F88 Grant')
    hid_act = _activity(run, g['id'], unique('F88 Hidden Completed'), 'Completed', '2026-06-10', visible=False)
    hid_pid = _photos(run, hid_act['id'], 1)[0]['id']
    planned = _activity(run, g['id'], unique('F88 Planned Visible'), 'Planned', _d(20))
    plan_pid = _photos(run, planned['id'], 1)[0]['id']
    hid_rep = _report(run, g['id'], unique('F88 Hidden Report'), visible=False)
    _report_file(run, hid_rep['id'])
    z = _grant(run, 'F88 Other Funder', funder='beta', cities=('udaipur',))
    z_rep = _report(run, z['id'], unique('F88 Other Funder Report'))
    _report_file(run, z_rep['id'])
    u = _onboard(run, g['id'])
    api = _client_api(run, u)
    for path in (f'/client/activities/{hid_act["id"]}/', f'/client/reports/{hid_rep["id"]}/file/',
                 f'/client/reports/{z_rep["id"]}/file/', f'/client/activities/{planned["id"]}/photos/{plan_pid}/',
                 f'/client/activities/{hid_act["id"]}/photos/{hid_pid}/'):
        _api_404(api, path)
    staff = _super(run)
    for path in (f'/csr/reports/{hid_rep["id"]}/file/', f'/csr/activities/{hid_act["id"]}/photos/{hid_pid}/'):
        req = urllib.request.Request(API + path)
        req.add_header('Authorization', f'Bearer {staff.token}')
        with urllib.request.urlopen(req) as r:
            _eq(r.status, 200, f'staff {path}')
    run.step('Five direct ids (hidden activity, hidden report file, other funder report file, planned photo, hidden photo): 404')
    page = _sign_in(run, u)
    _ready(page)
    for key in ('project', 'activities', 'reports'):
        _tab(page, {'project': 'Overview', 'activities': 'Activities', 'reports': 'Reports'}[key])
        for t in (hid_act['title'], hid_rep['title'], z_rep['title']):
            _eq(page.get_by_text(t).count(), 0, f'{t} on {key}')
    _tab(page, 'Activities')
    _eq(_act_card(page, planned['title']).locator('img').count(), 0, 'planned photos on screen')
    run.step('Screen: none of the hidden or foreign rows appear; the planned card has no photos', page)


STAFF_ROUTES = ('/csr', '/csr/projects', '/csr/{A}', '/csr/clients', '/dashboard', '/trials', '/admin')


WATCH_SIDEBAR = '''window.__f2Sidebar = false;
new MutationObserver(() => { if (document.querySelector('aside.sidebar')) window.__f2Sidebar = true; })
  .observe(document, { childList: true, subtree: true });'''


@auto('F-89')
def funder_cannot_open_staff_screens(run):
    a = run.seed['grants']['main']
    staff = run.page('viewer')
    staff.add_init_script(WATCH_SIDEBAR)
    staff.goto(FE + f'/csr/{a}')
    staff.locator(SIDEBAR).wait_for()
    _eq(staff.evaluate('window.__f2Sidebar'), True, 'sidebar watch on a staff page')
    page = _alpha_page(run)
    _ready(page)
    page.add_init_script(WATCH_SIDEBAR)
    for path in STAFF_ROUTES:
        page.goto(FE + path.format(A=a))
        page.wait_for_url(re.compile(r'/client(#.*)?$'), timeout=15000)
        _ready(page)
        _eq(page.evaluate('window.__f2Sidebar'), False, f'staff sidebar drawn on the way from {path}')
        run.step(f'{path.format(A=a)} -> /client', page)
    page.goto(FE + f'/csr/{a}/funder-preview')
    page.wait_for_url(re.compile(r'/unauthorized$'))
    wait_text(page, 'Access Denied')
    run.step('Funder preview route -> /unauthorized "Access Denied"', page)
    page.get_by_role('button', name='Dashboard').click()
    page.wait_for_url(re.compile(r'/client(#.*)?$'))
    _ready(page)
    run.step('Its "Dashboard" button -> / -> /client', page)
    page.goto(FE + '/')
    page.wait_for_url(re.compile(r'/client(#.*)?$'))
    _ready(page)
    u = run.user('funder_alpha')
    for door in ('/login', '/csr/login'):
        p = run.page()
        p.goto(FE + door)
        if door == '/login':
            p.get_by_label('Email Address').fill(u['email'])
            p.locator('input[type=password]').fill(u['password'])
            _submit(run, p, p.locator('button[type=submit]'))
        else:
            p.get_by_placeholder('Email address').fill(u['email'])
            p.get_by_placeholder('Password').fill(u['password'])
            _submit(run, p, p.locator('button[type=submit]').first)
        p.wait_for_url(re.compile(r'/client(#.*)?$'), timeout=20000)
        _ready(p)
        run.step(f'Funder signing in at staff {door} lands on /client', p)


@auto('F-90')
def funder_token_refused_by_staff(run):
    api = _role_api(run, 'funder_alpha')
    a = run.seed['grants']['main']
    for path, detail in ((('/csr/projects/', MODULE_REFUSAL)), (f'/csr/projects/{a}/funder-view/', MODULE_REFUSAL),
                         ('/csr/activities/', MODULE_REFUSAL), ('/csr/clients/', 'Admins only.'),
                         ('/csr/branding/', 'Admins only.'), ('/trials/', MODULE_REFUSAL)):
        status, body = api.call('GET', path)
        _eq((status, body), (403, {'detail': detail}), f'GET {path}')
    run.step('Funder token: staff endpoints 403 with the module refusal or "Admins only."')
    page = _alpha_page(run)
    _ready(page)
    page.goto(FE + f'/csr/{a}')
    page.wait_for_url(re.compile(r'/client(#.*)?$'))
    _ready(page)
    assert_no_text(page, 'Preview as funder')
    run.step('Screen: the staff grant page sends the funder back to /client', page)


@auto('F-91')
def staff_token_refused_by_funder_endpoints(run):
    for role in ('admin', 'editor'):
        api = _role_api(run, role)
        for path in ('/client/project/', '/client/certificate/'):
            status, body = api.call('GET', path)
            _eq((status, body), (403, {'detail': 'CSR client access required.'}), f'{role} GET {path}')
        run.step(f'{role}: /client/project/ and /client/certificate/ 403 "CSR client access required."')
        page = run.page(role, path='/client')
        page.wait_for_url(re.compile(r'/unauthorized$'))
        wait_text(page, 'Access Denied')
        run.step(f'Screen: {role} opening /client gets Access Denied', page)


@auto('F-92')
def funder_api_read_only(run):
    g = _grant(run, 'F92 Grant')
    rep = _report(run, g['id'], unique('F92 Report'), file_url='https://example.org/f92.pdf')
    u = _onboard(run, g['id'])
    api = _client_api(run, u)
    status, _ = api.call('POST', '/client/activities/', {})
    _eq(status, 405, 'POST /client/activities/')
    status, _ = api.call('DELETE', f'/client/reports/{rep["id"]}/')
    _eq(status, 405, 'DELETE /client/reports/<id>/')
    _eq([r['id'] for r in expect_ok(api.call('GET', '/client/reports/'), 200)], [rep['id']], 'report still there')
    run.step('POST and DELETE on the funder API: 405; the report is still listed')


@auto('F-93')
def public_branding_leaks_nothing(run):
    slug = run.user('funder_alpha')['portalPath'].split('/')[2]
    body = expect_ok(Api().call('GET', f'/client/branding/{slug}/'), 200)
    _eq(sorted(body), sorted(['slug', 'displayName', 'logoUrl', 'loginImageUrl', 'primaryColor', 'secondaryColor',
                              'logoVersion', 'loginImageVersion']), 'public branding fields')
    run.step('Anonymous GET /client/branding/<slug>/: only the eight display fields')
    g = _grant(run, 'F93 Grant')
    u = _onboard(run, g['id'])
    b = _branding(run, g['id'])
    _shell(run, "from csr.models import CSRClientBranding\n"
                f"CSRClientBranding.objects.filter(id={b['id']}).update(primary_color='red', secondary_color='#12345', "
                "logo_url='javascript:alert(1)', login_image_url='data:text/html,x')\n")
    slug2 = u['portalPath'].split('/')[2]
    body2 = expect_ok(Api().call('GET', f'/client/branding/{slug2}/'), 200)
    _eq({k: body2[k] for k in ('primaryColor', 'secondaryColor', 'logoUrl', 'loginImageUrl')},
        {'primaryColor': '', 'secondaryColor': '', 'logoUrl': '', 'loginImageUrl': ''}, 'blanked values')
    run.step('Stored non-#RRGGBB colours and hostile URL schemes go out blank')
    page = run.page(path=u['portalPath'])
    page.get_by_role('heading', name='Sign in').wait_for()
    _eq(page.locator('img[src^="javascript"], img[src^="data:text"]').count(), 0, 'hostile image on the login page')
    run.step('Screen: the login page renders without the hostile logo', page)


@auto('F-94')
def legacy_other_funder_link(run):
    own = _grant(run, 'F94 Own')
    _activity(run, own['id'], unique('F94 Done'), 'Completed', '2026-06-10')
    d = _grant(run, 'F94 Other Funder', funder='beta', cities=('udaipur',), financialYear='2025-26',
               startDate='2025-04-01', endDate='2026-03-31')
    u = _onboard(run, own['id'])
    _shell(run, "from csr.models import CSRClientUser\n"
                f"CSRClientUser.objects.get(id={u['clientUserId']}).extra_projects.add({d['id']})\n")
    page = _sign_in(run, u)
    _ready(page)
    page.get_by_role('button', name='FY 2025-26').click()
    page.locator('h1.cgrant', has_text=d['name']).wait_for()
    run.step('A legacy link to another funder\'s grant is listed and opens', page)
    api = _client_api(run, u)
    expect_ok(api.call('GET', f'/client/activities/?project_id={d["id"]}'), 200)
    _years(run, u['clientUserId'], [])
    _api_404(api, f'/client/activities/?project_id={d["id"]}')
    page.reload()
    _ready(page)
    _eq(page.get_by_role('button', name='FY 2025-26').count(), 0, 'unticked grant still offered')
    assert_no_text(page, d['name'])
    run.step('After an admin unticks it: gone from the switcher and 404 by ?project_id=', page)


# =============================================================== E. Preview as funder

def _preview(run, role, gid, viewport=(1400, 900)):
    page = run.page(role, path=f'/csr/{gid}')
    btn = page.get_by_role('button', name='Preview as funder')
    btn.wait_for()
    _eq(page.locator(SIDEBAR).count(), 1, 'staff sidebar on the grant page')
    calls = _requests(page, '/api/')
    btn.click()
    page.wait_for_url(re.compile(rf'/csr/{gid}/funder-preview$'))
    _ready(page)
    page.wait_for_load_state('networkidle')
    return page, calls


@auto('F-95')
def preview_opens_for_viewer(run):
    g = _grant(run, 'F95 No Login')
    _activity(run, g['id'], unique('F95 Done'), 'Completed', '2026-06-10')
    for role in ('viewer', 'editor', 'admin'):
        page, calls = _preview(run, role, g['id'])
        banner = page.get_by_role('complementary', name='Preview')
        _eq(banner.locator('.ctitle').text_content(), f'Preview — this is what the funder of {g["name"]} sees', 'banner')
        banner.get_by_role('button', name='Back').wait_for()
        for gone in ('Change password', 'Sign out'):
            _eq(page.get_by_text(gone, exact=True).count(), 0, gone)
        _eq(page.get_by_role('button', name='Account menu').count(), 0, 'Account menu')
        _eq(page.locator('.cportal').count(), 1, 'portal shell')
        _eq(page.locator(SIDEBAR).count(), 0, 'staff sidebar in the preview')
        fv = [u for u in calls if f'/api/csr/projects/{g["id"]}/funder-view/' in u]
        _eq(len(fv), 1, f'{role} funder-view requests {fv}')
        _eq([u for u in calls if '/api/client/' in u], [], 'client API calls')
        run.step(f'{role}: preview in the portal shell, banner + Back, one funder-view request, no /api/client/', page)


def _portal_snapshot(page):
    _ready(page)
    snap = {'tabs': _tab_names(page), 'h1': page.locator('h1.cgrant').text_content(),
            'state': ' '.join(page.locator('.cstate').text_content().split()),
            'name': page.locator('.cbar-name').text_content(), 'style': page.locator('.cportal').get_attribute('style')}
    _tab(page, 'Activities')
    snap['activities'] = _texts(_panel(page, 'activities').locator('h2.csec, .cact-t, .cpill'))
    _tab(page, 'Reports')
    snap['reports'] = ' '.join(_panel(page, 'reports').text_content().split())
    _tab(page, 'Deliverables')
    snap['deliverables'] = ' '.join(_panel(page, 'deliverables').text_content().split())
    _tab(page, 'Certificate')
    page.locator('#cpanel-certificate .cpanel').first.wait_for()
    snap['certificate'] = ' '.join(_panel(page, 'certificate').text_content().split())
    _tab(page, 'Overview')
    return snap


@auto('F-96')
def preview_matches_funder(run):
    g, a = _visibility_grant(run, 'F96')
    _report(run, g['id'], unique('F96 Shown Report'), file_url='https://example.org/f96.pdf')
    _report(run, g['id'], unique('F96 Held Report'), visible=False)
    wo = _work_order(run, g['id'])
    _deliverable(run, wo['id'], unique('F96 Shown Target'), 10, 4, 'In Progress', '2026-10-08')
    _deliverable(run, wo['id'], unique('F96 Held Target'), 3, None, visible=False)
    expect_ok(_super(run).call('POST', '/csr/expense-tags/', {
        'projectId': g['id'], 'manualAmount': '1500', 'note': unique('F96 Spend'), 'expenseDate': '2026-06-01'}), 201)
    u = _onboard(run, g['id'])
    funder = _sign_in(run, u)
    preview, _ = _preview(run, 'viewer', g['id'])
    for label, change in (('switch off, Active', None),
                          ('switch on, Active', {'showHeldBackToFunder': True}),
                          ('switch on, Closed', {'status': 'Closed'})):
        if change:
            expect_ok(_super(run).call('PATCH', f'/csr/projects/{g["id"]}/', change), 200)
            funder.reload()
            preview.reload()
        fs, ps = _portal_snapshot(funder), _portal_snapshot(preview)
        for key in fs:
            _eq(ps[key], fs[key], f'{label}: preview {key}')
        run.step(f'{label}: preview tabs, lists, counts, certificate and branding equal the funder\'s', preview)


@auto('F-97')
def preview_uses_staff_endpoints(run):
    g = _grant(run, 'F97 Grant')
    act = _activity(run, g['id'], unique('F97 Done'), 'Completed', '2026-06-10')
    pid = _photos(run, act['id'], 1)[0]['id']
    rep = _report(run, g['id'], unique('F97 Report'))
    _report_file(run, rep['id'])
    page, calls = _preview(run, 'viewer', g['id'])
    _field_section(page).locator('img').first.wait_for()
    if not any(f'/api/csr/activities/{act["id"]}/photos/{pid}/' in u for u in calls):
        raise AssertionError(f'photo not from the staff endpoint: {calls}')
    run.step('Overview photo comes from /api/csr/activities/<id>/photos/<pid>/', page)
    _tab(page, 'Reports (1)')
    with page.context.expect_page() as popup:
        _panel(page, 'reports').get_by_role('button', name=f'Open {rep["title"]}').click()
    popup.value.locator('img').wait_for()
    if not any(f'/api/csr/reports/{rep["id"]}/file/' in u for u in calls):
        raise AssertionError(f'report file not from the staff endpoint: {calls}')
    _eq([u for u in calls if '/api/client/' in u], [], 'client API calls')
    run.step('Report "Open" reads /api/csr/reports/<id>/file/; no /api/client/ call', page)


@auto('F-98')
def preview_back_and_failure(run):
    g = _grant(run, 'F98 Grant')
    page, _ = _preview(run, 'viewer', g['id'])
    page.get_by_role('complementary', name='Preview').get_by_role('button', name='Back').click()
    page.wait_for_url(re.compile(rf'/csr/{g["id"]}$'))
    page.get_by_role('button', name='Preview as funder').wait_for()
    run.step('Back returns to /csr/<G>', page)
    page.route(re.compile(rf'/api/csr/projects/{g["id"]}/funder-view/'), lambda route: route.fulfill(status=500, body='x'))
    page.goto(FE + f'/csr/{g["id"]}/funder-preview')
    banner = page.get_by_role('complementary', name='Preview')
    banner.get_by_role('button', name='Back').wait_for()
    alert = page.locator('main').get_by_role('alert')
    alert.wait_for()
    _eq(_words(alert), f'{COULDNT_LOAD} This is usually brief. Try again in a moment. Retry', 'failure')
    if page.evaluate('''() => { const b = document.querySelector('aside[aria-label=Preview]');
        const a = document.querySelector('main [role=alert]');
        return !!(b.compareDocumentPosition(a) & Node.DOCUMENT_POSITION_FOLLOWING); }''') is not True:
        raise AssertionError('banner is not above the failure panel')
    run.step('funder-view failing: banner and Back above "We couldn’t load your grant just now." with Retry', page)


@auto('F-99')
def preview_refused_without_csr(run):
    g = run.seed['grants']['main']
    page = run.page('tta_only', path=f'/csr/{g}/funder-preview')
    page.wait_for_url(re.compile(r'/unauthorized$'))
    wait_text(page, 'Access Denied')
    run.step('TTA-only staff opening the preview: /unauthorized', page)
    status, body = _role_api(run, 'tta_only').call('GET', f'/csr/projects/{g}/funder-view/')
    _eq((status, body), (403, {'detail': MODULE_REFUSAL}), 'tta_only funder-view')
    status, _ = Api().call('GET', f'/csr/projects/{g}/funder-view/')
    _eq(status, 401, 'no token')
    status, _ = _role_api(run, 'viewer').call('GET', '/csr/projects/987654/funder-view/')
    _eq(status, 404, 'missing grant')
    run.step('API: 403 module refusal without csr, 401 without a token, 404 for a missing grant')


# =============================================================== F. Mobile 390 px

def _logo_grant(run, label, **extra):
    g = _grant(run, label, **extra)
    u = _onboard(run, g['id'])
    _logo(run, _branding(run, g['id'])['id'])
    return g, u


def _box(loc):
    b = loc.bounding_box()
    if not b:
        raise AssertionError(f'{loc} has no box')
    return b


@auto('F-100')
def login_page_390(run):
    _, u = _logo_grant(run, 'F100 Grant')
    funder = run.seed['funders']['alpha']
    page = run.page(viewport=(390, 844), path=u['portalPath'])
    h1 = page.get_by_role('heading', name='Sign in')
    h1.wait_for()
    _eq(page.get_by_role('complementary').is_visible(), False, 'hero panel at 390 px')
    logo = page.get_by_role('img', name=funder)
    name = page.locator('main').get_by_text(funder, exact=True)
    lb, nb, hb = _box(logo), _box(name), _box(h1)
    if not (lb['x'] + lb['width'] <= nb['x'] and abs((lb['y'] + lb['height'] / 2) - (nb['y'] + nb['height'] / 2)) < 12):
        raise AssertionError(f'logo {lb} and name {nb} not side by side')
    if nb['width'] < 20 or max(lb['y'] + lb['height'], nb['y'] + nb['height']) > hb['y']:
        raise AssertionError(f'name {nb} hidden or not above Sign in {hb}')
    _eq(page.evaluate('document.documentElement.scrollWidth <= 390'), True, 'page wider than the screen')
    run.step('390 px login: no hero; logo and funder name in one row above "Sign in"', page)


@auto('F-101')
def portal_header_390(run):
    long_name = unique('F101 Long Funder Name Holdings and Industrial Enterprises Private Limited')
    opt = expect_ok(_super(run).call('POST', '/config/', {'category': 'csr_funder', 'value': long_name}), 201)
    g, u = _logo_grant(run, 'F101 Grant', funderId=opt['id'])
    page = _sign_in(run, u, viewport=(390, 844))
    _ready(page)
    bar = page.locator('header.cbar')
    logo, name = bar.locator('img.cbar-logo'), bar.locator('.cbar-name')
    lb, nb = _box(logo), _box(name)
    _eq(name.text_content(), long_name, 'header name')
    if nb['width'] < 40 or abs((lb['y'] + lb['height'] / 2) - (nb['y'] + nb['height'] / 2)) > 12:
        raise AssertionError(f'logo {lb} / name {nb} not in one row or name squeezed')
    clipped = page.evaluate('''(el) => ({ over: el.scrollWidth > el.clientWidth,
        ellipsis: getComputedStyle(el).textOverflow })''', name.element_handle())
    _eq(clipped, {'over': True, 'ellipsis': 'ellipsis'}, 'long name ends in an ellipsis')
    for hidden in ('.cbar-actions', '.cbar-ikf'):
        _eq(bar.locator(hidden).is_visible(), False, f'{hidden} at 390 px')
    run.step('390 px header: logo + long name with ellipsis in one row; buttons and IKF mark hidden', page)
    menu = bar.get_by_role('button', name='Account menu')
    menu.click()
    _eq(_texts(page.get_by_role('menuitem')), ['Change password', 'Sign out'], 'menu items')
    page.get_by_role('menuitem', name='Change password').click()
    dialog = page.get_by_role('dialog')
    dialog.get_by_text('Change Password').wait_for()
    run.step('Account menu -> Change password opens the dialog', page)
    dialog.get_by_role('button', name='Close').click()
    dialog.wait_for(state='detached')
    menu.click()
    page.get_by_role('menuitem', name='Sign out').click()
    page.wait_for_url(re.compile(re.escape(u['portalPath']) + '$'))
    page.get_by_role('heading', name='Sign in').wait_for()
    run.step('Account menu -> Sign out lands on the funder\'s own login', page)


@auto('F-102')
def tab_row_scrolls_390(run):
    page = _alpha_page(run, viewport=(390, 844))
    _ready(page)
    tabs = page.locator('.ctabs')
    dims = page.evaluate('(el) => ({ sw: el.scrollWidth, cw: el.clientWidth, ox: getComputedStyle(el).overflowX })',
                         tabs.element_handle())
    if not (dims['sw'] > dims['cw'] and dims['ox'] == 'auto'):
        raise AssertionError(f'tab row does not scroll on its own: {dims}')
    tabs.evaluate('(el) => { el.scrollLeft = 200; }')
    _eq(page.evaluate('[document.documentElement.scrollWidth <= window.innerWidth, window.scrollX]'), [True, 0],
        'page width and sideways scroll')
    run.step('Tab row scrolls horizontally; the page does not', page)
    tabs.evaluate('(el) => { el.scrollLeft = 0; }')
    page.get_by_role('tab', name='Overview').focus()
    page.keyboard.press('End')
    _selected(page, 'Certificate')
    page.wait_for_timeout(500)
    box = page.get_by_role('tab', name='Certificate').bounding_box()
    if not (box['x'] >= 0 and box['x'] + box['width'] <= 390):
        raise AssertionError(f'selected Certificate tab not scrolled into view: {box}')
    _eq(page.evaluate('[document.documentElement.scrollWidth <= window.innerWidth, window.scrollX]'), [True, 0],
        'page after selecting Certificate')
    run.step('Certificate selected: it scrolls into view inside the tab row', page)


@auto('F-103')
def athletes_table_390(run):
    g = _grant(run, 'F103 Grant')
    for i, st in enumerate(('Scholarship Awarded', 'National Finals', 'Participated')):
        _athlete(run, g['id'], unique(f'F103 Player With A Fairly Long Name {i}'), st, 'U19', 'Goalkeeper')
    page = _sign_in(run, _onboard(run, g['id']), viewport=(390, 844))
    _ready(page)
    _tab(page, 'Athletes (3)')
    panel = _panel(page, 'athletes')
    head = panel.locator('thead')
    hb = _box(head)
    if hb['width'] > 1 or hb['height'] > 1:
        raise AssertionError(f'column headings visible: {hb}')
    _eq(_texts(panel.locator('thead th')), ['Athlete Name', 'Position', 'Category', 'Status'], 'headings kept for readers')
    for row in panel.locator('tbody tr').all():
        cells = row.locator('td').all()
        name_box = _box(cells[0])
        for cell in cells[1:]:
            b = _box(cell)
            if b['y'] < name_box['y'] + name_box['height'] - 1:
                raise AssertionError(f'badge {b} not beneath the name {name_box}')
        pill = _box(row.locator('.cpill'))
        if pill['x'] < 0 or pill['x'] + pill['width'] > 390:
            raise AssertionError(f'status cut off: {pill}')
        cut = page.evaluate('(el) => el.scrollWidth > el.clientWidth', row.locator('.cpill').element_handle())
        _eq(cut, False, 'status text clipped')
    _eq(page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), True, 'page wider than the screen')
    run.step('390 px athletes: headings visually hidden, name on its own line, badges beneath, status whole', page)



# =============================================================== G. 12 Dec 2026 fixes

@auto('F-105')
def one_day_activity_on_overview(run):
    g = _grant(run, 'F105 Grant')
    a = _activity(run, g['id'], unique('F105 One Day'), 'Completed', '2026-08-05', None, kind='workshop')
    page = _sign_in(run, _onboard(run, g['id']))
    _ready(page)
    item = _field_section(page).locator('li.citem').filter(has_text=a['title'])
    item.wait_for()
    _eq(item.locator('.citem-s').text_content(), 'Workshop · Jaipur, Sawai Mansingh Stadium · 5 Aug 2026', 'meta line')
    run.step('a start date alone reads as that day: "Workshop · Jaipur, Sawai Mansingh Stadium · 5 Aug 2026"', page)


@auto('F-106')
def general_year_pill_last(run):
    own = _grant(run, 'F106 Own')
    prev = _grant(run, 'F106 Earlier', financialYear='2025-26', startDate='2025-04-01', endDate='2026-03-31')
    general = _grant(run, 'F106 General', financialYear='', startDate=None, endDate=None)
    u = _onboard(run, own['id'])
    _years(run, u['clientUserId'], [prev['id'], general['id']])
    page = _sign_in(run, u)
    _ready(page)
    bar = page.get_by_role('tablist', name='Financial Year')
    bar.get_by_role('button', name='General').wait_for()
    _eq(_texts(bar.get_by_role('button')), ['FY 2026-27', 'FY 2025-26', 'General'], 'pills')
    run.step('pills "FY 2026-27", "FY 2025-26", "General": General last', page)


@auto('F-107')
def description_not_sent_to_funder(run):
    note = 'E2E internal note'
    g = _grant(run, 'F107 Grant', description=note)
    u = _onboard(run, g['id'])
    body = expect_ok(_client_api(run, u).call('GET', '/client/project/'), 200)
    text = json.dumps(body)
    if note in text or '"description"' in text:
        raise AssertionError(f'/client/project/ carries the description: {text[:600]}')
    run.step('funder: /api/client/project/ has no description')
    view = expect_ok(_role_api(run, 'viewer').call('GET', f'/csr/projects/{g["id"]}/funder-view/'), 200)
    for row in [view['project']] + list(view.get('projects') or []):
        if 'description' in row or note in json.dumps(row):
            raise AssertionError(f'funder-view grant carries the description: {row}')
    run.step('preview: funder-view project and projects have no description')


@auto('F-108')
def funder_view_year_list(run):
    g = _grant(run, 'F108 Own')
    p = _grant(run, 'F108 Earlier', financialYear='2025-26', startDate='2025-04-01', endDate='2026-03-31')
    z = _grant(run, 'F108 Not Listed')
    u = _onboard(run, g['id'])
    _years(run, u['clientUserId'], [p['id']])
    api = _role_api(run, 'viewer')
    view = expect_ok(api.call('GET', f'/csr/projects/{g["id"]}/funder-view/'), 200)
    own = [r['id'] for r in expect_ok(_client_api(run, u).call('GET', '/client/project/'), 200)]
    _eq([r['id'] for r in view['projects']], [g['id'], p['id']], 'projects')
    _eq([r['id'] for r in view['projects']], own, 'projects against /client/project/')
    _eq(view['project']['id'], g['id'], 'project')
    run.step('funder-view: projects = the login\'s list (own grant first, then the other year); project = G')
    other = expect_ok(api.call('GET', f'/csr/projects/{g["id"]}/funder-view/?project_id={p["id"]}'), 200)
    _eq(other['project']['id'], p['id'], 'project with ?project_id')
    run.step('?project_id=<P>: project is P')
    status, _ = api.call('GET', f'/csr/projects/{g["id"]}/funder-view/?project_id={z["id"]}')
    _eq(status, 404, 'grant not on the list')
    run.step('?project_id=<Z> not on the list: 404')
    alone = expect_ok(api.call('GET', f'/csr/projects/{z["id"]}/funder-view/'), 200)
    _eq([r['id'] for r in alone['projects']], [z['id']], 'projects of a grant with no login')
    run.step('a grant with no login: projects is that grant alone')


@auto('F-109')
def date_only_planned_is_held_back(run):
    g = _grant(run, 'F109 Grant')
    p3 = _activity(run, g['id'], unique('F109 Planned Date Only'), 'Planned', None, None, date=_d(-10))
    if (p3.get('startDate'), p3.get('endDate')) != (None, None):
        raise AssertionError(f'P3 stored with dates {p3}')
    api = _client_api(run, _onboard(run, g['id']))
    _eq([a['id'] for a in expect_ok(api.call('GET', '/client/activities/'), 200) if a['id'] == p3['id']], [],
        'P3 with the switch off')
    run.step('switch off: the Planned activity whose only date has passed is not sent to the funder')
    expect_ok(_super(run).call('PATCH', f'/csr/projects/{g["id"]}/', {'showHeldBackToFunder': True}), 200)
    rows = [a for a in expect_ok(api.call('GET', '/client/activities/'), 200) if a['id'] == p3['id']]
    _eq([a['datePassed'] for a in rows], [True], 'P3 with the switch on')
    run.step('switch on: listed with datePassed true')
