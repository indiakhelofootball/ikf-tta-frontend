"""Case registry, per-case context, and the report.

A case is a function registered with @auto('G-01'). It receives a Run and
drives the browser through run.page(role). Each step that matters is recorded
with run.step(text) and a screenshot, so a failure shows the last good screen.
"""

import fnmatch
import html
import json
import time
import traceback
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from .browser import API, FE

AUTOMATED = {}


def auto(case_id):
    def wrap(fn):
        if case_id in AUTOMATED:
            raise ValueError(f'{case_id} registered twice')
        AUTOMATED[case_id] = fn
        return fn
    return wrap


class Skip(Exception):
    """Raised by a case that cannot run in this setup; reported, never counted as a pass."""


@dataclass
class Result:
    case_id: str
    title: str
    status: str = 'not run'
    seconds: float = 0.0
    steps: list = field(default_factory=list)
    error: str = ''


class Api:
    """Direct API calls, for server rules the screen cannot reach (e.g. a forced URL)."""

    def __init__(self, token=None):
        self.token = token

    @classmethod
    def login(cls, email, password):
        api = cls()
        status, body = api.call('POST', '/auth/login/', {'email': email, 'password': password})
        if status != 200:
            raise AssertionError(f'API login failed for {email}: {status} {body}')
        tok = body.get('token') or (body.get('tokens') or {}).get('access')
        return cls(tok)

    def call(self, method, path, data=None):
        url = API + path
        body = json.dumps(data).encode() if data is not None else None
        req = urllib.request.Request(url, data=body, method=method)
        req.add_header('Content-Type', 'application/json')
        if self.token:
            req.add_header('Authorization', f'Bearer {self.token}')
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


class Run:
    def __init__(self, browser, seed, shots_dir: Path, result: Result):
        self.browser = browser
        self.seed = seed
        self.shots_dir = shots_dir
        self.result = result
        self._contexts = []
        self._n = 0

    def user(self, role):
        return self.seed['users'][role]

    def page(self, role=None, viewport=(1400, 900), path=None):
        state = None
        if role:
            u = self.user(role)
            state = self.browser.staff_state(u['email'], u['password'])
        ctx = self.browser.context(viewport=viewport, storage_state=state)
        self._contexts.append(ctx)
        page = ctx.new_page()
        if path:
            page.goto(FE + path)
            page.wait_for_load_state('networkidle')
        return page

    def api(self, role=None):
        if role is None:
            return Api()
        u = self.user(role)
        return Api.login(u['email'], u['password'])

    def step(self, text, page=None):
        self._n += 1
        shot = ''
        if page is not None:
            page.wait_for_timeout(300)
            name = f'{self.result.case_id}_{self._n:02d}.png'
            page.screenshot(path=str(self.shots_dir / name), full_page=True)
            shot = name
        self.result.steps.append({'n': self._n, 'text': text, 'shot': shot})

    def close(self):
        for ctx in self._contexts:
            try:
                ctx.close()
            except Exception:  # noqa: BLE001
                pass


def run_cases(catalogue, browser, seed, run_dir: Path, only=None):
    shots = run_dir / 'shots'
    shots.mkdir(parents=True, exist_ok=True)
    results = []
    for case in catalogue:
        cid = case['id']
        if only and not any(fnmatch.fnmatchcase(cid, p) for p in only):
            continue
        res = Result(cid, case['title'])
        fn = AUTOMATED.get(cid)
        if fn is None:
            res.status = 'manual only'
            results.append(res)
            continue
        run = Run(browser, seed, shots, res)
        t0 = time.time()
        try:
            fn(run)
            res.status = 'pass'
        except Skip as e:
            res.status = 'skipped'
            res.error = str(e)
        except Exception as e:  # noqa: BLE001
            res.status = 'fail'
            res.error = f'{type(e).__name__}: {e}\n{traceback.format_exc(limit=4)}'
            try:
                for ctx in run._contexts[-1:]:
                    for p in ctx.pages[-1:]:
                        name = f'{cid}_FAIL.png'
                        p.screenshot(path=str(shots / name), full_page=True)
                        res.steps.append({'n': 99, 'text': 'screen at failure', 'shot': name})
            except Exception:  # noqa: BLE001
                pass
        finally:
            res.seconds = round(time.time() - t0, 1)
            run.close()
        print(f'{res.status.upper():12} {cid:8} {case["title"]}', flush=True)
        results.append(res)
    return results


def write_report(results, catalogue, run_dir: Path, meta: dict):
    by_id = {c['id']: c for c in catalogue}
    counts = {}
    for r in results:
        counts[r.status] = counts.get(r.status, 0) + 1
    (run_dir / 'results.json').write_text(
        json.dumps({'meta': meta, 'counts': counts, 'results': [r.__dict__ for r in results]}, indent=1),
        encoding='utf-8')

    rows = []
    for r in results:
        c = by_id[r.case_id]
        steps = ''.join(
            f'<li>{html.escape(s["text"])}'
            + (f' <a href="shots/{s["shot"]}" target="_blank">screenshot</a>' if s['shot'] else '')
            + '</li>' for s in r.steps)
        err = f'<pre>{html.escape(r.error)}</pre>' if r.error else ''
        rows.append(
            f'<tr class="{r.status.replace(" ", "-")}"><td>{r.case_id}</td><td>{html.escape(c["area"])}</td>'
            f'<td>{html.escape(r.title)}</td><td>{r.status}</td><td>{r.seconds}</td>'
            f'<td><ol>{steps}</ol>{err}</td></tr>')
    summary = ' · '.join(f'{k}: {v}' for k, v in sorted(counts.items()))
    meta_html = ''.join(f'<div><b>{html.escape(k)}</b>: {html.escape(str(v))}</div>' for k, v in meta.items())
    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>CSR end-to-end run</title><style>
body{{font:14px/1.45 system-ui,sans-serif;margin:24px;color:oklch(22% 0.01 250);background:oklch(98.5% 0.004 90)}}
table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid oklch(88% 0.01 250);padding:6px 8px;vertical-align:top;text-align:left}}
tr.pass td:nth-child(4){{color:oklch(45% 0.13 150);font-weight:600}}tr.fail td:nth-child(4){{color:oklch(50% 0.19 28);font-weight:600}}
tr.skipped td:nth-child(4),tr.manual-only td:nth-child(4){{color:oklch(55% 0.02 250)}}
pre{{white-space:pre-wrap;font-size:12px;background:oklch(95% 0.01 28);padding:6px}}ol{{margin:0;padding-left:18px}}
</style></head><body><h1>CSR end-to-end run</h1>{meta_html}<p><b>{summary}</b></p>
<table><thead><tr><th>ID</th><th>Area</th><th>Case</th><th>Result</th><th>s</th><th>Steps</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></body></html>"""
    (run_dir / 'report.html').write_text(page, encoding='utf-8')
    return counts
