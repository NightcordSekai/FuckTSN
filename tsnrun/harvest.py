# -*- coding: utf-8 -*-
"""拉取历史记录：找出「已合格」的条目，并把它的轨迹/阈值/围栏取回来。

设计要点
--------
* 只读：整个过程只调用 `listExerciseRecord` / `getExerciseRecord` /
  `statisticsExerciseRecord`，不会写任何数据。
* 复用优先：一条合格的旧记录里同时带着
    - 轨迹 `gitudeLatitude`（真实手机 GPS 采样）
    - 判定阈值 `rangeSetting` / `stepSetting` / `limitSpeed` / `endQualifiedTimeSetting`
    - 围栏 `geofence`
  这三样正是复现一次合格记录所需的全部输入，因此**不需要**再调 `getExerciseSetting`。
* 容错：服务端在不同版本里把 `gitudeLatitude` 存成 JSON 字符串或已解析的数组，
  `t` 存成秒或毫秒，点里的数字存成字符串或 number —— 这里统一归一成
  「秒级时间戳 + 浮点数 + 8 键」的真实 App 形态。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field as _field
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from loguru import logger

#: 真实 App 上报的点位键（服务端原样落库，没有 `m`）
POINT_KEYS_REAL = ('a', 'c', 'e', 'i', 'l', 'o', 's', 't')


def as_points(raw: Any) -> List[Dict[str, Any]]:
    """把 `gitudeLatitude` 归一成 dict 列表（兼容 str / list）。"""
    if raw is None:
        return []
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode('utf-8', 'replace')
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return []
        try:
            raw = json.loads(text)
        except ValueError:
            return []
    if isinstance(raw, dict):
        for key in ('data', 'points', 'list'):
            if isinstance(raw.get(key), list):
                raw = raw[key]
                break
    if not isinstance(raw, list):
        return []
    return [item for item in raw if isinstance(item, dict)]


def normalize_point(point: Dict[str, Any], index: int) -> Dict[str, Any]:
    """归一单个点：数字转浮点、时间戳统一成「秒」。"""
    lat = _num(point.get('a'))
    lon = _num(point.get('o'))
    stamp = _num(point.get('t'))
    if stamp > 1e11:  # 毫秒 -> 秒
        stamp = stamp / 1000.0
    paused = point.get('i')
    if isinstance(paused, str):
        paused = paused.strip().lower() in ('true', '1', 'yes')
    return {
        'a': round(lat, 12),
        'o': round(lon, 12),
        's': round(_num(point.get('s')), 6),
        't': round(stamp, 3),
        'c': int(_num(point.get('c', index)) or index),
        'e': int(_num(point.get('e'))),
        'i': bool(paused),
        'l': int(_num(point.get('l', 1)) or 1),
    }


def _num(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


@dataclass
class Limits:
    """一条记录自带的判定参数（全部来自服务端，不写死）。"""

    range_setting: float = 2.0
    step_setting: int = 1000
    limit_speed: float = 3.33
    limit_stride: float = 2.3
    limit_step_frequency: int = 300
    start_qualified_min: int = 6
    end_qualified_min: int = 22

    @classmethod
    def from_record(cls, row: Dict[str, Any]) -> 'Limits':
        return cls(
            range_setting=_num(row.get('rangeSetting'), 2.0) or 2.0,
            step_setting=int(_num(row.get('stepSetting'), 1000) or 1000),
            limit_speed=_num(row.get('limitSpeed'), 3.33) or 3.33,
            limit_stride=_num(row.get('limitStride'), 2.3) or 2.3,
            limit_step_frequency=int(_num(row.get('limitStepFrequency'), 300) or 300),
            start_qualified_min=int(_num(row.get('startQualifiedTimeSetting'), 6) or 6),
            end_qualified_min=int(_num(row.get('endQualifiedTimeSetting'), 22) or 22),
        )

    def as_dict(self) -> Dict[str, Any]:
        return {
            'range_setting': self.range_setting,
            'step_setting': self.step_setting,
            'required_range_m': self.range_setting * 1000.0,
            'limit_speed': self.limit_speed,
            'limit_stride': self.limit_stride,
            'limit_step_frequency': self.limit_step_frequency,
            'start_qualified_min': self.start_qualified_min,
            'end_qualified_min': self.end_qualified_min,
        }


@dataclass
class Reference:
    """一条可复用的历史记录。"""

    record_id: str
    start_ms: int
    end_ms: int
    sport_time_s: int
    sport_range_km: float
    steps: int
    step_numbers: List[int]
    points: List[Dict[str, Any]]
    limits: Limits
    geofence: List[List[Dict[str, float]]] = _field(default_factory=list)
    remark: str = ''
    status: str = ''
    raw: Dict[str, Any] = _field(default_factory=dict, repr=False)

    @property
    def distance_m(self) -> float:
        return self.sport_range_km * 1000.0

    def summary(self) -> str:
        from tsnrun import redact

        if redact.demo():
            return '<母本记录> <里程_km> km / <步数> 步 / <时长_s> s / <轨迹点数> 点 / <result>'
        if redact.enabled():
            return (f'{redact.record_id(self.record_id, name="母本记录")} '
                    f'{self.sport_range_km:.3f} km / {self.steps} 步 / '
                    f'{self.sport_time_s} s / {len(self.points)} 点 / {self.remark or self.status}')
        return (f'{self.record_id} {self.sport_range_km:.3f} km / {self.steps} 步 / '
                f'{self.sport_time_s} s / {len(self.points)} 点 / {self.remark or self.status}')

    @classmethod
    def from_detail(cls, detail: Dict[str, Any]) -> 'Reference':
        points = [normalize_point(p, i) for i, p in enumerate(as_points(detail.get('gitudeLatitude')))]
        segs = _parse_segments(detail.get('stepNumbers'))
        steps = int(_num(detail.get('step'), 0)) or (points[-1]['e'] if points else 0)
        return cls(
            record_id=str(detail.get('id') or ''),
            start_ms=int(_num(detail.get('startTime'))),
            end_ms=int(_num(detail.get('endTime'))),
            sport_time_s=int(_num(detail.get('sportTime'), 0)),
            sport_range_km=_num(detail.get('sportRange'), 0.0),
            steps=steps,
            step_numbers=segs,
            points=points,
            limits=Limits.from_record(detail),
            geofence=_parse_geofence(detail.get('geofence')),
            remark=str(detail.get('remark') or ''),
            status=str(detail.get('status') or ''),
            raw=dict(detail),
        )


def _parse_segments(raw: Any) -> List[int]:
    if isinstance(raw, list):
        values = raw
    elif isinstance(raw, str) and raw.strip():
        try:
            values = json.loads(raw)
        except ValueError:
            return []
    else:
        return []
    out: List[int] = []
    for item in values:
        try:
            out.append(int(float(item)))
        except (TypeError, ValueError):
            out.append(0)
    return out


def _parse_geofence(raw: Any) -> List[List[Dict[str, float]]]:
    """围栏从 `[{lng,lat} ×4] × N` 归一成 `[[(lat,lon) ×4] × N]`。"""
    if isinstance(raw, str) and raw.strip():
        try:
            raw = json.loads(raw)
        except ValueError:
            return []
    if not isinstance(raw, list):
        return []
    rings: List[List[Dict[str, float]]] = []
    for ring in raw:
        if not isinstance(ring, list):
            continue
        points = []
        for item in ring:
            if not isinstance(item, dict):
                continue
            lat = item.get('lat', item.get('a'))
            lon = item.get('lng', item.get('o', item.get('lon')))
            if lat is None or lon is None:
                continue
            points.append({'lat': _num(lat), 'lng': _num(lon)})
        if len(points) >= 3:
            rings.append(points)
    return rings


class HarvestError(RuntimeError):
    """账号里没有可用记录，或记录不完整。"""


async def list_records(tsn, status: int = 1, max_pages: int = 10) -> List[Dict[str, Any]]:
    """翻页拉某个状态下的全部记录（只读）。"""
    rows: List[Dict[str, Any]] = []
    seen = set()
    page = 1
    while page <= max_pages:
        payload = await tsn.listExerciseRecord(status, '', page)
        batch = _records_of(payload)
        fresh = [row for row in batch if str(row.get('id')) not in seen]
        if not fresh:
            break
        for row in fresh:
            seen.add(str(row.get('id')))
        rows.extend(fresh)
        if len(batch) < 10:
            break
        page += 1
    return rows


def _records_of(payload: Any) -> List[Dict[str, Any]]:
    if isinstance(payload, list):
        return [row for row in payload if isinstance(row, dict)]
    if isinstance(payload, dict):
        for key in ('records', 'data', 'list'):
            value = payload.get(key)
            if isinstance(value, list):
                return [row for row in value if isinstance(row, dict)]
    return []


async def load_reference(tsn, *, prefer_id: str = '', require_qualified: bool = True) -> Reference:
    """挑一条记录当复用母本：优先已合格，其次任意一条带轨迹的。"""
    if prefer_id:
        detail = await tsn.getExerciseRecord(prefer_id)
        ref = Reference.from_detail(detail or {})
        if not ref.points:
            raise HarvestError(f'记录 {prefer_id} 没有轨迹点，无法复用')
        logger.info('指定母本：{}', ref.summary())
        return ref

    qualified = await list_records(tsn, 1)
    candidates = qualified + ([] if require_qualified else await list_records(tsn, 0))
    if not candidates:
        raise HarvestError('账号里没有任何历史记录，无法复用。请先在 App 里正常跑一次。')

    for row in candidates:
        record_id = str(row.get('id') or '')
        if not record_id:
            continue
        detail = await tsn.getExerciseRecord(record_id)
        if not detail:
            continue
        ref = Reference.from_detail(detail)
        if not ref.points or ref.sport_range_km <= 0 or ref.steps <= 0:
            logger.debug('跳过不完整记录 {}', record_id)
            continue
        logger.info('复用母本：{}', ref.summary())
        return ref

    raise HarvestError('历史记录里没有「带完整轨迹」的条目，无法复用。')


def track_bbox(points: Sequence[Dict[str, Any]]) -> Tuple[float, float, float, float]:
    """轨迹包围盒 (min_lat, max_lat, min_lon, max_lon)。"""
    lats = [p['a'] for p in points]
    lons = [p['o'] for p in points]
    return min(lats), max(lats), min(lons), max(lons)


__all__ = [
    'Limits', 'Reference', 'HarvestError', 'POINT_KEYS_REAL',
    'as_points', 'normalize_point', 'list_records', 'load_reference', 'track_bbox',
]
