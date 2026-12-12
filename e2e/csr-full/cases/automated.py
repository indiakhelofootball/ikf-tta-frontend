"""Imports every cases/auto_*.py module so their @auto cases register with the runner."""

import importlib
from pathlib import Path

for _path in sorted(Path(__file__).resolve().parent.glob('auto_*.py')):
    importlib.import_module(f'cases.{_path.stem}')
