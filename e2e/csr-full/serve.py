"""Start the seeded local stack and keep it up (for writing cases or a hand walk).

    python serve.py            # fresh DB, backend :8000, frontend :3000
    python serve.py --be-port 8001 --fe-port 3001
    python run_all.py --reuse --seed runs/serve-<stamp>/seed.json --only G-01

Stop with Ctrl-C; both servers are killed with their child processes.
"""

import argparse
import datetime
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from harness import ports  # noqa: E402
from harness.paths import DEFAULT_BE, DEFAULT_FE, DEFAULT_PY  # noqa: E402
from run_all import utf8_console  # noqa: E402


def main():
    utf8_console()
    ap = argparse.ArgumentParser()
    ap.add_argument('--be-port', type=int, default=ports.DEFAULT_BE_PORT,
                    help=f'backend port (default {ports.DEFAULT_BE_PORT})')
    ap.add_argument('--fe-port', type=int, default=ports.DEFAULT_FE_PORT,
                    help=f'frontend port (default {ports.DEFAULT_FE_PORT})')
    args = ap.parse_args()
    try:
        ports.configure(args.be_port, args.fe_port)
    except ValueError as e:
        sys.exit(str(e))
    from harness import stack

    run_dir = HERE / 'runs' / ('serve-' + datetime.datetime.now().strftime('%Y%m%d-%H%M%S') + ports.suffix())
    run_dir.mkdir(parents=True)
    for port in (ports.BE_PORT, ports.FE_PORT):
        if stack.port_busy(port):
            sys.exit(f'Port {port} is in use.')
    db, seed = stack.fresh_database(str(DEFAULT_PY), DEFAULT_BE / 'backend', run_dir, run_dir / 'setup.log')
    be = stack.start_backend(str(DEFAULT_PY), DEFAULT_BE / 'backend', db, run_dir)
    fe = stack.start_frontend(DEFAULT_FE, run_dir)
    try:
        stack.wait_http(ports.API + '/', 90)
        stack.wait_http(ports.FE + '/', 300)
        print(f'READY seed={run_dir / "seed.json"}', flush=True)
        print('Logins: <role>@e2e.test / E2e-Pass-2026 (super, admin, editor, viewer, finance, editortta, ttaonly)', flush=True)
        while be.poll() is None and fe.poll() is None:
            time.sleep(2)
        print('A server exited; see backend.log / frontend.log', flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        stack.stop(fe)
        stack.stop(be)


if __name__ == '__main__':
    main()
