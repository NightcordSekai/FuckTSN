# -*- coding: utf-8 -*-
"""让 ``python -m tsnrun`` 直接进命令行。"""
from tsnrun.cli import main

if __name__ == '__main__':
    raise SystemExit(main())
