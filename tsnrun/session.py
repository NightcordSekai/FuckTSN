# -*- coding: utf-8 -*-
"""会话：选学校 → 建客户端 → 登录。

一条龙的第一段。输入只要「学校代号（或名字）+ 账号 + 密码」，其余全部自动发现：

* 学校列表来自公版匿名接口（无需账号）；
* 学校网关来自列表里的 `school_url`（每所学校自己的域名，有的是 `*.edu.cn`）；
* `loginByPassword` 与 `addExerciseRecord` 等接口都不需要 URL 里的学校段。
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from loguru import logger

from tsnrun import endpoints, redact, school as school_mod
from tsnrun.device import deviceModel
from tsnrun.public import TiShiNengSdkPublic

#: 学校代号在用户输入里可能写成名字、代号、带空格等，统一交给 school.pick


@dataclass
class Session:
    """一个已登录的会话。"""

    school: school_mod.School
    account: str
    sdk: TiShiNengSdkPublic
    user_info: Dict[str, Any] = field(default_factory=dict)
    extra: Dict[str, Any] = field(default_factory=dict)

    @property
    def name(self) -> str:
        return self.school.name or self.school.code

    def summary(self) -> str:
        parts = [f'{redact.school_name(self.name)}（{redact.code(self.school.code)}）']
        if self.user_info:
            for key, label, fn in (
                ('nickName', '昵称', redact.nickname),
                ('studentId', '学号', redact.account),
                ('deptName', '院系', redact.dept),
            ):
                value = self.user_info.get(key)
                if value:
                    parts.append(f'{label} {fn(value)}')
        return ' · '.join(parts)

    async def aclose(self) -> None:
        try:
            await self.sdk.aclose()
        except Exception:  # noqa: BLE001 - 关闭失败不影响主流程
            pass


async def list_schools(province: str = '广东') -> List[school_mod.School]:
    """匿名拉取某省的学校清单。"""
    directory = school_mod.SchoolDirectory()
    try:
        return await directory.list_schools(province=province)
    finally:
        await directory.aclose()


async def resolve(query: str, province: str = '广东') -> school_mod.School:
    """把用户输入的学校代号/名字解析成 School。"""
    return school_mod.pick(await list_schools(province=province), query)


async def login(search: str, account: str, password: str, *,
                province: str = '广东', device_id: Optional[str] = None,
                gateway: Optional[str] = None) -> Session:
    """按学校名/代号登录。"""
    chosen = await resolve(search, province=province)
    return await login_school(chosen, account, password, device_id=device_id, gateway=gateway)


async def login_school(chosen: school_mod.School, account: str, password: str, *,
                       device_id: Optional[str] = None,
                       gateway: Optional[str] = None) -> Session:
    """已在手上有 School 对象时直接登录。

    `chosen.gateway` 是清单里的 `school_url`，它可能是 H5 页面而不是业务接口，
    所以这里先探测可用地址，探不到再退回平台公版网关。
    """
    base = await school_mod.resolve_gateway(chosen, override=gateway or '')
    sdk = TiShiNengSdkPublic(
        1,
        chosen.school_id or 0,
        chosen.code,
        '',
        device_id or str(uuid.uuid4()),
        deviceModel.brand,
        deviceModel.model,
        deviceModel.osver,
        '',
        deviceModel.a_list,
    )
    sdk.setCloudUrl(base)
    label = redact.school_name(chosen.name) or redact.code(chosen.code)
    if redact.enabled():
        logger.info('登录 {}', label)
    else:
        logger.info('登录 {} <{}>', label, base)
    token = await sdk.getAccessToken(account, password)
    access = (token or {}).get('access_token') if isinstance(token, dict) else None
    if not access:
        await sdk.aclose()
        raise RuntimeError('登录失败：凭证未被接受（检查学号/密码与所选学校是否对应）')
    sdk.setToken(access)

    session = Session(school=chosen, account=account, sdk=sdk)
    session.user_info = await _safe(sdk.getLoginUserInfo()) or {}
    return session


async def _safe(coro: Any) -> Any:
    try:
        return await coro
    except Exception as exc:  # noqa: BLE001 - 辅助信息拿不到不影响登录
        logger.debug('辅助请求失败：{}', exc)
        return None


def describe_endpoints() -> Dict[str, str]:
    """打印当前生效的网关常量，便于排查。"""
    return {
        'gateway': endpoints.gateway(),
        'platform_host': endpoints.PLATFORM_HOST,
        'version': endpoints.VERSION_NAME,
    }


__all__ = ['Session', 'list_schools', 'resolve', 'login', 'login_school', 'describe_endpoints']
