"""Browser side of the run: one Chromium, one context per role, a live-site guard.

Every request is recorded. Any request to a production host is aborted and
fails the run, so a misconfigured frontend can never write to live. A request to
a local port that is not this run's own (another run's servers) fails it too.
"""

import re
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

from . import ports

FE = ports.FE
API = ports.API
LOCAL_HOSTS = {'localhost', '127.0.0.1', '::1', '0.0.0.0'}
LIVE_HOST = re.compile(r'indiakhelofootball\.com', re.I)


class LiveRequestBlocked(AssertionError):
    pass


class Browser:
    def __init__(self, run_dir: Path, headed=False):
        self.run_dir = run_dir
        self.state_dir = run_dir / 'auth'
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.live_hits = []
        self.api_hosts = set()
        self.foreign_local = []
        self.own_ports = {ports.BE_PORT, ports.FE_PORT}
        self.api_host = API.split('/api')[0]
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=not headed)

    def _guard(self, route):
        self.live_hits.append(route.request.url)
        route.abort()

    def context(self, viewport=(1400, 900), storage_state=None):
        ctx = self._browser.new_context(
            viewport={'width': viewport[0], 'height': viewport[1]},
            storage_state=storage_state,
            accept_downloads=True,
        )
        ctx.route(lambda url: bool(LIVE_HOST.search(url)), self._guard)
        ctx.on('request', self._note)
        ctx.set_default_timeout(15000)
        return ctx

    def _note(self, req):
        url = req.url
        if '/api/' in url:
            self.api_hosts.add(url.split('/api/')[0])
        try:
            parts = urlsplit(url)
            port = parts.port or {'http': 80, 'https': 443, 'ws': 80, 'wss': 443}.get(parts.scheme)
        except ValueError:
            return
        if parts.hostname in LOCAL_HOSTS and port not in self.own_ports:
            self.foreign_local.append(url)

    def staff_state(self, email, password):
        """Log a staff user in once and reuse the stored tokens."""
        path = self.state_dir / f'{email}.json'
        if path.exists():
            return str(path)
        ctx = self.context()
        page = ctx.new_page()
        page.goto(FE + '/login')
        page.get_by_label('Email Address').fill(email)
        page.locator('input[type=password]').fill(password)
        page.locator('button[type=submit]').click()
        page.wait_for_url(lambda u: '/login' not in u, timeout=20000)
        page.wait_for_timeout(800)
        ctx.storage_state(path=str(path))
        ctx.close()
        return str(path)

    def close(self):
        try:
            self._browser.close()
        finally:
            self._pw.stop()

    def check_isolation(self):
        bad = [h for h in self.api_hosts if h != self.api_host]
        if self.live_hits or bad or self.foreign_local:
            raise LiveRequestBlocked(
                f'Requests left the local stack: live={self.live_hits[:5]} api_hosts={sorted(self.api_hosts)} '
                f'other_local_ports={self.foreign_local[:5]} (own ports {sorted(self.own_ports)})'
            )
