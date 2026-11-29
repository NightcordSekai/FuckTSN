# -*- coding: utf-8 -*-
"""把一条重建好的跑步交给服务端：人脸三连 + addExerciseRecord + 回读。

真实 App 的上传顺序（抓包实测）：

1. `exerciseRunningFace` 传 **3 张**人脸，`type` 依次 1/2/3，`identify` 用同一个
   UUID，`coordinates` 是「经度,纬度」字符串，分别取轨迹的**首点 / 中点 / 末点**；
2. `addExerciseRecord` 一次性提交全部标量 + 轨迹 + 分段步数；
3. 1~2 秒后 `getExerciseRecord` 回读，看 `sportStatus` / `reachRange` / `remark`。

任何一步不符合预期就抛异常，由上层决定停手。
"""
from __future__ import annotations

import asyncio
import json
import time
import urllib.request
from typing import Any, Dict, List, Sequence

from loguru import logger

from tsnrun import gate, redact, reuse

#: 人脸文件名
FACE_NAME = 'face.jpg'

#: 上传完到回读之间的等待（真实 App 也是这个量级）
READBACK_DELAY_S = 1.5

#: 人脸下载超时
FACE_TIMEOUT_S = 30.0


class UploadError(RuntimeError):
    """上传链路出现非预期结果。"""


# --------------------------------------------------------------------------- #
# 人脸
# --------------------------------------------------------------------------- #

def face_url(user_info: Dict[str, Any]) -> str:
    """从 `getLoginUserInfo()` 的返回里取人脸地址。"""
    if not isinstance(user_info, dict):
        return ''
    for key in ('imageRouteUrl', 'imageUrl', 'faceUrl', 'avatar'):
        value = user_info.get(key)
        if isinstance(value, str) and value.startswith('http'):
            return value
    return ''


def fetch_face(url: str, *, timeout: float = FACE_TIMEOUT_S) -> bytes:
    """下载人脸原图。这个地址是对象存储直链，不需要登录态。"""
    if not url:
        raise UploadError('账号没有可用的人脸照片（getLoginUserInfo 里没有 imageRouteUrl）')
    request = urllib.request.Request(url, headers={'User-Agent': 'okhttp/4.9.0'})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = response.read()
    if not payload:
        raise UploadError('人脸照片下载为空')
    logger.info('人脸照片 {} 字节', len(payload) if not redact.enabled() else '<字节数>')
    return payload


async def load_face(tsn) -> bytes:
    """登录后取自己的人脸照片。"""
    info = await tsn.getLoginUserInfo()
    url = face_url(info or {})
    return await asyncio.to_thread(fetch_face, url)


# --------------------------------------------------------------------------- #
# 上传
# --------------------------------------------------------------------------- #

def face_anchors(points: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """人脸三连的位置：首点、中点、末点（与真实 App 一致）。"""
    if not points:
        raise UploadError('没有轨迹点，无法定位人脸拍摄位置')
    return [points[0], points[len(points) // 2], points[-1]]


def _coord(point: Dict[str, Any]) -> str:
    return f'{float(point["o"]):.6f},{float(point["a"]):.6f}'


async def upload_faces(tsn, run: reuse.Run, face: bytes) -> Dict[str, Any]:
    """上传三张人脸。返回 {'ok': bool, 'steps': [...]}。"""
    results = []
    ok = True
    for index, point in enumerate(face_anchors(run.points), start=1):
        value = await tsn.exerciseRunningFace(face, _coord(point), run.identify,
                                              runType=1, faceType=index)
        accepted = value is True or value == 'true' or value == 1
        ok = ok and accepted
        results.append({'type': index, 'coordinates': _coord(point), 'result': value})
        logger.info('人脸 {}/3 -> {}', index, value)
        if not accepted:
            logger.warning('人脸 {} 未被接受，后续 isFaceStatus 会判 0', index)
    return {'ok': ok, 'steps': results}


def submit_params(run: reuse.Run) -> Dict[str, Any]:
    """组装 `addExerciseRecord` 的实参。"""
    payload = reuse.to_payload(run)
    return {
        'sportType': payload['sportType'],
        'startTime': payload['startTime'],
        'endTime': payload['endTime'],
        'sportTime': payload['sportTime'],
        'sportRange': payload['sportRange'],
        'speed': payload['speed'],
        'avgSpeed': payload['avgSpeed'],
        'gitudeLatitude': json.dumps(payload['gitudeLatitude'], ensure_ascii=False, separators=(',', ':')),
        'stepNumbers': json.dumps(payload['stepNumbers'], separators=(',', ':')),
        'isSequencePoint': '0',
        'pointList': '[]',
        'okPointList': '[]',
        'isFaceStatus': 1,
        'uploadType': 0,
        'identify': payload['identify'],
        'geofence': json.dumps(run.geofence, ensure_ascii=False, separators=(',', ':')),
        'limitSpeed': run.limits.limit_speed,
        'limitStride': run.limits.limit_stride,
        'limitStepFrequency': run.limits.limit_step_frequency,
        'gpsDistance': payload['sportRange'],
        'trackPoints': payload['trackPoints'],
        'stepCount': payload['stepCount'],
        'elapsedSeconds': payload['elapsedSeconds'],
        'distanceMeters': payload['distanceMeters'],
    }


async def send(tsn, run: reuse.Run, face: bytes, *, with_face: bool = True) -> Dict[str, Any]:
    """完整上传一条记录并回读。"""
    report = gate.check_submission(run.points, run.segments, run.gate_meta(), run.geofence)
    if not report.ok:
        raise UploadError('本地门禁未通过：' + report.summary())

    faces: Dict[str, Any] = {'ok': False, 'steps': []}
    if with_face and face:
        faces = await upload_faces(tsn, run, face)

    params = submit_params(run)
    started = time.monotonic()
    response, record_id = await tsn.addExerciseRecord(**params)
    elapsed = time.monotonic() - started
    logger.info('addExerciseRecord -> id={} 用时 {:.2f}s', redact.record_id(record_id), elapsed)

    await asyncio.sleep(READBACK_DELAY_S)
    detail = await tsn.getExerciseRecord(record_id) if record_id else {}

    return {
        'record_id': str(record_id or ''),
        'response': response,
        'elapsed_s': round(elapsed, 2),
        'face': faces,
        'readback': _readback(detail or {}),
        'request': {
            'sportRange': params['sportRange'],
            'sportTime': params['sportTime'],
            'speed': params['speed'],
            'avgSpeed': params['avgSpeed'],
            'stepCount': params['stepCount'],
            'pointCount': len(run.points),
            'identify': params['identify'],
            'startTime': params['startTime'],
            'endTime': params['endTime'],
        },
    }


def _readback(detail: Dict[str, Any]) -> Dict[str, Any]:
    keys = ('status', 'sportStatus', 'reachRange', 'remark', 'remarkExp', 'step',
            'sportRange', 'speed', 'sportTime', 'avgSpeed', 'calorie', 'stride',
            'avgStep', 'addTime', 'startTime', 'endTime', 'isFaceStatus', 'identify')
    out = {key: detail.get(key) for key in keys if key in detail}
    out['_qualified'] = str(detail.get('sportStatus')) == '1' and detail.get('reachRange') not in (None, '', '0', '0.00')
    return out


def verdict(result: Dict[str, Any]) -> Dict[str, Any]:
    """把回读结果翻译成「通过 / 不通过 + 原因」。"""
    readback = result.get('readback') or {}
    if not result.get('record_id'):
        return {'ok': False, 'reason': '服务端没有返回记录 ID，可能根本没写库', 'readback': readback}
    if readback.get('_qualified'):
        return {'ok': True, 'reason': f"计入成绩 {readback.get('reachRange')} km", 'readback': readback}
    remark = readback.get('remark') or ''
    status = readback.get('sportStatus')
    if '黑名单' in remark or '作弊' in remark:
        return {'ok': False, 'reason': f'账号被判异常：{remark}', 'readback': readback}
    if status in (None, '', '0'):
        return {'ok': False, 'reason': f'记录已落库但未计入成绩（sportStatus={status}, remark={remark!r}）',
                'readback': readback}
    return {'ok': False, 'reason': f'未知状态 sportStatus={status} remark={remark!r}', 'readback': readback}


async def statistics(tsn) -> Dict[str, Any]:
    """拉一次累计统计，用于确认「总数 / 总里程」有没有变化。"""
    payload = await tsn.statisticsExerciseRecord()
    if not isinstance(payload, dict):
        return {}
    keys = ('allNum', 'qualifyTotalCountSunRun', 'totalCountZongSunRun', 'totalRangeZongSunRun',
            'leaveTotalCountZongSunRun', 'leaveTotalRangeZongSunRun')
    return {key: payload.get(key) for key in keys if key in payload}


__all__ = [
    'UploadError', 'face_url', 'fetch_face', 'load_face', 'face_anchors',
    'upload_faces', 'submit_params', 'send', 'verdict', 'statistics', 'FACE_NAME',
]
