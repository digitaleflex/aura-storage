#!/usr/bin/env python3
"""Backfill existing audiobook assets through the audio quality pipeline."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(os.environ.get("AURA_REPO_ROOT", str(Path(__file__).resolve().parents[1])))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from audiobook.backfill import main

if __name__ == "__main__":
    main()
