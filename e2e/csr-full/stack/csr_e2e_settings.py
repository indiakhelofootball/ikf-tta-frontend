"""
Settings for the CSR end-to-end run. Local only: a throwaway SQLite file,
never MySQL, never production.

The database path comes from CSR_E2E_DB so each run gets a fresh file and the
developer's own dev_local.sqlite3 is never touched.

Login throttles are raised because the suite signs in once per role and per
funder case; production keeps 10/min and the suite does not test throttling.
"""

import os

from backend.settings import *  # noqa: F401,F403
from backend.settings import REST_FRAMEWORK

_db = os.environ.get('CSR_E2E_DB')
if not _db:
    raise RuntimeError('CSR_E2E_DB is not set; refusing to guess a database file.')

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': _db,
        'ATOMIC_REQUESTS': True,
        'OPTIONS': {'timeout': 30},
    }
}

DEBUG = True
ALLOWED_HOSTS = ['localhost', '127.0.0.1', 'testserver']
CORS_ALLOW_ALL_ORIGINS = True

REST_FRAMEWORK = {
    **REST_FRAMEWORK,
    'DEFAULT_THROTTLE_RATES': {
        **REST_FRAMEWORK.get('DEFAULT_THROTTLE_RATES', {}),
        'login': '1000/min',
        'branding': '1000/min',
    },
}
