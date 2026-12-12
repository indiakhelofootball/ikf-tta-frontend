"""Automated staff cases S-01 to S-75, S-155, S-160, S-162 (login, shell, rail, account,
dashboard, activities).
See cases/md/staff.md for each case's text."""

import base64
import datetime
import json
import re
import struct
import time
import zlib
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import expect

from harness.browser import API, FE
from harness.runner import auto

from .helpers import assert_no_text, django_shell, expect_ok, funder_page, new_grant, unique, wait_text

MODULE_MSG = 'You do not have permission to perform this action on this module.'
FULL_RAIL = ['Dashboard', 'Projects', 'Partners', 'Contacts', 'Programmes & Workshops', 'Reports',
             'Work Utilisation']


expect.set_options(timeout=15000)

_tokens = {}


def _when_unlocked(fn):
    """Setup only. Other suites share this SQLite file, so a write can meet "database is
    locked"; the request is rolled back (ATOMIC_REQUESTS), so asking again is safe."""
    for attempt in range(5):
        try:
            return fn()
        except AssertionError as e:
            if 'OperationalError' not in str(e) or attempt == 4:
                raise
            time.sleep(2)


def _api(run, role):
    if role not in _tokens:
        _tokens[role] = _when_unlocked(lambda: run.api(role))
    return _tokens[role]


def _grant(run, **kw):
    signed_in = SimpleNamespace(seed=run.seed, api=lambda role: _api(run, role))
    return _when_unlocked(lambda: new_grant(signed_in, **kw))


def _day(offset=0):
    return (datetime.date.today() + datetime.timedelta(days=offset)).isoformat()


def _path(page):
    return urlparse(page.url).path


def _wait_path(page, path, timeout=20000):
    if callable(path):
        page.wait_for_url(lambda u: path(urlparse(u).path), timeout=timeout)
    else:
        page.wait_for_url(lambda u: urlparse(u).path == path, timeout=timeout)


def _exact(text):
    return re.compile('^' + re.escape(text) + '$')


def _session(run, role):
    """A page signed in as `role`. The sign-in behind it can time out while other
    suites hold the shared database, so it is tried again; no case asserts on it."""
    for attempt in range(3):
        try:
            return run.page(role)
        except PlaywrightTimeout:
            if attempt == 2:
                raise


def _staff(run, role, path, rail=False):
    page = _session(run, role)
    if rail:
        page.context.add_init_script("try { localStorage.setItem('tta_sidebar', 'open'); } catch (e) {}")
    page.goto(FE + path)
    page.wait_for_load_state('networkidle')
    return page


def _csr_login(run):
    page = run.page()
    page.goto(FE + '/csr/login')
    page.get_by_role('heading', name='Welcome back').wait_for()
    return page


def _submit_sign_in(page, button):
    """Click and wait for the login answer. A 500 here is the shared SQLite file being
    locked by another suite, so it is tried again; a lasting 500 still fails the case."""
    for _ in range(6):
        with page.expect_response(lambda r: urlparse(r.url).path == '/api/auth/login/', timeout=45000) as info:
            button.click()
        if info.value.status != 500:
            return
        page.wait_for_timeout(1500)
    raise AssertionError('POST /api/auth/login/ kept answering 500')


def _csr_fill(page, email, password):
    page.get_by_placeholder('Email address').fill(email)
    page.get_by_placeholder('Password').fill(password)
    return page.get_by_role('button', name='Log in', exact=True)


def _csr_sign_in(page, email, password):
    _submit_sign_in(page, _csr_fill(page, email, password))


def _funder(run):
    for attempt in range(4):
        try:
            return funder_page(run)
        except PlaywrightTimeout:
            if attempt == 3:
                raise


def _tta_sign_in(run, role):
    u = run.user(role)
    page = run.page()
    page.goto(FE + '/login')
    page.get_by_label('Email Address').fill(u['email'])
    page.locator('input[type=password]').fill(u['password'])
    _submit_sign_in(page, page.locator('button[type=submit]'))
    return page


def _track(page, path_re, method=None):
    seen = []

    def note(req):
        if re.search(path_re, urlparse(req.url).path) and (method is None or req.method == method):
            seen.append(req)
    page.on('request', note)
    return seen


class _Hold:
    """Hold matching requests until release(), to see the screen while it waits."""

    def __init__(self, page, path_re, method='GET', query=None):
        self.page, self.held = page, []
        self.method = method
        self.open = False

        def match(url):
            p = urlparse(url)
            return bool(re.search(path_re, p.path)) and (query is None or query in p.query)
        page.route(match, self._handle)

    def _handle(self, route):
        if self.open or route.request.method != self.method:
            route.continue_()
            return
        self.held.append(route)

    def wait_held(self):
        for _ in range(200):
            if self.held:
                return
            self.page.wait_for_timeout(50)
        raise AssertionError('the held request was never sent')

    def release(self):
        self.open = True
        held, self.held = self.held, []
        for r in held:
            r.continue_()


def _rewrite_list(page, path_re, keep, query=None):
    """Answer a GET list with the real server rows, keeping only those `keep` accepts."""

    def match(url):
        p = urlparse(url)
        return bool(re.search(path_re, p.path)) and (query is None or query in p.query)

    def handle(route):
        if route.request.method != 'GET':
            route.continue_()
            return
        resp = route.fetch()
        body = resp.json()
        rows = body.get('results', []) if isinstance(body, dict) else body
        rows = [r for r in rows if keep(r)]
        body = dict(body, results=rows, count=len(rows)) if isinstance(body, dict) else rows
        route.fulfill(response=resp, json=body)
    page.route(match, handle)
    return match


def _inr(v):
    n = float(v or 0)
    if n >= 10000000:
        return f'₹{n / 10000000:.2f} Cr'
    if n >= 100000:
        return f'₹{n / 100000:.2f} L'
    s = str(int(round(n)))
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


def _stat(page, key):
    card = page.locator('.stat').filter(has=page.locator('.stat-k', has_text=_exact(key)))
    return card.locator('.stat-v').inner_text().strip(), card.locator('.trend').inner_text().strip()


def _rail(page):
    return [t.strip() for t in page.locator('nav.sidebar-nav .sidebar-label').all_inner_texts()]


def _rail_sequence(page):
    return page.evaluate("""() => [...document.querySelectorAll('nav.sidebar-nav > *')]
        .map(e => e.classList.contains('sidebar-divider') ? '|' : e.innerText.trim())""")


def _png(w=2, h=2):
    raw = b''.join(b'\x00' + b'\x20\x80\x40' * w for _ in range(h))

    def chunk(kind, data):
        c = struct.pack('>I', len(data)) + kind + data
        return c + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


def _phone():
    return '7' + f'{int(time.time() * 1000) % 1000000000:09d}'


def _shell(run, code):
    out = django_shell(run.seed, code)
    m = re.search(r'RESULT=(.*)', out)
    if not m:
        raise AssertionError(f'django shell gave no RESULT: {out[-500:]}')
    return m.group(1).strip()


def _new_partner(run, active=True):
    name = unique('E2E S1 Partner')
    ids = _shell(run, f"""
from config.models import ConfigOption
from csr.models import CSRPartner
o = ConfigOption.objects.create(category='vendor_name', value={name!r}, is_active=True)
p = CSRPartner.objects.create(vendor_name=o, partner_category_id={run.seed['ids']['partner_category']}, is_active={active!r})
print('RESULT=%d,%d' % (o.id, p.id))
""")
    opt_id, rec_id = (int(x) for x in ids.split(','))
    return {'name': name, 'optionId': opt_id, 'recordId': rec_id}


def _activity(run, grant_id, kind='workshop', **kw):
    s = run.seed
    body = {
        'projectId': grant_id, 'title': unique('E2E S1 Activity'),
        'activityTypeId': s['ids'][f'type_{kind}'], 'status': 'Completed',
        'startDate': _day(-3), 'date': _day(-3), 'trialCityId': s['cities']['jaipur'],
        'location': 'Ground 1', 'deliveryMode': 'Self' if kind in ('workshop', 'training') else '',
        'visibleToClient': True,
    }
    if kind == 'workshop':
        body['workshopId'] = s['ids']['programme']
    if kind == 'training':
        body['trainingProgrammeId'] = s['ids']['programme']
    body.update(kw)
    return _when_unlocked(
        lambda: expect_ok(_api(run, 'super').call('POST', '/csr/activities/', body), 201))


def _form(run, role, grant_id, **kw):
    page = _staff(run, role, f'/csr/activities/new?project={grant_id}', **kw)
    page.locator('form.pform').wait_for()
    expect(page.locator('#a-type')).to_be_enabled()
    return page


def _pick(page, field, label):
    page.locator(f'#{field}').click()
    page.locator(f'#{field}-list li[role=option]').filter(
        has=page.locator('.cbx-label', has_text=_exact(label))).first.click()
    expect(page.locator(f'#{field}')).to_have_value(label)


def _options(page, field):
    page.locator(f'#{field}').click()
    page.locator(f'#{field}-list').wait_for()
    labels = [t.strip() for t in page.locator(f'#{field}-list li[role=option] .cbx-label').all_inner_texts()]
    page.keyboard.press('Escape')
    return labels


def _grant_tab(run, role, grant_id, tab='Activities'):
    page = _staff(run, role, f'/csr/{grant_id}')
    page.get_by_role('tab', name=re.compile('^' + tab + r'( \(\d+\))?$')).click()
    return page


def _row(page, title):
    return page.locator('.lwrap').filter(has=page.locator('.t1', has_text=_exact(title)))


def _fmt_day(page, iso):
    return page.evaluate(
        "(v) => new Date(v).toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' })", iso)


def _save(page):
    page.locator('.pform-actions button[type=submit]').click()


# ---------------------------------------------------------------- A. Login, shell, rail, account

@auto('S-01')
def csr_login_page_renders(run):
    page = _csr_login(run)
    wait_text(page, 'Together, we create opportunities that change lives through football.')
    expect(page.get_by_placeholder('Email address')).to_be_visible()
    expect(page.get_by_placeholder('Password')).to_be_visible()
    wait_text(page, 'Forgotten your password? Ask your administrator to reset it.')
    expect(page.get_by_role('button', name='Log in', exact=True)).to_be_visible()
    expect(page.get_by_role('button', name='Use a one-time code')).to_be_visible()
    expect(page.get_by_text('or', exact=True)).to_be_visible()
    expect(page.locator('aside.sidebar')).to_have_count(0)
    run.step('CSR login: heading, line, both inputs, reset note, Log in, "or", one-time code; no sidebar', page)


@auto('S-02')
def csr_login_empty_validation(run):
    page = _csr_login(run)
    sent = _track(page, r'/api/auth/login/$')
    page.get_by_role('button', name='Log in', exact=True).click()
    wait_text(page, 'Email is required')
    wait_text(page, 'Password is required')
    email_box = page.locator('.MuiTextField-root').filter(has=page.get_by_placeholder('Email address'))
    pw_box = page.locator('.MuiTextField-root').filter(has=page.get_by_placeholder('Password'))
    expect(email_box.locator('.MuiFormHelperText-root')).to_have_text('Email is required')
    expect(pw_box.locator('.MuiFormHelperText-root')).to_have_text('Password is required')
    page.wait_for_timeout(500)
    if sent:
        raise AssertionError(f'a login request was sent: {sent[0].url}')
    run.step('Empty submit: "Email is required" and "Password is required" under each field; no request', page)


@auto('S-03')
def csr_login_format_validation(run):
    page = _csr_login(run)
    sent = _track(page, r'/api/auth/login/$')
    page.get_by_placeholder('Email address').fill('abc')
    page.get_by_placeholder('Password').fill('12345')
    page.get_by_role('button', name='Log in', exact=True).click()
    wait_text(page, 'Please enter a valid email address')
    wait_text(page, 'Password must be at least 6 characters long')
    page.wait_for_timeout(500)
    if sent:
        raise AssertionError('a login request was sent for an invalid form')
    run.step('"abc" / "12345": valid-email and 6-character messages; no request', page)


@auto('S-04')
def csr_login_wrong_password(run):
    page = _csr_login(run)
    hold = _Hold(page, r'/api/auth/login/$', method='POST')
    _csr_fill(page, run.user('editor')['email'], 'Wrong-Pass-999').click()
    hold.wait_held()
    expect(page.get_by_role('button', name='Signing in...')).to_be_visible()
    run.step('While the request waits the button reads "Signing in..."', page)
    hold.release()
    expect(page.locator('.MuiAlert-root')).to_have_text('Invalid email or password')
    if _path(page) != '/csr/login':
        raise AssertionError(f'left the login page: {page.url}')
    run.step('Then the Alert "Invalid email or password" and the user stays on /csr/login', page)
    status, body = run.api().call('POST', '/auth/login/', {'email': run.user('editor')['email'],
                                                          'password': 'Wrong-Pass-999'})
    if status != 401 or (body or {}).get('message') != 'Invalid email or password':
        raise AssertionError(f'expected 401 Invalid email or password, got {status} {body}')
    run.step('API: POST /api/auth/login/ with a wrong password is 401 "Invalid email or password"')


@auto('S-05')
def csr_login_disabled_account(run):
    u = run.user('disabled')
    page = _csr_login(run)
    _csr_sign_in(page, u['email'], u['password'])
    expect(page.locator('.MuiAlert-root')).to_have_text('Invalid email or password')
    if _path(page) != '/csr/login':
        raise AssertionError(f'left the login page: {page.url}')
    run.step('Disabled account, correct password: Alert "Invalid email or password"; stays on /csr/login', page)
    right = run.api().call('POST', '/auth/login/', {'email': u['email'], 'password': u['password']})
    status, body = right
    if status != 401 or body != {'success': False, 'message': 'Invalid email or password'}:
        raise AssertionError(f'expected 401 {{success: false, message: "Invalid email or password"}}, got {status} {body}')
    wrong = run.api().call('POST', '/auth/login/', {'email': u['email'], 'password': 'Wrong-Pass-999'})
    if wrong != right:
        raise AssertionError(f'correct password {right} differs from wrong password {wrong}: the answer discloses the account')
    run.step('API: 401 "Invalid email or password", no tokens, identical to the wrong-password answer')


@auto('S-06')
def staff_sign_in_lands_on_dashboard(run):
    u = run.user('editor')
    page = _csr_login(run)
    _csr_sign_in(page, u['email'], u['password'])
    _wait_path(page, '/csr')
    expect(page.locator('.dashboard-header h1')).to_have_text('CSR Dashboard')
    expect(page.locator('.dashboard-breadcrumb')).to_have_text('Home / CSR Dashboard')
    run.step('Staff sign-in lands on /csr with "CSR Dashboard" and "Home / CSR Dashboard"', page)


@auto('S-07')
def funder_at_csr_door_goes_to_portal(run):
    u = run.user('funder_alpha')
    page = _csr_login(run)
    _csr_sign_in(page, u['email'], u['password'])
    _wait_path(page, lambda p: p == '/client' or p.startswith('/client/'))
    page.wait_for_load_state('networkidle')
    if not _path(page).startswith('/client'):
        raise AssertionError(f'funder ended on {page.url}')
    expect(page.locator('aside.sidebar--csr')).to_have_count(0)
    run.step(f'Funder signing in at /csr/login goes to the portal ({_path(page)}); no CSR rail', page)


@auto('S-08')
def signed_in_csr_login_redirects(run):
    page = _staff(run, 'editor', '/csr/login')
    _wait_path(page, '/csr')
    run.step('Signed-in staff opening /csr/login is sent to /csr', page)
    fp = _funder(run)
    fp.goto(FE + '/csr/login')
    _wait_path(fp, lambda p: p == '/client' or p.startswith('/client/'))
    if _path(fp) == '/csr/login':
        raise AssertionError('funder stayed on /csr/login')
    run.step(f'Signed-in funder opening /csr/login is sent to {_path(fp)}', fp)


@auto('S-09')
def tta_user_without_csr_at_csr_door(run):
    u = run.user('tta_only')
    page = _csr_login(run)
    _csr_sign_in(page, u['email'], u['password'])
    _wait_path(page, '/unauthorized')
    wait_text(page, 'Access Denied')
    wait_text(page, "You don't have permission to access this page. Please contact your administrator "
                    'if you believe this is an error.')
    expect(page.get_by_role('button', name='Go Back')).to_be_visible()
    expect(page.get_by_role('button', name='Dashboard')).to_be_visible()
    run.step('TTA-only user lands on /unauthorized: "Access Denied", the text, Go Back and Dashboard', page)


@auto('S-10')
def otp_invalid_phone(run):
    page = _csr_login(run)
    sent = _track(page, r'/api/auth/otp/request/$')
    page.get_by_role('button', name='Use a one-time code').click()
    page.get_by_placeholder('10-digit mobile number').fill('12345')
    page.get_by_role('button', name='Send code').click()
    wait_text(page, 'Enter a valid 10-digit mobile number.')
    page.wait_for_timeout(500)
    if sent:
        raise AssertionError('an OTP request was sent for an invalid number')
    run.step('"12345" + Send code: "Enter a valid 10-digit mobile number."; no request', page)
    page.get_by_role('button', name='Back to password').click()
    expect(page.get_by_placeholder('Email address')).to_be_visible()
    expect(page.get_by_role('button', name='Log in', exact=True)).to_be_visible()
    run.step('"Back to password" returns to the password form', page)
    status, body = run.api().call('POST', '/auth/otp/request/', {'phone': '12345'})
    if status != 400 or (body or {}).get('message') != 'Enter a valid 10-digit mobile number.':
        raise AssertionError(f'expected 400, got {status} {body}')
    run.step('API: POST /api/auth/otp/request/ "12345" is 400 with the same message')


def _otp_user(run, role, grants=()):
    phone = _phone()
    email = f's1otp{phone}@e2e.test'
    code = '482913'
    grant_lines = ''.join(
        f"UserModulePermission.objects.create(user=u, module={m!r}, can_view=True, can_edit={e!r})\n"
        for m, e in grants)
    _shell(run, f"""
import datetime, hashlib
from django.contrib.auth import get_user_model
from django.utils import timezone
from otp.models import OTPCode
from permissions.models import UserModulePermission
u = get_user_model().objects.create_user(email={email!r}, password='E2e-Pass-2026', role={role!r},
                                         first_name='E2E', last_name='Otp', phone={phone!r})
{grant_lines}OTPCode.objects.create(phone={phone!r}, code_hash=hashlib.sha256({code!r}.encode()).hexdigest(),
                       expires_at=timezone.now() + datetime.timedelta(seconds=900))
print('RESULT=ok')
""")
    return phone, code


def _stub_otp_request(page):
    page.route(lambda url: urlparse(url).path == '/api/auth/otp/request/',
               lambda route: route.fulfill(status=200, json={
                   'success': True, 'message': 'If an account exists for this number, an OTP has been sent.'}))


@auto('S-11')
def otp_send_countdown_wrong_code(run):
    phone, code = _otp_user(run, 'CSR_OPS', [('csr', False)])
    page = _csr_login(run)
    _stub_otp_request(page)
    page.get_by_role('button', name='Use a one-time code').click()
    page.get_by_placeholder('10-digit mobile number').fill(phone)
    page.get_by_role('button', name='Send code').click()
    wait_text(page, f'We sent a 6-digit code to {phone}.')
    wait_text(page, 'Resend available in 60s')
    run.step('Stubbed send (no SMS gateway locally): "We sent a 6-digit code to <phone>." and 60s', page)
    wait_text(page, re.compile(r'^Resend available in 5\ds$'), timeout=5000)
    run.step('The countdown is counting down', page)
    expect(page.get_by_role('button', name='Resend code')).to_be_visible(timeout=75000)
    run.step('At 0 the "Resend code" link appears', page)
    page.get_by_role('button', name='Use a different number').click()
    expect(page.get_by_placeholder('10-digit mobile number')).to_be_visible()
    run.step('"Use a different number" goes back to the phone step', page)
    page.get_by_role('button', name='Send code').click()
    page.get_by_placeholder('000000').fill('12')
    page.get_by_role('button', name='Verify and sign in').click()
    wait_text(page, 'Enter the 6-digit code sent to your phone.')
    run.step('"12": "Enter the 6-digit code sent to your phone."', page)
    wrong = '111111' if code != '111111' else '222222'
    page.get_by_placeholder('000000').fill(wrong)
    page.get_by_role('button', name='Verify and sign in').click()
    wait_text(page, 'Incorrect OTP. 2 attempt(s) left.')
    run.step('A wrong 6-digit code: the server message "Incorrect OTP. 2 attempt(s) left."', page)


@auto('S-12')
def otp_refused_for_funder(run):
    phone, code = _otp_user(run, 'CSR_CLIENT')
    page = _csr_login(run)
    _stub_otp_request(page)
    page.get_by_role('button', name='Use a one-time code').click()
    page.get_by_placeholder('10-digit mobile number').fill(phone)
    page.get_by_role('button', name='Send code').click()
    page.get_by_placeholder('000000').fill(code)
    page.get_by_role('button', name='Verify and sign in').click()
    wait_text(page, 'This login method is not available for your account.')
    if _path(page) != '/csr/login':
        raise AssertionError(f'left the login page: {page.url}')
    run.step('A funder entering a valid code: "This login method is not available for your account."', page)
    status, body = run.api().call('POST', '/auth/otp/verify/', {'phone': phone, 'code': code})
    if status != 403 or 'not available for your account' not in str(body):
        raise AssertionError(f'expected 403, got {status} {body}')
    run.step('API: POST /api/auth/otp/verify/ for the funder is 403 with the same message')


@auto('S-13')
def tta_sidebar_door_into_csr(run):
    page = _tta_sign_in(run, 'editor_tta')
    _wait_path(page, '/dashboard')
    page.locator('nav.sidebar-nav a[href="/csr"]').wait_for()
    expect(page.locator('aside.sidebar--csr')).to_have_count(0)
    run.step('editor_tta (csr + trials) signs in on /login and lands on /dashboard with the TTA sidebar', page)
    page.locator('nav.sidebar-nav a[href="/csr"]').click()
    _wait_path(page, '/csr')
    expect(page.locator('aside.sidebar--csr')).to_have_count(1)
    expect(page.locator('aside.sidebar')).to_have_count(1)
    run.step('Clicking "CSR" goes to /csr and the CSR rail replaces the TTA sidebar', page)


@auto('S-14')
def csr_only_user_sent_into_csr(run):
    page = _tta_sign_in(run, 'editor')
    _wait_path(page, '/csr')
    expect(page.locator('aside.sidebar--csr')).to_have_count(1)
    run.step('CSR-only user signing in on /login is replaced onto /csr', page)


@auto('S-15')
def rail_for_csr_editor(run):
    page = _staff(run, 'editor', '/csr')
    page.get_by_role('button', name='Toggle sidebar').click()
    page.locator('nav.sidebar-nav .sidebar-label', has_text='Work Utilisation').wait_for()
    got = _rail(page)
    if got != FULL_RAIL:
        raise AssertionError(f'rail items {got}')
    expect(page.locator('.sidebar-brand h2')).to_have_text('CSR')
    expect(page.locator('.sidebar-brand-words > span')).to_have_text('Project Delivery')
    expect(page.locator('.sidebar-promo p')).to_have_text('Building a better tomorrow through meaningful action today.')
    run.step('CSR editor rail: the seven items in order, no Funders/Branding/Switch to TTA; title and footer', page)


@auto('S-16')
def rail_for_admin_and_super(run):
    want = FULL_RAIL + ['|', 'Funders', 'Branding', '|', 'Switch to TTA']
    for role in ('super', 'admin'):
        page = _staff(run, role, '/csr', rail=True)
        page.locator('nav.sidebar-nav .sidebar-label', has_text='Switch to TTA').wait_for()
        got = _rail_sequence(page)
        if got != want:
            raise AssertionError(f'{role} rail {got}')
        run.step(f'{role}: every S-15 item, divider, Funders, Branding, divider, Switch to TTA', page)


@auto('S-17')
def switch_to_tta(run):
    page = _staff(run, 'editor', '/csr', rail=True)
    page.locator('nav.sidebar-nav .sidebar-label', has_text='Work Utilisation').wait_for()
    if 'Switch to TTA' in _rail(page):
        raise AssertionError('csr-only staff sees Switch to TTA')
    run.step('(a) csr-only staff: no "Switch to TTA"', page)
    page = _staff(run, 'editor_tta', '/csr', rail=True)
    link = page.locator('nav.sidebar-nav a', has_text='Switch to TTA')
    link.wait_for()
    run.step('(b) staff with csr and a TTA module (trials): "Switch to TTA" is there', page)
    link.click()
    _wait_path(page, '/dashboard')
    expect(page.locator('aside.sidebar--csr')).to_have_count(0)
    run.step('Clicking it goes to / and on to /dashboard in the TTA layout', page)


@auto('S-18')
def active_rail_item_on_grant_page(run):
    g = run.seed['grants']['main']
    page = _staff(run, 'viewer', f'/csr/{g}', rail=True)
    page.get_by_role('tab', name='Overview').wait_for()
    active = page.locator('nav.sidebar-nav a.sidebar-link.active')
    expect(active).to_have_count(1)
    expect(active).to_have_text('Projects')
    run.step(f'/csr/{g}: only "Projects" is highlighted', page)
    page.goto(FE + '/csr/partners')
    page.wait_for_load_state('networkidle')
    expect(active).to_have_count(1)
    expect(active).to_have_text('Partners')
    run.step('/csr/partners: only "Partners" is highlighted', page)


@auto('S-19')
def rail_account_menu(run):
    page = _staff(run, 'editor', '/csr', rail=True)
    who = page.get_by_role('button', name=re.compile('^Account menu for '))
    who.click()
    page.get_by_role('menuitem', name='Account').click()
    _wait_path(page, '/csr/account')
    page.locator('.csrx-page .ph h2', has_text=_exact('Account')).wait_for()
    run.step('Account menu > Account opens /csr/account', page)
    who.click()
    page.get_by_role('menuitem', name='Sign out').click()
    _wait_path(page, '/csr/login')
    page.get_by_role('heading', name='Welcome back').wait_for()
    token = page.evaluate("() => localStorage.getItem('tta_token')")
    if token:
        raise AssertionError('the token is still stored after Sign out')
    run.step('Account menu > Sign out ends the session and lands on /csr/login', page)


@auto('S-20')
def account_page_content(run):
    before = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=5)
    _when_unlocked(lambda: run.api('editor'))
    page = _session(run, 'editor')
    with page.expect_response(lambda r: urlparse(r.url).path == '/api/auth/profile/') as info:
        page.goto(FE + '/csr/account')
    page.locator('.csrx-page .ph h2', has_text=_exact('Account')).wait_for()
    wait_text(page, 'Who you are signed in as, and what this account can reach.')
    last = (info.value.json() or {}).get('last_login')
    if not last or datetime.datetime.fromisoformat(last.replace('Z', '+00:00')) < before:
        raise AssertionError(f'last_login {last!r} was not written by the sign-in made at {before.isoformat()}')
    shown = page.evaluate("""(v) => new Date(v).toLocaleString('en-IN', {
        day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })""", last)

    def fact(label):
        cell = page.locator('.facts .fc').filter(has=page.locator('.fl', has_text=_exact(label)))
        expect(cell.locator('.fv')).not_to_have_text('Loading…')
        return cell.locator('.fv').inner_text().strip()
    u = run.user('editor')
    expect(page.locator('.facts .fc .fl')).to_have_text(['Role', 'Email', 'Last signed in'])
    got = {k: fact(k) for k in ('Role', 'Email', 'Last signed in')}
    want = {'Role': u['role'], 'Email': u['email'], 'Last signed in': shown}
    if got != want:
        raise AssertionError(f'facts {got} != {want}')
    wait_text(page, 'Access is granted per module by an administrator. Ask one to change anything here.')
    expect(page.locator('.acct-row-name')).to_have_text(['CSR', 'Payments', 'Work orders', 'Vendors'])
    expect(page.locator('.acct-row .pill')).to_have_text(['Edit', 'No access', 'No access', 'No access'])
    expect(page.locator('.acct-actions').get_by_role('button', name='Sign out')).to_be_visible()
    run.step('Account: Role, Email, "Last signed in" from the profile (no Signed in at, no Status), '
             'four module rows, Sign out', page)


@auto('S-21')
def account_page_sign_out(run):
    page = _staff(run, 'viewer', '/csr/account')
    page.locator('.acct-actions').get_by_role('button', name='Sign out').click()
    _wait_path(page, '/csr/login')
    run.step('Sign out on /csr/account lands on /csr/login', page)
    page.goto(FE + '/csr')
    _wait_path(page, '/csr/login')
    run.step('Opening /csr afterwards returns to /csr/login', page)


@auto('S-22')
def header_back_button(run):
    page = _staff(run, 'viewer', '/csr', rail=True)
    page.locator('.panel.stats').wait_for()
    expect(page.locator('.dashboard-header').get_by_role('button', name='Go back')).to_have_count(0)
    run.step('No "Go back" on /csr', page)
    page.locator('nav.sidebar-nav a', has_text='Partners').click()
    _wait_path(page, '/csr/partners')
    back = page.locator('.dashboard-header').get_by_role('button', name='Go back')
    expect(back).to_be_visible()
    run.step('"Go back" is present on /csr/partners', page)
    back.click()
    _wait_path(page, '/csr')
    run.step('Clicking it returns to /csr', page)


@auto('S-23')
def session_expiry_returns_to_csr_door(run):
    page = _staff(run, 'viewer', '/csr/reports')
    page.evaluate("() => { localStorage.removeItem('tta_refresh'); localStorage.setItem('tta_token', 'corrupt.token.x'); }")
    run.step('On /csr/reports: refresh token removed, access token corrupted', page)
    page.reload()
    _wait_path(page, '/csr/login')
    run.step('After reload the user is on /csr/login (not /login)', page)


@auto('S-24')
def view_only_user_on_edit_routes(run):
    g = run.seed['grants']['main']
    page = _staff(run, 'viewer', '/csr/partners')
    for path in (f'/csr/activities/new?project={g}', '/csr/partners/new',
                 f'/csr/reports/new?project={g}', f'/csr/contacts/new?project={g}'):
        page.goto(FE + path)
        box = page.locator('.empty[role=alert]')
        expect(box.locator('h3')).to_have_text('You can view CSR, but not change it')
        expect(box.locator('p')).to_have_text('Ask an admin for edit access to make this change.')
        expect(box.get_by_role('button', name='Go back')).to_be_visible()
        expect(page.locator('aside.sidebar--csr')).to_have_count(1)
        run.step(f'{path}: no-edit notice inside the CSR shell', page)
    page.goto(FE + '/csr/partners')
    page.wait_for_load_state('networkidle')
    page.goto(FE + f'/csr/activities/new?project={g}')
    page.locator('.empty[role=alert]').get_by_role('button', name='Go back').click()
    _wait_path(page, '/csr/partners')
    run.step('"Go back" returns to the previous page (/csr/partners)', page)


@auto('S-25')
def no_csr_grant_on_edit_route(run):
    page = _staff(run, 'tta_only', '/csr/partners/new')
    _wait_path(page, '/unauthorized')
    wait_text(page, 'Access Denied')
    assert_no_text(page, 'You can view CSR, but not change it')
    run.step('TTA-only user on /csr/partners/new: /unauthorized "Access Denied", not the no-edit page', page)


@auto('S-26')
def funder_kept_out_of_csr_shell(run):
    page = _funder(run)
    for path in ('/csr', '/csr/account', '/csr/branding'):
        page.goto(FE + path)
        _wait_path(page, lambda p: p == '/client' or p.startswith('/client/'))
        page.wait_for_load_state('networkidle')
        expect(page.locator('aside.sidebar--csr')).to_have_count(0)
        run.step(f'Funder opening {path} is sent to {_path(page)}; no CSR rail', page)
    api = _api(run, 'funder_alpha')
    status, body = api.call('GET', '/csr/projects/')
    if status != 403 or (body or {}).get('detail') != MODULE_MSG:
        raise AssertionError(f'/csr/projects/: expected 403 module msg, got {status} {body}')
    status, body = api.call('GET', '/csr/branding/')
    if status != 403 or (body or {}).get('detail') != 'Admins only.':
        raise AssertionError(f'/csr/branding/: expected 403 Admins only., got {status} {body}')
    run.step('API as the funder: /api/csr/projects/ 403 module msg; /api/csr/branding/ 403 "Admins only."')


@auto('S-27')
def old_routes_redirect(run):
    page = _staff(run, 'viewer', '/csr/activities')
    _wait_path(page, '/csr')
    run.step('/csr/activities lands on /csr', page)
    page.goto(FE + '/csr/activity-types')
    _wait_path(page, '/csr')
    run.step('/csr/activity-types lands on /csr', page)


@auto('S-28')
def leftover_certificate_row_and_rail(run):
    u = run.user('cert_only')
    page = _csr_login(run)
    page.context.add_init_script("try { localStorage.setItem('tta_sidebar', 'open'); } catch (e) {}")
    _csr_sign_in(page, u['email'], u['password'])
    _wait_path(page, '/unauthorized')
    run.step('Leftover csr_certificate row only: sign-in at /csr/login lands on /unauthorized', page)
    page.goto(FE + '/csr/account')
    page.locator('.csrx-page .ph h2', has_text=_exact('Account')).wait_for()
    page.wait_for_load_state('networkidle')
    got = _rail(page)
    if got:
        raise AssertionError(f'rail {got}')
    run.step('On /csr/account the rail has no item', page)
    status, body = _api(run, 'cert_only').call('GET', '/csr/projects/')
    if status != 403 or (body or {}).get('detail') != MODULE_MSG:
        raise AssertionError(f'expected 403 module msg, got {status} {body}')
    grants = expect_ok(_api(run, 'cert_only').call('GET', '/permissions/me/'), 200).get('grants') or {}
    if 'csr_certificate' in grants:
        raise AssertionError(f'csr_certificate reported: {grants}')
    run.step('API: GET /api/csr/projects/ is 403 module msg; /permissions/me/ does not report csr_certificate')


# ---------------------------------------------------------------- B. Dashboard

def _dashboard(run, role, keep=None, only=None):
    page = _session(run, role)
    if keep is not None:
        _rewrite_list(page, r'^/api/csr/projects/$', keep)
    if only is not None:
        real = [expect_ok(_api(run, role).call('GET', f'/csr/projects/{i}/'), 200) for i in only]
        page.route(lambda url: urlparse(url).path == '/api/csr/projects/',
                   lambda route: route.fulfill(json={'count': len(real), 'next': None, 'previous': None,
                                                     'results': real}))
    with page.expect_response(lambda r: urlparse(r.url).path == '/api/csr/projects/'
                              and r.request.method == 'GET') as info:
        page.goto(FE + '/csr')
    rows = info.value.json()
    rows = rows.get('results', []) if isinstance(rows, dict) else rows
    if keep is not None:
        rows = [r for r in rows if keep(r)]
    page.locator('.panel.stats').wait_for()
    return page, rows


@auto('S-29')
def dashboard_with_open_grants(run):
    page, rows = _dashboard(run, 'editor')
    open_rows = [p for p in rows if p['status'] != 'Closed']
    funders = {p.get('clientName') or 'Unassigned' for p in open_rows}
    if len(open_rows) < 2 or len(funders) < 2:
        raise AssertionError(f'precondition: need 2 open grants with different funders, got {len(open_rows)}')
    total = sum(float(p['sanctionedAmount']) for p in open_rows)
    v, t = _stat(page, 'Total Sanctioned')
    if v != _inr(total) or t != f'{len(open_rows)} open grants':
        raise AssertionError(f'Total Sanctioned {v!r} / {t!r}; want {_inr(total)!r} / {len(open_rows)} open grants')
    v, t = _stat(page, 'Utilised')
    if not re.fullmatch(r'₹.+', v) or not re.fullmatch(r'\d+% of sanction', t):
        raise AssertionError(f'Utilised {v!r} / {t!r}')
    v, t = _stat(page, 'Remaining')
    if not re.fullmatch(r'-?₹.+', v) or not re.fullmatch(r'\d+% left|overspent', t):
        raise AssertionError(f'Remaining {v!r} / {t!r}')
    v, t = _stat(page, 'Not counted')
    if not re.fullmatch(r'₹.+', v) or not re.fullmatch(r'nothing pending|\d+ expenses?', t):
        raise AssertionError(f'Not counted {v!r} / {t!r}')
    run.step(f'Stat cards: {_inr(total)} with "{len(open_rows)} open grants", Utilised, Remaining, Not counted', page)

    stat = page.locator('.panel.statistic')
    expect(stat.locator('h3')).to_have_text('Statistic')
    expect(stat.locator('.stat-when')).to_have_text('By funder')
    expect(stat.locator('.stat-pair')).to_contain_text(['Utilised'])
    expect(stat.locator('.stat-pair')).to_contain_text(['Remaining'])
    expect(stat.locator('.donut svg')).to_be_visible()
    names = [t.strip() for t in stat.locator('.legend-nm').all_inner_texts()]
    if len(names) != min(6, len(funders)) or len(set(names)) != len(names) or not set(names) <= funders:
        raise AssertionError(f'legend {names} vs funders {funders}')
    run.step(f'Statistic panel: By funder, Utilised/Remaining, donut, one legend row per funder {names}', page)

    qa = [t.strip() for t in page.locator('.panel.quick .qa').all_inner_texts()]
    if qa != ['New Project', 'Projects', 'Reports', 'Utilisation']:
        raise AssertionError(f'quick actions {qa}')
    expect(page.locator('.limit-k')).to_have_text('Utilisation')
    expect(page.locator('.limit-pc')).to_have_text(re.compile(r'^\d+%$'))
    expect(page.locator('.limit-sub')).to_have_text(re.compile(r'^₹.+ counted of ' + re.escape(_inr(total)) + '$'))
    run.step('Quick actions New Project/Projects/Reports/Utilisation and the Utilisation meter', page)

    flow = page.locator('.panel.flow')
    expect(flow.locator('h3')).to_have_text('Sanctioned by grant')
    expect(flow.locator('.stat-when')).to_have_text('Open grants')
    expect(flow.locator('.flow-k')).to_have_text('Total sanctioned')
    expect(flow.locator('.flow-total')).to_have_text(_inr(total))
    expect(flow.locator('.flow-key')).to_contain_text('Sanctioned')
    expect(flow.locator('.flow-key')).to_contain_text('Utilised')
    expect(flow.locator('.pairgrp')).to_have_count(min(8, len(open_rows)))
    run.step(f'"Sanctioned by grant": key and {min(8, len(open_rows))} bar pairs (8 at most)', page)

    every, n = [], 1
    while True:
        body = expect_ok(_api(run, 'editor').call('GET', f'/csr/projects/?page={n}'), 200)
        every += body['results']
        if not body['next']:
            break
        n += 1
    true_open = len({p['id'] for p in every if p['status'] != 'Closed'})
    if true_open != len(open_rows):
        raise AssertionError(f'D-4: the dashboard counts {len(open_rows)} open grants, the server has {true_open} '
                             f'({len(every)} grants in all, {len(rows)} read by the page)')
    run.step(f'All {true_open} open grants on the server are in the totals')


@auto('S-30')
def dashboard_with_no_open_grants(run):
    page, rows = _dashboard(run, 'viewer', keep=lambda p: p['status'] == 'Closed')
    if any(p['status'] != 'Closed' for p in rows):
        raise AssertionError('precondition: only Closed grants should reach the page')
    run.step(f'Precondition: the page receives only the {len(rows)} Closed grant(s) of the real list (route filter; '
             'the shared stack cannot close every grant)')
    for k, trend in (('Total Sanctioned', '0 open grants'), ('Utilised', 'no open grants'),
                     ('Remaining', 'no open grants')):
        v, t = _stat(page, k)
        if (v, t) != ('—', trend):
            raise AssertionError(f'{k}: {v!r} / {t!r}')
    v, t = _stat(page, 'Not counted')
    if (v, t) != ('₹0', 'nothing pending'):
        raise AssertionError(f'Not counted {v!r} / {t!r}')
    expect(page.locator('.panel-empty')).to_have_count(2)
    expect(page.locator('.panel-empty').first).to_have_text('No grants yet.')
    expect(page.locator('.panel-empty').last).to_have_text('No grants yet.')
    figs = [t.strip() for t in page.locator('.stat-pair .fig, .donut-v, .flow-total').all_inner_texts()]
    if any(f != '—' for f in figs):
        raise AssertionError(f'grant money figures {figs}')
    expect(page.locator('.limit-sub')).to_have_text('— counted of —')
    run.step('All "—", "0 open grants"/"no open grants", Not counted ₹0 "nothing pending", '
             'both panels "No grants yet.", no ₹0 in grant figures', page)


@auto('S-31')
def dashboard_excludes_closed(run):
    s = run.seed['grants']
    page, rows = _dashboard(run, 'viewer', only=[s['main'], s['closed']])
    main = next(p for p in rows if p['id'] == s['main'])
    closed = next(p for p in rows if p['id'] == s['closed'])
    if closed['status'] != 'Closed' or main['status'] == 'Closed':
        raise AssertionError('precondition: one open and one Closed grant')
    run.step(f'Precondition: the page receives the open grant "{main["name"]}" and the Closed grant '
             f'"{closed["name"]}" only (route filter)')
    v, t = _stat(page, 'Total Sanctioned')
    if (v, t) != (_inr(main['sanctionedAmount']), '1 open grant'):
        raise AssertionError(f'Total Sanctioned {v!r} / {t!r}')
    labels = [x.strip() for x in page.locator('.pairlbl').all_inner_texts()]
    if labels != [main['name']]:
        raise AssertionError(f'bars {labels}')
    amts = [x.strip() for x in page.locator('.legend-amt').all_inner_texts()]
    if amts != [_inr(main['sanctionedAmount'])]:
        raise AssertionError(f'donut legend amounts {amts}')
    run.step(f'Total Sanctioned {v} with "1 open grant"; the Closed grant is not in the bars or the donut', page)


@auto('S-32')
def dashboard_tagged_not_counted(run):
    g = _grant(run, name=unique('E2E S1 Dash Grant'))
    number = 'PR-S1-' + time.strftime('%H%M%S') + str(g['id'])
    _shell(run, f"""
import datetime
from decimal import Decimal
from csr.models import CSRExpenseTag, CSRProject
from payments.models import PaymentRequest
from workorders.models import WorkOrder
wo = WorkOrder.objects.get(work_order_number='WO-E2E-001')
pr = PaymentRequest.objects.create(request_number={number!r}, vendor_id={run.seed['ids']['vendor']}, work_order=wo,
                                   gross_amount=Decimal('12345.00'), status='Draft',
                                   invoice_date=datetime.date.today() - datetime.timedelta(days=5))
CSRExpenseTag.objects.create(project=CSRProject.objects.get(pk={g['id']}), payment=pr, note='E2E S1 draft tag')
print('RESULT=ok')
""")
    run.step(f'Setup: new grant "{g["name"]}" with a Draft payment {number} of ₹12,345 tagged to it')
    page, rows = _dashboard(run, 'viewer', only=[g['id']])
    v, t = _stat(page, 'Not counted')
    if (v, t) != ('₹12,345', '1 expense'):
        raise AssertionError(f'Not counted {v!r} / {t!r}')
    expect(page.locator('.limit-warn')).to_have_text('₹12,345 tagged, not yet counted')
    run.step('Not counted "₹12,345" with "1 expense"; meter "₹12,345 tagged, not yet counted" '
             '(page given only this grant by route filter)', page)


@auto('S-33')
def view_only_has_no_new_project(run):
    page, _ = _dashboard(run, 'viewer')
    qa = [t.strip() for t in page.locator('.panel.quick .qa').all_inner_texts()]
    if qa != ['Projects', 'Reports', 'Utilisation']:
        raise AssertionError(f'quick actions {qa}')
    run.step('View-only quick actions: Projects, Reports, Utilisation', page)


@auto('S-34')
def quick_action_navigation(run):
    page, _ = _dashboard(run, 'editor')
    for label, path in (('New Project', '/csr/projects/new'), ('Projects', '/csr/projects'),
                        ('Reports', '/csr/reports'), ('Utilisation', '/csr/utilisation')):
        page.locator('.panel.quick .qa', has_text=_exact(label)).click()
        _wait_path(page, path)
        run.step(f'"{label}" opens {path}', page)
        if label != 'Utilisation':
            page.go_back()
            _wait_path(page, '/csr')
            page.locator('.panel.quick .qa').first.wait_for()


@auto('S-35')
def bar_tooltip(run):
    page, rows = _dashboard(run, 'viewer')
    grp = page.locator('.pairgrp').first
    name = grp.locator('.pairlbl').inner_text().strip()
    grp.hover()
    tip = page.get_by_role('tooltip')
    expect(tip.locator('.tip-t')).to_have_text(name)
    grant = next(p for p in rows if p['name'] == name)
    expect(tip.locator('.tip-r').nth(0)).to_have_text(re.compile(r'^Sanctioned\s*' + re.escape(_inr(grant['sanctionedAmount'])) + '$'))
    expect(tip.locator('.tip-r').nth(1)).to_have_text(re.compile(r'^Utilised\s*₹.+$'))
    run.step(f'Hovering the "{name}" bar pair shows its name, Sanctioned and Utilised', page)


# ---------------------------------------------------------------- C. Activities

@auto('S-36')
def add_activity_opens_form(run):
    s = run.seed
    g = s['grants']['main']
    name = s['grant_names']['main']
    page = _grant_tab(run, 'editor', g)
    page.get_by_role('button', name='Add Activity').click()
    page.wait_for_url(lambda u: urlparse(u).path == '/csr/activities/new'
                      and parse_qs(urlparse(u).query).get('project') == [str(g)])
    expect(page.locator('.dashboard-header h1')).to_have_text('New Activity')
    crumb = page.locator('nav.pform-crumb')
    expect(crumb.get_by_role('button')).to_have_text(name)
    expect(crumb).to_have_text(re.compile(r'^\s*' + re.escape(name) + r'\s*/\s*New Activity\s*$'))
    expect(page.locator('.pform-context')).to_have_text(f'Grant: {name} · TTA project: {s["project"]} · Season 5')
    legends = [t.strip() for t in page.locator('.pform-legend').all_inner_texts()]
    if legends != ['What happened', 'Term & status', 'Delivery', 'Photos']:
        raise AssertionError(f'sections {legends}')
    run.step('Add Activity: /csr/activities/new?project=G, "New Activity", breadcrumb, context line, four sections', page)


@auto('S-37')
def new_activity_without_grant(run):
    page = _staff(run, 'editor', '/csr/activities/new')
    wait_text(page, 'No grant selected')
    wait_text(page, "An activity has to belong to a grant. Open it from the grant's Activities tab.")
    expect(page.locator('form.pform')).to_have_count(0)
    run.step('"No grant selected" and its line; no form', page)
    page.get_by_role('button', name='Back to projects').click()
    _wait_path(page, '/csr/projects')
    run.step('"Back to projects" goes to /csr/projects', page)


@auto('S-38')
def activity_required_fields(run):
    g = _grant(run, name=unique('E2E S1 Req Grant'))
    page = _form(run, 'editor', g['id'])
    sent = _track(page, r'^/api/csr/activities/$', 'POST')
    _save(page)
    expect(page.locator('#a-title-help')).to_have_text('Required')
    expect(page.locator('#a-type-help')).to_have_text('Pick an activity type')
    page.wait_for_timeout(500)
    if sent:
        raise AssertionError('a POST was sent')
    run.step('Save with nothing: "Required" under Title, "Pick an activity type" under Activity Type; no request', page)
    status, body = _api(run, 'editor').call('POST', '/csr/activities/', {'projectId': g['id']})
    if status != 400 or 'title' not in body or 'activityTypeId' not in body:
        raise AssertionError(f'expected 400 naming title and activityTypeId, got {status} {body}')
    run.step('API: POST without them is 400 naming title and activityTypeId')


@auto('S-39')
def no_activity_types(run):
    g = run.seed['grants']['main']
    page = _session(run, 'editor')
    _rewrite_list(page, r'^/api/csr/activity-types/$', lambda r: False)
    page.goto(FE + f'/csr/activities/new?project={g}')
    page.locator('form.pform').wait_for()
    expect(page.locator('#a-type-help')).to_have_text(
        'No activity types yet. They are added in Admin > CSR > Activity Types, by an admin.')
    expect(page.locator('#a-type')).to_be_disabled()
    expect(page.locator('.pform-actions button[type=submit]')).to_be_disabled()
    run.step('Empty type catalog (route returns no rows): picker disabled with the help, Save disabled', page)


@auto('S-40')
def activity_type_combobox(run):
    page = _form(run, 'editor', run.seed['grants']['main'])
    expect(page.locator('#a-type')).to_have_attribute('placeholder', 'Search activity types')
    page.locator('#a-type').click()
    lst = page.locator('#a-type-list')
    expect(lst).to_be_visible()
    trial = lst.locator('li[role=option]').filter(has=page.locator('.cbx-label', has_text=_exact('Trial')))
    expect(trial.locator('.cbx-hint')).to_have_text('Master template')
    run.step('The list opens; the master type "Trial" carries "Master template"', page)
    page.locator('#a-type').fill('zzz')
    expect(lst.locator('.cbx-empty')).to_have_text('No activity type matches.')
    run.step('"zzz": "No activity type matches."', page)
    page.locator('#a-type').fill('')
    lst.locator('li[role=option]').filter(has=page.locator('.cbx-label', has_text=_exact('Workshop'))).click()
    expect(page.locator('#a-type')).to_have_value('Workshop')
    run.step('Picking puts "Workshop" in the box', page)
    page.get_by_role('button', name='Clear selection').click()
    expect(page.locator('#a-type')).to_have_value('')
    run.step('The x clears it', page)


@auto('S-41')
def type_cascade_trial(run):
    g = run.seed['grants']['main']
    page = _form(run, 'editor', g)
    _pick(page, 'a-type', 'Trial')
    sec = page.locator('section.pform-sec--detail')
    expect(sec.locator('.pform-legend')).to_have_text('Delivery')
    expect(sec.locator('.pform-sub')).to_have_text('What this trial was, and who ran it.')
    expect(sec.locator('label')).to_have_text(['Linked Trial (optional)'])
    expect(page.locator('#a-trial')).to_have_attribute('placeholder', "Search this grant's trials")
    expect(page.locator('#a-trial-help')).to_have_text('Link an existing trial, if this activity is one.')
    trials = expect_ok(_api(run, 'editor').call('GET', f'/csr/projects/{g}/trials/'), 200)
    want = [f"{t['trialCode']} — {t['trialName']}" for t in trials]
    got = _options(page, 'a-trial')
    if sorted(got) != sorted(want) or any('E2E-TRL-009' in x for x in got):
        raise AssertionError(f'trial options {got} != {want}')
    expect(page.locator('#a-delivery')).to_have_count(0)
    expect(page.locator('#a-partner')).to_have_count(0)
    run.step(f'Trial: Delivery with only "Linked Trial (optional)"; options {got}; no Delivered By/Partner', page)


@auto('S-42')
def type_cascade_workshop(run):
    page = _form(run, 'editor', run.seed['grants']['main'])
    _pick(page, 'a-type', 'Workshop')
    sec = page.locator('section.pform-sec--detail')
    expect(sec.locator('.pform-legend')).to_have_text('Delivery')
    expect(sec.locator('label')).to_have_text(['Workshop', 'Delivered By', 'Partner'])
    expect(page.locator('#a-workshop')).to_have_attribute('placeholder', 'Search workshops')
    expect(page.locator('#a-workshop-help')).to_have_text('For a workshop activity. Leave blank otherwise.')
    expect(page.locator('#a-trial')).to_have_count(0)
    expect(page.locator('#a-programme')).to_have_count(0)
    run.step('Workshop: Workshop (placeholder, help), Delivered By, Partner; no Linked Trial, no Training Programme', page)


@auto('S-43')
def type_cascade_training(run):
    page = _form(run, 'editor', run.seed['grants']['main'])
    _pick(page, 'a-type', 'Workshop')
    workshops = _options(page, 'a-workshop')
    _pick(page, 'a-type', 'Training')
    sec = page.locator('section.pform-sec--detail')
    expect(sec.locator('label')).to_have_text(['Training Programme', 'Delivered By', 'Partner'])
    expect(page.locator('#a-programme')).to_have_attribute('placeholder', 'Search training programmes')
    expect(page.locator('#a-programme-help')).to_have_text(
        'For a multi-month training. Pair it with the start and end dates above.')
    programmes = _options(page, 'a-programme')
    listed = [r['value'] for r in expect_ok(_api(run, 'editor').call(
        'GET', '/config/?category=training_programme&active=true'), 200)]
    if programmes != workshops or sorted(programmes) != sorted(listed):
        raise AssertionError(f'programmes {programmes} workshops {workshops} list {listed}')
    run.step(f'Training (type "Training"): its picker, Delivered By, Partner; same options as Workshop {programmes}', page)
    own = _grant(run, name=unique('E2E S1 Training Grant'))
    status, body = _api(run, 'editor').call('POST', '/csr/activities/', {
        'projectId': own['id'], 'title': 'E2E S1 refused', 'activityTypeId': run.seed['ids']['type_training'],
        'trainingProgrammeId': run.seed['ids']['partner_category']})
    if status != 400 or 'trainingProgrammeId' not in (body or {}):
        raise AssertionError(f'expected 400 on trainingProgrammeId for a non-programme row, got {status} {body}')
    run.step('API: a trainingProgrammeId from another catalog is refused 400')


@auto('S-44')
def type_cascade_generic(run):
    page = _form(run, 'editor', run.seed['grants']['main'])
    _pick(page, 'a-type', 'Unused Type')
    sec = page.locator('section.pform-sec--detail')
    expect(sec.locator('.pform-legend')).to_have_text('Delivery')
    expect(sec.locator('.pform-sub')).to_have_text('What this activity was, and who ran it.')
    expect(sec.locator('label')).to_have_text(['Delivered By', 'Partner'])
    run.step('Generic type ("Unused Type", not saved): Delivery with Delivered By and Partner only', page)


@auto('S-45')
def type_change_clears_fields(run):
    p1 = _new_partner(run)
    page = _form(run, 'editor', run.seed['grants']['main'])
    _pick(page, 'a-type', 'Workshop')
    _pick(page, 'a-workshop', run.seed['programmes'][0])
    page.locator('#a-delivery').select_option('Partner')
    _pick(page, 'a-partner', p1['name'])
    run.step('Workshop, a workshop, Delivered By Partner and a partner filled', page)
    _pick(page, 'a-type', 'Trial')
    _pick(page, 'a-type', 'Workshop')
    expect(page.locator('#a-workshop')).to_have_value('')
    expect(page.locator('#a-delivery')).to_have_value('')
    expect(page.locator('#a-delivery option:checked')).to_have_text('—')
    expect(page.locator('#a-partner')).to_have_value('')
    run.step('After Trial and back to Workshop: Workshop, Delivered By ("—") and Partner are empty', page)


@auto('S-46')
def programmes_loading_state(run):
    page = _session(run, 'editor')
    hold = _Hold(page, r'^/api/config/$', 'GET', query='category=training_programme')
    page.goto(FE + f'/csr/activities/new?project={run.seed["grants"]["main"]}')
    page.locator('form.pform').wait_for()
    hold.wait_held()
    _pick(page, 'a-type', 'Workshop')
    expect(page.locator('#a-workshop-help')).to_have_text('Loading workshops…')
    expect(page.locator('#a-workshop')).to_be_disabled()
    expect(page.locator('.pform-actions button[type=submit]')).to_be_disabled()
    assert_no_text(page, 'No workshops yet')
    run.step('List held: "Loading workshops…", picker and Save disabled, no "No workshops yet"', page)
    _pick(page, 'a-type', 'Training')
    expect(page.locator('#a-programme-help')).to_have_text('Loading training programmes…')
    run.step('Training while loading: "Loading training programmes…"', page)
    hold.release()
    expect(page.locator('#a-programme-help')).to_have_text(
        'For a multi-month training. Pair it with the start and end dates above.')
    expect(page.locator('#a-programme')).to_be_enabled()
    expect(page.locator('.pform-actions button[type=submit]')).to_be_enabled()
    run.step('Once the list arrives the picker and Save are enabled', page)


@auto('S-47')
def programmes_list_fails(run):
    page = _session(run, 'editor')
    failing = {'on': True}

    def match(url):
        p = urlparse(url)
        return p.path == '/api/config/' and 'category=training_programme' in p.query

    def handle(route):
        if failing['on'] and route.request.method == 'GET':
            route.fulfill(status=500, json={'detail': 'E2E forced failure'})
        else:
            route.continue_()
    page.route(match, handle)
    page.goto(FE + f'/csr/activities/new?project={run.seed["grants"]["main"]}')
    page.locator('form.pform').wait_for()
    _pick(page, 'a-type', 'Workshop')
    help_ = page.locator('#a-workshop-help')
    expect(help_).to_contain_text('Could not load the workshops.')
    expect(help_.get_by_role('button', name='Retry')).to_be_visible()
    expect(page.locator('.pform-actions button[type=submit]')).to_be_disabled()
    run.step('Config GET answers 500: "Could not load the workshops." with Retry; Save disabled', page)
    _pick(page, 'a-type', 'Unused Type')
    expect(page.locator('.pform-actions button[type=submit]')).to_be_enabled()
    run.step('A generic type (no workshop field) can still be saved: Save enabled (not clicked)', page)
    _pick(page, 'a-type', 'Workshop')
    expect(page.locator('.pform-actions button[type=submit]')).to_be_disabled()
    failing['on'] = False
    page.locator('#a-workshop-help').get_by_role('button', name='Retry').click()
    expect(page.locator('#a-workshop-help')).to_have_text('For a workshop activity. Leave blank otherwise.')
    expect(page.locator('.pform-actions button[type=submit]')).to_be_enabled()
    run.step('Server recovers, Retry loads the list and enables Save', page)


@auto('S-48')
def programmes_list_empty(run):
    page = _session(run, 'editor')
    _rewrite_list(page, r'^/api/config/$', lambda r: False, query='category=training_programme')
    page.goto(FE + f'/csr/activities/new?project={run.seed["grants"]["main"]}')
    page.locator('form.pform').wait_for()
    _pick(page, 'a-type', 'Workshop')
    expect(page.locator('#a-workshop-help')).to_have_text(
        'No workshops yet. They are added in CSR > Programmes & Workshops.')
    expect(page.locator('#a-workshop')).to_be_disabled()
    run.step('Empty programmes list (route returns no rows): "No workshops yet…", picker disabled', page)
    _pick(page, 'a-type', 'Training')
    expect(page.locator('#a-programme-help')).to_have_text(
        'No training programmes yet. They are added in CSR > Programmes & Workshops.')
    expect(page.locator('#a-programme')).to_be_disabled()
    run.step('Training: "No training programmes yet…", picker disabled', page)


@auto('S-49')
def status_options_and_default(run):
    page = _form(run, 'editor', run.seed['grants']['main'])
    opts = [t.strip() for t in page.locator('#a-status option').all_inner_texts()]
    if opts != ['Planned', 'Completed', 'Cancelled']:
        raise AssertionError(f'status options {opts}')
    expect(page.locator('#a-status')).to_have_value('Completed')
    dates = page.locator('section.pform-sec--dates input[type=date]')
    expect(dates).to_have_count(2)
    expect(page.locator('section.pform-sec--dates label[for=a-start]')).to_have_text('Start Date')
    expect(page.locator('section.pform-sec--dates label[for=a-end]')).to_have_text('End Date')
    expect(page.locator('section.pform-sec--dates > .pform-sub')).to_have_text('Leave End blank for a single-day activity.')
    run.step('Status offers Planned/Completed/Cancelled, "Completed" with no date; only Start and End dates', page)
    page.locator('#a-start').fill(_day(1))
    expect(page.locator('#a-status')).to_have_value('Planned')
    run.step('Start tomorrow: Planned', page)
    page.locator('#a-start').fill(_day(-1))
    expect(page.locator('#a-status')).to_have_value('Completed')
    run.step('Start yesterday: Completed', page)


@auto('S-50')
def picked_status_sticks(run):
    page = _form(run, 'editor', run.seed['grants']['main'])
    page.locator('#a-status').select_option('Cancelled')
    page.locator('#a-start').fill(_day(20))
    expect(page.locator('#a-status')).to_have_value('Cancelled')
    run.step('Cancelled picked, then a future start: Status stays Cancelled', page)


@auto('S-51')
def end_before_start_refused(run):
    g = _grant(run, name=unique('E2E S1 Dates Grant'))
    page = _form(run, 'editor', g['id'])
    sent = _track(page, r'^/api/csr/activities/$', 'POST')
    page.locator('#a-title').fill('T')
    _pick(page, 'a-type', 'Unused Type')
    page.locator('#a-start').fill('2026-12-10')
    page.locator('#a-end').fill('2026-12-01')
    _save(page)
    expect(page.locator('#a-end-help')).to_have_text('End date must be on or after the start date.')
    page.wait_for_timeout(500)
    if sent:
        raise AssertionError('a POST was sent')
    run.step('End before Start: the message under End Date; no request', page)
    status, body = _api(run, 'editor').call('POST', '/csr/activities/', {
        'projectId': g['id'], 'title': 'T', 'activityTypeId': run.seed['ids']['type_workshop'],
        'startDate': '2026-12-10', 'endDate': '2026-12-01'})
    if status != 400 or body.get('endDate') != ['End date must be on or after the start date.']:
        raise AssertionError(f'expected 400 endDate, got {status} {body}')
    run.step('API: 400 endDate "End date must be on or after the start date."')


@auto('S-52')
def funder_line_beside_save(run):
    g = run.seed['grants']['main']
    grant = expect_ok(_api(run, 'editor').call('GET', f'/csr/projects/{g}/'), 200)
    if grant.get('showHeldBackToFunder'):
        raise AssertionError('precondition: showHeldBackToFunder must be off')
    page = _form(run, 'editor', g)
    line = page.locator('.pform-actions p[aria-live=polite]')
    switch = page.get_by_role('switch', name='Visible to funder')
    expect(page.locator('#a-visible-help')).to_have_text(
        'The funder sees this activity, labelled Planned or Completed, unless you switch this off.')
    expect(switch).to_be_checked()
    expect(page.locator('#a-status')).to_have_value('Completed')
    expect(line).to_have_text('Visible to funder')
    run.step('(1) Visible on, Completed: "Visible to funder"', page)
    switch.uncheck()
    expect(line).to_have_text('Not visible to funder')
    run.step('(2) Switched off: "Not visible to funder"', page)
    switch.check()
    page.locator('#a-status').select_option('Cancelled')
    expect(line).to_have_text('Not visible to funder')
    run.step('(3) On again, Cancelled: "Not visible to funder"', page)
    page.locator('#a-status').select_option('Planned')
    expect(line).to_have_text('Visible to funder')
    page.locator('#a-end').fill(_day(-1))
    expect(line).to_have_text('Not visible to funder')
    run.step('(4) Planned with End yesterday: "Not visible to funder"', page)


@auto('S-53')
def city_from_grant_cities(run):
    g = run.seed['grants']['main']
    grant = expect_ok(_api(run, 'editor').call('GET', f'/csr/projects/{g}/'), 200)
    want = [f"{c['cityName']}, {c['state']}" for c in grant['cities']]
    page = _form(run, 'editor', g)
    expect(page.locator('#a-city')).to_have_attribute('placeholder', "Search this grant's cities")
    expect(page.locator('#a-city-help')).to_have_text('One of the cities this grant funds.')
    got = _options(page, 'a-city')
    if sorted(got) != sorted(want):
        raise AssertionError(f'cities {got} != {want}')
    run.step(f'Grant G lists only its cities {got} with the help', page)
    h = _grant(run, name=unique('E2E S1 No City Grant'))
    _shell(run, f"""
from csr.models import CSRProject
CSRProject.objects.get(pk={h['id']}).cities.clear()
print('RESULT=ok')
""")
    page = _form(run, 'editor', h['id'])
    expect(page.locator('#a-city')).to_be_disabled()
    expect(page.locator('#a-city-help')).to_have_text('This grant has no cities yet. Pick them on the grant first.')
    run.step('Grant H with no cities: picker disabled with "This grant has no cities yet…"', page)


@auto('S-54')
def server_refuses_city_outside_grant(run):
    s = run.seed
    g = _grant(run, name=unique('E2E S1 City Grant'), cities=('jaipur', 'ajmer'))
    kota = s['cities']['kota']
    status, body = _api(run, 'editor').call('POST', '/csr/activities/', {
        'projectId': g['id'], 'title': 'E2E S1 wrong city', 'activityTypeId': s['ids']['type_workshop'],
        'trialCityId': kota})
    if status != 400 or body != {'trialCityId': ["That city isn't one of this grant's cities."]}:
        raise AssertionError(f'expected 400 trialCityId, got {status} {body}')
    run.step('API: POST with a city outside the grant is 400 {trialCityId: [...]}')
    page = _form(run, 'editor', g['id'])

    def swap_city(route):
        if route.request.method != 'POST':
            route.continue_()
            return
        body = route.request.post_data_json
        body['trialCityId'] = kota
        route.continue_(post_data=json.dumps(body))
    page.route(lambda url: urlparse(url).path == '/api/csr/activities/', swap_city)
    page.locator('#a-title').fill('E2E S1 wrong city')
    _pick(page, 'a-type', 'Workshop')
    _pick(page, 'a-city', 'Jaipur, Rajasthan')
    _save(page)
    expect(page.locator('.pform-error')).to_have_text("trialCityId: That city isn't one of this grant's cities.")
    run.step('UI (request rewritten to Kota): "trialCityId: That city isn\'t one of this grant\'s cities." beside Save', page)
    acts = expect_ok(_api(run, 'editor').call('GET', f'/csr/activities/?project={g["id"]}'), 200)
    rows = acts.get('results', acts) if isinstance(acts, dict) else acts
    if rows:
        raise AssertionError(f'an activity was stored: {rows}')


@auto('S-55')
def partner_delivery_requires_partner(run):
    g = _grant(run, name=unique('E2E S1 Partner Rule Grant'))
    page = _form(run, 'editor', g['id'])
    sent = _track(page, r'^/api/csr/activities/$', 'POST')
    page.locator('#a-title').fill('E2E S1 partner rule')
    _pick(page, 'a-type', 'Workshop')
    page.locator('#a-delivery').select_option('Partner')
    _save(page)
    expect(page.locator('#a-partner-help')).to_have_text(
        'Name the partner that delivered this, or set delivery to Self.')
    page.wait_for_timeout(500)
    if sent:
        raise AssertionError('a POST was sent')
    run.step('Partner delivery with no partner: "Name the partner that delivered this, or set delivery to Self."; '
             'no request', page)
    status, body = _api(run, 'editor').call('POST', '/csr/activities/', {
        'projectId': g['id'], 'title': 'E2E S1 partner rule', 'activityTypeId': run.seed['ids']['type_workshop'],
        'deliveryMode': 'Partner'})
    if status != 400 or body.get('partnerId') != ['Name the partner that delivered this, or set delivery to Self.']:
        raise AssertionError(f'expected 400 partnerId, got {status} {body}')
    run.step('API: 400 partnerId "Name the partner that delivered this, or set delivery to Self."')


@auto('S-56')
def self_delivery_disables_partner(run):
    p1 = _new_partner(run)
    page = _form(run, 'editor', run.seed['grants']['main'])
    _pick(page, 'a-type', 'Workshop')
    _pick(page, 'a-partner', p1['name'])
    page.locator('#a-delivery').select_option('Self')
    expect(page.locator('#a-partner')).to_be_disabled()
    expect(page.locator('#a-partner-help')).to_have_text('Not needed — this one was delivered by TTA.')
    expect(page.locator('#a-partner')).to_have_value('')
    run.step('Self: Partner disabled with "Not needed — this one was delivered by TTA." and cleared', page)
    page.locator('#a-delivery').select_option('Partner')
    expect(page.locator('#a-partner')).to_be_enabled()
    expect(page.locator('#a-partner')).to_have_value('')
    run.step('Back to Partner: enabled and still empty', page)


@auto('S-57')
def partner_picker_active_only(run):
    p1 = _new_partner(run, active=True)
    p2 = _new_partner(run, active=False)
    page = _form(run, 'editor', run.seed['grants']['main'])
    _pick(page, 'a-type', 'Workshop')
    expect(page.locator('#a-partner')).to_have_attribute('placeholder', 'Search partners')
    expect(page.locator('#a-partner-help')).to_have_text('Partners added on the CSR Partners page.')
    got = _options(page, 'a-partner')
    if p1['name'] not in got or p2['name'] in got:
        raise AssertionError(f'partner options {got}')
    run.step(f'Partner picker lists the active "{p1["name"]}" and not the inactive "{p2["name"]}"', page)
    names = [r['name'] for r in expect_ok(_api(run, 'editor').call('GET', '/csr/partners/?limit=500'), 200)['results']]
    if p1['name'] not in names or p2['name'] in names:
        raise AssertionError(f'/csr/partners/ {names}')
    g = _grant(run, name=unique('E2E S1 Inactive Partner Grant'))
    status, body = _api(run, 'editor').call('POST', '/csr/activities/', {
        'projectId': g['id'], 'title': 'E2E S1 inactive partner', 'activityTypeId': run.seed['ids']['type_workshop'],
        'deliveryMode': 'Partner', 'partnerId': p2['optionId']})
    if status != 400 or body.get('partnerId') != [
            'This vendor is not a CSR partner. Add it on the CSR Partners page first.']:
        raise AssertionError(f'expected 400 partnerId not a partner, got {status} {body}')
    run.step('API: GET /csr/partners/ has P1 not P2; a write naming P2 is 400 "This vendor is not a CSR partner…"')
    page = _session(run, 'editor')
    _rewrite_list(page, r'^/api/csr/partners/$', lambda r: False)
    page.goto(FE + f'/csr/activities/new?project={run.seed["grants"]["main"]}')
    page.locator('form.pform').wait_for()
    _pick(page, 'a-type', 'Workshop')
    expect(page.locator('#a-partner-help')).to_have_text('No partners yet. Add one on the CSR Partners page.')
    run.step('With no partners (route returns no rows): "No partners yet. Add one on the CSR Partners page."', page)


@auto('S-58')
def create_activity_happy_path(run):
    s = run.seed
    g = _grant(run, name=unique('E2E S1 Create Grant'), cities=('jaipur',))
    p1 = _new_partner(run)
    page = _form(run, 'editor', g['id'])
    title = 'Life skills session'
    page.locator('#a-title').fill(title)
    _pick(page, 'a-type', 'Workshop')
    page.locator('#a-start').fill(_day(0))
    page.locator('#a-status').select_option('Completed')
    page.locator('#a-city').click()
    page.locator('#a-city-list li[role=option]').first.click()
    city = page.locator('#a-city').input_value().split(',')[0].strip()
    page.locator('#a-location').fill('Ground 2')
    page.locator('#a-desc').fill('Ran a session')
    page.locator('#a-workshop').click()
    page.locator('#a-workshop-list li[role=option]').first.click()
    page.locator('#a-delivery').select_option('Partner')
    _pick(page, 'a-partner', p1['name'])
    run.step('Form filled: Life skills session, Workshop, today, Completed, first city, Ground 2, partner', page)
    hold = _Hold(page, r'^/api/csr/activities/$', 'POST')
    _save(page)
    hold.wait_held()
    expect(page.locator('.pform-actions button[type=submit]')).to_have_text('Saving…')
    run.step('While the POST waits the button reads "Saving…"', page)
    hold.release()
    _wait_path(page, f'/csr/{g["id"]}')
    wait_text(page, 'Activity logged.')
    expect(page.get_by_role('tab', name=re.compile(r'^Activities'))).to_have_attribute('aria-selected', 'true')
    row = _row(page, title)
    cells = row.locator('.lrow > span')
    expect(cells.nth(0)).to_have_text(_fmt_day(page, _day(0)))
    expect(row.locator('.setrow-c .t2')).to_have_text('Visible to funder')
    expect(cells.nth(2)).to_have_text(f'{city} · Ground 2')
    expect(cells.nth(3)).to_have_text('Workshop')
    expect(row.locator('.lend .pill')).to_have_text('Completed')
    run.step(f'Back on /csr/{g["id"]} Activities tab, toast "Activity logged.", the new row as expected', page)


@auto('S-59')
def activities_tab_columns_and_footer(run):
    g = _grant(run, name=unique('E2E S1 List Grant'))
    page = _grant_tab(run, 'viewer', g['id'])
    expect(page.get_by_role('tab', name='Activities (0)')).to_be_visible()
    expect(page.locator('.empty h3')).to_have_text('No activities yet')
    run.step('With none: "No activities yet"', page)
    ranged = _activity(run, g['id'], startDate=_day(-10), date=_day(-10), endDate=_day(-8))
    _activity(run, g['id'])
    _activity(run, g['id'], kind='trial', linkedTrialId=run.seed['trials']['a'])
    page = _grant_tab(run, 'viewer', g['id'])
    expect(page.get_by_role('tab', name='Activities (3)')).to_have_attribute('aria-selected', 'true')
    expect(page.locator('.lgrid-head span')).to_have_text(['When', 'Activity', 'Location', 'Type', 'Status'])
    want = f'{_fmt_day(page, _day(-10))} → {_fmt_day(page, _day(-8))}'
    expect(_row(page, ranged['title']).locator('.lrow > span').nth(0)).to_have_text(want)
    expect(page.locator('.tfoot .cnt')).to_have_text('Showing 3 of 3 activities logged on this grant')
    run.step(f'Activities (3): headers, ranged row "{want}", footer "Showing 3 of 3 activities logged on this grant"', page)


@auto('S-60')
def activity_row_details(run):
    g = _grant(run, name=unique('E2E S1 Detail Grant'))
    a = _activity(run, g['id'], kind='trial', linkedTrialId=run.seed['trials']['a'], location='Stadium 7')
    page = _grant_tab(run, 'viewer', g['id'])
    row = _row(page, a['title'])
    col = row.locator('.lrow > span').nth(2).inner_text().strip()
    row.locator('button.xpand').click()
    expect(row.locator('button.xpand')).to_have_attribute('aria-label', f'Hide details for activity {a["title"]}')
    det = row.locator('.ldetail')
    expect(det.locator('div').filter(has=page.locator('.dk', has_text='Location')).locator('.dv')).to_have_text(col)
    expect(det.locator('div').filter(has=page.locator('.dk', has_text='Linked to')).locator('.dv')).to_have_text(
        'trial E2E-TRL-001')
    run.step(f'Details: Location "{col}" (same as the column) and Linked to "trial E2E-TRL-001"', page)


@auto('S-61')
def view_only_on_activities_tab(run):
    g = _grant(run, name=unique('E2E S1 View Grant'))
    planned = _activity(run, g['id'], status='Planned', startDate=_day(-5), date=_day(-5))
    _activity(run, g['id'])
    page = _grant_tab(run, 'viewer', g['id'])
    _row(page, planned['title']).wait_for()
    expect(page.get_by_role('button', name='Add Activity')).to_have_count(0)
    expect(page.locator('[aria-label^="Edit activity"]')).to_have_count(0)
    expect(page.locator('[aria-label^="Delete activity"]')).to_have_count(0)
    assert_no_text(page, 'Date passed — did this happen?')
    run.step('View-only: no Add Activity, no pencil or bin, no date-passed prompt', page)
    url = page.url
    _row(page, planned['title']).locator('.lrow').click()
    expect(_row(page, planned['title']).locator('.ldetail')).to_be_visible()
    if page.url != url:
        raise AssertionError(f'clicking the row navigated to {page.url}')
    run.step('Clicking a row expands its details instead of opening the edit page', page)


@auto('S-62')
def edit_activity_loads_record(run):
    s = run.seed
    g = _grant(run, name=unique('E2E S1 Edit Grant'))
    a = _activity(run, g['id'], location='Pitch 3', description='Stored note', startDate=_day(-4), date=_day(-4))
    page = _grant_tab(run, 'editor', g['id'])
    pencil = _row(page, a['title']).locator('.lend button.ico.g')
    expect(pencil).to_have_attribute('aria-label', f'Edit activity {a["title"]}')
    pencil.click()
    _wait_path(page, f'/csr/activities/{a["id"]}/edit')
    expect(page.locator('.dashboard-header h1')).to_have_text('Edit Activity')
    expect(page.locator('#a-title')).to_have_value(a['title'])
    expect(page.locator('#a-type')).to_have_value('Workshop')
    expect(page.locator('#a-start')).to_have_value(_day(-4))
    expect(page.locator('#a-status')).to_have_value('Completed')
    expect(page.locator('#a-city')).to_have_value('Jaipur, Rajasthan')
    expect(page.locator('#a-location')).to_have_value('Pitch 3')
    expect(page.locator('#a-desc')).to_have_value('Stored note')
    expect(page.locator('#a-workshop')).to_have_value(s['programmes'][0])
    expect(page.locator('#a-delivery')).to_have_value('Self')
    run.step('Pencil opens /csr/activities/A/edit "Edit Activity" with the stored values', page)
    page.locator('#a-start').fill(_day(15))
    expect(page.locator('#a-status')).to_have_value('Completed')
    run.step('A future start date leaves the stored status "Completed"', page)


@auto('S-63')
def edit_activity_save(run):
    g = _grant(run, name=unique('E2E S1 Update Grant'))
    a = _activity(run, g['id'])
    page = _staff(run, 'editor', f'/csr/activities/{a["id"]}/edit')
    expect(page.locator('#a-title')).to_have_value(a['title'])
    new_title = a['title'] + ' renamed'
    page.locator('#a-title').fill(new_title)
    with page.expect_request(lambda r: r.method == 'PUT'
                             and urlparse(r.url).path == f'/api/csr/activities/{a["id"]}/') as req:
        _save(page)
    body = req.value.post_data_json
    if body.get('projectId') != g['id']:
        raise AssertionError(f'PUT body projectId {body.get("projectId")}')
    _wait_path(page, f'/csr/{g["id"]}')
    wait_text(page, 'Activity updated.')
    expect(page.get_by_role('tab', name=re.compile(r'^Activities'))).to_have_attribute('aria-selected', 'true')
    _row(page, new_title).wait_for()
    run.step('Save: PUT carries projectId; back on the Activities tab with "Activity updated." and the new title', page)


@auto('S-64')
def edit_missing_activity(run):
    page = _staff(run, 'editor', '/csr/activities/999999/edit')
    wait_text(page, 'Activity not found')
    wait_text(page, 'No activity could be loaded for reference 999999. It may have been deleted, '
                    'or you may not have access to it.')
    run.step('"Activity not found" with the reference line', page)
    status, _ = _api(run, 'editor').call('GET', '/csr/activities/999999/')
    if status != 404:
        raise AssertionError(f'GET expected 404, got {status}')
    page.get_by_role('button', name='Back', exact=True).click()
    _wait_path(page, '/csr/projects')
    run.step('API GET is 404; "Back" goes to /csr/projects', page)


@auto('S-65')
def cancel_leaves_without_saving(run):
    g = _grant(run, name=unique('E2E S1 Cancel Grant'))
    sent = []
    for how in ('Cancel', 'breadcrumb'):
        page = _form(run, 'editor', g['id'])
        sent += _track(page, r'^/api/csr/activities/$', 'POST')
        page.locator('#a-title').fill('E2E S1 never saved')
        if how == 'Cancel':
            page.locator('.pform-actions').get_by_role('button', name='Cancel').click()
        else:
            page.locator('nav.pform-crumb').get_by_role('button', name=g['name']).click()
        _wait_path(page, f'/csr/{g["id"]}')
        expect(page.get_by_role('tab', name=re.compile(r'^Activities'))).to_have_attribute('aria-selected', 'true')
        expect(page.get_by_role('tab', name='Activities (0)')).to_be_visible()
        assert_no_text(page, 'Activity logged.')
        assert_no_text(page, 'E2E S1 never saved')
        run.step(f'{how}: back on /csr/G Activities tab, no toast, no new row', page)
    if sent:
        raise AssertionError('a POST was sent')


@auto('S-66')
def held_entries_on_edit(run):
    s = run.seed
    g = _grant(run, name=unique('E2E S1 Held Grant'), cities=('jaipur', 'ajmer'))
    p1 = _new_partner(run)
    wname = unique('E2E S1 Workshop')
    other = unique('E2E S1 Workshop Other')
    ids = _shell(run, f"""
from config.models import ConfigOption
a = ConfigOption.objects.create(category='training_programme', value={wname!r}, is_active=True)
b = ConfigOption.objects.create(category='training_programme', value={other!r}, is_active=False)
print('RESULT=%d,%d' % (a.id, b.id))
""")
    w_id, other_id = (int(x) for x in ids.split(','))
    a = _activity(run, g['id'], trialCityId=s['cities']['ajmer'], workshopId=w_id, deliveryMode='Partner',
                  partnerId=p1['optionId'])
    _shell(run, f"""
from config.models import ConfigOption
from csr.models import CSRPartner, CSRProject
CSRProject.objects.get(pk={g['id']}).cities.remove({s['cities']['ajmer']})
ConfigOption.objects.filter(pk={w_id}).update(is_active=False)
CSRPartner.objects.filter(pk={p1['recordId']}).update(is_active=False)
print('RESULT=ok')
""")
    run.step('Setup: activity holding Ajmer, a workshop and a partner; then Ajmer dropped from the grant, '
             'the workshop removed and the partner made inactive')
    page = _staff(run, 'editor', f'/csr/activities/{a["id"]}/edit')
    expect(page.locator('#a-title')).to_have_value(a['title'])
    expect(page.locator('#a-city')).to_have_value('Ajmer')
    expect(page.locator('#a-workshop')).to_have_value(f'{wname} (removed in TTA)')
    expect(page.locator('#a-partner')).to_have_value(p1['name'])
    run.step('Edit shows City "Ajmer", the workshop "(removed in TTA)" and the partner', page)
    _save(page)
    _wait_path(page, f'/csr/{g["id"]}')
    wait_text(page, 'Activity updated.')
    run.step('Saving unchanged is accepted ("Activity updated.")', page)
    status, body = _api(run, 'editor').call('PATCH', f'/csr/activities/{a["id"]}/', {'workshopId': other_id})
    want = 'That workshop has been removed from the catalog. Pick one that is still listed, or have it added back first.'
    if status != 400 or body.get('workshopId') != [want]:
        raise AssertionError(f'expected 400 workshopId retired, got {status} {body}')
    run.step('API: a different retired workshop is refused with "That workshop has been removed from the catalog…"')


@auto('S-67')
def photos_only_after_first_save(run):
    page = _form(run, 'editor', run.seed['grants']['main'])
    sec = page.locator('section.pform-sec--photos')
    expect(sec.locator('.pform-sub')).to_have_text("The funder's Overview leads with the latest activity photo.")
    expect(sec.locator('.pform-help')).to_have_text('Save the activity first, then open it again to add photos.')
    expect(sec.locator('input[type=file]')).to_have_count(0)
    run.step('New activity Photos: the sub-text, "Save the activity first…", no upload control', page)


def _photo_count(run, activity_id):
    body = expect_ok(_api(run, 'editor').call('GET', f'/csr/activities/{activity_id}/photos/'), 200)
    return len(body if isinstance(body, list) else body.get('results', []))


def _send_photo(page, activity_id, name, mime, data):
    token = page.evaluate("() => localStorage.getItem('tta_token')")
    r = page.context.request.post(
        f'{API}/csr/activities/{activity_id}/photos/', headers={'Authorization': f'Bearer {token}'},
        multipart={'file': {'name': name, 'mimeType': mime, 'buffer': data}})
    return r.status, r.json()


@auto('S-68')
def photos_upload_and_remove(run):
    g = _grant(run, name=unique('E2E S1 Photo Grant'))
    a = _activity(run, g['id'])
    page = _staff(run, 'editor', f'/csr/activities/{a["id"]}/edit')
    help_ = page.locator('.aphotos .pform-help')
    expect(help_).to_have_text('0 of 8. PNG, JPG or WEBP, up to 4 MB each. The funder sees them once the '
                               'activity is Completed and shown to them.')
    run.step('Before upload: "0 of 8. PNG, JPG or WEBP, up to 4 MB each…"', page)
    hold = _Hold(page, rf'^/api/csr/activities/{a["id"]}/photos/$', 'POST')
    page.get_by_label('Add activity photos').set_input_files(
        files=[{'name': 'pitch.png', 'mimeType': 'image/png', 'buffer': _png()}])
    hold.wait_held()
    expect(page.locator('label.aphotos-add')).to_have_text('Uploading…')
    run.step('During the upload the label reads "Uploading…"', page)
    hold.release()
    expect(page.locator('li.aphoto')).to_have_count(1)
    expect(page.locator('li.aphoto img')).to_be_visible()
    expect(help_).to_have_text(re.compile(r'^1 of 8\.'))
    if _photo_count(run, a['id']) != 1:
        raise AssertionError('the photo is not stored on the server')
    run.step('A thumbnail appears, "1 of 8…", and the server already holds it without Save', page)
    page.get_by_role('button', name='Remove pitch.png').click()
    expect(page.locator('li.aphoto')).to_have_count(0)
    expect(help_).to_have_text(re.compile(r'^0 of 8\.'))
    if _photo_count(run, a['id']) != 0:
        raise AssertionError('the photo is still stored after Remove')
    run.step('Remove takes it away, on the server too', page)


@auto('S-69')
def photos_wrong_type_or_large(run):
    g = _grant(run, name=unique('E2E S1 Photo Bad Grant'))
    a = _activity(run, g['id'])
    page = _staff(run, 'editor', f'/csr/activities/{a["id"]}/edit')
    page.locator('.aphotos .pform-help').wait_for()
    sent = _track(page, rf'^/api/csr/activities/{a["id"]}/photos/$', 'POST')
    inp = page.get_by_label('Add activity photos')
    inp.set_input_files(files=[{'name': 'logo.svg', 'mimeType': 'image/svg+xml',
                                'buffer': b'<svg xmlns="http://www.w3.org/2000/svg"/>'}])
    expect(page.locator('.aphotos .pform-help')).to_have_text('logo.svg: upload a PNG, JPG or WEBP photo.')
    run.step('SVG: "logo.svg: upload a PNG, JPG or WEBP photo."', page)
    inp.set_input_files(files=[{'name': 'big.jpg', 'mimeType': 'image/jpeg',
                                'buffer': b'\xff\xd8\xff\xe0' + b'\x00' * (5 * 1024 * 1024)}])
    expect(page.locator('.aphotos .pform-help')).to_have_text('big.jpg is larger than 4 MB. Export a smaller version.')
    page.wait_for_timeout(500)
    if sent or _photo_count(run, a['id']):
        raise AssertionError('a photo was uploaded')
    run.step('5 MB JPG: "big.jpg is larger than 4 MB. Export a smaller version."; nothing uploaded', page)
    for name, mime, data, want in (
            ('logo.svg', 'image/svg+xml', b'<svg/>', 'Upload a PNG, JPG or WEBP photo.'),
            ('big.jpg', 'image/jpeg', b'\xff\xd8\xff\xe0' + b'\x00' * (4 * 1024 * 1024),
             'The photo is larger than 4 MB. Export a smaller version.'),
            ('fake.png', 'image/png', b'not a png at all, just text', 'The file does not match its .png extension.')):
        status, body = _send_photo(page, a['id'], name, mime, data)
        if status != 400 or body.get('detail') != want:
            raise AssertionError(f'{name}: expected 400 {want!r}, got {status} {body}')
    run.step('API: the SVG, the over-4 MB JPG and a text file named .png are each refused with their own message')


@auto('S-70')
def photos_cap_of_eight(run):
    g = _grant(run, name=unique('E2E S1 Photo Cap Grant'))
    a = _activity(run, g['id'])
    png64 = base64.b64encode(_png()).decode()
    _shell(run, f"""
import base64, hashlib
from csr.models import CSRActivityPhoto
data = base64.b64decode({png64!r})
for i in range(7):
    CSRActivityPhoto.objects.create(activity_id={a['id']}, file_name='seed%d.png' % i, content_type='image/png',
                                    size=len(data), data=data, sha256=hashlib.sha256(data).hexdigest())
print('RESULT=ok')
""")
    page = _staff(run, 'editor', f'/csr/activities/{a["id"]}/edit')
    expect(page.locator('li.aphoto')).to_have_count(7)
    inp = page.get_by_label('Add activity photos')
    two = [{'name': f'pick{i}.png', 'mimeType': 'image/png', 'buffer': _png()} for i in range(2)]
    inp.set_input_files(files=two)
    expect(page.locator('.aphotos .pform-help')).to_have_text('Only 1 more photo can be added to this activity.')
    expect(page.locator('li.aphoto')).to_have_count(7)
    run.step('7 photos, pick 2: "Only 1 more photo can be added to this activity."', page)
    inp.set_input_files(files=[{'name': 'eighth.png', 'mimeType': 'image/png', 'buffer': _png()}])
    expect(page.locator('li.aphoto')).to_have_count(8)
    expect(inp).to_be_disabled()
    run.step('Adding 1 reaches 8 and the "Add photos" input is disabled', page)
    if _photo_count(run, a['id']) != 8:
        raise AssertionError('server does not hold 8 photos')
    status, body = _send_photo(page, a['id'], 'ninth.png', 'image/png', _png())
    want = 'An activity can carry up to 8 photos. Remove one first.'
    if status != 400 or body.get('detail') != want or _photo_count(run, a['id']) != 8:
        raise AssertionError(f'ninth photo: expected 400 {want!r}, got {status} {body}')
    run.step(f'API: a ninth photo is refused 400 "{want}"')


def _date_passed(run, g, title=None):
    return _activity(run, g, status='Planned', startDate=_day(-6), date=_day(-6),
                     **({'title': title} if title else {}))


@auto('S-71')
def date_passed_mark_completed(run):
    g = _grant(run, name=unique('E2E S1 Passed Grant'))
    a = _date_passed(run, g['id'])
    page = _grant_tab(run, 'editor', g['id'])
    prompt = page.get_by_role('group', name=f'Date passed for {a["title"]}')
    expect(prompt).to_contain_text('Date passed — did this happen?')
    for b in ('Mark completed', 'Cancelled', 'Change date'):
        expect(prompt.get_by_role('button', name=b)).to_be_visible()
    run.step('Under the row: "Date passed — did this happen?" with Mark completed, Cancelled, Change date', page)
    prompt.get_by_role('button', name='Mark completed').click()
    expect(_row(page, a['title']).locator('.lend .pill')).to_have_text('Completed')
    expect(prompt).to_have_count(0)
    run.step('Mark completed: Status "Completed" and the prompt is gone', page)


@auto('S-72')
def date_passed_cancelled_and_change_date(run):
    g = _grant(run, name=unique('E2E S1 Passed Two Grant'))
    a = _date_passed(run, g['id'])
    b = _date_passed(run, g['id'])
    page = _grant_tab(run, 'editor', g['id'])
    page.get_by_role('group', name=f'Date passed for {a["title"]}').get_by_role('button', name='Cancelled').click()
    row = _row(page, a['title'])
    expect(row.locator('.lend .pill')).to_have_text('Cancelled')
    expect(row.locator('.setrow-c .t2')).to_have_text('Not visible to funder')
    run.step('Cancelled: Status "Cancelled" and "Not visible to funder"', page)
    page.get_by_role('group', name=f'Date passed for {b["title"]}').get_by_role('button', name='Change date').click()
    _wait_path(page, f'/csr/activities/{b["id"]}/edit')
    stored = expect_ok(_api(run, 'editor').call('GET', f'/csr/activities/{b["id"]}/'), 200)
    if stored['status'] != 'Planned':
        raise AssertionError(f'Change date saved something: {stored["status"]}')
    run.step('Change date opens the edit page without saving (still Planned)', page)


@auto('S-73')
def delete_activity(run):
    g = _grant(run, name=unique('E2E S1 Delete Grant'))
    a = _activity(run, g['id'])
    page = _grant_tab(run, 'editor', g['id'])
    page.get_by_role('button', name=f'Delete activity {a["title"]}').click()
    dlg = page.get_by_role('dialog')
    expect(dlg.locator('#confirm-dialog-title')).to_have_text('Delete activity')
    expect(dlg).to_contain_text(f'Delete activity "{a["title"]}"?')
    dlg.get_by_role('button', name='Cancel').click()
    expect(dlg).to_have_count(0)
    _row(page, a['title']).wait_for()
    run.step('Dialog "Delete activity" with the title; Cancel keeps the row', page)
    page.get_by_role('button', name=f'Delete activity {a["title"]}').click()
    page.get_by_role('dialog').get_by_role('button', name='Delete').click()
    wait_text(page, 'Activity deleted.')
    expect(_row(page, a['title'])).to_have_count(0)
    run.step('Delete: toast "Activity deleted." and the row is gone', page)


@auto('S-74')
def view_only_api_write_refused(run):
    g = _grant(run, name=unique('E2E S1 Viewer Grant'))
    a = _activity(run, g['id'])
    api = _api(run, 'viewer')
    checks = [
        ('POST', '/csr/activities/', {'projectId': g['id'], 'title': 'E2E S1 viewer write',
                                      'activityTypeId': run.seed['ids']['type_workshop']}),
        ('PATCH', f'/csr/activities/{a["id"]}/', {'title': 'E2E S1 viewer patch'}),
        ('DELETE', f'/csr/activities/{a["id"]}/', None),
    ]
    for method, path, body in checks:
        status, data = api.call(method, path, body)
        if status != 403 or data != {'detail': MODULE_MSG}:
            raise AssertionError(f'{method} {path}: expected 403 module msg, got {status} {data}')
        run.step(f'viewer {method} {path}: 403 "{MODULE_MSG}"')
    stored = expect_ok(_api(run, 'editor').call('GET', f'/csr/activities/{a["id"]}/'), 200)
    if stored['title'] != a['title']:
        raise AssertionError('the activity changed')


@auto('S-75')
def activity_on_deleted_grant_refused(run):
    d = run.seed['grants']['binned']
    status, body = _api(run, 'editor').call('POST', '/csr/activities/', {
        'projectId': d, 'title': 'E2E S1 on deleted grant', 'activityTypeId': run.seed['ids']['type_workshop']})
    if status != 400 or body != {'projectId': [f'Invalid pk "{d}" - object does not exist.']}:
        raise AssertionError(f'expected 400 projectId invalid pk, got {status} {body}')
    run.step(f'POST with the soft-deleted grant {d}: 400 projectId "Invalid pk \\"{d}\\" - object does not exist."')



# ---------------------------------------------------------------- 12 Dec 2026 rulings

@auto('S-155')
def admin_without_csr_row_reads_csr(run):
    name = unique('E2E S155 Grant')
    _grant(run, name=name)
    u = run.user('admin_nocsr')
    page = _csr_login(run)
    page.context.add_init_script("try { localStorage.setItem('tta_sidebar', 'open'); } catch (e) {}")
    _csr_sign_in(page, u['email'], u['password'])
    _wait_path(page, '/csr')
    expect(page.locator('.dashboard-header h1')).to_have_text('CSR Dashboard')
    assert_no_text(page, 'Access Denied')
    run.step('ADMIN without a csr row: /csr/login lands on /csr "CSR Dashboard"', page)
    page.reload()
    page.locator('nav.sidebar-nav .sidebar-label', has_text='Switch to TTA').wait_for()
    got = _rail_sequence(page)
    want = FULL_RAIL + ['|', 'Funders', 'Branding', '|', 'Switch to TTA']
    if got != want:
        raise AssertionError(f'rail {got}')
    run.step('rail: every CSR item, Funders, Branding, Switch to TTA', page)
    page.goto(FE + '/csr/projects')
    wait_text(page, name)
    expect(page.get_by_role('button', name='New Project')).to_have_count(0)
    page.goto(FE + '/csr/projects/new')
    box = page.locator('.empty[role=alert]')
    expect(box.locator('h3')).to_have_text('You can view CSR, but not change it')
    run.step('/csr/projects lists grants with no "New Project"; /csr/projects/new is the no-edit page', page)
    failed = []
    page.on('response', lambda r: failed.append(f'{r.status} {r.url}')
            if '/api/csr/' in r.url and r.status >= 400 else None)
    page.goto(FE + '/csr/branding')
    page.get_by_role('heading', name='Client Portal Branding').wait_for()
    page.wait_for_load_state('networkidle')
    if failed:
        raise AssertionError(f'branding page reads failed: {failed}')
    run.step('/csr/branding loads with every read answered', page)
    a = _api(run, 'admin_nocsr')
    csr = (expect_ok(a.call('GET', '/permissions/me/'), 200).get('grants') or {}).get('csr') or {}
    if (csr.get('can_view'), csr.get('can_edit')) != (True, False):
        raise AssertionError(f'/permissions/me/ csr grant {csr}')
    expect_ok(a.call('GET', '/csr/projects/'), 200)
    status, body = a.call('POST', '/csr/projects/', {'name': unique('E2E S155 refused')})
    if status != 403 or (body or {}).get('detail') != MODULE_MSG:
        raise AssertionError(f'POST answered {status} {body}')
    run.step('API: csr view true, edit false; list 200; POST 403 module msg')


@auto('S-162')
def dashboard_load_failure(run):
    page = _session(run, 'viewer')
    page.route(re.compile(r'/api/csr/projects/(\?.*)?$'), lambda route: route.fulfill(
        status=500, content_type='application/json', body='{"detail":"boom"}'))
    others = _track(page, r'^/api/csr/(deliverables|activities|reports)/')
    page.goto(FE + '/csr')
    page.get_by_role('alert').filter(has_text='Could not load the CSR dashboard.').wait_for()
    page.wait_for_load_state('networkidle')
    assert_no_text(page, 'No grants yet.')
    assert_no_text(page, 'Total Sanctioned')
    if others:
        raise AssertionError(f'the dashboard asked for {[r.url for r in others]}')
    run.step('Failed grants read: "Could not load the CSR dashboard.", no empty state, no figures, '
             'no deliverables/activities/reports requests', page)
