# -*- coding: utf-8 -*-
"""离线自检：不需要账号、不联网，验证「重建 → 抖动 → 门禁」这条主链路。

    python -m pytest tests -q
    python -m tests.test_smoke
"""
from __future__ import annotations

import math
import random
import sys
from typing import Any, Dict, List

from tsnrun import gate, harvest, reuse


def synthetic_reference(points: int = 111, steps: int = 1195, seconds: int = 982) -> harvest.Reference:
    """造一条「形态像真机」的母本：非等间隔采样、环形轨迹、步数递增。"""
    rng = random.Random(7)
    start = 1793962207.0
    rows: List[Dict[str, Any]] = []
    clock = 0.0
    offset = 0
    # 175 m 半径跑两圈 ≈ 2.2 km，与真实合格记录的里程量级一致
    radius_lat = 175.0 / 111320.0
    radius_lon = 175.0 / (111320.0 * math.cos(math.radians(30.0)))
    for index in range(points):
        gap = 0 if index == 0 else rng.choice([1, 1, 1, 2, 3, 4, 6, 9, 14, 22, 46])
        clock += gap
        if index == points - 1:
            clock = float(seconds)
        angle = index / points * 2 * math.pi * 2
        lat = 30.0 + radius_lat * math.sin(angle) + rng.uniform(-0.00002, 0.00002)
        lon = 120.0 + radius_lon * math.cos(angle) + rng.uniform(-0.00002, 0.00002)
        offset = int(round(steps * index / (points - 1)))
        rows.append({
            'a': round(lat, 12), 'o': round(lon, 12),
            's': round(rng.uniform(0.3, 4.2), 6),
            't': round(start + clock, 3), 'c': index * 9 + 4,
            'e': offset, 'i': index == points - 1, 'l': 1,
        })
    rows[-1]['e'] = steps
    segments = [steps // 17] * 17
    segments[0] += steps - sum(segments)
    fence = [[
        {'lat': 30.01, 'lng': 119.99}, {'lat': 30.01, 'lng': 120.01},
        {'lat': 29.99, 'lng': 120.01}, {'lat': 29.99, 'lng': 119.99},
    ]]
    limits = harvest.Limits()
    return harvest.Reference(
        record_id='test-0001',
        start_ms=int(rows[0]['t'] * 1000),
        end_ms=int(rows[-1]['t'] * 1000),
        sport_time_s=seconds,
        sport_range_km=2.25,
        steps=steps,
        step_numbers=segments,
        points=[harvest.normalize_point(row, i) for i, row in enumerate(rows)],
        limits=limits,
        geofence=fence,
        remark='合格10',
        status='1',
        raw={},
    )


def main() -> int:
    ref = synthetic_reference()
    print(f'母本 {ref.summary()}')

    failures = 0
    for seed in (1, 2, 3, 42, 99):
        run = reuse.rebuild(ref, jitter=reuse.DEFAULT_JITTER, seed=seed)
        report = gate.check_submission(run.points, run.segments, run.gate_meta(), run.geofence)
        assert sum(run.segments) == run.steps, '分段步数求和不等于总步数'
        assert run.points[-1]['e'] == run.steps, '末点累计步数不等于总步数'
        assert run.points[-1]['i'] is True, '末点必须是暂停点'
        span = ref.points[-1]['t'] - ref.points[0]['t']
        assert run.used_s == int(round(span)), f'时长与点串不一致（{run.used_s} vs {span:.1f}）'
        fatal = [issue for issue in report.issues if issue.is_fatal] if hasattr(report, 'issues') else []
        mark = '✔' if report.ok else '✘'
        print(f'  {mark} seed={seed:<3} {report.summary()}')
        for line in report.detail_lines():
            print(f'      {line}')
        if not report.ok:
            failures += 1
        del fatal

    # 抖动幅度必须真的在 0.5% 量级
    run = reuse.rebuild(ref, jitter=0.005, seed=5)
    drift = max(abs(a['a'] - b['a']) for a, b in zip(ref.points, run.points))
    print(f'  坐标最大漂移 {drift * 111320:.1f} m（应远小于 1 m）')
    assert drift * 111320 < 1.0, '坐标漂移过大'

    print('\n全部通过' if not failures else f'\n{failures} 个种子未通过')
    return 0 if not failures else 1


def test_smoke() -> None:
    """pytest 入口：与 `python -m tests.test_smoke` 完全等价。"""
    assert main() == 0


if __name__ == '__main__':
    sys.exit(main())
