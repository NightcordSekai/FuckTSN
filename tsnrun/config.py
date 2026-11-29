# -*- coding: utf-8 -*-
"""可选配置层（纯标准库）。

命令行参数优先，缺省时读 `config.json`；文件不存在就用内置默认值。
这样两种用法都成立：

    python -m tsnrun run -s sysu -u 学号        # 全靠参数
    python -m tsnrun run                        # 全靠 config.json / 交互

配置文件示例见 `config.example.json`。**不要把真实账号密码写进去**——
本模块只认下面这几个键，且不会读取任何密码字段。
"""
from __future__ import annotations

import json
import os
from typing import Any, Dict, Optional

DEFAULTS: Dict[str, Any] = {
    'province': '广东',
    'school': '',
    'jitter': 0.005,
    'readback_delay_s': 1.5,
    'face_timeout_s': 30.0,
}

ENV_VAR = 'TSN_CONFIG'
DEFAULT_PATH = 'config.json'

_CACHE: Dict[str, Any] = {}


def config_path() -> str:
    """当前生效的配置文件路径（`TSN_CONFIG` 优先，否则 `./config.json`）。"""
    return os.environ.get(ENV_VAR) or DEFAULT_PATH


def load(path: Optional[str] = None) -> Dict[str, Any]:
    """读配置。文件缺失或损坏时静默回落到 `DEFAULTS`。"""
    cfg = dict(DEFAULTS)
    target = path or config_path()
    if not target:
        return cfg
    real = os.path.abspath(target)
    try:
        stamp = os.stat(real).st_mtime_ns
    except OSError:
        return cfg
    cached = _CACHE.get(real)
    if cached and cached[0] == stamp:
        return dict(cached[1])
    try:
        with open(real, encoding='utf-8') as handle:
            raw = json.load(handle)
    except (OSError, ValueError):
        return cfg
    if not isinstance(raw, dict):
        return cfg
    for key, value in raw.items():
        if key in DEFAULTS:
            cfg[key] = _coerce(key, value)
    _CACHE[real] = (stamp, dict(cfg))
    return cfg


def get(key: str, default: Any = None) -> Any:
    return load().get(key, DEFAULTS.get(key, default))


def _coerce(key: str, value: Any) -> Any:
    """按默认值的类型收敛，避免 "0.005" 这种字符串进到 float 参数里。"""
    default = DEFAULTS.get(key)
    if isinstance(default, float):
        try:
            return float(value)
        except (TypeError, ValueError):
            return default
    if isinstance(default, int) and not isinstance(default, bool):
        try:
            return int(value)
        except (TypeError, ValueError):
            return default
    if isinstance(default, str):
        return '' if value is None else str(value)
    return value


def mask(value: Any, keep: int = 3) -> str:
    """日志用的脱敏：只留首尾各 keep 个字符。"""
    text = '' if value is None else str(value)
    if len(text) <= keep * 2:
        return '*' * len(text)
    return f'{text[:keep]}{"*" * (len(text) - keep * 2)}{text[-keep:]}'


__all__ = ['DEFAULTS', 'ENV_VAR', 'DEFAULT_PATH', 'config_path', 'load', 'get', 'mask']
