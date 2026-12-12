"""Where this run's two servers listen.

run_all.py / serve.py call configure() before anything imports harness.browser,
harness.stack or the cases, because those copy FE and API at import time. That
lets several runs go side by side, each on its own ports and its own database.
"""

import sys

DEFAULT_BE_PORT = 8000
DEFAULT_FE_PORT = 3000

BE_PORT = DEFAULT_BE_PORT
FE_PORT = DEFAULT_FE_PORT
FE = f'http://localhost:{FE_PORT}'
API = f'http://localhost:{BE_PORT}/api'

_READERS = ('harness.browser', 'harness.stack', 'harness.runner', 'cases.helpers')


def configure(be_port, fe_port):
    global BE_PORT, FE_PORT, FE, API
    be_port, fe_port = int(be_port), int(fe_port)
    if be_port == fe_port:
        raise ValueError(f'backend and frontend need different ports (both {be_port})')
    for port in (be_port, fe_port):
        if not 1 <= port <= 65535:
            raise ValueError(f'port {port} is out of range')
    early = [m for m in _READERS if m in sys.modules]
    if early and (be_port, fe_port) != (BE_PORT, FE_PORT):
        raise RuntimeError(f'ports set after {early} already read them; configure() must run first')
    BE_PORT, FE_PORT = be_port, fe_port
    FE = f'http://localhost:{FE_PORT}'
    API = f'http://localhost:{BE_PORT}/api'


def suffix():
    """Run-folder suffix, so two runs started in the same second do not share a folder."""
    if (BE_PORT, FE_PORT) == (DEFAULT_BE_PORT, DEFAULT_FE_PORT):
        return ''
    return f'-be{BE_PORT}-fe{FE_PORT}'
