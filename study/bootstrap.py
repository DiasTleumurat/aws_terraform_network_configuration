"""Use project-local dependencies when present, ordinary pip dependencies otherwise."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / '.deps').exists():
    sys.path.insert(0, str(ROOT / '.deps'))
if (ROOT / '.deps' / 'prototype').exists():
    sys.path.insert(0, str(ROOT / '.deps' / 'prototype'))
