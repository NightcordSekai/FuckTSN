# -*- coding: utf-8 -*-
"""把一条真实合格记录改造成「今天刚跑完」的一次跑步，并做 0.5% 量级的微抖动。

思路
----
真实 App 的一次跑步由三部分组成：

1. **轨迹**：`gitudeLatitude` 里的采样点（1–66 s 一点，不是每秒一点），
   相邻点距离约 13 m，弦长总和 ≈ 上报里程的 0.98 倍。
2. **步数曲线**：每个点的 `e` 是累计步数，末点等于总步数。
3. **标量**：里程 / 时长 / 配速 / 步数 / 卡路里，服务端只信这几个上报值。

复用一条合格记录时，只做三件事：

* **平移时间轴**到「刚才」，保留原始采样间隔序列（含空档），这样时序形态
  与真机一致；
* 对坐标/速度/步数施加 ±0.5% 的微抖动（默认 0.5%，可调）；
* 重算所有派生标量（里程、配速、avgSpeed、步频、步幅、卡路里），
  保证彼此自洽。

全程不改变轨迹形状、不改变围栏归属，因此判定结果与母本一致。
"""
from __future__ import annotations

import datetime as _dt
import math
import random
import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

from loguru import logger

from tsnrun import harvest
from tsnrun.harvest import Limits, Reference

#: 抖动幅度（相对值）：坐标、速度、步数都按这个比例上下浮动
DEFAULT_JITTER = 0.005

#: 地球半径（米），与真实 GPS 换算一致
EARTH_RADIUS_M = 6371008.8

#: 中国时区
TZ = _dt.timezone(_dt.timedelta(hours=8))


def haversine(a: Dict[str, Any], b: Dict[str, Any]) -> float:
    """两点球面距离（米）。"""
    lat1, lon1 = math.radians(a['a']), math.radians(a['o'])
    lat2, lon2 = math.radians(b['a']), math.radians(b['o'])
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(min(1.0, h)))


def chain_length(points: Sequence[Dict[str, Any]]) -> float:
    return sum(haversine(a, b) for a, b in zip(points, points[1:]))


def pace_text(seconds: float, meters: float) -> str:
    """配速串，真实 App 的形态是 07'16"（ASCII 撇号 + 双引号）。"""
    if meters <= 0 or seconds <= 0:
        return '00\'00"'
    per_km = seconds / (meters / 1000.0)
    minutes, rest = divmod(int(round(per_km)), 60)
    return f"{minutes:02d}'{rest:02d}\""


@dataclass
class Run:
    """一次待上报的跑步。"""

    day: str
    start_ms: int
    end_ms: int
    used_s: int
    distance_m: float
    steps: int
    segments: List[int]
    points: List[Dict[str, Any]]
    limits: Limits
    geofence: List[List[Dict[str, float]]]
    identify: str
    pace: str
    source_id: str = ''

    @property
    def start_local(self) -> str:
        return _dt.datetime.fromtimestamp(self.start_ms / 1000.0, TZ).strftime('%Y-%m-%d %H:%M:%S')

    @property
    def end_local(self) -> str:
        return _dt.datetime.fromtimestamp(self.end_ms / 1000.0, TZ).strftime('%Y-%m-%d %H:%M:%S')

    def meta(self) -> Dict[str, Any]:
        return {
            'sport_range_km': round(self.distance_m / 1000.0, 3),
            'distance_m': round(self.distance_m, 2),
            'sport_time_s': self.used_s,
            'total_steps': self.steps,
            'identify': self.identify,
            'start_ts_ms': self.start_ms,
            'end_ts_ms': self.end_ms,
            'pace': self.pace,
            'point_count': len(self.points),
            'ok_point_count': len(self.points),
            'sport_type': '1',
            'face_ok': True,
            'source_id': self.source_id,
            **self.limits.as_dict(),
        }

    def gate_meta(self) -> Dict[str, Any]:
        """给 `gate.check_submission` 用的 meta（键名与门禁对齐）。"""
        return self.meta()

    def summary(self) -> str:
        from tsnrun import redact

        if redact.demo():
            return ('<日期> <开始> → <结束> <里程_km> km / <步数> 步 / <时长_s> s / '
                    '<配速> / <轨迹点数> 点')
        stride = self.distance_m / self.steps if self.steps else 0
        cadence = self.steps / self.used_s * 60 if self.used_s else 0
        return (f'{self.day} {self.start_local} → {self.end_local} '
                f'{self.distance_m / 1000:.3f} km / {self.steps} 步 / '
                f'{self.used_s} s / {self.pace} / 步幅 {stride:.3f} m / 步频 {cadence:.0f} spm / '
                f'{len(self.points)} 点')


def rebuild(ref: Reference, *, end_at_ms: Optional[int] = None,
            jitter: float = DEFAULT_JITTER, seed: Optional[int] = None,
            keep_day: bool = False) -> Run:
    """把母本改造成「刚跑完」的一次跑步。

    :param ref: 历史合格记录
    :param end_at_ms: 期望的结束时间（毫秒）。默认「现在」。
    :param jitter: 相对抖动幅度，0.005 = ±0.5%
    :param seed: 随机种子，便于复现
    :param keep_day: True 时保留母本的日期，只重排时钟（不推荐，服务端比对 addTime）
    """
    rng = random.Random(seed if seed is not None else uuid.uuid4().int)
    if not ref.points:
        raise ValueError('母本没有轨迹点')

    span_ms = int(ref.points[-1]['t'] * 1000) - int(ref.points[0]['t'] * 1000)
    span_ms = max(span_ms, int(ref.sport_time_s * 1000))

    end_ms = int(end_at_ms) if end_at_ms else int(_dt.datetime.now(TZ).timestamp() * 1000)
    start_ms = end_ms - span_ms

    # ---- 1. 时间轴平移：保留原始采样间隔序列 ----
    base = ref.points[0]['t'] * 1000.0
    points: List[Dict[str, Any]] = []
    for index, src in enumerate(ref.points):
        offset = src['t'] * 1000.0 - base
        stamp = (start_ms + offset) / 1000.0
        scale = 1.0 + rng.uniform(-jitter, jitter)
        points.append({
            'a': round(src['a'] + _lat_offset(rng, jitter), 12),
            'o': round(src['o'] + _lon_offset(rng, jitter), 12),
            's': round(max(0.0, src['s'] * scale), 6),
            't': round(stamp, 3),
            'c': int(src['c']),
            'e': 0,
            'i': bool(src['i']) if index < len(ref.points) - 1 else True,
            'l': 1,
        })

    # ---- 2. 步数曲线：末点步数 ±0.5%，中间按原比例 ----
    total_steps = int(round(ref.steps * (1.0 + rng.uniform(-jitter, jitter))))
    total_steps = max(total_steps, ref.limits.step_setting)
    raw_cum = [p['e'] for p in ref.points]
    tail = raw_cum[-1] or 1
    for point, value in zip(points, raw_cum):
        point['e'] = int(round(value / tail * total_steps))
    points[-1]['e'] = total_steps
    for index in range(len(points) - 2, -1, -1):
        if points[index]['e'] > points[index + 1]['e']:
            points[index]['e'] = points[index + 1]['e']

    # ---- 3. 里程：按抖动后的坐标重算，再叠加 ±0.5% ----
    measured = chain_length(points)
    # 真实合格记录：上报 = 弦长 / 0.986，即上报比弦长多约 1.4%
    distance_m = measured / 0.986 * (1.0 + rng.uniform(-jitter, jitter))

    # 分段步数：按母本的分段比例重分配，保证求和相等
    segments = _redistribute(ref.step_numbers, total_steps, rng, jitter)

    used_s = int(round(span_ms / 1000.0))
    identify = str(uuid.uuid4()).upper()
    day = _dt.datetime.fromtimestamp(start_ms / 1000.0, TZ).strftime('%Y-%m-%d')

    run = Run(
        day=day,
        start_ms=start_ms,
        end_ms=start_ms + span_ms,
        used_s=used_s,
        distance_m=distance_m,
        steps=total_steps,
        segments=segments,
        points=points,
        limits=ref.limits,
        geofence=ref.geofence,
        identify=identify,
        pace=pace_text(used_s, distance_m),
        source_id=ref.record_id,
    )
    logger.info('重建完成：{}', run.summary())
    return run


def _lat_offset(rng: random.Random, jitter: float) -> float:
    """纬度方向 ±(0.5% × 13 m) ≈ ±6.5 cm 的位置抖动，肉眼不可见。"""
    return rng.uniform(-1.0, 1.0) * jitter * 13.0 / 111320.0


def _lon_offset(rng: random.Random, jitter: float) -> float:
    return rng.uniform(-1.0, 1.0) * jitter * 13.0 / (111320.0 * 0.917)


def _redistribute(segments: Sequence[int], total: int, rng: random.Random,
                  jitter: float) -> List[int]:
    """按母本比例重分配步数分段，并做 ±0.5% 抖动，最后抹平余数。"""
    base = [max(0, int(v)) for v in segments] or [total]
    raw = [v * (1.0 + rng.uniform(-jitter, jitter)) for v in base]
    scale = total / sum(raw) if sum(raw) else 1.0
    out = [int(round(v * scale)) for v in raw]
    # 抹平余数：从最大的桶里加减
    diff = total - sum(out)
    guard = 0
    while diff != 0 and guard < 10000:
        index = out.index(max(out)) if diff < 0 else out.index(min(out))
        step = 1 if diff > 0 else -1
        if out[index] + step < 0:
            break
        out[index] += step
        diff -= step
        guard += 1
    return out


def to_payload(run: Run) -> Dict[str, Any]:
    """转成 SDK 的 `addExerciseRecord` 入参（字段名与真实 App 一致）。"""
    distance_km = run.distance_m / 1000.0
    hours = run.used_s / 3600.0 if run.used_s else 0.0
    avg_speed = distance_km / hours if hours else 0.0
    return {
        'sportType': 1,
        'startTime': run.start_ms,
        'endTime': run.end_ms,
        'sportTime': run.used_s,
        'sportRange': f'{distance_km:.2f}',
        'speed': run.pace,
        'avgSpeed': f'{avg_speed:.3f}',
        'gitudeLatitude': run.points,
        'stepNumbers': run.segments,
        'identify': run.identify,
        'stepCount': run.steps,
        'elapsedSeconds': run.used_s,
        'distanceMeters': run.distance_m,
        'trackPoints': run.points,
        'geofence': run.geofence,
    }


__all__ = [
    'Run', 'rebuild', 'to_payload', 'pace_text', 'haversine', 'chain_length',
    'DEFAULT_JITTER', 'TZ',
]
