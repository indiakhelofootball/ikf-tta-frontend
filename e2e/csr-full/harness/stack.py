"""Bring up a throwaway local CSR stack: fresh SQLite, seeded, backend + frontend.

Nothing here talks to production. The backend reads CSR_E2E_DB (a new file per
run) through stack/csr_e2e_settings.py, and the frontend is started with
REACT_APP_API_URL pointing at localhost so a live URL exported in the shell
cannot leak in.
"""

import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from . import ports

HERE = Path(__file__).resolve().parent.parent
STACK = HERE / 'stack'

BE_PORT = ports.BE_PORT
FE_PORT = ports.FE_PORT


def port_busy(port):
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(('127.0.0.1', port)) == 0


def backend_env(db_path):
    env = dict(os.environ)
    env.update({
        'CSR_E2E_DB': str(db_path),
        'PYTHONPATH': str(STACK),
        'DJANGO_SETTINGS_MODULE': 'csr_e2e_settings',
        'SECRET_KEY': 'local-e2e-only',
        'PYTHONUNBUFFERED': '1',
    })
    env.pop('DB_HOST', None)
    env.pop('DB_PASSWORD', None)
    return env


def manage(python, be_dir, db_path, *args, stdin=None, log=None):
    cmd = [python, 'manage.py', *args]
    r = subprocess.run(
        cmd, cwd=str(be_dir), env=backend_env(db_path), input=stdin,
        capture_output=True, text=True, encoding='utf-8', errors='replace',
    )
    if log:
        with open(log, 'a', encoding='utf-8') as f:
            f.write(f'$ {" ".join(cmd)}\n{r.stdout}\n{r.stderr}\n')
    if r.returncode != 0:
        raise RuntimeError(f'manage.py {" ".join(args)} failed:\n{r.stdout[-3000:]}\n{r.stderr[-3000:]}')
    return r.stdout


def fresh_database(python, be_dir, run_dir, log):
    db = run_dir / 'csr_e2e.sqlite3'
    if db.exists():
        db.unlink()
    manage(python, be_dir, db, 'migrate', '--noinput', log=log)
    seed_path = (HERE / 'stack' / 'seed.py').as_posix()
    code = f"exec(compile(open({seed_path!r}, encoding='utf-8').read(), {seed_path!r}, 'exec'))"
    out = manage(python, be_dir, db, 'shell', '-c', code, log=log)
    marker = 'SEED_JSON='
    line = next((l for l in out.splitlines() if l.startswith(marker)), None)
    if not line:
        raise RuntimeError(f'seed printed no {marker} line:\n{out[-3000:]}')
    seed = json.loads(line[len(marker):])
    seed['_stack'] = {'db': str(db), 'be_dir': str(be_dir), 'python': str(python)}
    (run_dir / 'seed.json').write_text(json.dumps(seed, indent=1), encoding='utf-8')
    return db, seed


def _spawn(cmd, cwd, env, log_path):
    log = open(log_path, 'w', encoding='utf-8')
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == 'win32' else 0
    return subprocess.Popen(cmd, cwd=str(cwd), env=env, stdout=log, stderr=subprocess.STDOUT,
                            creationflags=flags)


def start_backend(python, be_dir, db_path, run_dir):
    return _spawn([python, 'manage.py', 'runserver', str(BE_PORT), '--noreload'],
                  be_dir, backend_env(db_path), run_dir / 'backend.log')


def start_frontend(fe_dir, run_dir):
    env = dict(os.environ)
    env.update({
        'REACT_APP_API_URL': f'http://localhost:{BE_PORT}/api',
        'PORT': str(FE_PORT),
        'BROWSER': 'none',
        'CI': 'true',
    })
    npm = 'npm.cmd' if sys.platform == 'win32' else 'npm'
    return _spawn([npm, 'start'], fe_dir, env, run_dir / 'frontend.log')


def wait_http(url, timeout, ok=(200, 301, 302, 401, 403, 404)):
    end = time.time() + timeout
    last = None
    while time.time() < end:
        try:
            with urllib.request.urlopen(url, timeout=5) as r:
                if r.status in ok:
                    return
        except urllib.error.HTTPError as e:
            if e.code in ok:
                return
            last = e
        except Exception as e:  # noqa: BLE001
            last = e
        time.sleep(2)
    raise RuntimeError(f'{url} not up after {timeout}s: {last}')


def stop(proc):
    if proc is None or proc.poll() is not None:
        return
    if sys.platform == 'win32':
        subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'],
                       capture_output=True)
    else:
        proc.terminate()
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()


def git_head(path):
    r = subprocess.run(['git', '-C', str(path), 'log', '-1', '--format=%h %s'],
                       capture_output=True, text=True)
    return r.stdout.strip()


def django_shell(seed, code):
    """Run Python in the stack's Django shell (setup data a case cannot make through the API)."""
    st = seed['_stack']
    return manage(st['python'], Path(st['be_dir']), Path(st['db']), 'shell', '-c', code)
