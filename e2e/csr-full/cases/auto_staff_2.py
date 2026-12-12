"""Automated staff cases S-76 to S-154 and S-156 to S-159, S-161 (partners, contacts,
programmes, activity types, reports, branding, and the 12 Dec 2026 rulings). See cases/md/staff.md for each case's text.

The stack is shared with other runs, so lists hold rows this file did not make.
Each case makes its own records with unique() names, narrows a list to them with
the page's own search or filter, and reads totals from the API at the same moment.
"""

import json
import re
import struct
import time
import urllib.error
import urllib.request
import uuid
import zlib
from types import SimpleNamespace

from playwright.sync_api import Expect
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from harness.browser import API, FE
from harness.runner import auto

from .helpers import assert_no_text, django_shell, expect_ok, new_grant, unique, wait_text

expect = Expect()
expect.set_options(timeout=15000)

MODULE_MSG = 'You do not have permission to perform this action on this module.'
DEFAULT_MSG = 'You do not have permission to perform this action.'
VENDOR_HELP = 'Added in Admin > Vendor Names, by an admin.'
CATEGORY_HELP = 'Added in Admin > CSR > CSR Partner Types, by an admin.'
NO_EDIT = 'You can view CSR, but not change it'
PDF = b'%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n'


# ---------------------------------------------------------------- setup helpers

def _unlocked(call, tries=8):
    """SQLite answers 500 "database is locked" when parallel runs write at once.
    Only that answer is tried again; any other result goes back to the case."""
    for n in range(tries):
        try:
            result, error = call(), None
        except AssertionError as e:
            result, error = None, e
        seen = str(error) if error else (str(result[1]) if isinstance(result, tuple) and result[0] == 500 else '')
        if 'OperationalError' not in seen or n == tries - 1:
            break
        time.sleep(1)
    if error:
        raise error
    return result


def _api(run, role='super'):
    """One API sign-in per role, shared for ten minutes: every sign-in is a write."""
    cache = run.browser.__dict__.setdefault('_s2_api', {})
    api, at = cache.get(role, (None, 0))
    if time.time() - at > 600:
        api = _unlocked(lambda: run.api(role))
        plain = api.call
        api.call = lambda *args: _unlocked(lambda: plain(*args))
        cache[role] = (api, time.time())
    return api


def _grant(run, **kw):
    return new_grant(SimpleNamespace(seed=run.seed, api=lambda role: _api(run, role)), **kw)


def _page(run, role=None, path=None):
    for n in range(3):
        try:
            if role:
                run.browser.staff_state(run.user(role)['email'], run.user(role)['password'])
            break
        except PlaywrightTimeout:
            if n == 2:
                raise
    return run.page(role, path=path)


def _cfg(run, category, value):
    body = expect_ok(_api(run).call('POST', '/config/bulk/', {'items': [{'category': category, 'value': value}]}), 201)
    return (body['created'] or body['reactivated'])[0]['id']


def _retire_cfg(run, cid):
    expect_ok(_api(run).call('DELETE', f'/config/{cid}/'), 204)


def _partner(run, name, types, active=True):
    vn = _cfg(run, 'vendor_name', name)
    ids = [_cfg(run, 'partner_category', t) for t in types]
    p = expect_ok(_api(run).call('POST', '/csr/partner-records/', {'vendorNameId': vn, 'partnerCategoryIds': ids}), 201)
    if not active:
        expect_ok(_api(run).call('PATCH', f"/csr/partner-records/{p['id']}/", {'isActive': False}), 200)
    return {'id': p['id'], 'name': name, 'vn': vn, 'types': list(types), 'type_ids': ids}


def _activity(run, grant, title, partner_vn=None, type_key='type_workshop', **extra):
    body = {
        'projectId': grant['id'], 'activityTypeId': run.seed['ids'].get(type_key, type_key), 'title': title,
        'date': '2026-11-01', 'status': 'Completed', 'trialCityId': run.seed['cities']['jaipur'],
        'deliveryMode': 'Partner' if partner_vn else 'Self',
    }
    if partner_vn:
        body['partnerId'] = partner_vn
    body.update(extra)
    return expect_ok(_api(run).call('POST', '/csr/activities/', body), 201)


def _person(run, name, email='', designation='', phone='', active=True):
    body = {'name': name, 'email': email, 'designation': designation, 'phone': phone, 'isActive': active}
    return expect_ok(_api(run).call('POST', '/csr/people/', body), 201)


def _contact(run, grant, **body):
    body['projectId'] = grant['id']
    return expect_ok(_api(run).call('POST', '/csr/contacts/', body), 201)


def _report(run, grant, title, visible=True, **extra):
    body = {'projectId': grant['id'], 'title': title, 'reportType': '', 'fileUrl': 'https://docs.e2e.test/r.pdf',
            'visibleToClient': visible}
    body.update(extra)
    return expect_ok(_api(run).call('POST', '/csr/reports/', body), 201)


def _report_with_file(run, grant, title, upload, role='super'):
    """Since 12 Dec 2026 a report is created with its file or its link, so an
    upload goes in the same multipart save as the record."""
    body = {'projectId': grant['id'], 'title': title, 'reportType': '', 'fileUrl': '', 'visibleToClient': True}
    return expect_ok(_unlocked(lambda: _multipart(
        run, 'POST', '/csr/reports/', fields={'data': json.dumps(body)}, files={'file': upload}, role=role)), 201)


def _count(run, path, role='super'):
    sep = '&' if '?' in path else '?'
    return expect_ok(_api(run, role).call('GET', f'{path}{sep}limit=1'), 200)['count']


def _rows(run, path, role='super'):
    sep = '&' if '?' in path else '?'
    body = expect_ok(_api(run, role).call('GET', f'{path}{sep}limit=1000'), 200)
    return body['results'] if isinstance(body, dict) else body


def _multipart(run, method, path, fields=None, files=None, role='super'):
    boundary = uuid.uuid4().hex
    parts = []
    for k, v in (fields or {}).items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    for k, (fname, data, ctype) in (files or {}).items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"; filename="{fname}"\r\n'
                     f'Content-Type: {ctype}\r\n\r\n'.encode() + data + b'\r\n')
    body = b''.join(parts) + f'--{boundary}--\r\n'.encode()
    req = urllib.request.Request(API + path, data=body, method=method)
    req.add_header('Content-Type', f'multipart/form-data; boundary={boundary}')
    req.add_header('Authorization', f'Bearer {_api(run, role).token}')
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, raw.decode('utf-8', 'replace')[:500]


def _png(w, h, box=None):
    rows = []
    for y in range(h):
        row = bytearray([0])
        for x in range(w):
            inside = box is not None and box[0] <= x < box[2] and box[1] <= y < box[3]
            row += bytes((20, 90, 60, 255) if inside else (0, 0, 0, 0))
        rows.append(bytes(row))

    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff)

    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(b''.join(rows))) + chunk(b'IEND', b''))


def _suggest_slug(name):
    s = re.sub(r'\b(foundation|trust|limited|ltd|pvt|private|csr)\b', ' ', name.lower())
    return re.sub(r'^-+|-+$', '', re.sub(r'[^a-z0-9]+', '-', s))[:40]


# ---------------------------------------------------------------- page helpers

def _exact(text):
    return re.compile('^' + re.escape(text) + '$')


def _h1(page, text):
    expect(page.locator('h1').filter(has_text=_exact(text)).first).to_be_visible(timeout=15000)


def _url(page, path_regex):
    page.wait_for_url(re.compile(r'^' + re.escape(FE) + path_regex + r'$'), timeout=15000)


def _search(page, label, text):
    page.get_by_label(label, exact=True).fill(text)


def _footer(page):
    return page.locator('.tfoot .cnt').first.inner_text().replace('\n', ' ').strip()


def _track(page, method, fragment):
    seen = []
    page.on('request', lambda r: seen.append(r) if r.method == method and fragment in r.url else None)
    return seen


def _hold(page, predicate):
    """Pause matching requests until release() is called (to see a busy state)."""
    held = []
    state = {'open': False}

    def handler(route):
        if predicate(route.request) and not state['open']:
            held.append(route)
        else:
            route.continue_()

    page.route('**/api/**', handler)

    def release(abort=False):
        state['open'] = True
        for r in list(held):
            r.abort() if abort else r.continue_()
        held.clear()
    return held, release


def _fulfil(page, predicate, body, status=200):
    def handler(route):
        if predicate(route.request):
            route.fulfill(status=status, content_type='application/json', body=json.dumps(body))
        else:
            route.continue_()
    page.route('**/api/**', handler)


def _wait_held(page, held, timeout=15):
    end = time.time() + timeout
    while not held and time.time() < end:
        page.wait_for_timeout(100)
    if not held:
        raise AssertionError('the expected request was never sent')


def _pick(page, cid, label, typed=None):
    box = page.locator(f'#{cid}')
    box.click()
    box.fill(typed if typed is not None else label)
    _option(page, cid, label).first.click()


def _option(page, cid, label):
    return page.locator(f'#{cid}-list li[role=option]').filter(
        has=page.locator('.cbx-label').filter(has_text=_exact(label)))


def _row(page, name):
    return page.get_by_role('button', name=f'Open {name}', exact=True)


def _toast(page, text):
    expect(page.locator('.MuiSnackbar-root').filter(has_text=text).first).to_be_visible(timeout=15000)


def _selected_text(locator):
    return locator.evaluate('el => el.options[el.selectedIndex].text')


def _tab_selected(page, prefix):
    expect(page.get_by_role('tab', name=re.compile('^' + re.escape(prefix)))).to_have_attribute(
        'aria-selected', 'true', timeout=15000)


def _panel(page, title):
    return page.locator('.MuiPaper-root').filter(has=page.get_by_text(title, exact=True)).last


def _option_row(page, panel, name):
    return panel.locator('.MuiStack-root').filter(has=page.get_by_text(name, exact=True)).filter(
        has=page.get_by_role('button', name='Edit')).last


def _expect_403(status_body, msg):
    status, body = status_body
    if status != 403 or msg not in str(body):
        raise AssertionError(f'expected 403 {msg!r}, got {status} {body}')


def _expect_400(status_body, field, msg):
    status, body = status_body
    got = body.get(field) if isinstance(body, dict) else None
    got = got[0] if isinstance(got, list) else got
    if status != 400 or got != msg:
        raise AssertionError(f'expected 400 {field}: {msg!r}, got {status} {body}')


# ================================================================ D. Partners

@auto('S-76')
def partners_list(run):
    tag = unique('S76')
    p1 = _partner(run, f'E2E {tag} A Partner', [unique('E2E Education'), unique('E2E Life skills')])
    p2 = _partner(run, f'E2E {tag} B Partner', [unique('E2E Type')], active=False)
    grant = _grant(run)
    for i in (1, 2):
        _activity(run, grant, unique(f'E2E S76 activity {i}'), partner_vn=p1['vn'])
    _contact(run, grant, contactType='Vendor', partnerId=p1['vn'], name=unique('E2E S76 rep'))
    before = _count(run, '/csr/partner-records/', 'viewer')
    page = _page(run, 'viewer', path='/csr/partners')
    page.get_by_role('heading', name='Partners', exact=True).wait_for()
    wait_text(page, 'The organisations that deliver CSR work: life skills, player development, education. '
                    'Each one is a vendor from the TTA vendor list.')
    for head in ('Partner', 'Partner type', 'Activities', 'Contacts', 'Status'):
        page.locator('.lgrid-head span').filter(has_text=_exact(head)).first.wait_for()
    _row(page, p1['name']).wait_for()
    after = _count(run, '/csr/partner-records/', 'viewer')
    m = re.fullmatch(r'Showing (\d+) of (\d+) partners', _footer(page))
    if not m or m.group(1) != m.group(2) or not before <= int(m.group(2)) <= after:
        raise AssertionError(f'footer {_footer(page)!r}, API count {before}..{after}')
    names = page.locator('.lrow .t1').all_inner_texts()
    if names != sorted(names, key=lambda s: s.lower()) and names != sorted(names):
        raise AssertionError(f'rows are not sorted by name: {names[:10]}')
    run.step(f'full list: header, columns, footer "{_footer(page)}", rows sorted by name', page)
    _search(page, 'Search partners', tag)
    expect(page.locator('.lrow .t1')).to_have_text([p1['name'], p2['name']])
    r1, r2 = _row(page, p1['name']), _row(page, p2['name'])
    expect(r1.locator('.t2')).to_have_text(', '.join(p1['types']))
    expect(r1.locator('.fig')).to_have_text(['2 activities', '1 contact'])
    expect(r1.locator('.pill')).to_have_text('Active')
    expect(r2.locator('.fig')).to_have_text(['0 activities', '0 contacts'])
    expect(r2.locator('.pill')).to_have_text('Inactive')
    if not re.fullmatch(r'Showing 2 of \d+ partners', _footer(page)):
        raise AssertionError(f'footer after search: {_footer(page)!r}')
    run.step('P1 and P2 rows: types, counts, status, name order, "Showing 2 of N partners"', page)


@auto('S-77')
def partners_search_and_empty(run):
    tag = unique('S77')
    p1 = _partner(run, f'E2E {tag} One', [unique('E2E Life skills')])
    p2 = _partner(run, f'E2E {tag} Two', [unique('E2E Education')], active=False)
    page = _page(run, 'viewer', path='/csr/partners')
    _row(page, p1['name']).wait_for()
    _search(page, 'Search partners', 'life')
    _row(page, p1['name']).wait_for()
    expect(_row(page, p2['name'])).to_have_count(0)
    rows = _rows(run, '/csr/partner-records/', 'viewer')
    hits = [p for p in rows if 'life' in ' '.join([p['name']] + (p.get('partnerCategoryNames') or [])).lower()]
    shown = page.locator('.lrow').count()
    if not re.fullmatch(rf'Showing {shown} of {len(rows)} partners', _footer(page)) or shown != len(hits):
        raise AssertionError(f'footer {_footer(page)!r}; {shown} rows shown, {len(hits)} of {len(rows)} match "life"')
    run.step(f'"life" keeps P1 and drops P2: "{_footer(page)}"', page)
    _search(page, 'Search partners', 'zzz')
    wait_text(page, 'No partners match. Clear the search.')
    run.step('"zzz" shows the no-match line', page)
    empty = _page(run, 'viewer')
    _fulfil(empty, lambda r: r.method == 'GET' and '/csr/partner-records/' in r.url, {'count': 0, 'results': []})
    empty.goto(FE + '/csr/partners')
    wait_text(empty, 'No partners yet. Add a vendor from the TTA vendor list as a CSR partner.')
    run.step('with no partners at all (empty list served) the page reads "No partners yet..."', empty)


@auto('S-78')
def add_partner_only_for_editors(run):
    page = _page(run, 'editor', path='/csr/partners')
    page.get_by_role('button', name='Add partner').wait_for()
    run.step('editor sees "Add partner"', page)
    view = _page(run, 'viewer', path='/csr/partners')
    view.get_by_role('heading', name='Partners', exact=True).wait_for()
    view.locator('.twrap').wait_for()
    expect(view.get_by_role('button', name='Add partner')).to_have_count(0)
    run.step('viewer does not', view)
    vn = _cfg(run, 'vendor_name', unique('E2E S78 vendor'))
    pt = _cfg(run, 'partner_category', unique('E2E S78 type'))
    _expect_403(_api(run, 'viewer').call('POST', '/csr/partner-records/', {'vendorNameId': vn, 'partnerCategoryIds': [pt]}),
                MODULE_MSG)
    run.step('viewer POST /csr/partner-records/ refused 403 with the module message')


@auto('S-79')
def new_partner_vendor_list(run):
    v1 = unique('E2E S79 V1 free')
    v1_id = _cfg(run, 'vendor_name', v1)
    v2 = _partner(run, unique('E2E S79 V2 partner'), [unique('E2E S79 type')])
    v3 = unique('E2E S79 V3 removed')
    _retire_cfg(run, _cfg(run, 'vendor_name', v3))
    page = _page(run, 'editor', path='/csr/partners')
    page.get_by_role('button', name='Add partner').click()
    _url(page, '/csr/partners/new')
    _h1(page, 'New Partner')
    crumb = page.get_by_label('Breadcrumb')
    expect(crumb).to_have_text(re.compile(r'^\s*Partners\s*/\s*New Partner\s*$'))
    box = page.get_by_placeholder('Search vendor names')
    expect(box).to_have_attribute('id', 'p-vendor')
    box.click()
    _option(page, 'p-vendor', v1).wait_for()
    expect(_option(page, 'p-vendor', v2['name'])).to_have_count(0)
    expect(_option(page, 'p-vendor', v3)).to_have_count(0)
    expect(page.locator('#p-vendor-help')).to_have_text(VENDOR_HELP)
    opts = [o['name'] for o in expect_ok(_api(run, 'editor').call('GET', '/csr/partner-records/vendor-options/'), 200)]
    if v1 not in opts or v2['name'] in opts or v3 in opts or not v1_id:
        raise AssertionError('vendor-options API does not match the rule')
    run.step('New Partner: V1 offered by bare name, V2 (already partner) and V3 (removed) not; help line', page)


@auto('S-80')
def new_partner_no_vendors_left(run):
    page = _page(run, 'editor')
    _fulfil(page, lambda r: r.method == 'GET' and '/partner-records/vendor-options/' in r.url, [])
    page.goto(FE + '/csr/partners/new')
    expect(page.locator('#p-vendor')).to_be_disabled()
    expect(page.locator('#p-vendor-help')).to_have_text(f'No vendor names left to pick. {VENDOR_HELP}')
    expect(page.get_by_role('button', name='Save')).to_be_disabled()
    run.step('vendor-options served empty: picker disabled, "No vendor names left to pick..." and Save disabled', page)


@auto('S-81')
def new_partner_types_list(run):
    t1, t2 = unique('E2E S81 Education'), unique('E2E S81 Life skills')
    _cfg(run, 'partner_category', t1)
    _cfg(run, 'partner_category', t2)
    page = _page(run, 'editor')
    pred = lambda r: r.method == 'GET' and 'category=partner_category' in r.url  # noqa: E731
    held, release = _hold(page, pred)
    page.goto(FE + '/csr/partners/new')
    _wait_held(page, held)
    expect(page.locator('#p-category-help')).to_have_text('Loading partner types…')
    run.step('while the list loads: "Loading partner types…"', page)
    release()
    fs = page.locator('fieldset').filter(has=page.locator('legend', has_text='Partner types'))
    expect(fs.locator('legend')).to_have_text(re.compile(r'^Partner types\s*\*$'))
    fs.get_by_role('checkbox', name=t1, exact=True).wait_for()
    fs.get_by_role('checkbox', name=t2, exact=True).wait_for()
    n = fs.get_by_role('checkbox').count()
    for i in range(n):
        expect(fs.get_by_role('checkbox').nth(i)).not_to_be_checked()
    expect(page.locator('#p-category-help')).to_have_text(CATEGORY_HELP)
    run.step(f'{n} type checkboxes, none ticked, with the Admin help line', page)
    empty = _page(run, 'editor')
    _fulfil(empty, pred, [])
    empty.goto(FE + '/csr/partners/new')
    expect(empty.locator('#p-category-help')).to_have_text(f'No partner types yet. {CATEGORY_HELP}')
    run.step('no types in Admin: "No partner types yet..."', empty)
    bad = _page(run, 'editor')
    _fulfil(bad, pred, {'detail': 'down'}, status=500)
    bad.goto(FE + '/csr/partners/new')
    expect(bad.locator('#p-category-help')).to_contain_text('Could not load the partner types.')
    bad.locator('#p-category-help').get_by_role('button', name='Retry').wait_for()
    expect(bad.get_by_role('button', name='Save')).to_be_disabled()
    run.step('failed list: "Could not load the partner types." with Retry; Save disabled', bad)


@auto('S-82')
def new_partner_validation(run):
    _cfg(run, 'vendor_name', unique('E2E S82 vendor'))
    page = _page(run, 'editor', path='/csr/partners/new')
    posts = _track(page, 'POST', '/csr/partner-records/')
    page.get_by_role('button', name='Save').click()
    expect(page.locator('#p-vendor-help')).to_have_text('Pick a vendor.')
    expect(page.locator('#p-category-help')).to_have_text('Pick at least one partner type.')
    page.wait_for_timeout(500)
    if posts:
        raise AssertionError('a request was sent')
    run.step('"Pick a vendor." and "Pick at least one partner type."; nothing sent', page)
    vn = _cfg(run, 'vendor_name', unique('E2E S82 api vendor'))
    _expect_400(_api(run, 'editor').call('POST', '/csr/partner-records/', {'vendorNameId': vn, 'partnerCategoryIds': []}),
                'partnerCategoryIds', 'Pick the partner type.')
    run.step('API without types: 400 partnerCategoryIds "Pick the partner type."')


@auto('S-83')
def new_partner_save(run):
    v1 = unique('E2E S83 vendor')
    _cfg(run, 'vendor_name', v1)
    t = unique('E2E S83 Education')
    _cfg(run, 'partner_category', t)
    page = _page(run, 'editor', path='/csr/partners/new')
    _pick(page, 'p-vendor', v1)
    page.get_by_role('checkbox', name=t, exact=True).check()
    held, release = _hold(page, lambda r: r.method == 'POST' and '/csr/partner-records/' in r.url)
    page.get_by_role('button', name='Save').click()
    _wait_held(page, held)
    expect(page.get_by_role('button', name='Saving…')).to_be_disabled()
    run.step('Save shows "Saving…"', page)
    release()
    _url(page, r'/csr/partners/\d+')
    _toast(page, 'Partner added.')
    page.get_by_role('heading', name=v1, exact=True).wait_for()
    facts = page.locator('.pt-facts').first
    expect(facts.locator('.fc').filter(has_text='Partner types').locator('.fv')).to_have_text(t)
    expect(facts.locator('.fc').filter(has_text='Status').locator('.fv')).to_have_text('Active')
    run.step('lands on the partner with "Partner added.", its name, type and Active', page)


@auto('S-84')
def same_vendor_twice_refused(run):
    t = unique('E2E S84 type')
    v2 = _partner(run, unique('E2E S84 V2'), [t])
    _expect_400(_api(run, 'editor').call('POST', '/csr/partner-records/', {'vendorNameId': v2['vn'],
                                                                            'partnerCategoryIds': v2['type_ids']}),
                'vendorNameId', 'This vendor is already a CSR partner.')
    run.step('API: 400 vendorNameId "This vendor is already a CSR partner."')
    v1 = unique('E2E S84 stale')
    v1_id = _cfg(run, 'vendor_name', v1)
    page = _page(run, 'editor', path='/csr/partners/new')
    _pick(page, 'p-vendor', v1)
    page.get_by_role('checkbox', name=t, exact=True).check()
    expect_ok(_api(run).call('POST', '/csr/partner-records/', {'vendorNameId': v1_id, 'partnerCategoryIds': v2['type_ids']}), 201)
    page.get_by_role('button', name='Save').click()
    expect(page.locator('#p-vendor-help')).to_have_text('This vendor is already a CSR partner.')
    run.step('stale form: the refusal shows under "Partner name"', page)


@auto('S-85')
def removed_vendor_refused(run):
    v3 = _cfg(run, 'vendor_name', unique('E2E S85 V3'))
    _retire_cfg(run, v3)
    pt = _cfg(run, 'partner_category', unique('E2E S85 type'))
    _expect_400(_api(run, 'editor').call('POST', '/csr/partner-records/', {'vendorNameId': v3, 'partnerCategoryIds': [pt]}),
                'vendorNameId', 'This vendor name has been removed in TTA Admin.')
    run.step('API: 400 vendorNameId "This vendor name has been removed in TTA Admin."')


@auto('S-86')
def partner_detail_no_tta_link(run):
    p1 = _partner(run, unique('E2E S86 partner'), [unique('E2E S86 type')])
    page = _page(run, 'viewer', path=f"/csr/partners/{p1['id']}")
    sec = page.locator('section').filter(has=page.get_by_role('heading', name='From TTA', exact=True))
    expect(sec.locator('.fc .fl')).to_have_text('TTA vendor record')
    expect(sec.locator('.fc .fv')).to_have_text('Not set up in TTA yet. An admin links it in TTA Vendors.')
    expect(sec.locator('p.pform-help')).to_have_text('Read-only. Kept in TTA Vendors.')
    run.step('"From TTA": not set up in TTA yet, read-only note', page)


def _link_vendor(run, vn, entity='', city='', state='', service=True):
    code = (
        "from config.models import ConfigOption\n"
        "from vendors.models import VendorServiceType\n"
        "from test_support.factories import create_vendor\n"
        f"opt = ConfigOption.objects.get(pk={vn})\n"
        f"v = create_vendor(vendor_name=opt.value, vendor_name_ref=opt, entity_name={entity!r}, city={city!r},"
        " state=" + repr(state) + ", pan_number='QQQPE2026Z', account_number='77665544332211',"
        " address='E2E Secret Lane 42', email='s87@e2e.test')\n"
    )
    if service:
        code += ("st = ConfigOption.objects.filter(category='service_type', value='Vendor').first()\n"
                 "VendorServiceType.objects.create(vendor=v, service_type=st)\n")
    django_shell(run.seed, code)


@auto('S-87')
def partner_detail_tta_link(run):
    full = _partner(run, unique('E2E S87 linked'), [unique('E2E S87 type')])
    entity = unique('E2E S87 Registered Pvt Ltd')
    _link_vendor(run, full['vn'], entity=entity, city='Jaipur', state='Rajasthan')
    sparse = _partner(run, unique('E2E S87 sparse'), [unique('E2E S87 type')])
    _link_vendor(run, sparse['vn'], service=False)
    page = _page(run, 'viewer', path=f"/csr/partners/{full['id']}")
    sec = page.locator('section').filter(has=page.get_by_role('heading', name='From TTA', exact=True))
    expect(sec.locator('.fc .fl')).to_have_text(['Registered name', 'Service types', 'City, State'])
    expect(sec.locator('.fc .fv')).to_have_text([entity, 'Vendor', 'Jaipur, Rajasthan'])
    for secret in ('QQQPE2026Z', '77665544332211', 'E2E Secret Lane 42', 'IDFC'):
        assert_no_text(page, secret)
    run.step('linked vendor: registered name, service types, city/state; no PAN, bank or address', page)
    data = expect_ok(_api(run, 'viewer').call('GET', f"/csr/partner-records/{full['id']}/"), 200)['vendorRecord']
    if set(data) - {'id', 'name', 'registeredName', 'serviceTypes', 'city', 'state'}:
        raise AssertionError(f'vendorRecord sends more than the allowed fields: {sorted(data)}')
    run.step('API vendorRecord carries only id, name, registeredName, serviceTypes, city, state')
    page2 = _page(run, 'viewer', path=f"/csr/partners/{sparse['id']}")
    sec2 = page2.locator('section').filter(has=page2.get_by_role('heading', name='From TTA', exact=True))
    expect(sec2.locator('.fc .fv')).to_have_text([sparse['name'], 'Not set', 'Not set'])
    run.step('a vendor with no service type or city reads "Not set" there', page2)


@auto('S-88')
def partner_detail_delivered(run):
    p1 = _partner(run, unique('E2E S88 partner'), [unique('E2E S88 type')])
    grant = _grant(run)
    a1 = _activity(run, grant, unique('E2E S88 first'), partner_vn=p1['vn'])
    _activity(run, grant, unique('E2E S88 second'), partner_vn=p1['vn'])
    rep = unique('E2E S88 rep')
    _contact(run, grant, contactType='Vendor', partnerId=p1['vn'], name=rep, designation='Coach', email='s88@e2e.test')
    page = _page(run, 'viewer', path=f"/csr/partners/{p1['id']}")
    acts = page.locator('section').filter(has=page.get_by_role('heading', name='Activities delivered'))
    expect(acts.locator('.lgrid-head span')).to_have_text(['Date', 'Activity', 'Type', 'Grant', 'City', 'Status'])
    expect(acts.locator('.lrow')).to_have_count(2)
    cons = page.locator('section').filter(has=page.get_by_role('heading', name='Contacts', exact=True))
    expect(cons.locator('.lgrid-head span')).to_have_text(['Name', 'Designation', 'Email', 'Grant', 'Phone'])
    expect(cons.locator('.lrow span')).to_have_text([rep, 'Coach', 's88@e2e.test', grant['name'], '—'])
    run.step('2 activities and 1 contact with the stated columns', page)
    acts.get_by_role('button', name=a1['title']).click()
    _url(page, f"/csr/{grant['id']}")
    _tab_selected(page, 'Activities')
    run.step('clicking an activity opens its grant on the Activities tab', page)
    p2 = _partner(run, unique('E2E S88 idle'), [unique('E2E S88 type')])
    page2 = _page(run, 'viewer', path=f"/csr/partners/{p2['id']}")
    wait_text(page2, 'No activities name this partner yet.')
    wait_text(page2, 'No contacts represent this partner yet.')
    run.step('an unused partner shows both empty lines', page2)


@auto('S-89')
def partner_vendor_removed(run):
    p1 = _partner(run, unique('E2E S89 partner'), [unique('E2E S89 type')])
    _retire_cfg(run, p1['vn'])
    marked = f"{p1['name']} (removed in TTA)"
    page = _page(run, 'viewer', path='/csr/partners')
    _search(page, 'Search partners', p1['name'])
    expect(page.locator('.lrow .t1')).to_have_text([marked])
    run.step('list reads "<name> (removed in TTA)"', page)
    detail = _page(run, 'viewer', path=f"/csr/partners/{p1['id']}")
    detail.get_by_role('heading', name=marked, exact=True).wait_for()
    wait_text(detail, "This vendor name was removed in TTA Admin. Past activities keep it; it can't be picked for new ones.")
    run.step('detail shows the removed-in-TTA notice', detail)


@auto('S-90')
def edit_partner_types_and_active(run):
    t1, t2 = unique('E2E S90 first'), unique('E2E S90 second')
    p1 = _partner(run, unique('E2E S90 partner'), [t1])
    t2_id = _cfg(run, 'partner_category', t2)
    page = _page(run, 'editor', path=f"/csr/partners/{p1['id']}")
    page.get_by_role('button', name='Edit', exact=True).click()
    _url(page, f"/csr/partners/{p1['id']}/edit")
    expect(page.get_by_label('Breadcrumb')).to_have_text(re.compile(rf"^\s*Partners\s*/\s*Edit {re.escape(p1['name'])}\s*$"))
    name_box = page.locator('#p-vendor')
    expect(name_box).to_have_value(p1['name'])
    expect(name_box).to_have_attribute('readonly', '')
    expect(page.locator('#p-vendor-help')).to_have_text(VENDOR_HELP)
    wait_text(page, 'An inactive partner stays on past activities but cannot be picked for new ones.')
    page.get_by_role('heading', name='From TTA', exact=True).wait_for()
    run.step('edit page: breadcrumb, read-only name with help, Active help, From TTA', page)
    page.get_by_label('Active', exact=True).uncheck()
    page.get_by_role('checkbox', name=t2, exact=True).check()
    with page.expect_request(lambda r: r.method == 'PATCH' and f"/csr/partner-records/{p1['id']}/" in r.url) as req:
        page.get_by_role('button', name='Save').click()
    sent = req.value.post_data_json
    if sorted(sent) != ['isActive', 'partnerCategoryIds'] or sent['isActive'] is not False \
            or sorted(sent['partnerCategoryIds']) != sorted(p1['type_ids'] + [t2_id]):
        raise AssertionError(f'PATCH body {sent}')
    _url(page, f"/csr/partners/{p1['id']}")
    _toast(page, 'Partner updated.')
    expect(page.locator('.pt-facts').first.locator('.fc').filter(has_text='Status').locator('.fv')).to_have_text('Inactive')
    run.step('PATCH carried partnerCategoryIds and isActive only; "Partner updated." and Inactive', page)
    other = _cfg(run, 'vendor_name', unique('E2E S90 other'))
    _expect_400(_api(run, 'editor').call('PATCH', f"/csr/partner-records/{p1['id']}/", {'vendorNameId': other}),
                'vendorNameId', "A partner's vendor can't be changed. Add the other vendor as its own partner.")
    run.step('API: changing vendorNameId refused with 400')


@auto('S-91')
def edit_partner_untick_all(run):
    t1 = unique('E2E S91 only')
    p1 = _partner(run, unique('E2E S91 partner'), [t1])
    page = _page(run, 'editor', path=f"/csr/partners/{p1['id']}/edit")
    patches = _track(page, 'PATCH', '/csr/partner-records/')
    page.get_by_role('checkbox', name=t1, exact=True).uncheck()
    page.get_by_role('button', name='Save').click()
    expect(page.locator('#p-category-help')).to_have_text('Pick at least one partner type.')
    page.wait_for_timeout(500)
    if patches:
        raise AssertionError('a PATCH was sent')
    run.step('"Pick at least one partner type."; nothing sent', page)
    _expect_400(_api(run, 'editor').call('PATCH', f"/csr/partner-records/{p1['id']}/", {'partnerCategoryIds': []}),
                'partnerCategoryIds', 'Pick the partner type.')
    run.step('API: 400 partnerCategoryIds "Pick the partner type."')


@auto('S-92')
def edit_partner_retired_type_stays(run):
    t = unique('E2E S92 Education')
    p1 = _partner(run, unique('E2E S92 partner'), [t])
    _retire_cfg(run, p1['type_ids'][0])
    page = _page(run, 'editor', path=f"/csr/partners/{p1['id']}/edit")
    box = page.get_by_role('checkbox', name=f'{t} (removed in TTA)', exact=True)
    expect(box).to_be_checked()
    run.step('the held, retired type reads "(removed in TTA)" and is ticked', page)
    page.get_by_role('button', name='Save').click()
    _toast(page, 'Partner updated.')
    run.step('saving keeps it: "Partner updated."', page)
    u = _cfg(run, 'partner_category', unique('E2E S92 other'))
    _retire_cfg(run, u)
    _expect_400(_api(run, 'editor').call('PATCH', f"/csr/partner-records/{p1['id']}/",
                                         {'partnerCategoryIds': p1['type_ids'] + [u]}),
                'partnerCategoryIds',
                'That partner type has been removed from the catalog. Pick one that is still listed, or have it added back first.')
    run.step('API: a retired type not held is refused with 400')


@auto('S-93')
def inactive_partner_not_pickable(run):
    p1 = _partner(run, unique('E2E S93 partner'), [unique('E2E S93 type')])
    active = _partner(run, unique('E2E S93 active'), [unique('E2E S93 type')])
    grant = _grant(run)
    act = _activity(run, grant, unique('E2E S93 activity'), partner_vn=p1['vn'])
    expect_ok(_api(run).call('PATCH', f"/csr/partner-records/{p1['id']}/", {'isActive': False}), 200)
    page = _page(run, 'editor', path=f"/csr/activities/new?project={grant['id']}")
    _pick(page, 'a-type', 'Workshop')
    page.locator('#a-delivery').select_option('Partner')
    page.locator('#a-partner').click()
    page.locator('#a-partner-list').wait_for()
    _option(page, 'a-partner', active['name']).wait_for()
    expect(_option(page, 'a-partner', p1['name'])).to_have_count(0)
    page.locator('#a-partner').fill(p1['name'])
    expect(page.locator('#a-partner-list .cbx-empty')).to_have_text('No partner matches.')
    run.step('new Workshop activity: the inactive partner is not offered', page)
    edit = _page(run, 'editor', path=f"/csr/activities/{act['id']}/edit")
    expect(edit.locator('#a-partner')).to_have_value(p1['name'])
    edit.get_by_role('button', name='Save').click()
    _toast(edit, 'Activity updated.')
    if expect_ok(_api(run).call('GET', f"/csr/activities/{act['id']}/"), 200)['partnerId'] != p1['vn']:
        raise AssertionError('the activity lost its partner on save')
    run.step('existing activity A keeps the partner selected and saves', edit)


@auto('S-94')
def remove_unused_partner(run):
    p2 = _partner(run, unique('E2E S94 partner'), [unique('E2E S94 type')])
    page = _page(run, 'editor', path=f"/csr/partners/{p2['id']}")
    page.get_by_role('button', name='Remove', exact=True).click()
    dlg = page.get_by_role('dialog')
    expect(dlg.locator('#confirm-dialog-title')).to_have_text('Remove partner')
    expect(dlg).to_contain_text(f"Remove {p2['name']} as a CSR partner? The vendor stays in the TTA vendor list.")
    held, release = _hold(page, lambda r: r.method == 'DELETE' and '/csr/partner-records/' in r.url)
    dlg.get_by_role('button', name='Remove').click()
    _wait_held(page, held)
    expect(dlg.get_by_role('button', name='Working…')).to_be_visible()
    run.step('dialog text; the button reads "Working…" while the delete is pending', page)
    release()
    _url(page, '/csr/partners')
    _search(page, 'Search partners', p2['name'])
    wait_text(page, 'No partners match. Clear the search.')
    run.step('back on Partners, P2 gone', page)
    page.goto(FE + '/csr/partners/new')
    page.locator('#p-vendor').click()
    _option(page, 'p-vendor', p2['name']).wait_for()
    run.step('its vendor is offered again in Add partner', page)


@auto('S-95')
def remove_partner_in_use(run):
    p1 = _partner(run, unique('E2E S95 partner'), [unique('E2E S95 type')])
    _activity(run, _grant(run), unique('E2E S95 activity'), partner_vn=p1['vn'])
    page = _page(run, 'editor', path=f"/csr/partners/{p1['id']}")
    page.get_by_role('button', name='Remove', exact=True).click()
    page.get_by_role('dialog').get_by_role('button', name='Remove').click()
    expect(page.get_by_role('dialog')).to_have_count(0)
    expect(page.locator('.MuiAlert-standardError')).to_have_text(
        "This partner is named on 1 activity, so it can't be removed. Make it inactive instead.")
    run.step('dialog closes; the refusal Alert names 1 activity', page)


@auto('S-96')
def partner_detail_viewer(run):
    p1 = _partner(run, unique('E2E S96 partner'), [unique('E2E S96 type')])
    page = _page(run, 'viewer', path=f"/csr/partners/{p1['id']}")
    page.get_by_role('heading', name=p1['name'], exact=True).wait_for()
    expect(page.get_by_role('button', name='Edit', exact=True)).to_have_count(0)
    expect(page.get_by_role('button', name='Remove', exact=True)).to_have_count(0)
    run.step('viewer: no Edit and no Remove', page)
    page.goto(FE + f"/csr/partners/{p1['id']}/edit")
    wait_text(page, NO_EDIT)
    run.step('edit URL shows the no-edit page', page)
    api = _api(run, 'viewer')
    _expect_403(api.call('PATCH', f"/csr/partner-records/{p1['id']}/", {'isActive': False}), MODULE_MSG)
    _expect_403(api.call('DELETE', f"/csr/partner-records/{p1['id']}/"), MODULE_MSG)
    run.step('API PATCH and DELETE refused 403 with the module message')


@auto('S-97')
def partner_not_found(run):
    text = ('No partner could be loaded for reference 999999. It may have been removed, '
            'or you may not have access to it.')
    for role, path in (('viewer', '/csr/partners/999999'), ('editor', '/csr/partners/999999/edit')):
        page = _page(run, role, path=path)
        page.get_by_role('heading', name='Partner not found').wait_for()
        expect(page.locator('.pform-state-bad p')).to_have_text(re.compile(r'\s+'.join(map(re.escape, text.split()))))
        page.get_by_role('button', name='Back to partners').wait_for()
        run.step(f'{role} {path}: "Partner not found" with Back to partners', page)
    if _api(run, 'viewer').call('GET', '/csr/partner-records/999999/')[0] != 404:
        raise AssertionError('API did not return 404')
    run.step('API GET 404')


# ======================================================== E. Contacts, programmes

def _people_page(run, role):
    page = _page(run, role, path='/csr/contacts')
    page.get_by_role('heading', name='Contacts', exact=True).wait_for()
    page.locator('.twrap').wait_for()
    return page


def _person_row(page, name):
    return page.locator('.lrow').filter(has=page.locator('.t1').filter(has_text=_exact(name)))


@auto('S-98')
def contacts_list(run):
    tag = unique('S98')
    a = _person(run, f'E2E {tag} A', email=f"a-{tag.replace(' ', '')}@x.in", designation='Coach', phone='9000000001')
    b = _person(run, f'E2E {tag} B', active=False)
    before = _count(run, '/csr/people/', 'viewer')
    page = _people_page(run, 'viewer')
    wait_text(page, "The IKF people picked as IKF representatives on each grant's Contacts tab. Client and partner "
                    "representatives are typed on the grant itself. Editing a person here updates every grant.")
    expect(page.locator('.lgrid-head span')).to_have_text(['Name', 'Designation', 'Email', 'Phone', 'Status'])
    _person_row(page, a['name']).wait_for()
    after = _count(run, '/csr/people/', 'viewer')
    m = re.fullmatch(r'Showing (\d+) of (\d+) people', _footer(page))
    if not m or m.group(1) != m.group(2) or not before <= int(m.group(2)) <= after:
        raise AssertionError(f'footer {_footer(page)!r}, API count {before}..{after}')
    _search(page, 'Search contacts', tag)
    expect(_person_row(page, a['name']).locator('.t1, .t2, .fig, .pill')).to_have_text(
        [a['name'], 'Coach', a['email'], '9000000001', 'Active'])
    expect(_person_row(page, b['name']).locator('.t2, .fig, .pill')).to_have_text(['—', '—', '—', 'Inactive'])
    if not re.fullmatch(r'Showing 2 of \d+ people', _footer(page)):
        raise AssertionError(f'footer after search {_footer(page)!r}')
    run.step('heading, columns, A Active with values, B Inactive with "—" blanks, footer', page)


@auto('S-99')
def contacts_search_and_empty(run):
    tag = unique('S99')
    a = _person(run, f'E2E {tag} A', email=f"s99-{tag.replace(' ', '')}@x.in")
    _person(run, f'E2E {tag} B')
    page = _people_page(run, 'viewer')
    _search(page, 'Search contacts', a['email'][:-3])
    expect(page.locator('.lrow .t1')).to_have_text([a['name']])
    run.step("part of A's email lists A only", page)
    _search(page, 'Search contacts', 'zzz')
    wait_text(page, 'No people match. Clear the search.')
    run.step('"zzz": no-match line', page)
    empty = _page(run, 'viewer')
    _fulfil(empty, lambda r: r.method == 'GET' and '/csr/people/' in r.url, {'count': 0, 'results': []})
    empty.goto(FE + '/csr/contacts')
    wait_text(empty, 'No people yet.')
    run.step('an empty list (served empty) reads "No people yet."', empty)


@auto('S-100')
def add_person(run):
    stamp = unique('S100').split(' ')[1]
    name = f'Ravi {stamp}'
    page = _people_page(run, 'editor')
    page.get_by_role('button', name='Add person').click()
    form = page.locator('form.people-form')
    expect(form.locator('h3')).to_have_text('New person')
    submit = form.get_by_role('button', name='Add person')
    expect(submit).to_be_disabled()
    form.get_by_label('Name').fill('   ')
    expect(submit).to_be_disabled()
    run.step('"New person": submit disabled while Name is blank', page)
    form.get_by_label('Name').fill(f' {name} ')
    form.get_by_label('Designation').fill('Coach')
    form.get_by_label('Email').fill(f'ravi-{stamp}@x.in')
    form.get_by_label('Phone').fill('9999999999')
    submit.click()
    expect(page.locator('form.people-form')).to_have_count(0)
    _search(page, 'Search contacts', name)
    expect(_person_row(page, name).locator('.t1')).to_have_text(name)
    expect(_person_row(page, name).locator('.pill')).to_have_text('Active')
    run.step('form closes; trimmed name listed as Active', page)


@auto('S-101')
def duplicate_email_refused(run):
    stamp = unique('S101').split(' ')[1]
    email = f'a{stamp}@x.in'
    _person(run, unique('E2E S101 A'), email=email)
    page = _people_page(run, 'editor')
    page.get_by_role('button', name='Add person').click()
    form = page.locator('form.people-form')
    form.get_by_label('Name').fill('Other')
    form.get_by_label('Email').fill(email.upper())
    posts = _track(page, 'POST', '/csr/people/')
    form.get_by_role('button', name='Add person').click()
    expect(form.get_by_role('alert')).to_have_text(f'A person with the email "{email.upper()}" is already on the list.')
    if posts:
        raise AssertionError('the client check let a request through')
    run.step('client check names the email; nothing sent', page)
    late = f'b{stamp}@x.in'
    _person(run, unique('E2E S101 late'), email=late)
    form.get_by_label('Email').fill(late.upper())
    form.get_by_role('button', name='Add person').click()
    expect(form.get_by_role('alert')).to_have_text('A person with this email is already on the list.')
    run.step('a person added since the page loaded: the server 400 text shows in the form', page)


@auto('S-102')
def edit_person(run):
    a = _person(run, unique('E2E S102 A'), phone='9000000002')
    page = _people_page(run, 'editor')
    _search(page, 'Search contacts', a['name'])
    page.get_by_role('button', name=f"Edit {a['name']}").click()
    form = page.locator('form.people-form')
    expect(form.locator('h3')).to_have_text(f"Edit {a['name']}")
    form.get_by_label('Phone').fill('9123456780')
    form.get_by_label('Active (offered on grants)').uncheck()
    form.get_by_role('button', name='Save').click()
    expect(page.locator('form.people-form')).to_have_count(0)
    row = _person_row(page, a['name'])
    expect(row.locator('.fig')).to_have_text('9123456780')
    expect(row.locator('.pill')).to_have_text('Inactive')
    run.step('"Edit <name>"; after saving the row shows the new phone and Inactive', page)


@auto('S-103')
def delete_only_for_admins(run):
    a = _person(run, unique('E2E S103 A'))
    for role, sees_delete in (('editor_tta', False), ('admin', True)):
        page = _people_page(run, role)
        _search(page, 'Search contacts', a['name'])
        page.get_by_role('button', name=f"Edit {a['name']}").wait_for()
        expect(page.get_by_role('button', name=f"Delete {a['name']}")).to_have_count(1 if sees_delete else 0)
        run.step(f'{role}: Edit{" and Delete" if sees_delete else " only"}', page)
    _expect_403(_api(run, 'editor_tta').call('DELETE', f"/csr/people/{a['id']}/"), 'Admins only.')
    run.step('REP DELETE refused 403 "Admins only."')


@auto('S-104')
def admin_deletes_unused_person(run):
    c = _person(run, unique('E2E S104 C'))
    page = _people_page(run, 'admin')
    _search(page, 'Search contacts', c['name'])
    page.get_by_role('button', name=f"Delete {c['name']}").click()
    dlg = page.get_by_role('dialog')
    expect(dlg.locator('#confirm-dialog-title')).to_have_text('Delete person')
    expect(dlg).to_contain_text(f"Delete {c['name']} from the contacts list? This cannot be undone.")
    dlg.get_by_role('button', name='Delete').click()
    wait_text(page, 'No people match. Clear the search.')
    run.step('dialog text; C is removed', page)


@auto('S-105')
def admin_delete_person_on_grant(run):
    a = _person(run, unique('E2E S105 A'))
    _contact(run, _grant(run), contactType='IKF', personId=a['id'])
    page = _people_page(run, 'admin')
    _search(page, 'Search contacts', a['name'])
    page.get_by_role('button', name=f"Delete {a['name']}").click()
    page.get_by_role('dialog').get_by_role('button', name='Delete').click()
    expect(page.locator('.MuiAlert-standardError')).to_have_text(
        f"{a['name']} is a contact on 1 grant, so they can't be deleted. Mark them inactive instead, "
        "or remove them from those grants first.")
    _person_row(page, a['name']).wait_for()
    run.step('refusal Alert; A stays', page)


@auto('S-106')
def read_only_contacts(run):
    a = _person(run, unique('E2E S106 A'))
    page = _people_page(run, 'viewer')
    _search(page, 'Search contacts', a['name'])
    _person_row(page, a['name']).wait_for()
    for name in ('Add person', f"Edit {a['name']}", f"Delete {a['name']}"):
        expect(page.get_by_role('button', name=name)).to_have_count(0)
    run.step('viewer: no Add person, Edit or Delete', page)
    api = _api(run, 'viewer')
    _expect_403(api.call('POST', '/csr/people/', {'name': unique('E2E S106 x')}), DEFAULT_MSG)
    _expect_403(api.call('PUT', f"/csr/people/{a['id']}/", {'name': a['name']}), DEFAULT_MSG)
    run.step('API POST and PUT refused 403 with the default message')


def _grant_contacts_tab(run, grant):
    page = _page(run, 'editor', path=f"/csr/{grant['id']}")
    page.get_by_role('tab', name=re.compile(r'^Contacts')).click()
    return page


@auto('S-107')
def grant_contact_ikf(run):
    grant = _grant(run)
    a = _person(run, unique('E2E S107 A'), email=f"s107-{int(time.time() * 1000)}@x.in",
                designation='Programme Lead', phone='9000000107')
    page = _grant_contacts_tab(run, grant)
    page.get_by_role('button', name='Add Contact').click()
    _url(page, re.escape(f"/csr/contacts/new?project={grant['id']}"))
    _h1(page, 'New Contact')
    page.get_by_role('heading', name='Who they are').wait_for()
    page.locator('#c-type').select_option(label='IKF representative')
    expect(page.locator('#c-person')).to_have_attribute('placeholder', 'Search people by name, designation or email')
    _pick(page, 'c-person', a['name'])
    sec = page.locator('section').filter(has=page.get_by_role('heading', name='Contact details'))
    expect(sec.locator('.pform-sub')).to_have_text('From CSR > Contacts. Changing them there updates every grant.')
    expect(sec.locator('#c-designation')).to_have_value('Programme Lead')
    expect(sec.locator('#c-email')).to_have_value(a['email'])
    expect(sec.locator('#c-phone')).to_have_value('9000000107')
    for f in ('#c-designation', '#c-email', '#c-phone'):
        expect(sec.locator(f)).to_have_attribute('readonly', '')
    run.step('New Contact: IKF person picked, read-only Contact details from CSR > Contacts', page)
    page.get_by_role('button', name='Save').click()
    _url(page, f"/csr/{grant['id']}")
    _toast(page, 'Contact added.')
    _tab_selected(page, 'Contacts')
    run.step('back on the grant Contacts tab with "Contact added."', page)


@auto('S-108')
def grant_contact_person_required(run):
    grant = _grant(run)
    page = _page(run, 'editor', path=f"/csr/contacts/new?project={grant['id']}")
    page.locator('#c-type').select_option('IKF')
    page.get_by_role('button', name='Save').click()
    expect(page.locator('#c-person-help')).to_have_text('Pick a person')
    run.step('"Pick a person" under Person', page)
    _expect_400(_api(run, 'editor').call('POST', '/csr/contacts/', {'projectId': grant['id'], 'contactType': 'IKF'}),
                'personId', 'Pick a person from CSR > Contacts.')
    run.step('API: 400 personId "Pick a person from CSR > Contacts."')


@auto('S-109')
def grant_contact_client_typed(run):
    grant = _grant(run)
    page = _page(run, 'editor', path=f"/csr/contacts/new?project={grant['id']}")
    page.locator('#c-type').select_option(label='Client representative')
    expect(page.locator('#c-person')).to_have_count(0)
    sec = page.locator('section').filter(has=page.get_by_role('heading', name='Contact details'))
    expect(sec.locator('.pform-sub')).to_have_text('Typed for this grant only.')
    expect(sec.locator('label')).to_have_text([re.compile(r'^Name\s*\*$'), 'Designation', 'Email', 'Phone'])
    page.get_by_role('button', name='Save').click()
    expect(page.locator('#c-name-help')).to_have_text('Enter the name.')
    run.step('typed Contact details; empty Name: "Enter the name."', page)
    sec.locator('#c-name').fill(unique('E2E S109 client'))
    page.get_by_role('button', name='Save').click()
    _url(page, f"/csr/{grant['id']}")
    _toast(page, 'Contact added.')
    run.step('with a Name it saves: "Contact added."', page)
    _expect_400(_api(run, 'editor').call('POST', '/csr/contacts/', {'projectId': grant['id'], 'contactType': 'Client',
                                                                     'name': '  '}),
                'name', 'Enter the name.')
    run.step('API blank name: 400 name "Enter the name."')


@auto('S-110')
def grant_contact_partner_rep(run):
    grant = _grant(run)
    t = unique('E2E S110 Education')
    p1 = _partner(run, unique('E2E S110 partner'), [t])
    page = _page(run, 'editor', path=f"/csr/contacts/new?project={grant['id']}")
    page.locator('#c-type').select_option(label='Partner representative')
    sel = page.locator('#c-partner')
    expect(sel.locator('option').first).to_have_text('— none —')
    if _selected_text(sel) != '— none —':
        raise AssertionError('the partner select does not start at "— none —"')
    expect(page.locator('#c-partner-help')).to_have_text('Which partner this person represents.')
    sel.select_option(str(p1['vn']))
    wait_text(page, f'Partner type: {t} (set on the partner)')
    run.step('select starts at "— none —"; help; picking P1 shows its partner type', page)
    empty = _page(run, 'editor')
    _fulfil(empty, lambda r: r.method == 'GET' and re.search(r'/api/csr/partners/(\?|$)', r.url), {'count': 0, 'results': []})
    empty.goto(FE + f"/csr/contacts/new?project={grant['id']}")
    empty.locator('#c-type').select_option('Vendor')
    expect(empty.locator('#c-partner')).to_be_disabled()
    expect(empty.locator('#c-partner-help')).to_have_text('No partners yet. Add one on the CSR Partners page.')
    run.step('no partners (served empty): disabled, "No partners yet..."', empty)
    _expect_400(_api(run, 'editor').call('POST', '/csr/contacts/', {'projectId': grant['id'], 'contactType': 'Client',
                                                                     'name': 'X', 'partnerId': p1['vn']}),
                'partnerId', 'A partner organisation applies only to a partner representative. Set the contact type '
                             'to partner, or clear the organisation.')
    run.step('API: a partner on a client contact refused with 400')


@auto('S-111')
def same_person_twice_refused(run):
    grant = _grant(run)
    a = _person(run, unique('E2E S111 A'))
    _contact(run, grant, contactType='IKF', personId=a['id'])
    page = _page(run, 'editor', path=f"/csr/contacts/new?project={grant['id']}")
    page.locator('#c-type').select_option('IKF')
    _pick(page, 'c-person', a['name'])
    page.get_by_role('button', name='Save').click()
    expect(page.locator('#c-person-help')).to_have_text(f"{a['name']} is already a contact of this type on this grant.")
    run.step('the refusal shows under Person', page)


@auto('S-112')
def retired_person_not_offered(run):
    grant = _grant(run)
    b = _person(run, unique('E2E S112 B'))
    active = _person(run, unique('E2E S112 active'))
    held = _contact(run, grant, contactType='IKF', personId=b['id'])
    expect_ok(_api(run).call('PUT', f"/csr/people/{b['id']}/", {'name': b['name'], 'isActive': False}), 200)
    page = _page(run, 'editor', path=f"/csr/contacts/new?project={grant['id']}")
    page.locator('#c-type').select_option('IKF')
    page.locator('#c-person').click()
    _option(page, 'c-person', active['name']).wait_for()
    page.locator('#c-person').fill(b['name'])
    expect(page.locator('#c-person-list .cbx-empty')).to_have_text('No person matches.')
    run.step('a new IKF contact does not offer the inactive person', page)
    edit = _page(run, 'editor', path=f"/csr/contacts/{held['id']}/edit")
    expect(edit.locator('#c-person')).to_have_value(f"{b['name']} (inactive)")
    edit.get_by_role('button', name='Save').click()
    _toast(edit, 'Contact updated.')
    run.step('an existing contact shows "<B> (inactive)" and still saves', edit)
    other = _grant(run)
    _expect_400(_api(run, 'editor').call('POST', '/csr/contacts/', {'projectId': other['id'], 'contactType': 'IKF',
                                                                     'personId': b['id']}),
                'personId', 'This person is retired on CSR > Contacts. Pick an active person.')
    run.step('API: a new pick of B refused with 400')


@auto('S-113')
def contact_form_no_grant_not_found(run):
    page = _page(run, 'editor', path='/csr/contacts/new')
    page.get_by_role('heading', name='No grant selected').wait_for()
    wait_text(page, "A contact has to belong to a grant. Open it from the grant's Contacts tab.")
    page.get_by_role('button', name='Back to projects').wait_for()
    run.step('/csr/contacts/new: "No grant selected" with Back to projects', page)
    page.goto(FE + '/csr/contacts/999999/edit')
    page.get_by_role('heading', name='Contact not found').wait_for()
    expect(page.locator('.pform-state-bad p')).to_have_text(re.compile(
        r'No contact could be loaded for reference 999999\.\s+It may have been\s+deleted, or you may not have access to it\.'))
    page.get_by_role('button', name='Back', exact=True).wait_for()
    run.step('/csr/contacts/999999/edit: "Contact not found" with Back', page)


def _programmes(run, role):
    page = _page(run, role, path='/csr/programmes')
    page.get_by_role('heading', name='Programmes & Workshops', exact=True).wait_for()
    return page


@auto('S-114')
def programmes_list(run):
    tag = unique('S114')
    x, y = f'E2E {tag} X', f'E2E {tag} Y'
    _cfg(run, 'training_programme', x)
    _cfg(run, 'training_programme', y)
    page = _programmes(run, 'viewer')
    wait_text(page, 'The workshops and training programmes picked on a CSR activity. One list serves both the '
                    'Workshop and the Training Programme field.')
    panel = _panel(page, 'Programmes & Workshops')
    expect(panel).to_contain_text('You can view this list. Ask an admin for CSR edit access to change it.')
    panel.get_by_placeholder('Filter by name').fill(tag)
    expect(panel.get_by_text(x, exact=True)).to_be_visible()
    expect(panel.get_by_text(y, exact=True)).to_be_visible()
    for name in ('Edit', 'Delete', 'Add'):
        expect(panel.get_by_role('button', name=name, exact=True)).to_have_count(0)
    expect(panel.get_by_text('Add New', exact=True)).to_have_count(0)
    run.step('panel lists X and Y with the filter; viewer sub-text and no Edit/Delete/Add New', page)


@auto('S-115')
def programmes_loading(run):
    page = _page(run, 'viewer')
    pred = lambda r: r.method == 'GET' and 'category=training_programme' in r.url  # noqa: E731
    held, release = _hold(page, pred)
    page.goto(FE + '/csr/programmes')
    _wait_held(page, held)
    panel = _panel(page, 'Programmes & Workshops')
    expect(panel.get_by_role('status')).to_have_text('Loading…')
    expect(panel.locator('.MuiCircularProgress-root')).to_be_visible()
    assert_no_text(page, 'No options added yet.')
    run.step('slow load: "Loading…" with a spinner, never "No options added yet."', page)
    release(abort=True)
    expect(panel.get_by_role('alert')).to_contain_text(
        'Could not load Programmes & Workshops. Check your connection and try again.')
    panel.get_by_role('button', name='Retry').click()
    expect(panel.get_by_placeholder('Filter by name')).to_be_visible()
    run.step('failed load: error with Retry; Retry loads the list', page)


@auto('S-116')
def programmes_add(run):
    name = unique('Football 101')
    page = _programmes(run, 'editor')
    panel = _panel(page, 'Programmes & Workshops')
    expect(panel).to_contain_text('Renaming one updates every activity that uses it. Removing one keeps it on the '
                                  'activities that already have it.')
    panel.get_by_text('Add New', exact=True).wait_for()
    panel.get_by_placeholder('Option name').fill(name)
    with page.expect_response(lambda r: '/config/bulk/' in r.url and r.request.method == 'POST') as resp:
        panel.get_by_role('button', name='Add', exact=True).click()
    if resp.value.status != 201:
        raise AssertionError(f'bulk add returned {resp.value.status}')
    panel.get_by_placeholder('Filter by name').fill(name)
    expect(panel.get_by_text(name, exact=True)).to_be_visible()
    page.reload()
    _panel(page, 'Programmes & Workshops').get_by_placeholder('Filter by name').fill(name)
    expect(_panel(page, 'Programmes & Workshops').get_by_text(name, exact=True)).to_be_visible()
    run.step('added, and still listed after a reload', page)
    form = _page(run, 'editor', path=f"/csr/activities/new?project={run.seed['grants']['main']}")
    _pick(form, 'a-type', 'Workshop')
    form.locator('#a-workshop').click()
    form.locator('#a-workshop').fill(name)
    _option(form, 'a-workshop', name).wait_for()
    run.step('offered in the activity Workshop picker', form)


@auto('S-117')
def programmes_duplicate(run):
    x = unique('E2E S117 X')
    _cfg(run, 'training_programme', x)
    page = _programmes(run, 'editor')
    panel = _panel(page, 'Programmes & Workshops')
    panel.get_by_placeholder('Filter by name').wait_for()
    posts = _track(page, 'POST', '/config/bulk/')
    panel.get_by_placeholder('Option name').fill(x.lower())
    panel.get_by_role('button', name='Add', exact=True).click()
    expect(panel.locator('.MuiAlert-standardWarning')).to_have_text(f'"{x.lower()}" already exists.')
    page.wait_for_timeout(500)
    if posts:
        raise AssertionError('a request was sent')
    run.step('lower-case duplicate: warning, nothing sent', page)


@auto('S-118')
def programmes_rename(run):
    x = unique('E2E S118 X')
    x_id = _cfg(run, 'training_programme', x)
    act = _activity(run, _grant(run), unique('E2E S118 activity'), workshopId=x_id)
    x2 = unique('E2E S118 X2')
    listed = unique('E2E S118 listed')
    _cfg(run, 'training_programme', listed)
    page = _programmes(run, 'editor')
    panel = _panel(page, 'Programmes & Workshops')
    panel.get_by_placeholder('Filter by name').fill('S118')
    _option_row(page, panel, x).get_by_role('button', name='Edit').click()
    panel.get_by_placeholder('Option name').first.fill(x2)
    panel.get_by_role('button', name='Save').click()
    expect(page.locator('.MuiAlert-standardSuccess')).to_have_text(
        f'Renamed "{x}" to "{x2}". Every CSR activity using it follows automatically.')
    if expect_ok(_api(run).call('GET', f"/csr/activities/{act['id']}/"), 200)['workshopName'] != x2:
        raise AssertionError('the activity does not show the new name')
    run.step('rename Alert; the activity reads X2', page)
    edit = _page(run, 'editor', path=f"/csr/activities/{act['id']}/edit")
    expect(edit.locator('#a-workshop')).to_have_value(x2)
    run.step('the activity form shows X2', edit)
    y = unique('E2E S118 Y')
    panel.get_by_placeholder('Filter by name').fill('S118')
    _option_row(page, panel, x2).get_by_role('button', name='Edit').click()
    renames = _track(page, 'POST', '/config/rename/')
    panel.get_by_placeholder('Option name').first.fill(listed)
    panel.get_by_role('button', name='Save').click()
    expect(panel.locator('.MuiAlert-standardWarning')).to_have_text(f'"{listed}" already exists.')
    page.wait_for_timeout(500)
    if renames:
        raise AssertionError('a rename onto a listed name was sent')
    run.step('a clash with a listed name is stopped in the browser', page)
    _cfg(run, 'training_programme', y)
    panel.get_by_placeholder('Option name').first.fill(y)
    panel.get_by_role('button', name='Save').click()
    expect(page.locator('.MuiAlert-standardError')).to_have_text(f'"{y}" already exists. Use merge to combine two names.')
    run.step('a clash (added since the page loaded) shows the server text', page)


@auto('S-119')
def programmes_delete_keeps_held(run):
    y = unique('E2E S119 Y')
    y_id = _cfg(run, 'training_programme', y)
    grant = _grant(run)
    act = _activity(run, grant, unique('E2E S119 activity'), workshopId=y_id)
    page = _programmes(run, 'editor')
    panel = _panel(page, 'Programmes & Workshops')
    panel.get_by_placeholder('Filter by name').fill(y)
    with page.expect_response(lambda r: f'/config/{y_id}/' in r.url and r.request.method == 'DELETE'):
        _option_row(page, panel, y).get_by_role('button', name='Delete').click()
    expect(page.get_by_role('dialog')).to_have_count(0)
    expect(panel.get_by_text(y, exact=True)).to_have_count(0)
    run.step('Delete: no confirm, Y leaves the list', page)
    row = expect_ok(_api(run).call('GET', f'/config/{y_id}/'), 200)
    if row['isActive'] is not False:
        raise AssertionError(f'config row not soft-deleted: {row}')
    edit = _page(run, 'editor', path=f"/csr/activities/{act['id']}/edit")
    expect(edit.locator('#a-workshop')).to_have_value(f'{y} (removed in TTA)')
    run.step('activity A reads "Y (removed in TTA)"', edit)
    new = _page(run, 'editor', path=f"/csr/activities/new?project={grant['id']}")
    _pick(new, 'a-type', 'Workshop')
    new.locator('#a-workshop').click()
    new.locator('#a-workshop').fill(y)
    expect(new.locator('#a-workshop-list .cbx-empty')).to_be_visible()
    run.step('a new activity does not offer Y', new)


@auto('S-120')
def programmes_write_refused(run):
    item = {'items': [{'category': 'training_programme', 'value': unique('E2E S120 Z')}]}
    _expect_403(_api(run, 'viewer').call('POST', '/config/bulk/', item), MODULE_MSG)
    run.step('viewer training_programme write: 403 module message')
    _expect_403(_api(run, 'editor').call('POST', '/config/bulk/',
                                         {'items': [{'category': 'season', 'value': unique('E2E S120 season')}]}),
                MODULE_MSG)
    run.step('csr editor season write: 403 module message')


def _admin_csr(run, role='admin'):
    page = _page(run, role, path='/admin')
    page.get_by_text('Admin Settings', exact=True).first.wait_for()
    page.get_by_text('CSR', exact=True).first.click()
    _panel(page, 'Activity Types').wait_for()
    return page


@auto('S-121')
def activity_types_in_admin(run):
    page = _page(run, 'admin', path='/admin')
    page.get_by_text('Admin Settings', exact=True).first.wait_for()
    wait_text(page, 'Manage the dropdown options available across the application.')
    expect(page.get_by_text('Activity Types', exact=True)).to_have_count(0)
    page.get_by_text('CSR', exact=True).first.click()
    for title in ('Funder Organisations', 'CSR Partner Types', 'Activity Types'):
        _panel(page, title).wait_for()
    expect(_panel(page, 'Activity Types')).to_contain_text(
        'The kinds of CSR activity (e.g. Trial, Workshop, Training Programme). Picked when adding an activity inside a '
        'CSR project. A name containing trial, workshop or training shows that kind\'s fields on the activity form. '
        'Added and edited only here; an activity type in use cannot be deleted.')
    run.step('CSR section: three panels and the Activity Types sub-text', page)


@auto('S-122')
def admin_adds_renames_activity_type(run):
    stamp = unique('S122').split(' ')[1]
    first, second = f'Workshop - Life Skills {stamp}', f'Life Skills Workshop {stamp}'
    page = _admin_csr(run)
    panel = _panel(page, 'Activity Types')
    panel.get_by_placeholder('Filter by name').wait_for()
    panel.get_by_placeholder('Option name').last.fill(first)
    panel.get_by_role('button', name='Add', exact=True).click()
    panel.get_by_placeholder('Filter by name').fill(stamp)
    expect(_option_row(page, panel, first)).to_be_visible()
    run.step('added', page)
    _option_row(page, panel, first).get_by_role('button', name='Edit').click()
    panel.get_by_placeholder('Option name').first.fill(second)
    panel.get_by_role('button', name='Save').click()
    expect(_option_row(page, panel, second)).to_be_visible()
    expect(panel.get_by_text(first, exact=True)).to_have_count(0)
    names = [t['name'] for t in _rows(run, '/csr/activity-types/')]
    if second not in names or first in names:
        raise AssertionError('the server list does not hold the rename')
    run.step('renamed', page)
    form = _page(run, 'admin', path=f"/csr/activities/new?project={run.seed['grants']['main']}")
    _pick(form, 'a-type', second, typed=stamp)
    form.get_by_text('Workshop', exact=True).wait_for()
    expect(form.locator('#a-workshop')).to_be_visible()
    run.step('a new activity offers it and shows the Workshop fields', form)


@auto('S-123')
def admin_deletes_unused_type(run):
    t = expect_ok(_api(run).call('POST', '/csr/activity-types/', {'name': unique('E2E S123 type')}), 201)
    page = _admin_csr(run)
    panel = _panel(page, 'Activity Types')
    panel.get_by_placeholder('Filter by name').fill(t['name'])
    _option_row(page, panel, t['name']).get_by_role('button', name='Delete').click()
    dlg = page.get_by_role('dialog')
    expect(dlg.locator('#confirm-dialog-title')).to_have_text('Delete activity type?')
    expect(dlg).to_contain_text(f'Delete the activity type "{t["name"]}"? This cannot be undone.')
    dlg.get_by_role('button', name='Delete').click()
    expect(panel.get_by_text(t['name'], exact=True)).to_have_count(0)
    if _api(run).call('GET', f"/csr/activity-types/{t['id']}/")[0] != 404:
        raise AssertionError('type still on the server')
    run.step('dialog text; T leaves the list (and the server)', page)


@auto('S-124')
def activity_type_in_use(run):
    t = expect_ok(_api(run).call('POST', '/csr/activity-types/', {'name': unique('E2E S124 type')}), 201)
    grant = _grant(run)
    for i in (1, 2):
        _activity(run, grant, unique(f'E2E S124 act {i}'), type_key=t['id'])
    page = _admin_csr(run)
    panel = _panel(page, 'Activity Types')
    panel.get_by_placeholder('Filter by name').fill(t['name'])
    _option_row(page, panel, t['name']).get_by_role('button', name='Delete').click()
    page.get_by_role('dialog').get_by_role('button', name='Delete').click()
    expect(panel.locator('.MuiAlert-standardError')).to_have_text(
        "This activity type is used by 2 activities, so it can't be deleted.")
    expect(_option_row(page, panel, t['name'])).to_be_visible()
    run.step('Alert inside the Activity Types panel; T stays', page)


@auto('S-125')
def rep_cannot_write_activity_types(run):
    api = _api(run, 'editor_tta')
    _expect_403(api.call('POST', '/csr/activity-types/', {'name': 'X'}), 'Admins only.')
    _expect_403(api.call('DELETE', f"/csr/activity-types/{run.seed['ids']['type_unused']}/"), 'Admins only.')
    expect_ok(api.call('GET', '/csr/activity-types/'), 200)
    run.step('REP: POST and DELETE 403 "Admins only."; GET 200')
    page = _page(run, 'editor_tta', path='/admin')
    _url(page, '/unauthorized')
    run.step('REP /admin goes to /unauthorized', page)


# ================================================================== F. Reports

def _reports_page(run, role='viewer', grant=None):
    page = _page(run, role, path='/csr/reports')
    page.get_by_role('heading', name='Reports', exact=True).wait_for()
    page.locator('.gate').wait_for()
    if grant:
        page.locator('select[aria-label="Grant"]').select_option(str(grant['id']))
    return page


def _report_names(page):
    return [t.strip() for t in page.locator('.lrow .t1').all_inner_texts()]


@auto('S-126')
def reports_defaults(run):
    g1, g2 = _grant(run), _grant(run)
    _report(run, g1, unique('E2E S126 visible'), True)
    _report(run, g1, unique('E2E S126 hidden'), False)
    _report(run, g2, unique('E2E S126 other'), False)

    def pending():
        rows = _rows(run, '/csr/reports/', 'viewer')
        return sum(1 for r in rows if not r['visibleToClient']), len(rows)
    p0, t0 = pending()
    page = _reports_page(run)
    wait_text(page, 'Every report across every grant. A report reaches the funder only once it is marked client-visible.')
    p1, t1 = pending()
    n = int(page.locator('.gate-n').inner_text())
    gate = page.locator('.gate-t').inner_text()
    m = re.fullmatch(r'(reports are|report is) written but not yet released to the funder, of (\d+) in all', gate)
    if not (p0 <= n <= p1) or not m or not (t0 <= int(m.group(2)) <= t1) or (m.group(1) == 'report is') != (n == 1):
        raise AssertionError(f'gate {n} {gate!r}; API pending {p0}..{p1}, total {t0}..{t1}')
    run.step(f'gate figure {n}: "{gate}"', page)
    expect(page.get_by_placeholder('Search report name, grant or activity')).to_be_visible()
    for label, text in (('Funder', 'All reports'), ('Grant', 'All grants'), ('Sort reports', 'Newest first')):
        if _selected_text(page.locator(f'select[aria-label="{label}"]')) != text:
            raise AssertionError(f'{label} does not default to {text}')
    expect(page.locator('.lgrid-head span')).to_have_text(['Added', 'File', 'Activity', 'Grant', 'Funder'])
    rows = page.locator('.lrow').count()
    if rows != min(5, t1) and rows != min(5, t0):
        raise AssertionError(f'{rows} rows on page 1 of {t0}..{t1}')
    run.step('toolbar defaults, columns, pages of 5', page)
    page.locator('select[aria-label="Grant"]').select_option(str(g1['id']))
    expect(page.locator('.lrow .pill')).to_have_text(['Not visible', 'Visible'])
    run.step('chips "Visible" and "Not visible"', page)


@auto('S-127')
def reports_funder_filter(run):
    g = _grant(run)
    vis = [_report(run, g, unique(f'E2E S127 vis {i}'), True)['title'] for i in range(3)]
    hid = [_report(run, g, unique(f'E2E S127 hid {i}'), False)['title'] for i in range(3)]
    page = _reports_page(run, grant=g)
    page.get_by_role('button', name='Next').click()
    expect(page.locator('.pgr-status')).to_have_text('Page 2 of 2')
    fsel = page.locator('select[aria-label="Funder"]')
    fsel.select_option(label='Not visible to funder')
    if sorted(_report_names(page)) != sorted(hid):
        raise AssertionError(f'Not visible view: {_report_names(page)}')
    run.step('"Not visible to funder": only unreleased', page)
    fsel.select_option(label='Visible to funder')
    if sorted(_report_names(page)) != sorted(vis):
        raise AssertionError(f'Visible view: {_report_names(page)}')
    run.step('"Visible to funder": only released', page)
    fsel.select_option(label='All reports')
    expect(page.locator('.pgr-status')).to_have_text('Page 1 of 2')
    run.step('"All reports": all six, back on page 1', page)


@auto('S-128')
def reports_grant_filter_and_search(run):
    g1, g2 = _grant(run), _grant(run)
    act = _activity(run, g1, unique('E2E S128 activity'))
    on_act = _report(run, g1, unique('E2E S128 on activity'), activityId=act['id'])['title']
    plain = _report(run, g1, unique('E2E S128 plain'))['title']
    _report(run, g2, unique('E2E S128 other grant'))
    page = _reports_page(run, grant=g1)
    if sorted(_report_names(page)) != sorted([on_act, plain]):
        raise AssertionError(f'grant filter shows {_report_names(page)}')
    run.step("Grant = G1: only G1's reports", page)
    _search(page, 'Search reports', act['title'])
    expect(page.locator('.lrow .t1')).to_have_text([on_act])
    expect(page.locator('.lrow .t2').first).to_have_text(act['title'])
    if not re.fullmatch(r'Showing 1 of 1 matching, of \d+ filed in total', _footer(page)):
        raise AssertionError(f'footer {_footer(page)!r}')
    run.step(f'search by activity title narrows to its report: "{_footer(page)}"', page)


@auto('S-129')
def reports_sort_options(run):
    g = _grant(run)
    a1 = _activity(run, g, unique('E2E S129 Bravo activity'))
    a2 = _activity(run, g, unique('E2E S129 Alpha activity'))
    tag = unique('S129')
    names = []
    for title, rtype, act in (('Charlie', 'Zeta', a1), ('alpha', 'Mid', a2), ('Bravo', 'Alpha', None)):
        names.append(f'{title} {tag}')
        _report(run, g, f'{title} {tag}', reportType=rtype, activityId=act['id'] if act else None)
        time.sleep(1.1)
    page = _reports_page(run, grant=g)
    sel = page.locator('select[aria-label="Sort reports"]')
    expect(sel.locator('option')).to_have_text(['Newest first', 'Oldest first', 'Name A–Z', 'Name Z–A',
                                                'By report type', 'By activity', 'By grant'])
    c, a, b = names
    expected = {
        'Newest first': [b, a, c], 'Oldest first': [c, a, b], 'Name A–Z': [a, b, c], 'Name Z–A': [c, b, a],
        'By report type': [b, a, c], 'By activity': [a, c, b],
    }
    for label, order in expected.items():
        sel.select_option(label=label)
        got = [n.split(' (')[0] for n in _report_names(page)]
        if got != order:
            raise AssertionError(f'{label}: got {got}, expected {order}')
    run.step('seven options; each of the six within one grant orders as named', page)
    g2 = _grant(run, name=f'AAA E2E S129 first grant {tag}')
    first = _report(run, g2, f'Delta {tag}')['title']
    page = _reports_page(run)
    _search(page, 'Search reports', tag)
    expect(page.locator('.lrow')).to_have_count(4)
    if _report_names(page)[0] != first:
        raise AssertionError('the newest report is not first before sorting')
    by_grant = ['Delta', 'Bravo', 'alpha', 'Charlie']
    page.locator('select[aria-label="Sort reports"]').select_option(label='Oldest first')
    if _report_names(page)[-1] != first:
        raise AssertionError('"Oldest first" does not put the newest report last')
    page.locator('select[aria-label="Sort reports"]').select_option(label='By grant')
    got = [n.split(' ')[0] for n in _report_names(page)]
    if got != by_grant:
        raise AssertionError(f'By grant: {got}, expected {by_grant}')
    run.step('"By grant" puts the alphabetically first grant\'s report on top', page)


@auto('S-130')
def reports_pagination(run):
    g = _grant(run)
    for i in range(7):
        _report(run, g, unique(f'E2E S130 r{i}'))
    page = _reports_page(run, grant=g)
    prev, nxt = page.get_by_role('button', name='Previous'), page.get_by_role('button', name='Next')
    expect(page.locator('.pgr-status')).to_have_text('Page 1 of 2')
    expect(prev).to_be_disabled()
    expect(page.locator('.lrow')).to_have_count(5)
    nxt.click()
    expect(page.locator('.pgr-status')).to_have_text('Page 2 of 2')
    expect(nxt).to_be_disabled()
    expect(page.locator('.lrow')).to_have_count(2)
    run.step('"Page 2 of 2"; Next disabled on the last page', page)
    prev.click()
    expect(page.locator('.pgr-status')).to_have_text('Page 1 of 2')
    expect(prev).to_be_disabled()
    run.step('Previous back to page 1, disabled there', page)


@auto('S-131')
def report_row_opens_grant(run):
    g = _grant(run)
    r = _report(run, g, unique('E2E S131 report'))
    page = _reports_page(run, grant=g)
    page.get_by_role('button', name=re.compile('^' + re.escape(f"Open {r['title']}"))).click()
    _url(page, f"/csr/{g['id']}")
    _tab_selected(page, 'Reports')
    run.step('click: grant opens on the Reports tab', page)
    page2 = _reports_page(run, grant=g)
    page2.get_by_role('button', name=re.compile('^' + re.escape(f"Open {r['title']}"))).focus()
    page2.keyboard.press('Enter')
    _url(page2, f"/csr/{g['id']}")
    _tab_selected(page2, 'Reports')
    run.step('focus and Enter: same', page2)


@auto('S-132')
def report_download_and_link(run):
    g = _grant(run)
    docx = ('e2e-s132.docx', b'PK e2e', 'application/octet-stream')
    pdf = ('e2e-s132.pdf', PDF, 'application/pdf')
    ids = {}
    for upload in (docx, pdf):
        ids[upload[0]] = _report_with_file(run, g, unique('E2E S132 upload'), upload)['id']
    link = f"https://docs.e2e.test/s132-{g['id']}"
    r2 = _report(run, g, unique('E2E S132 link'), fileUrl=link)
    page = _reports_page(run, grant=g)
    ctx = page.context
    ctx.route('https://docs.e2e.test/**', lambda route: route.fulfill(
        status=200, content_type='text/html', body='<h1>E2E linked document</h1>'))
    with page.expect_download() as dl:
        page.get_by_role('button', name=f'Download uploaded file {docx[0]}').click()
    with open(dl.value.path(), 'rb') as fh:
        if dl.value.suggested_filename != docx[0] or fh.read() != docx[1]:
            raise AssertionError(f'downloaded {dl.value.suggested_filename} with different bytes')
    expect(page).to_have_url(FE + '/csr/reports')
    run.step('uploaded Word file downloads under its own name, byte for byte; the row does not navigate', page)
    with ctx.expect_page() as tab, page.expect_response(
            lambda r: f"/csr/reports/{ids[pdf[0]]}/file/" in r.url and r.request.method == 'GET') as resp:
        page.get_by_role('button', name=f'Download uploaded file {pdf[0]}').click()
    if resp.value.status != 200 or not tab.value:
        raise AssertionError(f'PDF: file GET {resp.value.status}')
    expect(page).to_have_url(FE + '/csr/reports')
    run.step('uploaded PDF opens in a new tab; the row does not navigate', page)
    with ctx.expect_page(lambda p: True) as pop:
        page.locator('.lrow').filter(has_text=r2['title']).locator('a[title="Open document"]').click()
    expect(pop.value).to_have_url(link)
    expect(page).to_have_url(FE + '/csr/reports')
    run.step('R2 link icon opens its link in a new tab', pop.value)
    status, body = _api(run, 'viewer').call('GET', f"/csr/reports/{r2['id']}/file/")
    if status != 404 or body.get('detail') != 'Not found.':
        raise AssertionError(f'expected 404 Not found., got {status} {body}')
    run.step('API file GET on a report with no upload: 404 "Not found."')


@auto('S-133')
def reports_load_failure(run):
    page = _page(run, 'viewer')
    _fulfil(page, lambda r: r.method == 'GET' and re.search(r'/api/csr/reports/(\?|$)', r.url),
            {'detail': 'E2E reports are down.'}, status=500)
    page.goto(FE + '/csr/reports')
    alert = page.locator('.MuiAlert-standardError')
    expect(alert).to_contain_text('E2E reports are down.')
    alert.get_by_role('button', name='Retry').wait_for()
    expect(page.locator('.gate')).to_have_count(0)
    assert_no_text(page, 'No reports yet')
    run.step('error Alert with Retry; no gate figure and no "No reports yet"', page)


@auto('S-134')
def reports_empty(run):
    page = _page(run, 'viewer')
    _fulfil(page, lambda r: r.method == 'GET' and re.search(r'/api/csr/reports/(\?|$)', r.url), {'count': 0, 'results': []})
    page.goto(FE + '/csr/reports')
    expect(page.locator('.gate-n')).to_have_text('0')
    expect(page.locator('.gate-t')).to_have_text('reports are written but not yet released to the funder')
    wait_text(page, 'No reports yet')
    wait_text(page, 'A report is a document filed against a grant or one of its activities.')
    run.step('no reports (served empty): gate 0 and "No reports yet"', page)


def _reports_tab(run, grant, role='editor'):
    page = _page(run, role, path=f"/csr/{grant['id']}")
    page.get_by_role('tab', name=re.compile(r'^Reports')).click()
    return page


@auto('S-135')
def new_report_form(run):
    g = _grant(run)
    acts = [_activity(run, g, unique(f'E2E S135 act {i}'))['title'] for i in (1, 2)]
    _activity(run, _grant(run), unique('E2E S135 elsewhere'))
    qtype = unique('Quarterly')
    _report(run, _grant(run), unique('E2E S135 typed'), reportType=qtype)
    page = _reports_tab(run, g)
    page.get_by_role('button', name='Add Report').click()
    _url(page, re.escape(f"/csr/reports/new?project={g['id']}"))
    _h1(page, 'New Report')
    page.get_by_role('heading', name='The report').wait_for()
    wait_text(page, 'Name it, give its type, and attach the document.')
    order = ['Report Name *', 'Report Type', 'Attach *', 'Upload a file', 'or paste a link',
             'Date shown to funder (optional)', 'Show to funder', 'More', 'Activity (optional)']
    dom = page.evaluate("""() => [...document.querySelectorAll('form.pform label, form.pform legend, form.pform summary')]
        .map(e => e.textContent.replace(/\\s+/g, ' ').trim())""")
    if [x for x in dom if x in order] != order:
        raise AssertionError(f'field order {dom}')
    expect(page.locator('#r-title-help')).to_have_text('What this report is.')
    expect(page.locator('#r-type-help')).to_have_text('Optional. Types already used on other reports are suggested.')
    expect(page.locator(f'#r-type-used option[value="{qtype}"]')).to_have_count(1)
    expect(page.locator('#r-file-help')).to_have_text('PDF, image, Word, Excel or PowerPoint, up to 15 MB.')
    expect(page.locator('#r-attach-help')).to_have_text('A file or a link, either is enough')
    expect(page.get_by_label('Show to funder')).to_be_checked()
    expect(page.locator('#r-visible-help')).to_have_text('The funder sees this title on their portal.')
    expect(page.locator('details.pform-more')).not_to_have_attribute('open', re.compile('.*'))
    expect(page.locator('#r-activity option')).to_have_count(1 + len(acts))
    opts = page.locator('#r-activity option').all_text_contents()
    if opts[0] != '— None —' or sorted(opts[1:]) != sorted(acts):
        raise AssertionError(f'activity options {opts}')
    expect(page.locator('.pform-actions p.pform-help')).to_have_text('Visible to funder')
    run.step('New Report: fields in order with their help, type suggestions, More closed with this grant\'s '
             'activities, "Visible to funder" beside Save', page)


@auto('S-136')
def report_required_fields(run):
    g = _grant(run)
    page = _page(run, 'editor', path=f"/csr/reports/new?project={g['id']}")
    posts = _track(page, 'POST', '/csr/reports/')
    page.get_by_role('button', name='Save').click()
    expect(page.locator('#r-title-help')).to_have_text('Required')
    expect(page.locator('#r-attach-help')).to_have_text('Upload the report, or paste a Drive link.')
    page.wait_for_timeout(500)
    if posts:
        raise AssertionError('a request was sent')
    run.step('"Required" and "Upload the report, or paste a Drive link."; nothing sent', page)


def _gate(run):
    page = _page(run, 'editor', path='/csr/reports')
    page.locator('.gate-n').wait_for()
    return int(page.locator('.gate-n').inner_text())


@auto('S-137')
def report_link_only(run):
    g = _grant(run)
    name = unique('Q3 report')
    before = _gate(run)
    page = _page(run, 'editor', path=f"/csr/reports/new?project={g['id']}")
    page.locator('#r-title').fill(name)
    page.locator('#r-type').fill('Quarterly')
    page.locator('#r-url').fill('https://drive.google.com/x')
    page.get_by_label('Show to funder').uncheck()
    expect(page.locator('.pform-actions p.pform-help')).to_have_text('Not visible to funder')
    run.step('unticked: "Not visible to funder" beside Save', page)
    with page.expect_request(lambda r: r.method == 'POST' and re.search(r'/api/csr/reports/$', r.url)) as req:
        page.get_by_role('button', name='Save').click()
    if 'application/json' not in (req.value.headers.get('content-type') or ''):
        raise AssertionError('the save was not a JSON POST')
    _url(page, f"/csr/{g['id']}")
    _toast(page, 'Report filed.')
    _tab_selected(page, 'Reports')
    run.step('back on the grant Reports tab with "Report filed."', page)
    lst = _reports_page(run, 'editor', grant=g)
    expect(lst.locator('.lrow .t1')).to_have_text([f'{name} (Quarterly)'])
    expect(lst.locator('.lrow .pill')).to_have_text(['Not visible'])
    after = int(lst.locator('.gate-n').inner_text())
    if after < before + 1:
        raise AssertionError(f'gate {before} -> {after}')
    run.step(f'/csr/reports lists "{name} (Quarterly)" Not visible; gate {before} -> {after}', lst)


@auto('S-138')
def report_link_must_be_http(run):
    g = _grant(run)
    page = _page(run, 'editor', path=f"/csr/reports/new?project={g['id']}")
    page.locator('#r-title').fill('X')
    page.locator('#r-url').fill('drive.google.com/x')
    page.get_by_role('button', name='Save').click()
    expect(page.locator('p.pform-error')).to_have_text('fileUrl: Enter a valid http:// or https:// link.')
    _url(page, re.escape(f"/csr/reports/new?project={g['id']}"))
    run.step('server refusal shown; page stays', page)


@auto('S-139')
def report_file_only(run):
    g = _grant(run)
    name = unique('Annual')
    fname = 'e2e-annual.pdf'
    page = _page(run, 'editor', path=f"/csr/reports/new?project={g['id']}")
    page.locator('#r-title').fill(name)
    page.set_input_files('#r-file', files=[{'name': fname, 'mimeType': 'application/pdf', 'buffer': PDF}])
    expect(page.locator('#r-file-help')).to_have_text(f'{fname} ({len(PDF)} B) will be uploaded on save.')
    page.get_by_role('button', name='Clear chosen file').wait_for()
    run.step('chosen file named with its size, "Clear chosen file"', page)
    sent = _track(page, 'POST', '/csr/reports/')
    page.get_by_role('button', name='Save').click()
    _toast(page, 'Report filed.')
    if len(sent) != 1 or 'multipart/form-data' not in (sent[0].headers.get('content-type') or ''):
        raise AssertionError(f'{len(sent)} POSTs; content-type {[s.headers.get("content-type") for s in sent]}')
    run.step('one multipart request; "Report filed."', page)
    lst = _reports_page(run, 'editor', grant=g)
    lst.get_by_role('button', name=f'Download uploaded file {fname}').wait_for()
    run.step('the Reports row shows the download icon', lst)


@auto('S-140')
def report_file_refused_client_side(run):
    g = _grant(run)
    page = _page(run, 'editor', path=f"/csr/reports/new?project={g['id']}")
    page.locator('#r-title').fill(unique('E2E S140'))
    posts = _track(page, 'POST', '/csr/reports/')
    page.set_input_files('#r-file', files=[{'name': 'big.pdf', 'mimeType': 'application/pdf',
                                            'buffer': PDF + b'0' * (16 * 1024 * 1024)}])
    expect(page.locator('#r-file-help')).to_have_text('The file is larger than 15 MB.')
    page.get_by_role('button', name='Save').click()
    page.wait_for_timeout(500)
    run.step('16 MB PDF: "The file is larger than 15 MB."', page)
    page.set_input_files('#r-file', files=[{'name': 'bundle.zip', 'mimeType': 'application/zip', 'buffer': b'PK\x03\x04x'}])
    expect(page.locator('#r-file-help')).to_have_text(
        'Upload a PDF, image (PNG, JPG, WEBP), Word, Excel or PowerPoint file.')
    page.get_by_role('button', name='Save').click()
    page.wait_for_timeout(500)
    if posts:
        raise AssertionError('a save was sent with a refused file')
    run.step('.zip: type message; Save blocked for both', page)
    page.set_input_files('#r-file', files=[{'name': 'fake.pdf', 'mimeType': 'application/pdf', 'buffer': b'not a pdf'}])
    page.get_by_role('button', name='Save').click()
    expect(page.locator('p.pform-error')).to_have_text('Nothing was saved. The file does not match its .pdf extension.')
    run.step('bytes that do not match .pdf: "Nothing was saved. The file does not match..."', page)


@auto('S-141')
def edit_report_stored_file(run):
    g = _grant(run)
    fname = 'e2e-s141.pdf'
    r = _report_with_file(run, g, unique('E2E S141 report'), (fname, PDF, 'application/pdf'))
    page = _page(run, 'editor', path=f"/csr/reports/{r['id']}/edit")
    expect(page.locator('.pform-attach-file')).to_have_text(f'{fname} ({len(PDF)} B)')
    for b in ('Download', 'Replace', 'Remove'):
        page.get_by_role('button', name=b, exact=True).wait_for()
    run.step('stored file with Download, Replace, Remove', page)
    page.get_by_role('button', name='Remove', exact=True).click()
    wait_text(page, f'{fname} will be removed on save.')
    page.get_by_role('button', name='Save').click()
    expect(page.locator('#r-attach-help')).to_have_text('Upload the report, or paste a Drive link.')
    run.step('Remove then Save refused: no file and no link', page)
    page.get_by_role('button', name='Keep current file').click()
    expect(page.locator('.pform-attach-file')).to_have_text(f'{fname} ({len(PDF)} B)')
    run.step('"Keep current file" restores it', page)
    page.get_by_role('button', name='Replace', exact=True).click()
    page.set_input_files('#r-file', files=[{'name': 'e2e-s141-new.pdf', 'mimeType': 'application/pdf', 'buffer': PDF + b'%2'}])
    with page.expect_request(lambda q: q.method == 'PUT' and f"/csr/reports/{r['id']}/" in q.url) as req:
        page.get_by_role('button', name='Save').click()
    if 'multipart/form-data' not in (req.value.headers.get('content-type') or ''):
        raise AssertionError('Replace did not send a multipart PUT')
    _toast(page, 'Report updated.')
    if expect_ok(_api(run).call('GET', f"/csr/reports/{r['id']}/"), 200)['uploadedFileName'] != 'e2e-s141-new.pdf':
        raise AssertionError('the new file was not stored')
    run.step('Replace and Save: multipart PUT, "Report updated.", new file stored', page)


@auto('S-142')
def report_form_no_grant_not_found(run):
    page = _page(run, 'editor', path='/csr/reports/new')
    page.get_by_role('heading', name='No grant selected').wait_for()
    wait_text(page, "A report has to belong to a grant. Open it from the grant's Reports tab.")
    run.step('/csr/reports/new: "No grant selected"', page)
    page.goto(FE + '/csr/reports/999999/edit')
    page.get_by_role('heading', name='Report not found').wait_for()
    expect(page.locator('.pform-state-bad p')).to_have_text(re.compile(
        r'No report could be loaded for reference 999999\.\s+It may have been\s+deleted, or you may not have access to it\.'))
    run.step('/csr/reports/999999/edit: "Report not found"', page)


# ======================================================== G. Branding and Admin link

def _funder_grant(run, tag):
    funder = unique(f'E2E {tag} Trust')
    fid = _cfg(run, 'csr_funder', funder)
    grant = _grant(run, funderId=fid)
    return grant, funder


def _branding_page(run, role='admin'):
    page = _page(run, role, path='/csr/branding')
    page.get_by_role('heading', name='Client Portal Branding').wait_for()
    page.locator('.twrap, .panel').first.wait_for()
    return page


def _open_new(page, grant=None):
    page.get_by_role('button', name='New', exact=True).click()
    dlg = page.get_by_role('dialog')
    expect(dlg.locator('h2')).to_have_text('New Branding')
    if grant:
        dlg.get_by_role('combobox', name='Project').click()
        page.get_by_role('option', name=grant['name'], exact=True).click()
    return dlg


def _field(dlg, label):
    return dlg.get_by_label(label, exact=True)


def _helper(dlg, label):
    fid = _field(dlg, label).get_attribute('aria-describedby')
    return dlg.locator(f'[id="{fid}"]')


def _branding_for(run, grant, slug):
    return expect_ok(_api(run).call('POST', '/csr/branding/', {'projectId': grant['id'], 'slug': slug, 'isActive': True}), 201)


@auto('S-143')
def branding_page(run):
    main = expect_ok(_api(run).call('GET', f"/csr/projects/{run.seed['grants']['main']}/"), 200)
    rows = [b for b in _rows(run, '/csr/branding/') if b['projectId'] == main['id']]
    if not rows:
        raise AssertionError('the main grant has no branding row')
    f, slug = rows[0]['displayName'], rows[0]['slug']
    for role in ('admin', 'super'):
        page = _page(run, role, path='/csr')
        page.locator('a[href="/csr/branding"]').click()
        _url(page, '/csr/branding')
        _h1(page, 'Branding')
        page.get_by_role('heading', name='Client Portal Branding').wait_for()
        wait_text(page, re.compile(r"White-label a funder.s portal — logo, colours and login image,\s+per grant\. "
                                   r"The funder reaches their branded login at\s+/client/<slug>/login\."))
        page.get_by_role('button', name='Admin Settings').wait_for()
        page.get_by_role('button', name='New', exact=True).wait_for()
        row = page.locator('.setrow').filter(has_text=f'/client/{slug}/login')
        expect(row.locator('.setrow-n')).to_have_text(f)
        row.get_by_role('button', name=f'Edit branding {f}').wait_for()
        row.get_by_role('button', name=f'Delete branding {f}').wait_for()
        run.step(f'{role}: Branding page, header, buttons, row "{f}" /client/{slug}/login with its icons', page)
        expect_ok(_api(run, role).call('GET', '/csr/branding/'), 200)
    run.step('GET /csr/branding/ 200 for both')


@auto('S-144')
def admin_settings_link(run):
    page = _branding_page(run)
    page.get_by_role('button', name='Admin Settings').click()
    _url(page, '/admin')
    page.get_by_text('Admin Settings', exact=True).first.wait_for()
    _h1(page, 'Admin')
    run.step('/admin in the TTA layout with "Admin Settings"', page)


@auto('S-145')
def new_branding_validation(run):
    page = _branding_page(run)
    dlg = _open_new(page)
    dlg.get_by_role('button', name='Save').click()
    wait_text(dlg, 'Pick a project')
    expect(_helper(dlg, 'Slug (URL key)')).to_have_text('Required')
    run.step('"New Branding": "Pick a project" and "Required"', page)
    status, body = _api(run, 'admin').call('POST', '/csr/branding/', {})
    if status != 400 or 'projectId' not in body or 'slug' not in body:
        raise AssertionError(f'API without project and slug: {status} {body}')
    run.step('API without projectId and slug: 400 naming both')


@auto('S-146')
def new_branding_slug_and_funder(run):
    grant, funder = _funder_grant(run, 'S146 Acme')
    page = _branding_page(run)
    dlg = _open_new(page, grant)
    expect(_field(dlg, 'Funder name')).to_have_value(funder)
    expect(_field(dlg, 'Funder name')).to_have_attribute('readonly', '')
    expect(_helper(dlg, 'Funder name')).to_have_text(
        "The grant's funder. Renamed in Admin > CSR > Funder Organisations, by an admin.")
    slug = _suggest_slug(funder)
    expect(_field(dlg, 'Slug (URL key)')).to_have_value(slug)
    expect(_helper(dlg, 'Slug (URL key)')).to_have_text(
        f'Invitation link: /client/{slug}/login. It locks once the funder signs in.')
    run.step(f'Funder name "{funder}" read-only; slug suggested "{slug}" with the invitation line', page)


@auto('S-147')
def brand_colour_validation(run):
    grant, _ = _funder_grant(run, 'S147')
    page = _branding_page(run)
    dlg = _open_new(page, grant)
    colour = _field(dlg, 'Primary colour')
    for bad in ('blue', '#FFF'):
        colour.fill(bad)
        dlg.get_by_role('button', name='Save').click()
        expect(_helper(dlg, 'Primary colour')).to_have_text('Use a 6-digit hex colour, e.g. #2C6A4F.')
        run.step(f'"{bad}": hex error', page)
    colour.fill('#FFFF99')
    expect(_helper(dlg, 'Primary colour')).to_have_text(
        'Too light for text on white; the portal will use a darker shade of it for text.')
    run.step('"#FFFF99": too-light helper', page)
    colour.fill('2c6a4f')
    dlg.get_by_role('button', name='Save').click()
    _toast(page, 'Branding saved.')
    row = [b for b in _rows(run, '/csr/branding/') if b['projectId'] == grant['id']]
    if not row or row[0]['primaryColor'] != '#2C6A4F':
        raise AssertionError(f'saved colour: {row}')
    run.step('"2c6a4f" accepted and saved as #2C6A4F', page)
    _expect_400(_api(run, 'admin').call('PATCH', f"/csr/branding/{row[0]['id']}/", {'primaryColor': 'blue'}),
                'primaryColor', 'Enter a colour as #RRGGBB, for example #0B5FFF.')
    run.step('API bad colour: 400 "Enter a colour as #RRGGBB, for example #0B5FFF."')


@auto('S-148')
def logo_image_checks(run):
    grant, _ = _funder_grant(run, 'S148')
    page = _branding_page(run)
    dlg = _open_new(page, grant)
    logo = dlg.get_by_label('Logo file')
    logo_box = dlg.locator('.bimg').filter(has=page.locator('.bimg-l', has_text=_exact('Logo')))
    logo.set_input_files(files=[{'name': 'mark.svg', 'mimeType': 'image/svg+xml', 'buffer': b'<svg xmlns="http://www.w3.org/2000/svg"/>'}])
    expect(logo_box.get_by_role('alert')).to_have_text('Upload a PNG, JPG or WEBP image.')
    run.step('SVG refused', page)
    logo.set_input_files(files=[{'name': 'huge.png', 'mimeType': 'image/png', 'buffer': _png(4, 4) + b'0' * (2 * 1024 * 1024)}])
    expect(logo_box.get_by_role('alert')).to_have_text('The logo is larger than 1 MB. Export a smaller version.')
    run.step('2 MB PNG refused', page)
    logo.set_input_files(files=[{'name': 'acme-logo.png', 'mimeType': 'image/png', 'buffer': _png(400, 200, (40, 40, 360, 160))}])
    expect(logo_box.locator('.bimg-n')).to_have_text(re.compile(r'^acme-logo\.png, \d+ KB, uploaded when you save$'))
    expect(logo_box.locator('.bimg-ok')).to_have_text('Empty edges were trimmed.')
    logo_box.get_by_role('button', name='Remove').wait_for()
    expect(dlg.locator('section[aria-label="Preview"] img').first).to_have_attribute('src', re.compile('^blob:'))
    run.step('valid PNG: name, size, trimmed note, Remove; Preview shows it', page)
    b = _branding_for(run, grant, unique('s148').replace(' ', '-'))
    for fname, data, ctype, msg in (
            ('mark.svg', b'<svg/>', 'image/svg+xml', 'Upload a PNG, JPG or WEBP image.'),
            ('huge.png', _png(4, 4) + b'0' * (2 * 1024 * 1024), 'image/png',
             'The logo is larger than 1 MB. Export a smaller version.')):
        status, body = _multipart(run, 'POST', f"/csr/branding/{b['id']}/image/logo/", files={'file': (fname, data, ctype)},
                                  role='admin')
        if status != 400 or body.get('detail') != msg:
            raise AssertionError(f'{fname}: {status} {body}')
    run.step('server refuses the SVG and the 2 MB PNG with the same messages')


@auto('S-149')
def save_branding(run):
    grant, funder = _funder_grant(run, 'S149')
    page = _branding_page(run)
    dlg = _open_new(page, grant)
    _field(dlg, 'Primary colour').fill('#1F4E79')
    _field(dlg, 'Secondary colour').fill('#22C55E')
    dlg.get_by_role('combobox', name='Status').click()
    page.get_by_role('option', name='Active', exact=True).click()
    slug = _field(dlg, 'Slug (URL key)').input_value()
    dlg.get_by_role('button', name='Save').click()
    _toast(page, 'Branding saved.')
    expect(page.get_by_role('dialog')).to_have_count(0)
    row = page.locator('.setrow').filter(has_text=f'/client/{slug}/login')
    expect(row.locator('.setrow-n')).to_have_text(funder)
    run.step('"Branding saved.", dialog closed, new row listed', page)


@auto('S-150')
def unsafe_image_url(run):
    grant, _ = _funder_grant(run, 'S150')
    page = _branding_page(run)
    dlg = _open_new(page, grant)
    _field(dlg, 'Logo URL').fill('javascript:alert(1)')
    dlg.get_by_role('button', name='Save').click()
    expect(page.locator('.MuiSnackbar-root .MuiAlert-standardError, .MuiSnackbar-root .MuiAlert-filledError').first) \
        .to_have_text('logoUrl: Enter a valid http:// or https:// link.')
    run.step('toast "logoUrl: Enter a valid http:// or https:// link."', page)


@auto('S-151')
def slug_locked_after_sign_in(run):
    grant, funder = _funder_grant(run, 'S151')
    email = f"s151-{int(time.time() * 1000)}@e2e.test"
    client = expect_ok(_api(run).call('POST', '/csr/clients/', {
        'projectId': grant['id'], 'email': email, 'password': 'E2e-Pass-2026', 'firstName': 'S151', 'lastName': 'Funder',
    }), 201)['clientUser']
    django_shell(run.seed, "from django.contrib.auth import get_user_model\nfrom django.utils import timezone\n"
                           f"get_user_model().objects.filter(email={email!r}).update(last_login=timezone.now())\n")
    page = _branding_page(run)
    page.get_by_role('button', name=f'Edit branding {funder}').click()
    dlg = page.get_by_role('dialog')
    slug_box = _field(dlg, 'Slug (URL key)')
    expect(slug_box).to_be_disabled()
    slug = slug_box.input_value()
    expect(_helper(dlg, 'Slug (URL key)')).to_have_text(f'Locked: a funder has already signed in at /client/{slug}/login.')
    run.step('funder has signed in (last_login set): slug disabled with the Locked helper', page)
    b = [r for r in _rows(run, '/csr/branding/') if r['projectId'] == grant['id']][0]
    _expect_400(_api(run, 'admin').call('PATCH', f"/csr/branding/{b['id']}/", {'slug': slug + '-x'}),
                'slug', 'A funder has already signed in through this link, so it can no longer change.')
    run.step('API slug change: 400')
    grant2, funder2 = _funder_grant(run, 'S151 real')
    email2 = f"s151r-{int(time.time() * 1000)}@e2e.test"
    c2 = expect_ok(_api(run).call('POST', '/csr/clients/', {
        'projectId': grant2['id'], 'email': email2, 'password': 'E2e-Pass-2026', 'firstName': 'S151', 'lastName': 'Real',
    }), 201)['clientUser']
    portal = _page(run)
    portal.goto(FE + c2['portalPath'])
    portal.get_by_placeholder('Email address').fill(email2)
    portal.get_by_placeholder('Password').fill('E2e-Pass-2026')
    for _ in range(6):
        with portal.expect_response(lambda r: '/auth/login/' in r.url and r.request.method == 'POST') as login:
            portal.get_by_role('button', name='Sign In').click()
        if login.value.status != 500 or 'OperationalError' not in login.value.text():
            break
        portal.wait_for_timeout(1000)
    portal.wait_for_url(lambda url: '/login' not in url, timeout=20000)
    run.step('a second funder signs in through their portal for real', portal)
    b2 = [r for r in _rows(run, '/csr/branding/') if r['projectId'] == grant2['id']][0]
    if not b2['slugLocked']:
        raise AssertionError(f'after a real portal sign-in the slug is not locked (slugLocked false for {funder2}); '
                             f'client {client["id"]}')
    run.step('a real sign-in locks the slug')


@auto('S-152')
def inactive_and_delete_branding(run):
    grant, funder = _funder_grant(run, 'S152')
    _branding_for(run, grant, unique('s152').replace(' ', '-'))
    page = _branding_page(run)
    page.get_by_role('button', name=f'Edit branding {funder}').click()
    dlg = page.get_by_role('dialog')
    dlg.get_by_role('combobox', name='Status').click()
    page.get_by_role('option', name='Inactive', exact=True).click()
    dlg.get_by_role('button', name='Save').click()
    _toast(page, 'Branding saved.')
    row = page.locator('.setrow').filter(has=page.locator('.setrow-n', has_text=_exact(funder)))
    expect(row.locator('.pill')).to_have_text('Inactive')
    run.step('Inactive pill after saving', page)
    row.get_by_role('button', name=f'Delete branding {funder}').click()
    cd = page.get_by_role('dialog')
    expect(cd.locator('#confirm-dialog-title')).to_have_text('Delete branding')
    expect(cd).to_contain_text(f'Delete branding "{funder}"?')
    cd.get_by_role('button', name='Delete').click()
    _toast(page, 'Branding deleted.')
    expect(row).to_have_count(0)
    run.step('"Branding deleted." and the row is gone', page)


@auto('S-153')
def rep_refused_branding(run):
    page = _page(run, 'editor_tta', path='/csr')
    page.locator('a[href="/csr/partners"]').wait_for()
    expect(page.locator('a[href="/csr/branding"]')).to_have_count(0)
    run.step('REP rail has no Branding item', page)
    page.goto(FE + '/csr/branding')
    _url(page, '/unauthorized')
    run.step('/csr/branding goes to /unauthorized', page)
    _expect_403(_api(run, 'editor_tta').call('GET', '/csr/branding/'), 'Admins only.')
    run.step('API GET 403 "Admins only."')


@auto('S-154')
def admin_csr_lists(run):
    stamp = unique('S154').split(' ')[1]
    sports, sport = f'Sports {stamp}', f'Sport {stamp}'
    old_funder = f'E2E S154 Funder {stamp}'
    _cfg(run, 'csr_funder', old_funder)
    page = _admin_csr(run, 'super')
    types = _panel(page, 'CSR Partner Types')
    types.get_by_placeholder('Option name').last.fill(sports)
    with page.expect_response(lambda r: '/config/bulk/' in r.url and r.request.method == 'POST'):
        types.get_by_role('button', name='Add', exact=True).click()
    types.get_by_placeholder('Filter by name').fill(stamp)
    expect(_option_row(page, types, sports)).to_be_visible()
    form = _page(run, 'super', path='/csr/partners/new')
    form.get_by_role('checkbox', name=sports, exact=True).wait_for()
    run.step('added partner type is offered on /csr/partners/new', form)
    _option_row(page, types, sports).get_by_role('button', name='Edit').click()
    types.get_by_placeholder('Option name').first.fill(sport)
    types.get_by_role('button', name='Save').click()
    expect(page.locator('.MuiAlert-standardSuccess')).to_have_text(
        re.compile(rf'^Renamed partner category "{re.escape(sports)}" to "{re.escape(sport)}"\. Updated \d+ vendor\(s\)\.$'))
    run.step('partner-type rename message', page)
    funders = _panel(page, 'Funder Organisations')
    funders.get_by_placeholder('Filter by name').fill(stamp)
    _option_row(page, funders, old_funder).get_by_role('button', name='Edit').click()
    new_funder = f'E2E S154 Renamed Funder {stamp}'
    funders.get_by_placeholder('Option name').first.fill(new_funder)
    funders.get_by_role('button', name='Save').click()
    expect(page.locator('.MuiAlert-standardSuccess')).to_have_text(
        f'Renamed funder "{old_funder}" to "{new_funder}". Every CSR grant using it follows automatically.')
    run.step('funder rename message', page)
    admin = _admin_csr(run, 'admin')
    t2 = _panel(admin, 'CSR Partner Types')
    t2.get_by_placeholder('Option name').last.fill(f'Nope {stamp}')
    with admin.expect_response(lambda r: '/config/bulk/' in r.url and r.request.method == 'POST') as resp:
        t2.get_by_role('button', name='Add', exact=True).click()
    if resp.value.status != 403:
        raise AssertionError(f'ADMIN without config edit got {resp.value.status}')
    expect(admin.locator('.MuiAlert-standardError')).to_have_text(
        'Failed to save — the change was not saved. Check your connection and try again.')
    run.step('ADMIN without the config grant: 403 behind "Failed to save..."', admin)


# ================================================================ 12 Dec 2026 rulings

def _shell(run, code):
    out = _unlocked(lambda: django_shell(run.seed, code))
    m = re.search(r'RESULT=(.*)', out)
    if not m:
        raise AssertionError(f'django shell gave no RESULT: {out[-500:]}')
    return m.group(1).strip()


@auto('S-156')
def programmes_writes_need_csr_edit(run):
    from .auto_grants_2 import ensure_user
    cfg = ensure_user(run, 'cfgcsrview', 'CSR_OPS', [('config', True), ('csr', False)])
    programme = unique('E2E S156 Programme')
    body = {'items': [{'category': 'training_programme', 'value': programme}]}
    _expect_403(_api(run, cfg).call('POST', '/config/bulk/', body), MODULE_MSG)
    left = _rows(run, '/config/?category=training_programme')
    if any(o.get('value') == programme for o in left):
        raise AssertionError('the refused programme was written')
    run.step('config edit + csr view: a training_programme write is 403 module msg; nothing written')
    other = expect_ok(_api(run, cfg).call('POST', '/config/bulk/', {
        'items': [{'category': 'partner_category', 'value': unique('E2E S156 Type')}]}), 201)
    _retire_cfg(run, (other['created'] or other['reactivated'])[0]['id'])
    run.step('the same user writes partner_category: 201 (config still rules other lists)')
    made = expect_ok(_api(run, 'editor').call('POST', '/config/bulk/', body), 201)
    _retire_cfg(run, (made['created'] or made['reactivated'])[0]['id'])
    run.step('a CSR editor with no config grant writes the programme: 201')


@auto('S-157')
def activity_type_names_unique(run):
    msg = 'An activity type with this name already exists.'
    a = _api(run, 'admin')
    name = unique('E2E Kind')
    t = expect_ok(a.call('POST', '/csr/activity-types/', {'name': name}), 201)
    _expect_400(a.call('POST', '/csr/activity-types/', {'name': name.lower()}), 'name', msg)
    run.step('POST the same name in lower case: 400 on name')
    u = expect_ok(a.call('POST', '/csr/activity-types/', {'name': unique('E2E Kind U')}), 201)
    _expect_400(a.call('PUT', f"/csr/activity-types/{u['id']}/", {'name': name.upper(), 'isMaster': False}), 'name', msg)
    if expect_ok(a.call('GET', f"/csr/activity-types/{u['id']}/"), 200)['name'] != u['name']:
        raise AssertionError('the refused rename changed U')
    run.step('PUT another type onto it in upper case: 400 on name; U unchanged')
    renamed = expect_ok(a.call('PUT', f"/csr/activity-types/{t['id']}/", {'name': name.lower(), 'isMaster': False}), 200)
    if renamed['name'] != name.lower():
        raise AssertionError(f'own-name case change stored {renamed}')
    run.step("a type may change the case of its own name: 200")
    for row in (t, u):
        expect_ok(a.call('DELETE', f"/csr/activity-types/{row['id']}/"), 204)


@auto('S-158')
def report_needs_name_and_file_or_link(run):
    g = _grant(run)
    a = _api(run, 'editor')
    link = 'https://docs.e2e.test/s158.pdf'
    base = {'projectId': g['id'], 'reportType': '', 'visibleToClient': True}
    _expect_400(a.call('POST', '/csr/reports/', dict(base, title='', fileUrl=link)), 'title', 'Required')
    run.step('no name: 400 title "Required"')
    _expect_400(a.call('POST', '/csr/reports/', dict(base, title=unique('E2E S158 R'), fileUrl='')),
                'fileUrl', 'Upload the report, or paste a Drive link.')
    run.step('no file and no link: 400 fileUrl "Upload the report, or paste a Drive link."')
    if _rows(run, f"/csr/reports/?project={g['id']}"):
        raise AssertionError('a refused report was stored')
    r = _report_with_file(run, g, unique('E2E S158 R2'), ('e2e-s158.pdf', PDF, 'application/pdf'), role='editor')
    if not r.get('hasFile'):
        raise AssertionError(f'the multipart create kept no file: {r}')
    run.step('multipart create with the file: 201 with the file')
    old = _shell(run, f"""
from csr.models import CSRReport
r = CSRReport.objects.create(project_id={g['id']}, title='E2E S158 older', file_url='', visible_to_client=True)
print('RESULT=%d' % r.id)
""")
    got = expect_ok(a.call('PATCH', f'/csr/reports/{old}/', {'visibleToClient': False}), 200)
    if got.get('visibleToClient') is not False:
        raise AssertionError(f'PATCH answered {got}')
    run.step('an older report with neither: a PATCH that does not touch them is 200')


@auto('S-159')
def links_must_belong_to_the_grant(run):
    g = _grant(run)
    h = _grant(run)
    ah = _activity(run, h, unique('E2E S159 H activity'))
    a = _api(run, 'editor')
    body = {'projectId': g['id'], 'activityTypeId': run.seed['ids']['type_trial'], 'title': unique('E2E S159 trial'),
            'date': '2026-11-01', 'status': 'Completed', 'trialCityId': run.seed['cities']['jaipur'],
            'deliveryMode': 'Self', 'linkedTrialId': run.seed['trials']['other']}
    _expect_400(a.call('POST', '/csr/activities/', body), 'linkedTrialId', "That trial isn't one of this grant's trials.")
    run.step("a trial of another season: 400 linkedTrialId")
    _expect_400(a.call('POST', '/csr/reports/', {
        'projectId': g['id'], 'title': unique('E2E S159 report'), 'fileUrl': 'https://docs.e2e.test/s159.pdf',
        'activityId': ah['id'], 'visibleToClient': True}),
        'activityId', "That activity isn't one of this grant's activities.")
    run.step("another grant's activity on a report: 400 activityId")
    expect_ok(a.call('POST', '/csr/activities/', dict(body, linkedTrialId=run.seed['trials']['a'])), 201)
    run.step("the grant's own trial: 201")


@auto('S-161')
def partner_counts_skip_deleted_grants(run):
    p = _partner(run, unique('E2E S161 Partner'), [unique('E2E S161 Type')])
    g = _grant(run)
    _activity(run, g, unique('E2E S161 activity'), partner_vn=p['vn'])

    def counts():
        one = expect_ok(_api(run, 'editor').call('GET', f"/csr/partner-records/{p['id']}/"), 200)['activityCount']
        row = [r for r in _rows(run, '/csr/partner-records/', 'editor') if r['id'] == p['id']]
        return one, (row[0]['activityCount'] if row else None)
    if counts() != (1, 1):
        raise AssertionError(f'before the delete {counts()}')
    run.step('activityCount 1 on the record and in the list')
    expect_ok(_api(run).call('DELETE', f"/csr/projects/{g['id']}/"), 204)
    if counts() != (0, 0):
        raise AssertionError(f'after the delete {counts()}')
    run.step('after the grant is deleted: activityCount 0 in both')
