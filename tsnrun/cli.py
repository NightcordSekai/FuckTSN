# -*- coding: utf-8 -*-
"""命令行：一条龙完成「选学校 → 登录 → 拉母本 → 重建 → 抖动 → 上传」。

典型用法::

    python -m tsnrun schools                 # 看某省学校清单
    python -m tsnrun run                     # 交互式一条龙（推荐）
    python -m tsnrun run -u 学号 -p 密码 -s sysu
    python -m tsnrun run --dry-run           # 只跑到门禁，不发送
    python -m tsnrun peek                    # 只看母本与历史，不改任何东西

所有子命令都支持 `--province`（默认 广东）。
"""
from __future__ import annotations

import argparse
import asyncio
import getpass
import json
import sys
from typing import Any, Dict, List, Optional

from loguru import logger

from tsnrun import gate, harvest, post, redact, reuse, session, school as school_mod


# --------------------------------------------------------------------------- #
# 交互
# --------------------------------------------------------------------------- #

def _ask(prompt: str, default: str = '') -> str:
    tail = f'（默认 {default}）' if default else ''
    try:
        value = input(f'{prompt}{tail}: ').strip()
    except EOFError:
        value = ''
    return value or default


def _ask_password() -> str:
    try:
        return getpass.getpass('密码（输入不显示）: ')
    except (EOFError, KeyboardInterrupt):
        return ''


def _choose(schools: List[school_mod.School]) -> school_mod.School:
    """打印学校列表并让用户选序号。"""
    print(school_mod.render(schools))
    if redact.demo():
        print('  演示模式：清单已换成示例院校，请输入学校代号选择（不显示真实名称）')
    while True:
        raw = _ask(f'选择学校序号 1-{len(schools)}（也可直接输入代号）')
        if not raw:
            continue
        if redact.demo() and raw.isdigit():
            print('  演示模式下不按序号选，请输入学校代号')
            continue
        if raw.isdigit():
            index = int(raw)
            if 1 <= index <= len(schools):
                return schools[index - 1]
            continue
        try:
            return school_mod.pick(schools, raw)
        except school_mod.SchoolNotFound as exc:
            print(f'  {exc}')


def _prompt_credentials(args: argparse.Namespace) -> tuple[str, str]:
    account = args.user or _ask('学号 / 账号')
    password = args.password or _ask_password()
    if not account or not password:
        raise SystemExit('账号或密码为空，已退出')
    return account, password


# --------------------------------------------------------------------------- #
# 打印
# --------------------------------------------------------------------------- #

def _rule(title: str) -> None:
    print(f'\n=== {title} ===')


def _print_run(run: reuse.Run) -> None:
    stride = run.distance_m / run.steps if run.steps else 0.0
    cadence = run.steps / run.used_s * 60 if run.used_s else 0.0
    r = redact
    _rule('待上传记录')
    print(f'  日期      {r.value("日期", run.day)}')
    print(f'  起止      {r.value("开始", run.start_local)} → {r.value("结束", run.end_local)}')
    print(f'  时长      {r.value("时长_s", run.used_s)}'
          + ('' if r.demo() else f'（{run.used_s / 60:.1f} 分钟）'))
    print(f'  里程      {r.value("里程_km", f"{run.distance_m / 1000:.3f}")}')
    if r.demo():
        print(f'  步数      <步数>（步幅 <步幅_m>，步频 <步频_spm>）')
    else:
        print(f'  步数      {run.steps}（步幅 {stride:.3f} m，步频 {cadence:.0f} 步/分）')
    print(f'  配速      {r.value("配速", run.pace)}')
    print(f'  轨迹点    {r.value("轨迹点数", len(run.points))} 个'
          + ('' if r.demo() else f'（原始采样间隔，1–66 s 一点）'))
    print(f'  分段步数  {r.value("分段步数", run.segments)}')
    print(f'  围栏      {r.value("围栏环数", len(run.geofence))} 个环')
    print(f'  identify  {r.uuid_text(run.identify)}')
    if run.source_id:
        print(f'  母本记录  {r.record_id(run.source_id, name="母本记录")}')


def _print_report(report: gate.ComplianceReport) -> None:
    _rule('本地门禁')
    print(f'  {report.summary()}')
    for line in report.detail_lines():
        print(f'  {line}')


# --------------------------------------------------------------------------- #
# 子命令
# --------------------------------------------------------------------------- #

async def cmd_schools(args: argparse.Namespace) -> int:
    schools = await session.list_schools(province=args.province)
    if redact.demo():
        # 演示模式不打印真实清单，改用示例院校（数量也不暴露）
        print(f'{args.province}：<总数> 所')
        print(school_mod.render(schools))
        return 0
    print(f'{args.province}：{len(schools)} 所')
    print(school_mod.render(schools))
    if redact.enabled():
        print('  （脱敏模式：名称与代号已打码，选择时请用 -s 传真实代号）')
    return 0


async def cmd_peek(args: argparse.Namespace) -> int:
    account, password = _prompt_credentials(args)
    sess = await session.login(args.school, account, password, province=args.province,
                               gateway=args.gateway)
    try:
        _rule('账号')
        print(f'  {sess.summary()}')
        print(f'  网关  {redact.gateway(sess.sdk.cloudUrl)}')
        _rule('累计统计')
        stats = await post.statistics(sess.sdk)
        if redact.demo():
            print('  ' + ' '.join(f'{k}=<{k}>' for k in stats) if stats else '  <空>')
        else:
            print(f'  {stats}')
        _rule('最近记录')
        for status, label in ((1, '计入成绩'), (0, '未计入')):
            payload = await sess.sdk.listExerciseRecord(status, '', 1)
            rows = (payload or {}).get('records') or []
            print(f'  [{label}] {len(rows)} 条')
            if redact.demo():
                for _row in rows[:5]:
                    print('    <startTime> <sportRange> km <step> 步 <speed> <remark>')
                continue
            for row in rows[:5]:
                print(f'    {row.get("startTime")} {row.get("sportRange")} km '
                      f'{row.get("step")} 步 {row.get("speed")} {row.get("remark")}')
        ref = await harvest.load_reference(sess.sdk)
        _rule('可复用母本')
        if redact.demo():
            print('  <母本记录> <里程_km> km / <步数> 步 / <时长_s> s / <轨迹点数> 点 / <result>')
        else:
            print(f'  {ref.summary()}')
    finally:
        await sess.aclose()
    return 0


async def cmd_run(args: argparse.Namespace) -> int:
    account, password = _prompt_credentials(args)

    # ---- 1. 学校 ----
    if args.school:
        chosen = await session.resolve(args.school, province=args.province)
    else:
        schools = await session.list_schools(province=args.province)
        chosen = _choose(schools)
    print(f'学校：{redact.school_line(chosen)}')

    # ---- 2. 登录（网关可能是 H5 页，resolve_gateway 会先探再退）----
    sess = await session.login_school(chosen, account, password, gateway=args.gateway)
    try:
        _rule('账号')
        print(f'  {sess.summary()}')
        print(f'  网关  {redact.gateway(sess.sdk.cloudUrl)}')

        # ---- 3. 母本 ----
        ref = await harvest.load_reference(sess.sdk)
        _rule('复用母本')
        if redact.demo():
            print('  <母本记录> <里程_km> km / <步数> 步 / <时长_s> s / <轨迹点数> 点 / <result>')
        else:
            print(f'  {ref.summary()}')

        # ---- 4. 重建 + 抖动 ----
        run = reuse.rebuild(ref, jitter=args.jitter, seed=args.seed)
        _print_run(run)

        # ---- 5. 门禁 ----
        report = gate.check_submission(run.points, run.segments, run.gate_meta(), run.geofence)
        _print_report(report)
        if not report.ok and not args.force:
            print('\n门禁未通过，已停手（加 --force 可忽略）')
            return 2

        if args.dry_run:
            print('\n--dry-run：到此为止，没有发送任何写请求')
            return 0

        # ---- 6. 发送 ----
        if not args.yes:
            confirm = _ask('确认上传这一条？输入 yes 继续')
            if confirm.lower() not in ('yes', 'y'):
                print('已取消')
                return 0

        before = await post.statistics(sess.sdk)
        face = b'' if args.no_face else await post.load_face(sess.sdk)
        _rule('上传')
        result = await post.send(sess.sdk, run, face, with_face=not args.no_face)
        verdict = post.verdict(result)
        after = await post.statistics(sess.sdk)

        _rule('回读')
        readback = result.get('readback') or {}
        if redact.demo():
            for key, _val in readback.items():
                print(f'  {key}: <{key}>')
        elif redact.enabled():
            for key, val in readback.items():
                print(f'  {key}: {redact.value(key, val)}')
        else:
            print(json.dumps(readback, ensure_ascii=False, indent=2))
        _rule('统计变化')
        if redact.enabled():
            print(f'  前 {sorted(before)} 共 {len(before)} 项')
            print(f'  后 {sorted(after)} 共 {len(after)} 项')
        else:
            print(f'  前 {before}')
            print(f'  后 {after}')
        _rule('结论')
        print(('  ✔ ' if verdict['ok'] else '  ✘ ') + str(verdict['reason']))

        if args.save:
            _save(args.save, {'run': run.meta(), 'result': result, 'verdict': verdict,
                              'statistics': {'before': before, 'after': after}})
            print(f'  已存 {args.save}')
        return 0 if verdict['ok'] else 3
    finally:
        await sess.aclose()


def _save(path: str, payload: Dict[str, Any]) -> None:
    with open(path, 'w', encoding='utf-8') as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)


# --------------------------------------------------------------------------- #
# 参数
# --------------------------------------------------------------------------- #

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='tsnrun',
        description='校园阳光跑记录复用工具（仅用于自己账号的离线数据整理与自查）',
    )
    parser.add_argument('-v', '--verbose', action='store_true', help='打印调试日志')
    sub = parser.add_subparsers(dest='cmd', required=True)

    def redact_flags(p: argparse.ArgumentParser, *, top: bool = False) -> None:
        """脱敏开关。子命令上也挂一份（SUPPRESS 让顶层值不被覆盖），
        `tsnrun --demo schools` 和 `tsnrun schools --demo` 都成立。"""
        default = False if top else argparse.SUPPRESS
        p.add_argument('--redact', action='store_true', default=default,
                       help='输出脱敏：学校/学号/昵称/院系/ID/UUID 打码，适合贴日志')
        p.add_argument('--demo', action='store_true', default=default,
                       help='演示模式：学校改用知名院校，数值换成 <字段名>，可录屏公开')

    redact_flags(parser, top=True)

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument('--province', default='广东', help='省份（默认 广东）')
        p.add_argument('-u', '--user', default='', help='学号 / 账号')
        p.add_argument('-p', '--password', default='', help='密码（不填则交互输入）')
        p.add_argument('-s', '--school', default='', help='学校代号或名称片段')
        p.add_argument('-g', '--gateway', default='',
                       help='强制指定业务网关（默认自动探测，见 docs/FINDINGS.md 第 1 节）')
        redact_flags(p)

    p_schools = sub.add_parser('schools', help='列出学校')
    p_schools.add_argument('--province', default='广东')
    redact_flags(p_schools)
    p_schools.set_defaults(func=cmd_schools)

    p_peek = sub.add_parser('peek', help='只看账号状态与可复用母本，不发任何写请求')
    common(p_peek)
    p_peek.set_defaults(func=cmd_peek)

    p_run = sub.add_parser('run', help='一条龙：拉母本 → 重建 → 抖动 → 门禁 → 上传')
    common(p_run)
    p_run.add_argument('--jitter', type=float, default=reuse.DEFAULT_JITTER,
                       help=f'抖动幅度（默认 {reuse.DEFAULT_JITTER} = ±0.5%%）')
    p_run.add_argument('--seed', type=int, default=None, help='随机种子（便于复现）')
    p_run.add_argument('--dry-run', action='store_true', help='只跑到门禁')
    p_run.add_argument('--yes', action='store_true', help='不询问直接上传')
    p_run.add_argument('--force', action='store_true', help='门禁不通过也继续')
    p_run.add_argument('--no-face', action='store_true', help='跳过人脸三连')
    p_run.add_argument('--save', default='', help='把结果存成 JSON')
    p_run.set_defaults(func=cmd_run)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    redact.set_enabled(getattr(args, 'redact', False))
    redact.set_demo(getattr(args, 'demo', False))
    logger.remove()
    logger.add(sys.stderr, level='DEBUG' if args.verbose else 'INFO',
               format='<level>{level: <7}</level> {message}')
    try:
        return asyncio.run(args.func(args))
    except KeyboardInterrupt:
        print('\n已中断')
        return 130
    except (harvest.HarvestError, post.UploadError, school_mod.SchoolNotFound) as exc:
        print(f'\n✘ {exc}')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
