# -*- coding: utf-8 -*-
"""学校发现：匿名拉省份 → 拉学校清单 → 定位某所学校。

平台把「省份 / 学校清单 / 学校详情」放在登录前就能访问的公开接口上，
所以这里完全不需要账号，也不需要任何写死的学校标识。

用法::

    schools = await api.list_schools('广东')
    target = pick(schools, 'sysu')          # 按 code / 名称片段挑一所
    print(target.code, target.gateway)
"""
from __future__ import annotations

from dataclasses import dataclass, field as _field
from typing import Any, Dict, Iterable, List, Optional

from loguru import logger

from tsnrun import redact
from tsnrun.base import TiShiNengSdkBase

#: 匿名探测用的占位设备号（不要和真实设备混用）
PROBE_DEVICE_ID = 'tsnrun-probe'

#: 学校记录里可能出现的字段别名（平台不同版本命名不一致）
_CODE_KEYS = ('schoolCode', 'code', 'school_code')
_NAME_KEYS = ('school_name', 'name', 'schoolName')
_ID_KEYS = ('school_id', 'id', 'schoolId')
_URL_KEYS = ('school_url', 'url', 'schoolUrl')
_LAN_KEYS = ('lan_url', 'lanUrl')
_TYPE_KEYS = ('sysType', 'sys_type')


class SchoolNotFound(LookupError):
    """按名字/代码都没匹配到学校。"""


class GatewayUnreachable(RuntimeError):
    """学校的 `school_url` 不是可用的业务网关，且回退地址也不通。"""


def _first(row: Dict[str, Any], keys: Iterable[str], default: Any = '') -> Any:
    for key in keys:
        if key in row and row[key] not in (None, ''):
            return row[key]
    return default


@dataclass
class School:
    """一所学校的接入信息（全部来自公开接口，没有写死值）。"""

    code: str
    name: str
    school_id: int = 0
    gateway: str = ''
    lan_gateway: str = ''
    province: str = ''
    sys_type: str = ''
    raw: Dict[str, Any] = _field(default_factory=dict, repr=False)

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> 'School':
        return cls(
            code=str(_first(row, _CODE_KEYS)),
            name=str(_first(row, _NAME_KEYS)),
            school_id=int(_first(row, _ID_KEYS, 0) or 0),
            gateway=str(_first(row, _URL_KEYS)),
            lan_gateway=str(_first(row, _LAN_KEYS)),
            province=str(_first(row, ('province_name', 'provinceName'), '')),
            sys_type=str(_first(row, _TYPE_KEYS, '')),
            raw=dict(row),
        )

    def describe(self) -> str:
        return f'{self.name}（{self.code}，id={self.school_id}，网关={self.gateway or "-"}）'


class SchoolDirectory:
    """匿名学校目录。用完记得 ``await aclose()``。"""

    def __init__(self, base: Optional[TiShiNengSdkBase] = None):
        self._base = base or TiShiNengSdkBase(1, 0, PROBE_DEVICE_ID, 'X', 'X', '')
        self._owns_base = base is None

    # ---- 省份 / 学校 ------------------------------------------------
    async def list_provinces(self) -> List[Dict[str, Any]]:
        payload = await self._base.httpPostStrict('/app/province/findAllProvince', {})
        return _as_rows(payload)

    async def province_id(self, province: str) -> int:
        """按省份名（支持简称）查 id。"""
        rows = await self.list_provinces()
        wanted = _normalize(province)
        for row in rows:
            name = _normalize(str(_first(row, ('province_name', 'name', 'provinceName'), '')))
            if name == wanted or name.startswith(wanted) or wanted.startswith(name):
                return int(_first(row, ('province_id', 'id', 'provinceId'), 0) or 0)
        raise SchoolNotFound(f'没有找到省份：{province}')

    async def list_schools(self, province: str = '广东') -> List[School]:
        pid = await self.province_id(province)
        payload = await self._base.httpPostStrict('/app/sch/listSchoolByProvinceId',
                                                  {'provinceId': pid})
        schools = [School.from_row(row) for row in _as_rows(payload)]
        if redact.demo():
            logger.info('{}：<总数> 所学校', redact.value('省份', province))
        elif redact.enabled():
            logger.info('{}：** 所学校', redact.value('省份', province))
        else:
            logger.info('{}：{} 所学校', province, len(schools))
        return schools

    async def detail(self, code: str) -> Dict[str, Any]:
        """学校详情（匿名可查）；不存在时会抛协议异常。"""
        payload = await self._base.httpPostStrict('/upms/sysSchool/getSchoolDetail',
                                                  {'schoolCode': code})
        return payload if isinstance(payload, dict) else {}

    async def aclose(self) -> None:
        if self._owns_base:
            await self._base.aclose()


def _as_rows(payload: Any) -> List[Dict[str, Any]]:
    """公开接口把数组放在 data / records 里，两种都兼容。"""
    if isinstance(payload, list):
        return [row for row in payload if isinstance(row, dict)]
    if isinstance(payload, dict):
        for key in ('data', 'records', 'list', 'rows'):
            value = payload.get(key)
            if isinstance(value, list):
                return [row for row in value if isinstance(row, dict)]
    return []


def _normalize(text: str) -> str:
    return text.strip().replace('省', '').replace('市', '').replace(' ', '').lower()


# --------------------------------------------------------------------------- #
# 网关探测
# --------------------------------------------------------------------------- #

#: 判断「这个地址是不是业务网关」用的探针路径（登录接口，不传参数必然报错）
PROBE_PATH = '/auth/oauth/token'


def gateway_candidates(gate: str) -> List[str]:
    """把 `school_url` 展开成一串候选网关。

    清单里的 `school_url` 有的是 **H5 前端页**（`https://x.edu.cn/h5?school=x`），
    只认页面不认接口；真正接业务的往往就是同一个域名的根。所以按「根 → 首页 → 原址」
    的顺序试，哪个先回平台风格的 JSON 就用哪个。
    """
    if not gate:
        return []
    import urllib.parse as _url

    parts = _url.urlsplit(gate if '://' in gate else f'https://{gate}')
    root = f'{parts.scheme}://{parts.netloc}'
    out: List[str] = []
    for item in (root, f'{root}/h5', gate.rstrip('/')):
        if item and item not in out:
            out.append(item)
    return out


async def probe_gateway(candidate: str, *, timeout: float = 8.0) -> bool:
    """探一下这个地址是不是业务网关。

    判据：`/auth/oauth/token` 返回的是平台风格的 JSON（带 `code`/`msg`），
    而不是 nginx 的 HTML 错误页。这一条足够把「H5 页面」和「真接口」分开。
    """
    import httpx

    url = candidate.rstrip('/') + PROBE_PATH
    headers = {'user-agent': 'okhttp/4.9.0', 'channel': 'Android'}
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
            response = await client.post(url, data={'grant_type': 'password'}, headers=headers)
    except Exception:  # noqa: BLE001 - 不通就是不通，不需要区分原因
        return False
    text = response.text or ''
    return response.status_code < 500 and text.lstrip().startswith('{') and '"code"' in text


async def resolve_gateway(chosen: 'School', *, override: str = '') -> str:
    """给一所学校找出真正能用的业务网关。"""
    from tsnrun import endpoints, redact

    if override:
        return override

    # 演示模式连域名都不打印（域名能反查到学校）
    shown = redact.gateway if redact.enabled() else (lambda url: url)
    label = redact.school_name(chosen.name) or redact.code(chosen.code)

    candidates = gateway_candidates(chosen.gateway)
    for candidate in candidates:
        if await probe_gateway(candidate):
            logger.info('{} 的业务网关：{}', label, shown(candidate))
            return candidate
    # 学校自建域名全不通时，按顺序退到平台侧的业务网关
    for fallback in endpoints.FALLBACK_GATEWAYS:
        if fallback in candidates:
            continue
        if await probe_gateway(fallback):
            logger.warning('{} 的 {} 都不通，改用平台网关 {}',
                           label, shown(chosen.gateway) or '-', shown(fallback))
            return fallback
    raise GatewayUnreachable(
        f'{label} 的网关都连不上'
        f'（试过：{", ".join(shown(c) for c in candidates) or "无"}'
        f' 及平台候选 {", ".join(shown(g) for g in endpoints.FALLBACK_GATEWAYS)}）'
    )


def pick(schools: List[School], query: str) -> School:
    """按 code 精确匹配，其次按名称包含匹配；都失败则抛 SchoolNotFound。"""
    text = query.strip()
    if not text:
        raise SchoolNotFound('学校查询为空')
    lowered = text.lower()
    for school in schools:
        if school.code.lower() == lowered:
            return school
    hits = [s for s in schools if lowered in s.name.lower()]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        raise SchoolNotFound(f'没有匹配到学校：{query}')
    names = '、'.join(s.name for s in hits[:8])
    raise SchoolNotFound(f'{query} 匹配到 {len(hits)} 所（{names}），请用学校代码重试')


def render(schools: List[School]) -> str:
    """命令行里的两列表格。

    `--demo` 时不打印真实清单（否则截图里会出现使用者自己的学校），改为演示用的
    几所知名院校；`--redact` 时逐行打码学校名与代号。
    """
    from tsnrun import redact

    if redact.demo():
        lines = [f'{i:>4}. {name:<12}  {code}'
                 for i, (name, code) in enumerate(redact.DEMO_SCHOOLS, 1)]
        lines.append('  …（演示模式：真实清单已隐藏，上面的院校仅作示例）')
        return '\n'.join(lines)

    width = max((len(s.name) for s in schools), default=4)
    width = min(max(width, 8), 30)
    lines = []
    for index, school in enumerate(schools, 1):
        if redact.enabled():
            seed = school.code or school.name
            lines.append(f'{index:>4}. {redact.school_name(school.name, seed=seed):<{width}}'
                         f'  {redact.code(school.code, seed=seed)}')
        else:
            lines.append(f'{index:>4}. {school.name:<{width}}  {school.code}')
    return '\n'.join(lines)


__all__ = [
    'School', 'SchoolDirectory', 'SchoolNotFound', 'GatewayUnreachable', 'pick', 'render',
    'gateway_candidates', 'probe_gateway', 'resolve_gateway', 'PROBE_DEVICE_ID', 'PROBE_PATH',
]
