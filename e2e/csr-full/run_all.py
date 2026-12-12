"""Run the whole CSR test catalogue against a throwaway local stack.

    python run_all.py                      # everything
    python run_all.py --only "G-*" F-03    # some cases (wildcards allowed)
    python run_all.py --headed             # watch the browser
    python run_all.py --reuse              # servers already running on 3000/8000
    python run_all.py --be-port 8001 --fe-port 3001   # a second run beside the first

Defaults point at the worktrees that hold the code now live; pass --fe / --be
to test another checkout. The run never touches production: the database is a
new SQLite file under the run folder and any request to the live host is
blocked and fails the run. Each run on its own --be-port / --fe-port has its own
database and servers, and fails if the browser reaches any other local port.
"""

import argparse
import datetime
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from harness import ports  # noqa: E402
from harness.paths import DEFAULT_BE, DEFAULT_FE, DEFAULT_PY  # noqa: E402


def utf8_console():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8', errors='replace')
        except (AttributeError, ValueError):
            pass


def parser():
    ap = argparse.ArgumentParser()
    ap.add_argument('--fe', type=Path, default=DEFAULT_FE)
    ap.add_argument('--be', type=Path, default=DEFAULT_BE)
    ap.add_argument('--python', type=Path, default=DEFAULT_PY, help='backend venv python')
    ap.add_argument('--out', type=Path, default=HERE / 'runs')
    ap.add_argument('--only', nargs='*')
    ap.add_argument('--headed', action='store_true')
    ap.add_argument('--be-port', type=int, default=ports.DEFAULT_BE_PORT,
                    help=f'backend port (default {ports.DEFAULT_BE_PORT})')
    ap.add_argument('--fe-port', type=int, default=ports.DEFAULT_FE_PORT,
                    help=f'frontend port (default {ports.DEFAULT_FE_PORT})')
    ap.add_argument('--reuse', action='store_true',
                    help='use servers already on --be-port/--fe-port and the seed.json in --seed')
    ap.add_argument('--seed', type=Path, help='seed.json from an earlier run (with --reuse)')
    return ap


def main():
    utf8_console()
    args = parser().parse_args()
    try:
        ports.configure(args.be_port, args.fe_port)
    except ValueError as e:
        sys.exit(str(e))

    from cases.catalogue import CATALOGUE
    import cases.automated  # noqa: F401  (registers the @auto functions)
    from harness import stack
    from harness.browser import Browser
    from harness.runner import run_cases, write_report

    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S') + ports.suffix()
    run_dir = args.out / stamp
    run_dir.mkdir(parents=True)
    log = run_dir / 'setup.log'
    be_dir = args.be / 'backend'

    meta = {
        'started': stamp,
        'frontend': f'{args.fe} @ {stack.git_head(args.fe)}',
        'backend': f'{args.be} @ {stack.git_head(args.be)}',
        'ports': f'backend {ports.BE_PORT}, frontend {ports.FE_PORT}',
    }
    print('\n'.join(f'{k}: {v}' for k, v in meta.items()), flush=True)

    be = fe = None
    browser = None
    try:
        if args.reuse:
            seed = json.loads(args.seed.read_text(encoding='utf-8'))
            meta['database'] = 'reused servers'
        else:
            for port in (ports.BE_PORT, ports.FE_PORT):
                if stack.port_busy(port):
                    sys.exit(f'Port {port} is in use. Stop that server or pass --reuse.')
            print('Fresh database: migrate + seed ...', flush=True)
            db, seed = stack.fresh_database(str(args.python), be_dir, run_dir, log)
            meta['database'] = str(db)
            print('Starting backend and frontend ...', flush=True)
            be = stack.start_backend(str(args.python), be_dir, db, run_dir)
            fe = stack.start_frontend(args.fe, run_dir)
            stack.wait_http(ports.API + '/', 90)
            stack.wait_http(ports.FE + '/', 300)

        browser = Browser(run_dir, headed=args.headed)
        results = run_cases(CATALOGUE, browser, seed, run_dir, only=args.only)
        browser.check_isolation()
        meta['isolation'] = 'no request left localhost'
    finally:
        if browser:
            browser.close()
        stack.stop(fe)
        stack.stop(be)

    counts = write_report(results, CATALOGUE, run_dir, meta)
    print('\n' + ' · '.join(f'{k}: {v}' for k, v in sorted(counts.items())))
    print(f'Report: {run_dir / "report.html"}')
    sys.exit(1 if counts.get('fail') else 0)


if __name__ == '__main__':
    main()
