# -*- coding: utf-8 -*-
"""让 `pytest` 在源码树里直接跑，不需要先 pip install。"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
