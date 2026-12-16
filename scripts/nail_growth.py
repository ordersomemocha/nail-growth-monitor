#!/usr/bin/env python3
"""Run the nail-growth CLI directly from a checkout without installing it."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nail_growth.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
