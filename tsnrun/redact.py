# -*- coding: utf-8 -*-
"""输出脱敏：让截图、录屏、贴日志都能直接公开。

两级模式，命令行分别是 `--redact` 和 `--demo`（也可以 `TSN_REDACT=1` / `TSN_DEMO=1`）：

**redact（部分遮蔽）** —— 保留能看懂结构的信息，只打掉能指认到人的部分：

| 字段 | 原样 | 脱敏后 |
|---|---|---|
| 学校名 | `某某大学` | `XX大学` |
| 学校代码 | `abcd` | `a***` |
| 昵称 | `张三` | `张*` |
| 学号 | `20230001` | `2023**01` |
| 院系 | `信息与智能工程学院` | `XX学院` |
| 记录 ID | `1316000000000000000` | `1316…0000` |
| UUID | `A7AA10CB-…-E85205` | `A7AA…5205` |

**demo（只留字段名）** —— 面向公开展示：学校换成任意一所**知名院校**（每次进程内固定），
所有具体数值一律换成 `<字段名>`，输出里不含任何可以反查的真实数据。

设计原则：**只做替换，不改结构**。脱敏前后行数与字段名都不变，
所以「脱敏输出」和「真实输出」可以逐行对照。
"""
from __future__ import annotations

import hashlib
import os
from typing import Any

REDACT_ENV = 'TSN_REDACT'
DEMO_ENV = 'TSN_DEMO'

#: demo 模式下用来「掩盖」的知名院校。只用于显示，不参与任何请求。
DEMO_SCHOOLS = (
    ('中山大学', 'sysu'),
    ('深圳大学', 'szu'),
    ('华南师范大学', 'scnu'),
    ('暨南大学', 'jnu'),
    ('南方医科大学', 'smu'),
    ('汕头大学', 'stu'),
)

_REDACT = False
_DEMO = False


# --------------------------------------------------------------------------- #
# 开关
# --------------------------------------------------------------------------- #

def _env_on(name: str) -> bool:
    return os.environ.get(name, '').strip().lower() in ('1', 'true', 'yes', 'on')


def enabled() -> bool:
    """当前是否需要脱敏（任一模式）。"""
    return _REDACT or _DEMO or _env_on(REDACT_ENV) or _env_on(DEMO_ENV)


def demo() -> bool:
    """是否是 demo 级（只留字段名）。"""
    return _DEMO or _env_on(DEMO_ENV)


def set_enabled(value: bool) -> None:
    global _REDACT
    _REDACT = bool(value)


def set_demo(value: bool) -> None:
    global _DEMO
    _DEMO = bool(value)


# --------------------------------------------------------------------------- #
# 通用
# --------------------------------------------------------------------------- #

def value(name: str, raw: Any = None) -> str:
    """打印一个数/串：demo 模式只回字段名，redact 模式原样（由调用方决定怎么遮）。"""
    if demo():
        return f'<{name}>'
    return '' if raw is None else str(raw)


def _pick_demo_school(seed: str) -> tuple:
    digest = hashlib.sha256(seed.encode('utf-8')).hexdigest()
    return DEMO_SCHOOLS[int(digest[:8], 16) % len(DEMO_SCHOOLS)]


# --------------------------------------------------------------------------- #
# 各字段
# --------------------------------------------------------------------------- #

def school_name(name: Any, *, seed: str = '') -> str:
    """学校名。demo 模式换成知名院校（同一 seed 固定同一所）。"""
    text = '' if name is None else str(name)
    if demo():
        return _pick_demo_school(seed or text)[0]
    if not enabled() or not text:
        return text
    if '大学' in text:
        return 'XX大学'
    if '学院' in text:
        return 'XX学院'
    if '学校' in text:
        return 'XX学校'
    return 'XX'


def code(raw: Any, *, seed: str = '') -> str:
    """学校代码。demo 模式换成对应知名院校的代码。"""
    text = '' if raw is None else str(raw)
    if demo():
        return _pick_demo_school(seed or text)[1]
    if not enabled() or not text:
        return text
    return f'{text[0]}***' if len(text) > 1 else '*'


def nickname(raw: Any) -> str:
    text = '' if raw is None else str(raw)
    if demo():
        return '<昵称>'
    if not enabled() or not text:
        return text
    return f'{text[0]}*' if len(text) > 1 else '*'


def account(raw: Any) -> str:
    """学号 / 账号。"""
    text = '' if raw is None else str(raw)
    if demo():
        return '<学号>'
    if not enabled() or not text:
        return text
    if len(text) <= 8:
        return text[0] + '*' * (len(text) - 1)
    return f'{text[:4]}{"*" * (len(text) - 8)}{text[-4:]}'


def dept(raw: Any) -> str:
    text = '' if raw is None else str(raw)
    if demo():
        return '<院系>'
    if not enabled() or not text:
        return text
    for suffix in ('学院', '学部', '系'):
        if text.endswith(suffix):
            return f'XX{suffix}'
    return 'XX'


def record_id(raw: Any, *, name: str = '记录ID') -> str:
    text = '' if raw is None else str(raw)
    if demo():
        return f'<{name}>'
    if not enabled() or not text:
        return text
    if len(text) <= 12:
        return text[:2] + '…' + text[-2:]
    return f'{text[:4]}…{text[-4:]}'


def uuid_text(raw: Any, *, name: str = 'identify') -> str:
    text = '' if raw is None else str(raw)
    if demo():
        return f'<{name}>'
    if not enabled() or not text:
        return text
    return f'{text[:4]}…{text[-4:]}' if len(text) > 10 else '…'


def gateway(url: Any) -> str:
    """网关地址。demo 模式下连域名都不露。"""
    text = '' if url is None else str(url)
    if demo():
        return '<网关>'
    if not enabled() or not text:
        return text
    return '<网关>'


def metric(name: str, raw: Any) -> str:
    """门禁指标。demo 模式只留字段名。"""
    text = f'{raw}' if raw is not None else ''
    if demo():
        return f'{name}=<{name}>'
    return f'{name}={text}'


def school_id(raw: Any) -> str:
    """平台内的学校主键。两种脱敏模式都抹掉——它能直接反查到是哪所学校。"""
    text = '' if raw is None else str(raw)
    if demo():
        return '<id>'
    if not enabled() or not text:
        return text
    return '***'


def school_line(chosen: Any) -> str:
    """学校的一行描述（`School.describe()` 的脱敏版）。"""
    seed = str(getattr(chosen, 'code', '') or getattr(chosen, 'name', ''))
    if not enabled():
        return chosen.describe()
    return (f'{school_name(getattr(chosen, "name", ""), seed=seed)}'
            f'（{code(getattr(chosen, "code", ""), seed=seed)}，'
            f'id={school_id(getattr(chosen, "school_id", 0))}，'
            f'网关={gateway(getattr(chosen, "gateway", "")) or "-"}）')


__all__ = [
    'REDACT_ENV', 'DEMO_ENV', 'DEMO_SCHOOLS', 'enabled', 'demo', 'set_enabled', 'set_demo',
    'value', 'school_name', 'school_id', 'code', 'nickname', 'account', 'dept', 'record_id',
    'uuid_text', 'gateway', 'metric', 'school_line',
]
