"""Automated funder-side cases (F-*). See cases/md/funder.md for each case's text."""

import os
import re
import struct
import time
import zlib

from playwright.sync_api import TimeoutError as PlaywrightTimeout

from harness.browser import API, FE
from harness.runner import Api, Skip, auto

from .helpers import assert_no_text, django_shell, expect_ok, new_grant, unique, wait_text

PW = 'Kestrel-Harbour-2026'
GRAPHITE = 'rgb(36, 48, 64)'
SESSION_ENDED = 'Your session ended. Sign in again.'
SIGNED_OUT = ('Your session has ended. Open your organisation’s portal link to sign in again — it is in the '
              'invitation email from India Khelo Football.')
UNKNOWN_SLUG = "This portal link isn't recognised. Use the link from your invitation email."
DEFAULT_PW_HELP = 'Share this with the funder; they can change it with Change password on their portal.'
OTHER_FUNDER_NOTE = ('Linked before only the same funder’s grants were allowed. Once unticked and saved, '
                     'it cannot be ticked again.')


# ---------------------------------------------------------------- set-up helpers

# Several runs may share one SQLite file. A write that meets another run's lock is
# answered 500 OperationalError and rolled back whole (ATOMIC_REQUESTS), so it is
# safe to send again. Nothing else is retried, and each retry is in the report.
class _PatientApi:
    def __init__(self, run, token=None):
        self.run, self.api = run, Api(token)

    def call(self, method, path, data=None):
        for attempt in range(12):
            status, body = self.api.call(method, path, data)
            if status != 500 or 'OperationalError' not in str(body):
                break
            self.run.step(f'(local stack: SQLite was locked by another run, sent again: {method} {path})')
            time.sleep(0.5 + attempt * 0.3)
        return status, body


def _api_login(run, email, password):
    body = expect_ok(_PatientApi(run).call('POST', '/auth/login/', {'email': email, 'password': password}), 200)
    return _PatientApi(run, body['token'])


def _login_status(run, email, password):
    return _PatientApi(run).call('POST', '/auth/login/', {'email': email, 'password': password})[0]


def _api(run, role='super'):
    cache = run.__dict__.setdefault('_apis', {})
    if role not in cache:
        u = run.user(role)
        cache[role] = _api_login(run, u['email'], u['password'])
    return cache[role]


def _email(tag='funder'):
    return re.sub(r'[^a-z0-9]+', '', unique(tag).lower()) + '@e2e.test'


def _slugify(value):
    value = re.sub(r'[^\w\s-]', '', value.lower())
    return re.sub(r'[-\s]+', '-', value).strip('-_')


def _suggest_slug(name):
    s = re.sub(r'\b(foundation|trust|limited|ltd|pvt|private|csr)\b', ' ', name.lower())
    return re.sub(r'[^a-z0-9]+', '-', s).strip('-')[:40]


def _org(run):
    """A funder organisation of this case's own, so its grants and slugs are not shared."""
    name = unique('E2E Funder Org')
    body = expect_ok(_api(run).call('POST', '/config/', {'category': 'csr_funder', 'value': name}), 201)
    return {'id': body['id'], 'name': name}


def _new_grant(run, **kw):
    for attempt in range(12):
        try:
            return new_grant(run, **kw)
        except AssertionError as e:
            if 'OperationalError' not in str(e) or attempt == 11:
                raise
            run.step('(local stack: SQLite was locked by another run, sent again: new grant)')
            time.sleep(0.5 + attempt * 0.3)


def _grant(run, org=None, **extra):
    org = org or _org(run)
    g = _new_grant(run, name=unique('E2E F Grant'), funderId=org['id'], **extra)
    g['org'] = org
    return g


def _bare_grant(run, fy='2026-27'):
    """A grant with no funder set; the API refuses one, so it is made in the shell."""
    name = unique('E2E No Funder Grant')
    code = (
        "import datetime\nfrom decimal import Decimal\nfrom csr.models import CSRProject\n"
        f"g = CSRProject.objects.create(name={name!r}, funder=None, sanctioned_amount=Decimal('1000'), "
        f"project_id={run.seed['ids']['project']}, season='Season 5', financial_year={fy!r}, "
        "start_date=datetime.date(2026, 4, 1), end_date=datetime.date(2027, 3, 31), status='Active')\n"
        "print('GRANT_ID=%d' % g.id)\n"
    )
    gid = int(re.search(r'GRANT_ID=(\d+)', django_shell(run.seed, code)).group(1))
    return {'id': gid, 'name': name}


def _login_on(run, grant, email=None, password=PW, first='Fiona', last='Funder'):
    email = email or _email()
    body = expect_ok(_api(run).call('POST', '/csr/clients/', {
        'projectId': grant['id'], 'email': email, 'password': password, 'firstName': first, 'lastName': last,
    }), 201)
    row = body['clientUser']
    row['password'] = password
    return row


def _branding(run, grant_id):
    page = 1
    while True:
        _, body = _api(run).call('GET', f'/csr/branding/?page={page}')
        rows = body['results'] if isinstance(body, dict) else body
        for r in rows:
            if r['projectId'] == grant_id:
                return r
        if not isinstance(body, dict) or not body.get('next'):
            return None
        page += 1


def _put_branding(run, row, **changes):
    body = {k: row[k] for k in ('projectId', 'slug', 'logoUrl', 'loginImageUrl', 'primaryColor',
                                'secondaryColor', 'isActive')}
    body.update(changes)
    return expect_ok(_api(run).call('PUT', f'/csr/branding/{row["id"]}/', body), 200)


def _client_row(run, cid):
    rows = expect_ok(_api(run).call('GET', '/csr/clients/'), 200)
    return next(r for r in rows if r['id'] == cid)


def _png(w, h, pixel=None, noise=False):
    if noise:
        data = zlib.compress(b''.join(b'\x00' + os.urandom(w * 4) for _ in range(h)), 0)
    else:
        raw = b''.join(b'\x00' + b''.join(bytes(pixel(x, y)) for x in range(w)) for y in range(h))
        data = zlib.compress(raw, 9)

    def chunk(kind, payload):
        return (struct.pack('>I', len(payload)) + kind + payload
                + struct.pack('>I', zlib.crc32(kind + payload) & 0xffffffff))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0))
            + chunk(b'IDAT', data) + chunk(b'IEND', b''))


class _Hold:
    """Holds matching requests until release(), so a busy label can be read on screen."""

    def __init__(self, page, glob, method):
        self.method, self.held, self.holding = method, [], True
        page.route(glob, self._handle)

    def _handle(self, route):
        if self.holding and route.request.method == self.method:
            self.held.append(route)
        else:
            route.fallback()

    def release(self):
        self.holding = False
        for r in self.held:
            r.fallback()


def _requests(page, needle, method=None):
    seen = []
    page.on('request', lambda r: seen.append(r) if needle in r.url and (method is None or r.method == method) else None)
    return seen


def _page(run, role=None, path=None, viewport=(1400, 900)):
    """run.page(), with the same locked-SQLite resend as _PatientApi for what the screen writes."""
    for attempt in range(4):
        try:
            page = run.page(role, viewport=viewport)
            break
        except PlaywrightTimeout:
            if attempt == 3:
                raise
            run.step(f'(local stack: staff sign-in of {role} timed out in set-up, signed in again)')

    def send(route):
        if route.request.method in ('GET', 'OPTIONS'):
            route.fallback()
            return
        for attempt in range(12):
            resp = route.fetch()
            if resp.status != 500 or 'OperationalError' not in resp.text():
                break
            run.result.steps.append({'n': run._n, 'shot': '', 'text': '(local stack: SQLite was locked by another '
                                     f'run, sent again: {route.request.method} {route.request.url})'})
            time.sleep(0.5 + attempt * 0.3)
        route.fulfill(response=resp)
    page.context.route(API + '/**', send)
    if path:
        page.goto(FE + path)
        page.wait_for_load_state('networkidle')
    return page


def _seeded_portal(run, who='funder_alpha'):
    u = run.user(who)
    return _portal(run, u['portalPath'], u['email'], u['password'])


def _door(run, path, viewport=(1400, 900)):
    page = _page(run, viewport=viewport)
    page.goto(FE + path)
    page.get_by_role('heading', name='Sign in').wait_for()
    page.wait_for_load_state('networkidle')
    return page


def _sign_in(page, email, password):
    page.get_by_placeholder('Email address').fill(email)
    page.get_by_placeholder('Password').fill(password)
    page.get_by_role('button', name='Sign In').click()


def _portal(run, path, email, password, viewport=(1400, 900)):
    page = _door(run, path, viewport)
    _sign_in(page, email, password)
    page.wait_for_url(FE + '/client', timeout=20000)
    page.get_by_role('button', name='Sign out').wait_for()
    page.wait_for_load_state('networkidle')
    return page


def _row(page, email):
    return page.locator('.lrow', has_text=email).first


def _snack(page, text):
    page.locator('.MuiSnackbar-root', has_text=text).first.wait_for(state='visible')


def _open_funder_tab(run, role, grant_id):
    page = _page(run, role, path=f'/csr/{grant_id}')
    page.get_by_role('tab', name='Funder').click()
    page.get_by_text('Funder logins', exact=True).wait_for()
    page.wait_for_load_state('networkidle')
    return page


def _onboard_dialog(page):
    page.get_by_role('button', name='Onboard Funder').click()
    dialog = page.get_by_role('dialog', name='Onboard a Funder')
    dialog.wait_for()
    return dialog


def _fill_onboard(dialog, email, password, first='Fiona', last='Funder'):
    dialog.get_by_label('First Name').fill(first)
    dialog.get_by_label('Last Name').fill(last)
    dialog.get_by_label('Email', exact=True).fill(email)
    dialog.get_by_label('Initial Password').fill(password)


def _pick(page, field, option):
    field.click()
    page.get_by_role('option', name=option, exact=True).click()


def _record_copies(page):
    """Record what the page copies instead of writing to this machine's real, shared clipboard."""
    page.evaluate('() => { navigator.clipboard.writeText = async (t) => { window.__copied = t; }; }')


def _local(page, key):
    return page.evaluate(f'() => localStorage.getItem({key!r})')


def _bg(locator):
    return locator.evaluate('el => getComputedStyle(el).backgroundColor')


def _expect_eq(what, got, want):
    if got != want:
        raise AssertionError(f'{what}: expected {want!r}, got {got!r}')


def _squash(text):
    return re.sub(r'\s+', ' ', text).strip()


# ------------------------------------------------------------------- A. staff side

@auto('F-01')
def funders_page_opens_for_admin(run):
    u = run.user('funder_alpha')
    for role in ('admin', 'super'):
        page = _page(run, role, path='/csr')
        page.locator('a[href="/csr/clients"]').click()
        page.wait_for_url(FE + '/csr/clients')
        page.get_by_role('heading', name='Funders', exact=True, level=2).wait_for()
        wait_text(page, 'Each funder gets a read-only login onto one grant. They sign in with the password you set, '
                        'and can change it from their portal.')
        page.get_by_role('button', name='Onboard Funder').wait_for()
        row = _row(page, u['email'])
        row.wait_for()
        _expect_eq('column heads', [_squash(t) for t in page.locator('.lgrid-head > span').all_text_contents()],
                   ['Onboarded', 'Funder', 'Email', 'Grant', 'Access'])
        if not re.fullmatch(r'\d{2} [A-Z][a-z]{2,3} \d{4}', row.locator('.fig').inner_text().strip()):
            raise AssertionError(f'onboarded date: {row.locator(".fig").inner_text()!r}')
        row.get_by_text('Alpha Funder', exact=True).wait_for()
        row.get_by_text(run.seed['grant_names']['main']).first.wait_for()
        row.get_by_text(u['portalPath'], exact=True).wait_for()
        _expect_eq('row buttons', [_squash(t) for t in row.get_by_role('button').all_inner_texts()],
                   ['Copy link', 'Other years', 'Reset password', 'Revoke'])
        n = page.locator('.lrow').count()
        page.get_by_text(f'Showing {n} of {n} {"funder" if n == 1 else "funders"} onboarded in total', exact=True).wait_for()
        run.step(f'{role}: Funders opened from the sidebar; heads, seeded row and footer as written', page)


@auto('F-02')
def funders_page_empty_state(run):
    raise Skip('the shared seeded stack always holds the seeded funder logins, so the empty list cannot occur')


@auto('F-03')
def non_admin_cannot_reach_funders_or_branding(run):
    for role in ('editor', 'viewer'):
        page = _page(run, role, path='/csr/projects')
        page.locator('a[href="/csr/projects"]').first.wait_for()
        for href in ('/csr/clients', '/csr/branding'):
            if page.locator(f'a[href="{href}"]').count():
                raise AssertionError(f'{role}: sidebar shows a link to {href}')
        assert_no_text(page, re.compile(r'^Funders$'))
        assert_no_text(page, re.compile(r'^Branding$'))
        run.step(f'{role}: sidebar has Projects but no Funders or Branding', page)
        for path in ('/csr/clients', '/csr/branding'):
            page.goto(FE + path)
            page.wait_for_url(FE + '/unauthorized')
            wait_text(page, 'Access Denied')
            wait_text(page, "You don't have permission to access this page. Please contact your "
                            'administrator if you believe this is an error.')
            page.get_by_role('button', name='Go Back').wait_for()
            page.get_by_role('button', name='Dashboard').wait_for()
            run.step(f'{role}: {path} lands on /unauthorized "Access Denied"', page)


@auto('F-04')
def non_admin_refused_by_funder_api(run):
    for role in ('editor', 'viewer'):
        api = run.api(role)
        cid = run.user('funder_alpha')['clientUserId']
        checks = [
            ('GET', '/csr/clients/', None),
            ('POST', '/csr/clients/', {'projectId': run.seed['grants']['main'], 'email': 'x@e2e.test',
                                       'password': 'Str0ng-Pass-2026', 'firstName': 'X', 'lastName': 'Y'}),
            ('PATCH', f'/csr/clients/{cid}/access/', {'isActive': False}),
            ('POST', f'/csr/clients/{cid}/password/', {'password': 'Xyz12345!long'}),
            ('PATCH', f'/csr/clients/{cid}/years/', {'extraProjectIds': []}),
            ('GET', '/csr/branding/', None),
        ]
        for method, path, body in checks:
            status, data = api.call(method, path, body)
            if status != 403 or 'Admins only' not in str(data):
                raise AssertionError(f'{role} {method} {path}: expected 403 Admins only, got {status} {data}')
        run.step(f'{role}: all 6 funder-admin calls refused with 403 "Admins only."')
    expect_ok(run.api('super').call('GET', '/csr/clients/'), 200)
    run.step('super admin still reads the list (200), so the refusals are role-based')


@auto('F-05')
def funder_tab_admins_only(run):
    gid = run.seed['grants']['main']
    page = _page(run, 'admin', path=f'/csr/{gid}')
    page.get_by_role('tab', name='Funder').wait_for()
    tabs = [t.strip() for t in page.get_by_role('tab').all_inner_texts()]
    want = [r'Overview', r'Contacts \(\d+\)', r'Activities \(\d+\)', r'Reports \(\d+\)', r'Contracts',
            r'Athletes \(\d+\)', r'Utilisation', r'Funder']
    if len(tabs) != len(want) or not all(re.fullmatch(w, t) for w, t in zip(want, tabs)):
        raise AssertionError(f'admin tabs: expected {want}, got {tabs}')
    run.step(f'admin sees tabs {tabs}', page)
    for role in ('editor', 'viewer'):
        page = _page(run, role)
        calls = _requests(page, '/api/csr/clients/')
        page.goto(FE + f'/csr/{gid}')
        page.get_by_role('tab', name='Overview').wait_for()
        page.wait_for_load_state('networkidle')
        tabs = [t.strip() for t in page.get_by_role('tab').all_inner_texts()]
        if 'Funder' in tabs:
            raise AssertionError(f'{role} sees a Funder tab: {tabs}')
        if calls:
            raise AssertionError(f'{role}: page called {calls[0].url}')
        run.step(f'{role}: tabs {tabs}, no Funder tab and no /api/csr/clients/ call', page)


@auto('F-06')
def funder_tab_content_and_empty_state(run):
    g = _grant(run)
    h = _grant(run)
    login = _login_on(run, h)
    page = _open_funder_tab(run, 'admin', g['id'])
    wait_text(page, 'The read-only logins that sign in to this grant.')
    page.get_by_role('button', name='Onboard Funder').wait_for()
    wait_text(page, 'No funder login on this grant yet')
    wait_text(page, 'Onboarding a funder creates their portal login and ties it to this grant.')
    page.get_by_role('heading', name='Portal branding').wait_for()
    run.step('grant without a login: Funder logins section, empty state, Portal branding below', page)

    page = _open_funder_tab(run, 'admin', h['id'])
    _row(page, login['email']).wait_for()
    shown = page.locator('.lrow').all_inner_texts()
    if len(shown) != 1:
        raise AssertionError(f'expected only this grant\'s one login, got {len(shown)} rows: {shown}')
    assert_no_text(page, run.user('funder_alpha')['email'])
    assert_no_text(page, 'No funder login on this grant yet')
    page.get_by_role('heading', name='Portal branding').wait_for()
    run.step('grant with one login: only that login is listed', page)


@auto('F-07')
def funder_tab_lists_other_year_logins(run):
    org = _org(run)
    a = _grant(run, org)
    b = _grant(run, org, financialYear='2025-26')
    live = _login_on(run, a, first='Lena')
    gone = _login_on(run, a, first='Ravi')
    for cl in (live, gone):
        expect_ok(_api(run).call('PATCH', f'/csr/clients/{cl["id"]}/years/', {'extraProjectIds': [b['id']]}), 200)
    expect_ok(_api(run).call('PATCH', f'/csr/clients/{gone["id"]}/access/', {'isActive': False}), 200)

    page = _open_funder_tab(run, 'admin', b['id'])
    wait_text(page, 'No funder login on this grant yet')
    section = page.locator('section[aria-label="Logins of other grants that also open this one"]')
    section.get_by_text('Also open this grant as another year', exact=True).wait_for()
    section.get_by_text('These logins sign in to another grant and have this one ticked as another year. '
                        'They are managed on their own grant’s Funder tab or on the Funders page.').wait_for()
    for cl in (live, gone):
        section.locator('.lrow', has_text=cl['email']).get_by_text(f'Signs in to {a["name"]}', exact=True).wait_for()
    if section.get_by_role('button').count():
        raise AssertionError('the read-only "also open" rows carry action buttons')
    if section.locator('.lrow', has_text=live['email']).get_by_text('Revoked', exact=True).count():
        raise AssertionError('active login shows a Revoked pill')
    section.locator('.lrow', has_text=gone['email']).get_by_text('Revoked', exact=True).wait_for()
    run.step('B\'s Funder tab lists both logins read-only as "Signs in to A"; the revoked one has the pill', page)


@auto('F-08')
def onboard_from_funders_page(run):
    g = _grant(run)
    if _branding(run, g['id']) is not None:
        raise AssertionError('new grant already has a branding row')
    email = _email()
    page = _page(run, 'admin', path='/csr/clients')
    dialog = _onboard_dialog(page)
    _pick(page, dialog.get_by_label('Project'), f'{g["org"]["name"]} — {g["name"]}')
    _fill_onboard(dialog, email, PW)
    hold = _Hold(page, '**/api/csr/clients/', 'POST')
    dialog.get_by_role('button', name='Create Funder').click()
    dialog.get_by_role('button', name='Creating…').wait_for()
    run.step('button reads "Creating…" while saving', page)
    hold.release()
    page.get_by_role('dialog', name='Send these to the funder').wait_for()
    if page.get_by_role('dialog', name='Onboard a Funder').count():
        raise AssertionError('onboard dialog still open')
    slug = _slugify(g['org']['name'])
    path = f'/client/{slug}/login'
    page.get_by_role('button', name='Done').click()
    _row(page, email).get_by_text(path, exact=True).wait_for()
    run.step(f'new row shows portal path {path}', page)
    b = _branding(run, g['id'])
    if not b or b['slug'] != slug:
        raise AssertionError(f'branding row for the grant: expected slug {slug}, got {b}')
    page.goto(FE + '/csr/branding')
    page.locator('.setrow', has_text=path).wait_for()
    run.step('Branding page now holds the grant\'s branding row', page)

    g2 = _grant(run, g['org'])
    second = _login_on(run, g2)
    _expect_eq('second grant of the same funder gets the next free slug', second['portalPath'],
               f'/client/{slug}-2/login')
    run.step(f'a second grant of the same funder gets {second["portalPath"]}')


@auto('F-09')
def second_login_reuses_link(run):
    g = _grant(run)
    first = _login_on(run, g)
    before = _put_branding(run, _branding(run, g['id']), primaryColor='#2C6A4F',
                           logoUrl=FE + '/logo192.png')
    email = _email()
    page = _page(run, 'admin', path='/csr/clients')
    dialog = _onboard_dialog(page)
    _pick(page, dialog.get_by_label('Project'), f'{g["org"]["name"]} — {g["name"]}')
    _fill_onboard(dialog, email, PW)
    dialog.get_by_role('button', name='Create Funder').click()
    page.get_by_role('dialog', name='Send these to the funder').wait_for()
    page.get_by_role('button', name='Done').click()
    for e in (first['email'], email):
        _row(page, e).get_by_text(first['portalPath'], exact=True).wait_for()
    run.step(f'both logins show {first["portalPath"]}', page)
    after = _branding(run, g['id'])
    for k in ('id', 'slug', 'logoUrl', 'primaryColor', 'isActive'):
        _expect_eq(f'branding {k}', after[k], before[k])
    run.step('branding (slug, logo, colour) unchanged')


@auto('F-10')
def onboard_client_validation(run):
    page = _page(run, 'admin', path='/csr/clients')
    posts = _requests(page, '/api/csr/clients/', 'POST')
    dialog = _onboard_dialog(page)
    dialog.get_by_text(DEFAULT_PW_HELP).wait_for()
    create = dialog.get_by_role('button', name='Create Funder')
    create.click()
    dialog.get_by_text('Pick a project', exact=True).wait_for()
    dialog.get_by_text('Required', exact=True).wait_for()
    dialog.get_by_text('At least 8 characters', exact=True).wait_for()
    run.step('empty form: Pick a project / Required / At least 8 characters', page)
    dialog.get_by_label('Email', exact=True).fill('abc')
    create.click()
    dialog.get_by_text('Enter a valid email', exact=True).wait_for()
    dialog.get_by_label('Initial Password').fill('short')
    create.click()
    dialog.get_by_text('At least 8 characters', exact=True).wait_for()
    run.step('email "abc": Enter a valid email; password "short": At least 8 characters', page)
    page.wait_for_timeout(500)
    if posts:
        raise AssertionError(f'{len(posts)} onboarding request(s) sent')


@auto('F-11')
def onboard_refused_by_server(run):
    g = _grant(run)
    page = _page(run, 'admin', path='/csr/clients')
    option = f'{g["org"]["name"]} — {g["name"]}'
    tries = [
        (run.user('funder_alpha')['email'].upper(), PW, 'A user with this email already exists.'),
        (_email(), 'password123', 'This password is too common.'),
        (_email(), '12345678', 'This password is too common. This password is entirely numeric.'),
    ]
    for email, password, message in tries:
        dialog = _onboard_dialog(page)
        _pick(page, dialog.get_by_label('Project'), option)
        _fill_onboard(dialog, email, password)
        dialog.get_by_role('button', name='Create Funder').click()
        _snack(page, message)
        dialog.wait_for()
        run.step(f'{email} / {password}: dialog stays open, snackbar "{message}"', page)
        dialog.get_by_role('button', name='Cancel').click()
        dialog.wait_for(state='hidden')
        status, body = _api(run).call('POST', '/csr/clients/', {
            'projectId': g['id'], 'email': email, 'password': password, 'firstName': 'F', 'lastName': 'L'})
        if status != 400 or body.get('success') is not False or 'errors' not in body:
            raise AssertionError(f'API: expected 400 success false errors, got {status} {body}')
    for pid in (999999, run.seed['grants']['binned']):
        status, body = _api(run).call('POST', '/csr/clients/', {
            'projectId': pid, 'email': _email(), 'password': PW, 'firstName': 'F', 'lastName': 'L'})
        if status != 400 or body.get('errors', {}).get('projectId') != 'Project not found.':
            raise AssertionError(f'projectId {pid}: expected 400 Project not found., got {status} {body}')
    run.step('API: unknown and deleted projectId -> 400 "Project not found."')
    rows = expect_ok(_api(run).call('GET', '/csr/clients/'), 200)
    emails = [r['email'].lower() for r in rows]
    if emails.count(tries[0][0].lower()) != 1 or any(t[0] in emails for t in tries[1:]):
        raise AssertionError('a refused login was created')
    if any(r['projectId'] == g['id'] for r in rows) or _branding(run, g['id']) is not None:
        raise AssertionError('a refused onboarding left a login or a branding row on the grant')
    run.step('nothing created: no new login, no branding row for the grant')


@auto('F-12')
def onboard_with_no_grants(run):
    raise Skip('the shared seeded stack always holds live grants, so "no grants" cannot occur')


@auto('F-13')
def onboard_from_funder_tab_locked(run):
    g = _grant(run)
    page = _open_funder_tab(run, 'admin', g['id'])
    dialog = _onboard_dialog(page)
    option = f'{g["org"]["name"]} — {g["name"]}'
    project = dialog.get_by_label('Project')
    project.get_by_text(option, exact=True).wait_for()
    project.click()
    page.get_by_role('option').first.wait_for()
    options = [o.strip() for o in page.get_by_role('option').all_inner_texts()]
    _expect_eq('project options', options, [option])
    page.keyboard.press('Escape')
    run.step(f'Project preselected to "{option}", the only option', page)
    email = _email()
    _fill_onboard(dialog, email, PW)
    with page.expect_request(lambda r: r.url.endswith('/api/csr/clients/') and r.method == 'POST') as req:
        dialog.get_by_role('button', name='Create Funder').click()
    _expect_eq('projectId sent', req.value.post_data_json.get('projectId'), g['id'])
    page.get_by_role('dialog', name='Send these to the funder').wait_for()
    page.get_by_role('button', name='Done').click()
    _row(page, email).wait_for()
    run.step(f'save sent projectId={g["id"]}; the login is listed on the tab', page)


@auto('F-14')
def send_details_dialog(run):
    g = _grant(run)
    email = _email()
    page = _page(run, 'admin', path='/csr/clients')
    _record_copies(page)
    dialog = _onboard_dialog(page)
    _pick(page, dialog.get_by_label('Project'), f'{g["org"]["name"]} — {g["name"]}')
    _fill_onboard(dialog, email, PW)
    dialog.get_by_role('button', name='Create Funder').click()
    send = page.get_by_role('dialog', name='Send these to the funder')
    send.wait_for()
    send.get_by_text('The password is shown only now. Copy the details and send them to the funder.').wait_for()
    url = f'{FE}/client/{_slugify(g["org"]["name"])}/login'
    for label, value in (('Portal link', url), ('Email', email), ('Password', PW)):
        field = send.get_by_label(label, exact=True)
        _expect_eq(f'{label} value', field.input_value(), value)
        if field.get_attribute('readonly') is None:
            raise AssertionError(f'{label} is not read-only')
    run.step('dialog shows read-only Portal link, Email, Password', page)
    send.get_by_role('button', name='Copy all').click()
    _snack(page, 'Details copied.')
    pasted = page.evaluate('() => window.__copied')
    _expect_eq('clipboard', pasted.split('\n'), [
        'Your CSR programme portal', f'Link: {url}', f'Email: {email}', f'Password: {PW}',
        'After signing in, you can change the password with Change password at the top of the portal.'])
    run.step('"Details copied." and the clipboard is handed the five lines', page)
    send.get_by_role('button', name='Done').click()
    send.wait_for(state='hidden')
    page.reload()
    _row(page, email).wait_for()
    if PW in page.content():
        raise AssertionError('password present in the page after reload')
    run.step('after reload the password is nowhere on the page', page)


@auto('F-15')
def copy_link_and_row_without_link(run):
    ga = _grant(run)
    a = _login_on(run, ga)
    gb = _grant(run)
    b = _login_on(run, gb)
    _put_branding(run, _branding(run, gb['id']), isActive=False)
    page = _page(run, 'admin', path='/csr/clients')
    _record_copies(page)
    _row(page, a['email']).get_by_role('button', name=f'Copy portal link for {a["email"]}').click()
    _snack(page, 'Link copied.')
    _expect_eq('clipboard', page.evaluate('() => window.__copied'), FE + a['portalPath'])
    run.step('Copy link on A: "Link copied." and the clipboard is handed the full link', page)
    rb = _row(page, b['email'])
    rb.get_by_text('No portal link. Set it up on the Branding page.', exact=True).wait_for()
    if rb.get_by_role('button', name=re.compile('Copy')).count():
        raise AssertionError('row without a link still offers Copy link')
    run.step('B (branding inactive): no Copy link, "No portal link. Set it up on the Branding page."', page)
    page = _open_funder_tab(run, 'admin', gb['id'])
    _row(page, b['email']).get_by_text('No portal link. Set it up under Portal branding below.', exact=True).wait_for()
    run.step('B on its grant Funder tab: "No portal link. Set it up under Portal branding below."', page)
    _expect_eq('API portalPath for B', _client_row(run, b['id'])['portalPath'], '')


@auto('F-16')
def reset_funder_password(run):
    g = _grant(run)
    f = _login_on(run, g)
    new_pw = 'Otter-Lantern-5150'
    page = _page(run, 'admin', path='/csr/clients')
    _row(page, f['email']).get_by_role('button', name='Reset password').click()
    dialog = page.get_by_role('dialog', name='Reset password')
    dialog.get_by_text(f'Sets a new password for {f["email"]}. They sign in with this one from now on.',
                       exact=True).wait_for()
    dialog.get_by_label('New Password').fill(new_pw)
    hold = _Hold(page, '**/api/csr/clients/*/password/', 'POST')
    dialog.get_by_role('button', name='Reset Password').click()
    dialog.get_by_role('button', name='Saving…').wait_for()
    run.step('button reads "Saving…" while saving', page)
    hold.release()
    _snack(page, f'Password reset for {f["email"]}.')
    dialog.wait_for(state='hidden')
    run.step('snackbar "Password reset for <email>." and the dialog closed', page)
    _expect_eq('login with old password', _login_status(run, f['email'], PW), 401)
    _expect_eq('login with new password', _login_status(run, f['email'], new_pw), 200)
    run.step('API: old password refused (401), new one accepted (200)')
    expect_ok(_api(run).call('PATCH', f'/csr/clients/{f["id"]}/access/', {'isActive': False}), 200)
    expect_ok(_api(run).call('POST', f'/csr/clients/{f["id"]}/password/', {'password': 'Badger-Quilt-7781'}), 200)
    _expect_eq('isActive after resetting a revoked login', _client_row(run, f['id'])['isActive'], False)
    run.step('a reset on a revoked login leaves it revoked')


@auto('F-17')
def reset_password_validation(run):
    g = _grant(run)
    f = _login_on(run, g)
    page = _page(run, 'admin', path='/csr/clients')
    posts = _requests(page, '/password/', 'POST')
    _row(page, f['email']).get_by_role('button', name='Reset password').click()
    dialog = page.get_by_role('dialog', name='Reset password')
    field = dialog.get_by_label('New Password')
    field.fill('abc')
    dialog.get_by_role('button', name='Reset Password').click()
    dialog.get_by_text('At least 8 characters', exact=True).wait_for()
    page.wait_for_timeout(400)
    if posts:
        raise AssertionError('a request was sent for a 3-character password')
    run.step('"abc": helper "At least 8 characters", no request', page)
    field.fill('password1')
    dialog.get_by_role('button', name='Reset Password').click()
    _snack(page, 'This password is too common.')
    run.step('"password1": snackbar "This password is too common."', page)
    field.fill(f['email'] + '1')
    dialog.get_by_role('button', name='Reset Password').click()
    page.locator('.MuiSnackbar-root', has_text=re.compile('The password is too similar to the email')).wait_for()
    run.step('"<email>1": snackbar "The password is too similar to the email address."', page)
    status, body = _api(run).call('POST', f'/csr/clients/{f["id"]}/password/', {'password': 'password1'})
    if status != 400 or body.get('success') is not False or not isinstance(body.get('errors', {}).get('password'), list):
        raise AssertionError(f'API: expected 400 errors.password list, got {status} {body}')
    run.step('API: 400 {"success": false, "errors": {"password": [...]}}')


@auto('F-18')
def revoke_portal_access(run):
    g = _grant(run)
    f = _login_on(run, g)
    funder = _portal(run, f['portalPath'], f['email'], f['password'])
    urls = []
    funder.on('framenavigated', lambda fr: urls.append(fr.url) if fr == funder.main_frame else None)
    page = _page(run, 'admin', path='/csr/clients')
    _row(page, f['email']).get_by_role('button', name='Revoke').click()
    confirm = page.get_by_role('dialog', name='Revoke portal access')
    confirm.get_by_text(f'Revoke portal access for {f["email"]}? They are signed out immediately. Their reports '
                        'and certificate are kept, and you can restore access later.').wait_for()
    hold = _Hold(page, '**/api/csr/clients/*/access/', 'PATCH')
    confirm.get_by_role('button', name='Revoke').click()
    confirm.get_by_role('button', name='Working…').wait_for()
    run.step('confirm dialog text; button reads "Working…"', page)
    hold.release()
    _snack(page, 'Access revoked.')
    row = _row(page, f['email'])
    row.get_by_text('Revoked', exact=True).wait_for()
    row.get_by_role('button', name='Restore').wait_for()
    run.step('"Access revoked."; row shows the Revoked pill and Restore', page)
    funder.bring_to_front()
    funder.evaluate("() => window.dispatchEvent(new Event('focus'))")
    funder.wait_for_url(FE + f['portalPath'], timeout=20000)
    funder.get_by_text(SESSION_ENDED, exact=True).wait_for()
    if FE + f['portalPath'] + '?reason=expired' not in urls:
        raise AssertionError(f'funder was not sent to {f["portalPath"]}?reason=expired; went through {urls}')
    run.step('funder\'s next call fails; sent to their door with "Your session ended. Sign in again."', funder)


@auto('F-19')
def revoked_funder_cannot_sign_in(run):
    g = _grant(run)
    f = _login_on(run, g)
    expect_ok(_api(run).call('PATCH', f'/csr/clients/{f["id"]}/access/', {'isActive': False}), 200)
    page = _door(run, f['portalPath'])
    _sign_in(page, f['email'], f['password'])
    page.get_by_role('alert').filter(has_text='Invalid email or password').wait_for()
    _expect_eq('url', page.url, FE + f['portalPath'])
    run.step('revoked funder: "Invalid email or password", still on the login page', page)
    status, body = _PatientApi(run).call('POST', '/auth/login/', {'email': f['email'], 'password': f['password']})
    if status != 401 or body != {'success': False, 'message': 'Invalid email or password'}:
        raise AssertionError(f'API: expected 401 Invalid email or password, got {status} {body}')
    run.step('API: 401 {"success": false, "message": "Invalid email or password"}')


@auto('F-20')
def restore_portal_access(run):
    g = _grant(run)
    f = _login_on(run, g)
    title = unique('E2E Kept Report')
    expect_ok(_api(run).call('POST', '/csr/reports/', {
        'projectId': g['id'], 'title': title, 'reportType': 'Quarterly Progress',
        'documentDate': '30 September 2026', 'fileUrl': FE + '/robots.txt', 'fileName': '',
        'visibleToClient': True}), 201)

    def seen():
        api = _api_login(run, f['email'], f['password'])
        return [expect_ok(api.call('GET', p), 200) for p in ('/client/reports/', '/client/certificate/')]
    before = seen()
    if title not in str(before[0]):
        raise AssertionError(f'the report is not visible before the revoke: {before[0]}')
    expect_ok(_api(run).call('PATCH', f'/csr/clients/{f["id"]}/access/', {'isActive': False}), 200)
    page = _page(run, 'admin', path='/csr/clients')
    _row(page, f['email']).get_by_role('button', name='Restore').click()
    confirm = page.get_by_role('dialog', name='Restore portal access')
    confirm.get_by_text(f'Restore portal access for {f["email"]}?', exact=True).wait_for()
    confirm.get_by_role('button', name='Restore').click()
    _snack(page, 'Access restored.')
    row = _row(page, f['email'])
    row.get_by_role('button', name='Revoke').wait_for()
    if row.get_by_text('Revoked', exact=True).count():
        raise AssertionError('Revoked pill still shown')
    run.step('"Access restored."; pill gone, button reads Revoke', page)
    portal = _portal(run, f['portalPath'], f['email'], f['password'])
    portal.get_by_role('heading', name=g['name']).wait_for()
    _expect_eq('reports and certificate after the restore', seen(), before)
    portal.get_by_text(title).first.wait_for()
    run.step('restored funder signs in and sees the same reports and certificate', portal)


@auto('F-21')
def access_endpoint_guards(run):
    g = _grant(run)
    f = _login_on(run, g)
    status, body = _api(run).call('PATCH', f'/csr/clients/{f["id"]}/access/', {'isActive': 'no'})
    if status != 400 or body != {'success': False, 'errors': {'isActive': 'Must be true or false.'}}:
        raise AssertionError(f'isActive "no": expected 400 Must be true or false., got {status} {body}')
    run.step('isActive "no" -> 400 "Must be true or false."')
    email = _email('stafflink')
    code = (
        "from django.contrib.auth import get_user_model\nfrom csr.models import CSRClientUser, CSRProject\n"
        f"u = get_user_model().objects.create_user(email={email!r}, password='Staff-Link-2026x', "
        "first_name='Staff', last_name='Link', role='CSR_OPS')\n"
        f"l = CSRClientUser.objects.create(user=u, project=CSRProject.objects.get(id={g['id']}))\n"
        "print('LINK_ID=%d' % l.id)\n"
    )
    link = int(re.search(r'LINK_ID=(\d+)', django_shell(run.seed, code)).group(1))
    for method, path, body in (
            ('PATCH', f'/csr/clients/{link}/access/', {'isActive': False}),
            ('POST', f'/csr/clients/{link}/password/', {'password': 'Heron-Basket-4412'}),
            ('PATCH', f'/csr/clients/{link}/years/', {'extraProjectIds': []})):
        status, data = _api(run).call(method, path, body)
        if status != 403 or data != {'detail': 'Not a funder account.'}:
            raise AssertionError(f'{method} {path} on a staff link: expected 403 Not a funder account., got {status} {data}')
    run.step('access / password / years on a link whose user is staff -> 403 "Not a funder account."')
    _expect_eq('staff account still signs in with its own password',
               _login_status(run, email, 'Staff-Link-2026x'), 200)


def _years_dialog(page, email):
    _row(page, email).get_by_role('button', name='Other years').click()
    dialog = page.get_by_role('dialog', name='Other years')
    dialog.wait_for()
    return dialog


def _year_labels(dialog):
    return [_squash(t) for t in dialog.locator('label.MuiFormControlLabel-root').all_inner_texts()]


def _year_box(dialog, name):
    return dialog.locator('label', has_text=name).locator('input[type=checkbox]')


@auto('F-22')
def other_years_tick_same_funder(run):
    org = _org(run)
    a = _grant(run, org)
    b = _grant(run, org, financialYear='2025-26')
    c = _grant(run, org, financialYear='2024-25')
    d = _new_grant(run, name=unique('E2E F Grant Beta'), funder='beta')
    login = _login_on(run, a)
    page = _page(run, 'admin', path='/csr/clients')
    dialog = _years_dialog(page, login['email'])
    dialog.get_by_text(f'{login["email"]} signs in to {a["name"]}. Tick any other grant they should also be able '
                       'to open from the year switcher on their portal.').wait_for()
    labels = _year_labels(dialog)
    _expect_eq('offered grants', sorted(labels), sorted([
        f'{org["name"]} — {b["name"]} · FY 2025-26', f'{org["name"]} — {c["name"]} · FY 2024-25']))
    if any(d['name'] in t for t in labels):
        raise AssertionError('another funder\'s grant is offered')
    run.step('only the same funder\'s other grants B and C are offered, labelled with FY', page)
    _year_box(dialog, b['name']).check()
    hold = _Hold(page, '**/api/csr/clients/*/years/', 'PATCH')
    dialog.get_by_role('button', name='Save').click()
    dialog.get_by_role('button', name='Saving…').wait_for()
    hold.release()
    _snack(page, f'Years updated for {login["email"]}.')
    _row(page, login['email']).get_by_text(f'Also sees: {b["name"]} (FY 2025-26)', exact=True).wait_for()
    run.step('"Saving…", "Years updated for <email>.", row shows "Also sees: B (FY 2025-26)"', page)
    portal = _portal(run, login['portalPath'], login['email'], login['password'])
    bar = portal.get_by_role('tablist', name='Financial Year')
    bar.get_by_role('button', name='FY 2025-26').click()
    portal.get_by_role('heading', name=b['name']).wait_for()
    if bar.get_by_role('button', name='FY 2024-25').count():
        raise AssertionError('unticked grant C appears in the year switcher')
    run.step('the funder\'s year switcher offers B (FY 2025-26) and opens it; C is not offered', portal)


@auto('F-23')
def other_years_grant_without_funder(run):
    a = _bare_grant(run)
    login = _login_on(run, a)
    page = _page(run, 'admin', path='/csr/clients')
    dialog = _years_dialog(page, login['email'])
    dialog.get_by_text('There are no other grants of this funder.', exact=True).wait_for()
    run.step('"There are no other grants of this funder."', page)
    with page.expect_request(lambda r: '/years/' in r.url and r.method == 'PATCH') as req:
        dialog.get_by_role('button', name='Save').click()
    _expect_eq('years sent', req.value.post_data_json, {'extraProjectIds': []})
    _snack(page, f'Years updated for {login["email"]}.')
    run.step('Save sends an empty list', page)


@auto('F-24')
def other_years_legacy_other_funder(run):
    org = _org(run)
    a = _grant(run, org)
    b = _grant(run, org, financialYear='2025-26')
    d = _new_grant(run, name=unique('E2E F Grant Beta'), funder='beta', financialYear='2024-25')
    login = _login_on(run, a)
    django_shell(run.seed, "from csr.models import CSRClientUser\n"
                           f"CSRClientUser.objects.get(id={login['id']}).extra_projects.add({d['id']})\n")
    page = _page(run, 'admin', path='/csr/clients')
    dialog = _years_dialog(page, login['email'])
    labels = _year_labels(dialog)
    want = [f'{org["name"]} — {b["name"]} · FY 2025-26',
            f'Beta Capital — {d["name"]} · FY 2024-25 (another funder) {OTHER_FUNDER_NOTE}']
    _expect_eq('offered grants, same funder first', labels, want)
    if not _year_box(dialog, d['name']).is_checked():
        raise AssertionError('legacy grant D is not ticked')
    run.step('D listed last with " (another funder)" and the red note; ticked', page)
    dialog.get_by_role('button', name='Save').click()
    _snack(page, f'Years updated for {login["email"]}.')
    run.step('resubmitting with D still ticked is accepted', page)
    dialog = _years_dialog(page, login['email'])
    _year_box(dialog, d['name']).uncheck()
    dialog.get_by_role('button', name='Save').click()
    dialog.wait_for(state='hidden')
    dialog = _years_dialog(page, login['email'])
    if any(d['name'] in t for t in _year_labels(dialog)):
        raise AssertionError('D still offered after it was unticked and saved')
    run.step('after untick + Save, D is no longer offered', page)
    status, body = _api(run).call('PATCH', f'/csr/clients/{login["id"]}/years/', {'extraProjectIds': [d['id']]})
    if status != 400:
        raise AssertionError(f're-adding D: expected 400, got {status} {body}')
    run.step('API: re-adding D is refused (400)')


@auto('F-25')
def other_years_server_refuses_other_funder(run):
    org = _org(run)
    a = _grant(run, org)
    b = _grant(run, org, financialYear='2025-26')
    d = _new_grant(run, name=unique('E2E F Grant Beta'), funder='beta')
    e = _bare_grant(run)
    login = _login_on(run, a)
    path = f'/csr/clients/{login["id"]}/years/'
    cases = [
        ([d['id']], f'Not the same funder: {d["name"]} is funded by Beta Capital (this login is for {org["name"]}).'),
        ([e['id']], f'Funder not set, so the same funder cannot be confirmed: {e["name"]} has no funder set '
                    f'(this login is for {org["name"]}).'),
        ([999999], 'Grant not found: [999999].'),
        ('abc', 'A list of grant ids.'),
    ]
    for ids, message in cases:
        status, body = _api(run).call('PATCH', path, {'extraProjectIds': ids})
        if status != 400 or body.get('errors', {}).get('extraProjectIds') != message:
            raise AssertionError(f'{ids}: expected 400 {message!r}, got {status} {body}')
        run.step(f'{ids!r} -> 400 "{message}"')
    _expect_eq('nothing saved', _client_row(run, login['id'])['extraProjects'], [])

    page = _page(run, 'admin', path='/csr/clients')
    dialog = _years_dialog(page, login['email'])
    dialog.locator('label', has_text=b['name']).wait_for()
    expect_ok(_api(run).call('PATCH', f'/csr/projects/{b["id"]}/', {'funderId': run.seed['ids']['funder_beta']}), 200)
    _year_box(dialog, b['name']).check()
    dialog.get_by_role('button', name='Save').click()
    _snack(page, f'Not the same funder: {b["name"]} is funded by Beta Capital (this login is for {org["name"]}).')
    run.step('stale page: B moved to another funder after the dialog opened; Save shows the server text', page)
    _expect_eq('nothing saved', _client_row(run, login['id'])['extraProjects'], [])


@auto('F-26')
def other_years_own_grant_dropped_and_untick(run):
    org = _org(run)
    a = _grant(run, org)
    b = _grant(run, org, financialYear='2025-26')
    login = _login_on(run, a)
    body = expect_ok(_api(run).call('PATCH', f'/csr/clients/{login["id"]}/years/',
                                    {'extraProjectIds': [a['id'], b['id']]}), 200)
    _expect_eq('stored extras', [p['id'] for p in body['clientUser']['extraProjects']], [b['id']])
    run.step('PATCH [A, B] stores only B')
    funder_api = _api_login(run, login['email'], login['password'])
    expect_ok(funder_api.call('GET', f'/client/activities/?project_id={b["id"]}'), 200)
    page = _page(run, 'admin', path='/csr/clients')
    dialog = _years_dialog(page, login['email'])
    _year_box(dialog, b['name']).uncheck()
    dialog.get_by_role('button', name='Save').click()
    _snack(page, f'Years updated for {login["email"]}.')
    run.step('B unticked and saved', page)
    status, data = funder_api.call('GET', f'/client/activities/?project_id={b["id"]}')
    if status != 404 or data != {'detail': 'Not found.'}:
        raise AssertionError(f'funder reading B after untick: expected 404 Not found., got {status} {data}')
    run.step('funder GET /api/client/activities/?project_id=B -> 404 "Not found."')
    portal = _portal(run, login['portalPath'], login['email'], login['password'])
    bar = portal.get_by_role('tablist', name='Financial Year')
    bar.get_by_role('button', name='FY 2026-27').wait_for()
    if bar.get_by_role('button', name='FY 2025-26').count():
        raise AssertionError('year switcher still offers B')
    run.step('year switcher no longer lists B', portal)


def _branding_dialog(page, title):
    dialog = page.get_by_role('dialog', name=title)
    dialog.wait_for()
    return dialog


def _open_edit(page, slug):
    page.locator('.setrow', has_text=f'/client/{slug}/login').get_by_role(
        'button', name=re.compile('^Edit branding')).click()
    return _branding_dialog(page, 'Edit Branding')


@auto('F-27')
def branding_page_list_and_create(run):
    g = _grant(run)
    org = g['org']['name']
    page = _page(run, 'admin', path='/csr/branding')
    page.get_by_role('heading', name='Client Portal Branding').wait_for()
    page.locator('code', has_text='/client/<slug>/login').wait_for()
    page.get_by_role('button', name='Admin Settings').wait_for()
    page.get_by_role('button', name='New', exact=True).click()
    dialog = _branding_dialog(page, 'New Branding')
    _pick(page, dialog.get_by_label('Project'), g['name'])
    funder = dialog.get_by_label('Funder name')
    _expect_eq('Funder name', funder.input_value(), org)
    if funder.get_attribute('readonly') is None:
        raise AssertionError('Funder name is editable')
    slug = _suggest_slug(org)
    _expect_eq('suggested slug', dialog.get_by_label('Slug (URL key)').input_value(), slug)
    dialog.get_by_text(f'Invitation link: /client/{slug}/login. It locks once the funder signs in.', exact=True).wait_for()
    dialog.get_by_text("The grant's funder. Renamed in Admin > CSR > Funder Organisations, by an admin.", exact=True).wait_for()
    preview = dialog.locator('section[aria-label="Preview"]')
    preview.get_by_text('Sign in to your programme report', exact=True).wait_for()
    preview.get_by_text(f'Programme report for {org}', exact=True).wait_for()
    run.step('New Branding: funder name read-only from the grant, slug suggested, live preview', page)
    dialog.get_by_role('button', name='Save').click()
    _snack(page, 'Branding saved.')
    page.locator('.setrow', has_text=f'/client/{slug}/login').get_by_text(org, exact=True).wait_for()
    run.step(f'"Branding saved."; row {org} /client/{slug}/login', page)


@auto('F-28')
def branding_validation(run):
    g = _grant(run)
    page = _page(run, 'admin', path='/csr/branding')
    page.get_by_role('button', name='New', exact=True).click()
    dialog = _branding_dialog(page, 'New Branding')
    posts = _requests(page, '/api/csr/branding/', 'POST')
    dialog.get_by_role('button', name='Save').click()
    dialog.get_by_text('Pick a project', exact=True).wait_for()
    dialog.get_by_text('Required', exact=True).wait_for()
    run.step('empty Save: "Pick a project" and slug "Required"', page)
    _pick(page, dialog.get_by_label('Project'), g['name'])
    slug = re.sub(r'[^a-z0-9]+', '-', unique('e2e brand').lower())
    dialog.get_by_label('Slug (URL key)').fill(slug)
    colour = dialog.get_by_label('Primary colour', exact=True)
    colour.fill('blue')
    dialog.get_by_role('button', name='Save').click()
    dialog.get_by_text('Use a 6-digit hex colour, e.g. #2C6A4F.', exact=True).wait_for()
    page.wait_for_timeout(400)
    if posts:
        raise AssertionError('a branding request was sent for invalid input')
    run.step('"blue": "Use a 6-digit hex colour, e.g. #2C6A4F."; nothing sent', page)
    status, body = _api(run).call('POST', '/csr/branding/', {'projectId': g['id'], 'slug': slug + '-api',
                                                             'primaryColor': 'blue'})
    if status != 400 or 'primaryColor' not in body:
        raise AssertionError(f'server colour check: expected 400 primaryColor, got {status} {body}')
    colour.fill('#FFFFF0')
    dialog.get_by_text('Too light for text on white; the portal will use a darker shade of it for text.', exact=True).wait_for()
    run.step('"#FFFFF0": too-light helper', page)
    dialog.get_by_role('button', name='Save').click()
    _snack(page, 'Branding saved.')
    _expect_eq('saved colour', _branding(run, g['id'])['primaryColor'], '#FFFFF0')
    run.step('#FFFFF0 saves', page)


@auto('F-29')
def branding_image_rules(run):
    g = _grant(run)
    _login_on(run, g)
    row = _put_branding(run, _branding(run, g['id']), logoUrl=FE + '/logo192.png')
    slug = row['slug']
    page = _page(run, 'admin', path='/csr/branding')
    dialog = _open_edit(page, slug)
    dialog.get_by_text('PNG, JPG or WEBP, up to 1 MB. Empty edges are trimmed.', exact=True).wait_for()
    dialog.get_by_text('Optional programme photo, up to 4 MB. A dark overlay keeps text readable.', exact=True).wait_for()
    logo = dialog.get_by_label('Logo file')
    logo.set_input_files({'name': 'big.png', 'mimeType': 'image/png', 'buffer': _png(800, 700, noise=True)})
    dialog.get_by_role('alert').filter(has_text='The logo is larger than 1 MB. Export a smaller version.').wait_for()
    logo.set_input_files({'name': 'anim.gif', 'mimeType': 'image/gif', 'buffer': b'GIF89a' + b'\x00' * 64})
    dialog.get_by_role('alert').filter(has_text='Upload a PNG, JPG or WEBP image.').wait_for()
    run.step('2 MB PNG and .gif refused inline', page)

    solid = _png(240, 100, lambda x, y: (20, 90, 60, 255))
    logo.set_input_files({'name': 'solid.jpg', 'mimeType': 'image/jpeg', 'buffer': solid})
    dialog.get_by_text(re.compile(r'^solid\.jpg, \d+ KB, uploaded when you save$')).wait_for()
    dialog.get_by_role('button', name='Save').click()
    _snack(page, 'Nothing was saved. Logo: The file does not match its .jpg extension.')
    if _branding(run, g['id'])['logoFile'] is not None:
        raise AssertionError('a refused logo was stored')
    run.step('server refuses a PNG named .jpg: "Nothing was saved. Logo: ..."', page)

    margins = _png(300, 160, lambda x, y: (20, 90, 60, 255) if 50 <= x < 250 and 35 <= y < 125 else (0, 0, 0, 0))
    logo.set_input_files({'name': 'margins.png', 'mimeType': 'image/png', 'buffer': margins})
    dialog.get_by_text('Empty edges were trimmed.', exact=True).wait_for()
    dialog.get_by_text(re.compile(r'^margins\.png, \d+ KB, uploaded when you save$')).wait_for()
    run.step('logo with empty margins: "Empty edges were trimmed.", "<name>, <size>, uploaded when you save"', page)
    dialog.get_by_role('button', name='Save').click()
    _snack(page, 'Branding saved.')
    stored = _branding(run, g['id'])['logoFile']
    if not stored:
        raise AssertionError('logo not stored after Save')
    public = expect_ok(_PatientApi(run).call('GET', f'/client/branding/{slug}/'), 200)
    if not public['logoVersion']:
        raise AssertionError('public branding does not use the uploaded logo')
    run.step(f'saved: logo stored ({stored["name"]}, {stored["size"]} bytes)', page)

    dialog = _open_edit(page, slug)
    dialog.locator('.bimg', has=page.locator('.bimg-l', has_text=re.compile('^Logo$'))).get_by_role(
        'button', name='Remove').click()
    dialog.get_by_role('button', name='Save').click()
    _snack(page, 'Branding saved.')
    _expect_eq('logo file after Remove', _branding(run, g['id'])['logoFile'], None)
    public = expect_ok(_PatientApi(run).call('GET', f'/client/branding/{slug}/'), 200)
    _expect_eq('public logo after Remove', (public['logoVersion'], public['logoUrl']),
               ('', FE + '/logo192.png'))
    run.step('Remove + Save: the upload is gone and the pasted Logo URL is used again', page)


@auto('F-30')
def branding_inactive_kills_door(run):
    g = _grant(run)
    f = _login_on(run, g)
    slug = _branding(run, g['id'])['slug']
    page = _page(run, 'admin', path='/csr/branding')
    dialog = _open_edit(page, slug)
    _pick(page, dialog.get_by_label('Status'), 'Inactive')
    dialog.get_by_role('button', name='Save').click()
    _snack(page, 'Branding saved.')
    page.locator('.setrow', has_text=f'/client/{slug}/login').get_by_text('Inactive', exact=True).wait_for()
    run.step('branding row shows the Inactive pill', page)
    page.goto(FE + '/csr/clients')
    _row(page, f['email']).get_by_text('No portal link. Set it up on the Branding page.', exact=True).wait_for()
    run.step('the funder\'s row: "No portal link. Set it up on the Branding page."', page)
    _expect_eq('public branding status', _PatientApi(run).call('GET', f'/client/branding/{slug}/')[0], 404)
    door = _door(run, f'/client/{slug}/login')
    door.get_by_role('alert').filter(has_text=UNKNOWN_SLUG).wait_for()
    _expect_eq('title', door.title(), 'CSR Portal')
    _expect_eq('button colour', _bg(door.get_by_role('button', name='Sign In')), GRAPHITE)
    run.step('door: unrecognised-link warning over a plain graphite form titled "CSR Portal"', door)
    _sign_in(door, f['email'], f['password'])
    door.wait_for_url(FE + '/client', timeout=20000)
    door.get_by_role('button', name='Sign out').wait_for()
    run.step('the unbranded form still signs the funder in', door)


@auto('F-31')
def delete_branding(run):
    g = _grant(run)
    f = _login_on(run, g)
    org = g['org']['name']
    slug = _branding(run, g['id'])['slug']
    page = _page(run, 'admin', path='/csr/branding')
    page.locator('.setrow', has_text=f'/client/{slug}/login').get_by_role(
        'button', name=f'Delete branding {org}').click()
    confirm = page.get_by_role('dialog', name='Delete branding')
    confirm.get_by_text(f'Delete branding "{org}"?', exact=True).wait_for()
    confirm.get_by_role('button', name='Delete').click()
    _snack(page, 'Branding deleted.')
    page.locator('.setrow', has_text=f'/client/{slug}/login').wait_for(state='detached')
    run.step('"Branding deleted." and the row is gone', page)
    page.goto(FE + '/csr/clients')
    _row(page, f['email']).get_by_text('No portal link. Set it up on the Branding page.', exact=True).wait_for()
    door = _door(run, f'/client/{slug}/login')
    door.get_by_role('alert').filter(has_text=UNKNOWN_SLUG).wait_for()
    run.step('the login shows "No portal link..." and the old slug\'s door shows the warning', door)


@auto('F-32')
def slug_locks_after_funder_signed_in(run):
    g = _grant(run)
    f = _login_on(run, g)
    slug = _branding(run, g['id'])['slug']
    portal = _portal(run, f['portalPath'], f['email'], f['password'])
    run.step('the funder signed in through their door', portal)
    problems = []
    page = _page(run, 'admin', path='/csr/branding')
    dialog = _open_edit(page, slug)
    if dialog.get_by_label('Slug (URL key)').is_enabled():
        problems.append('Slug (URL key) is still editable')
    if not dialog.get_by_text(f'Locked: a funder has already signed in at /client/{slug}/login.', exact=True).count():
        problems.append('no "Locked: ..." helper')
    run.step('Edit Branding after the funder signed in', page)
    row = _branding(run, g['id'])
    status, body = _api(run).call('PUT', f'/csr/branding/{row["id"]}/', {
        'projectId': g['id'], 'slug': slug + '-moved', 'isActive': True})
    want = 'A funder has already signed in through this link, so it can no longer change.'
    if status != 400 or want not in str(body):
        problems.append(f'API slug change: expected 400 "{want}", got {status} (slugLocked={row["slugLocked"]})')
    if problems:
        raise AssertionError('; '.join(problems))


@auto('F-33')
def funder_tab_portal_branding(run):
    g = _grant(run)
    org = g['org']['name']
    f = _login_on(run, g)
    expect_ok(_api(run).call('DELETE', f'/csr/branding/{_branding(run, g["id"])["id"]}/'), 204)
    h = _grant(run)
    _login_on(run, h)
    h_slug = _branding(run, h['id'])['slug']

    page = _open_funder_tab(run, 'admin', g['id'])
    page.get_by_role('heading', name='Portal branding').wait_for()
    wait_text(page, 'The logo, colours and login image of this grant’s funder portal, and the link its logins '
                    f'sign in at. It belongs to this grant only; other grants of {org} keep their own.')
    wait_text(page, 'No branding for this grant yet')
    wait_text(page, 'Without it, this grant’s logins have no portal link of their own.')
    _row(page, f['email']).get_by_text('No portal link. Set it up under Portal branding below.', exact=True).wait_for()
    run.step('grant without branding: empty state and "New"', page)
    page.get_by_role('button', name='New', exact=True).click()
    dialog = _branding_dialog(page, 'New Branding')
    project = dialog.get_by_label('Project')
    project.get_by_text(g['name'], exact=True).wait_for()
    if project.get_attribute('aria-disabled') != 'true':
        raise AssertionError('Project is not fixed to this grant')
    slug = dialog.get_by_label('Slug (URL key)').input_value()
    dialog.get_by_role('button', name='Save').click()
    _snack(page, 'Branding saved.')
    _row(page, f['email']).get_by_text(f'/client/{slug}/login', exact=True).wait_for()
    run.step(f'Project fixed to the grant; after Save the logins table shows /client/{slug}/login', page)

    page = _open_funder_tab(run, 'admin', h['id'])
    page.locator('.setrow', has_text=f'/client/{h_slug}/login').wait_for()
    _expect_eq('branding rows on H', page.locator('.setrow').count(), 1)
    for name in ('Admin Settings', 'New'):
        if page.get_by_role('button', name=name, exact=True).count():
            raise AssertionError(f'H\'s tab shows a "{name}" button')
    run.step('grant with branding: only its own row, no Admin Settings, no New', page)


# --------------------------------------------------------- B. funder login page

def _branded(run, **branding):
    g = _grant(run)
    f = _login_on(run, g)
    row = _branding(run, g['id'])
    if branding:
        row = _put_branding(run, row, **branding)
    return g, f, row


@auto('F-34')
def branded_login_page(run):
    g, f, row = _branded(run, primaryColor='#2C6A4F', logoUrl=FE + '/logo192.png')
    name = g['org']['name']
    page = _door(run, f'/client/{row["slug"]}/login')
    _expect_eq('title', page.title(), f'{name} · CSR Portal')
    hero = page.get_by_role('complementary', name=f'{name} CSR Portal')
    for text in ('Programme report', name, 'What your grant has delivered, where and when, with photos and '
                 'reports, kept up to date by India Khelo Football.'):
        hero.get_by_text(text, exact=True).wait_for()
    _expect_eq('hero colour', _bg(hero), 'rgb(44, 106, 79)')
    main = page.get_by_role('main')
    main.get_by_role('img', name=name).wait_for()
    main.get_by_text(name, exact=True).wait_for()
    main.get_by_role('heading', name='Sign in').wait_for()
    for text in ('Use the email your invitation was sent to.', 'Forgotten your password? Ask your programme contact '
                 'to reset it.', 'Delivered by India Khelo Football'):
        main.get_by_text(text, exact=True).wait_for()
    page.get_by_placeholder('Email address').wait_for()
    page.get_by_placeholder('Password').wait_for()
    page.get_by_role('button', name='Show password').wait_for()
    page.get_by_role('button', name='Sign In').wait_for()
    assert_no_text(page, re.compile('OTP', re.I))
    run.step('branded door: title, hero in the funder colour, logo + name, form, footer, no OTP', page)


@auto('F-35')
def login_page_without_colour_or_logo(run):
    g, f, row = _branded(run)
    name = g['org']['name']
    page = _door(run, f'/client/{row["slug"]}/login')
    _expect_eq('title', page.title(), f'{name} · CSR Portal')
    _expect_eq('hero colour', _bg(page.get_by_role('complementary')), GRAPHITE)
    _expect_eq('button colour', _bg(page.get_by_role('button', name='Sign In')), GRAPHITE)
    avatar = page.get_by_role('main').locator('.MuiAvatar-root')
    _expect_eq('avatar', avatar.inner_text().strip(), name[0])
    page.get_by_role('main').get_by_text(name, exact=True).wait_for()
    run.step('no colour or logo: graphite hero and button, initial avatar beside the name', page)


@auto('F-36')
def broken_logo_falls_back(run):
    g, f, row = _branded(run, logoUrl=API + '/e2e-missing-logo.png')
    name = g['org']['name']
    page = _door(run, f'/client/{row["slug"]}/login')
    main = page.get_by_role('main')
    main.locator('.MuiAvatar-root', has_text=name[0]).wait_for()
    main.get_by_text(name, exact=True).wait_for()
    _expect_eq('images left in the form', main.locator('img').count(), 0)
    run.step('a logo URL that 404s falls back to the initial avatar and name', page)


@auto('F-37')
def unknown_slug(run):
    u = run.user('funder_alpha')
    page = _door(run, f'/client/{_slugify(unique("nope"))}/login')
    page.get_by_role('alert').filter(has_text=UNKNOWN_SLUG).wait_for()
    _expect_eq('title', page.title(), 'CSR Portal')
    run.step('unknown slug: warning, title "CSR Portal"', page)
    _sign_in(page, u['email'], u['password'])
    page.wait_for_url(FE + '/client', timeout=20000)
    page.get_by_role('button', name='Sign out').wait_for()
    _expect_eq('remembered slug', _local(page, 'tta_client_slug'), None)
    run.step('the form signs the funder in; the unknown slug is not remembered', page)
    page.evaluate("() => localStorage.setItem('tta_login_time', String(Date.now() - 9 * 3600 * 1000))")
    page.reload()
    page.get_by_text(SIGNED_OUT, exact=True).wait_for()
    _expect_eq('url after expiry', page.url.split('?')[0], FE + '/client')
    run.step('a later expiry shows the neutral signed-out text at /client', page)


@auto('F-38')
def wrong_password(run):
    u = run.user('funder_alpha')
    page = _door(run, u['portalPath'])
    hold = _Hold(page, '**/api/auth/login/', 'POST')
    _sign_in(page, u['email'], 'Not-The-Password-1')
    page.get_by_text('Signing in…', exact=True).wait_for()
    run.step('"Signing in…" while the request is out', page)
    hold.release()
    page.get_by_role('alert').filter(has_text='Invalid email or password').wait_for()
    _expect_eq('url', page.url, FE + u['portalPath'])
    run.step('red alert "Invalid email or password"; still on the door', page)


@auto('F-39')
def empty_fields_and_malformed_email(run):
    page = _door(run, run.user('funder_alpha')['portalPath'])
    logins = _requests(page, '/api/auth/login/')
    page.get_by_role('button', name='Sign In').click()
    page.get_by_role('alert').filter(has_text='Enter your email and password.').wait_for()
    run.step('empty: "Enter your email and password."', page)
    page.get_by_placeholder('Email address').fill('abc')
    page.get_by_placeholder('Password').fill('Whatever-123')
    page.get_by_role('button', name='Sign In').click()
    page.wait_for_timeout(500)
    message = page.get_by_placeholder('Email address').evaluate('el => el.validationMessage')
    if not message:
        raise AssertionError('the email field reports no validation message for "abc"')
    if logins:
        raise AssertionError(f'{len(logins)} login request(s) sent')
    run.step(f'"abc": the browser blocks the submit ({message!r}); no request', page)


@auto('F-40')
def show_hide_password(run):
    page = _door(run, run.user('funder_alpha')['portalPath'])
    field = page.get_by_placeholder('Password')
    field.fill('Secret-Value-9')
    _expect_eq('type', field.get_attribute('type'), 'password')
    page.get_by_role('button', name='Show password').click()
    _expect_eq('type after Show', field.get_attribute('type'), 'text')
    page.get_by_role('button', name='Hide password').wait_for()
    run.step('Show password: plain text, button now "Hide password"', page)
    page.get_by_role('button', name='Hide password').click()
    _expect_eq('type after Hide', field.get_attribute('type'), 'password')
    page.get_by_role('button', name='Show password').wait_for()
    run.step('Hide password: masked again', page)


@auto('F-41')
def login_throttling(run):
    raise Skip('the e2e stack raises the login throttle to 1000/min (stack/csr_e2e_settings.py); 10/min cannot be reached')


@auto('F-42')
def branding_lookup_throttled(run):
    raise Skip('the e2e stack raises the branding throttle to 1000/min (stack/csr_e2e_settings.py); 60/min cannot be reached')


@auto('F-43')
def sign_in_remembers_slug(run):
    u = run.user('funder_alpha')
    page = _seeded_portal(run)
    _expect_eq('url', page.url, FE + '/client')
    _expect_eq('tta_client_slug', _local(page, 'tta_client_slug'), u['portalPath'].split('/')[2])
    run.step('lands on /client; tta_client_slug remembered', page)


@auto('F-44')
def already_signed_in(run):
    u = run.user('funder_alpha')
    a = _seeded_portal(run)
    a.goto(FE + u['portalPath'])
    a.wait_for_url(FE + '/client')
    a.get_by_role('button', name='Sign out').wait_for()
    run.step('funder session: the door redirects straight to /client', a)
    b = _page(run, 'admin')
    b.goto(FE + u['portalPath'])
    b.get_by_role('alert').filter(has_text="You're signed in to TTA as staff. Sign in with the client's account "
                                           'to view their portal.').wait_for()
    run.step('staff session: info alert on the door', b)
    _sign_in(b, u['email'], u['password'])
    b.wait_for_url(FE + '/client', timeout=20000)
    b.get_by_role('button', name='Sign out').wait_for()
    run.step('signing in with the funder account opens the portal', b)


@auto('F-45')
def staff_signs_in_on_funder_door(run):
    staff = run.user('editor')
    page = _door(run, run.user('funder_alpha')['portalPath'])
    _sign_in(page, staff['email'], staff['password'])
    page.wait_for_url(FE + '/unauthorized', timeout=20000)
    wait_text(page, 'Access Denied')
    _expect_eq('tta_client_slug', _local(page, 'tta_client_slug'), None)
    run.step('staff account on a funder door ends on /unauthorized; no slug stored', page)


@auto('F-46')
def signed_out_client_route(run):
    slug = run.user('funder_alpha')['portalPath'].split('/')[2]
    page = _page(run)
    page.goto(FE + '/client/x/login')
    page.evaluate(f"() => localStorage.setItem('tta_client_slug', {slug!r})")
    page.goto(FE + '/client')
    page.wait_for_url(FE + f'/client/{slug}/login')
    page.get_by_role('heading', name='Sign in').wait_for()
    run.step('remembered slug: /client goes to the branded door', page)
    page = _page(run)
    page.goto(FE + '/client')
    page.get_by_text(SIGNED_OUT, exact=True).wait_for()
    _expect_eq('url', page.url, FE + '/client')
    run.step('no slug: the neutral signed-out text, not the staff login', page)


@auto('F-47')
def session_ended_notice_once(run):
    path = run.user('funder_alpha')['portalPath']
    page = _page(run)
    page.goto(FE + path + '?reason=expired')
    page.get_by_role('alert').filter(has_text=SESSION_ENDED).wait_for()
    page.wait_for_url(FE + path)
    run.step('"Your session ended. Sign in again."; the ?reason leaves the address', page)
    page.reload()
    page.get_by_role('heading', name='Sign in').wait_for()
    page.wait_for_load_state('networkidle')
    assert_no_text(page, SESSION_ENDED)
    run.step('after reload: no notice', page)


@auto('F-48')
def session_expiry_to_own_door(run):
    u = run.user('funder_alpha')
    page = _seeded_portal(run)
    dialogs = []
    page.on('dialog', lambda d: (dialogs.append(d.message), d.dismiss()))
    urls = []
    page.on('framenavigated', lambda fr: urls.append(fr.url) if fr == page.main_frame else None)
    page.evaluate("() => localStorage.setItem('tta_login_time', String(Date.now() - 9 * 3600 * 1000))")
    page.reload()
    page.wait_for_url(FE + u['portalPath'], timeout=20000)
    page.get_by_role('alert').filter(has_text=SESSION_ENDED).wait_for()
    if FE + u['portalPath'] + '?reason=expired' not in urls:
        raise AssertionError(f'not sent to the door with ?reason=expired; went through {urls}')
    if dialogs:
        raise AssertionError(f'browser alert() shown: {dialogs}')
    run.step('8 h passed: no alert(), sent to the funder\'s own door with the session-ended notice', page)


@auto('F-49')
def sign_out_desktop(run):
    g = _grant(run)
    f = _login_on(run, g)
    page = _portal(run, f['portalPath'], f['email'], f['password'], viewport=(1280, 900))
    page.get_by_role('button', name='Sign out').click()
    page.wait_for_url(FE + f['portalPath'], timeout=20000)
    page.get_by_role('heading', name='Sign in').wait_for()
    page.get_by_role('complementary', name=f'{g["org"]["name"]} CSR Portal').wait_for()
    run.step('Sign out lands on the funder\'s own branded door', page)


def _pw_dialog(page):
    page.get_by_role('button', name='Change password').click()
    dialog = page.get_by_role('dialog', name='Change Password')
    dialog.wait_for()
    return dialog


def _fill_pw(dialog, old, new, confirm):
    dialog.get_by_label('Current password').fill(old)
    dialog.get_by_label('New password', exact=True).fill(new)
    dialog.get_by_label('Confirm new password').fill(confirm)


@auto('F-50')
def change_password_happy_path(run):
    g = _grant(run)
    f = _login_on(run, g)
    other = _portal(run, f['portalPath'], f['email'], f['password'])
    other_refresh = _local(other, 'tta_refresh')
    page = _portal(run, f['portalPath'], f['email'], f['password'])
    dialog = _pw_dialog(page)
    new_pw = 'Plover-Granite-6262'
    _fill_pw(dialog, f['password'], new_pw, new_pw)
    hold = _Hold(page, '**/api/auth/change-password/', 'POST')
    dialog.get_by_role('button', name='Change').click()
    dialog.get_by_role('button', name='Saving…').wait_for()
    hold.release()
    dialog.get_by_role('alert').filter(has_text='Password changed.').wait_for()
    for label in ('Current password', 'New password', 'Confirm new password'):
        _expect_eq(f'{label} after save', dialog.get_by_label(label, exact=True).input_value(), '')
    run.step('"Saving…" then "Password changed."; fields cleared; dialog still open', page)
    dialog.get_by_role('button', name='Close').click()
    dialog.wait_for(state='hidden')
    page.reload()
    page.get_by_role('button', name='Sign out').wait_for()
    page.wait_for_load_state('networkidle')
    _expect_eq('url after reload', page.url, FE + '/client')
    run.step('this tab stays signed in', page)
    _expect_eq('other device refresh', _PatientApi(run).call('POST', '/auth/token/refresh/', {'refresh': other_refresh})[0], 401)
    _expect_eq('sign in with old password', _login_status(run, f['email'], f['password']), 401)
    _expect_eq('sign in with new password', _login_status(run, f['email'], new_pw), 200)
    run.step('other device\'s refresh refused; old password refused, new one accepted')


@auto('F-51')
def change_password_client_validation(run):
    page = _seeded_portal(run)
    calls = _requests(page, '/api/auth/change-password/')
    dialog = _pw_dialog(page)
    change = dialog.get_by_role('button', name='Change')
    change.click()
    dialog.get_by_text('Fill in all fields', exact=True).wait_for()
    _fill_pw(dialog, 'Anything-123', 'short', 'short')
    change.click()
    dialog.get_by_text('New password must be at least 8 characters', exact=True).wait_for()
    _fill_pw(dialog, 'Anything-123', 'Longer-Pass-1', 'Longer-Pass-2')
    change.click()
    dialog.get_by_text('New passwords do not match', exact=True).wait_for()
    page.wait_for_timeout(400)
    if calls:
        raise AssertionError(f'{len(calls)} change-password request(s) sent')
    run.step('"Fill in all fields" / "at least 8 characters" / "do not match"; no request', page)


@auto('F-52')
def change_password_refused_by_server(run):
    g = _grant(run)
    f = _login_on(run, g)
    page = _portal(run, f['portalPath'], f['email'], f['password'])
    dialog = _pw_dialog(page)
    with page.expect_response(lambda r: r.url.endswith('/api/auth/change-password/')) as resp:
        _fill_pw(dialog, 'Wrong-Current-1', 'Plover-Granite-6262', 'Plover-Granite-6262')
        dialog.get_by_role('button', name='Change').click()
    _expect_eq('status', resp.value.status, 400)
    dialog.get_by_text('Old password is incorrect', exact=True).wait_for()
    run.step('wrong current password: "Old password is incorrect" (400)', page)
    with page.expect_response(lambda r: r.url.endswith('/api/auth/change-password/')) as resp:
        _fill_pw(dialog, f['password'], 'password123', 'password123')
        dialog.get_by_role('button', name='Change').click()
    _expect_eq('status', resp.value.status, 400)
    dialog.get_by_text('This password is too common.', exact=True).wait_for()
    assert_no_text(dialog, 'new_password')
    run.step('common new password: "This password is too common." with no field key (400)', page)



# --------------------------------------------------------- 12 Dec 2026 rulings

@auto('F-104')
def second_branding_refused(run):
    g = _grant(run)
    page = _open_funder_tab(run, 'admin', g['id'])
    wait_text(page, 'No branding for this grant yet')
    dialog = _onboard_dialog(page)
    email = _email()
    _fill_onboard(dialog, email, PW)
    dialog.get_by_role('button', name='Create Funder').click()
    page.get_by_role('dialog', name='Send these to the funder').wait_for()
    page.get_by_role('button', name='Done').click()
    _row(page, email).wait_for()
    slug = _branding(run, g['id'])['slug']
    page.locator('.setrow', has_text=f'/client/{slug}/login').wait_for()
    assert_no_text(page, 'No branding for this grant yet')
    if page.get_by_role('button', name='New', exact=True).count():
        raise AssertionError('"New" is still offered after onboarding made the branding')
    run.step(f'after onboarding on the tab, Portal branding shows /client/{slug}/login and no "New"', page)
    page = _page(run, 'admin', path='/csr/branding')
    page.get_by_role('button', name='New', exact=True).click()
    project = _branding_dialog(page, 'New Branding').get_by_label('Project')
    project.click()
    page.get_by_role('option').first.wait_for()
    options = [o.strip() for o in page.get_by_role('option').all_inner_texts()]
    if g['name'] in options:
        raise AssertionError(f'{g["name"]} is offered for a second branding')
    page.keyboard.press('Escape')
    run.step('Branding page "New": the grant is not in the Project list', page)
    status, body = _api(run).call('POST', '/csr/branding/', {'projectId': g['id'], 'slug': _slugify(unique('f104'))})
    got = (body or {}).get('projectId') if isinstance(body, dict) else None
    if status != 400 or got not in (['This grant already has portal branding.'], 'This grant already has portal branding.'):
        raise AssertionError(f'second branding answered {status} {body}')
    run.step('API: 400 projectId "This grant already has portal branding."')
