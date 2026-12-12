"""Shared helpers for automated cases.

Rule for every case: do not change the seeded records other cases read
(seed.json). A case that needs to change something creates its own record
first, named with unique(), and works on that.
"""

import itertools
import re
import time

from harness.browser import FE
from harness.stack import django_shell  # noqa: F401  (re-exported for cases)

_n = itertools.count(1)
_stamp = time.strftime('%H%M%S')


def unique(prefix):
    return f'{prefix} {_stamp}-{next(_n)}'


def expect_ok(status_body, *codes):
    status, body = status_body
    if status not in codes:
        raise AssertionError(f'expected {codes}, got {status}: {str(body)[:400]}')
    return body


def new_grant(run, name=None, funder='alpha', cities=('jaipur',), as_role='super', **extra):
    """Create a fresh Active grant through the API (super admin by default)."""
    seed = run.seed
    api = run.api(as_role)
    body = {
        'name': name or unique('E2E Grant'),
        'funderId': seed['ids'][f'funder_{funder}'],
        'sanctionedAmount': '300000',
        'projectRefId': seed['ids']['project'],
        'season': 'Season 5',
        'financialYear': '2026-27',
        'startDate': '2026-04-01',
        'endDate': '2027-03-31',
        'cityIds': [seed['cities'][c] for c in cities],
    }
    body.update(extra)
    return expect_ok(api.call('POST', '/csr/projects/', body), 201)


def funder_page(run, who='funder_alpha', viewport=(1400, 900)):
    """Sign a funder in through their branded portal login and return the page."""
    u = run.user(who)
    page = run.page(viewport=viewport)
    page.goto(FE + u['portalPath'])
    page.get_by_placeholder('Email address').fill(u['email'])
    page.get_by_placeholder('Password').fill(u['password'])
    page.get_by_role('button', name='Sign In').click()
    page.wait_for_url(lambda url: '/login' not in url, timeout=20000)
    page.wait_for_load_state('networkidle')
    return page


def wait_text(page, text, timeout=15000):
    """Wait until visible text appears (exact substring or regex)."""
    target = re.compile(text) if isinstance(text, re.Pattern) else text
    page.get_by_text(target).first.wait_for(state='visible', timeout=timeout)


def assert_no_text(page, text):
    n = page.get_by_text(text).count()
    if n:
        raise AssertionError(f'did not expect to see {text!r} ({n} found)')
