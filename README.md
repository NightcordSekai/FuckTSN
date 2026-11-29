# tsnrun

校园「阳光跑 / 阳光晨跑」记录复用工具（Python 3.9+，仅用自己账号）。

一句话流程：**选学校 → 输账号密码 → 自动取一张历史合格记录的轨迹 → 平移到现在 → 做 0.5% 的微抖动 → 过一遍本地门禁 → 上传 → 回读结果**。

- 不写死任何学校、学号、坐标、UUID；
- 学校清单来自平台公开接口，107 所广东高校一个不改就能跑；
- 全部逻辑可离线跑：`--dry-run` 只到门禁，一个写请求都不发。

> ⚠️ 这个仓库是**协议研究 + 数据自检**工具。它不会、也没法帮你「凭空创造」运动量：
> 它只会把**你自己已经跑出来的合格记录**重新表达一次。请只在自己的账号上使用，
> 并自行确认所在学校的校规允许这种数据整理方式。

---

## 安装

```bash
git clone <this-repo> tsnrun
cd tsnrun
python -m venv .venv
.venv/Scripts/activate      # Windows
# source .venv/bin/activate # macOS / Linux
pip install -r requirements.txt
```

依赖只有三个：`httpx`、`pycryptodome`、`loguru`。

## 三步上手

```bash
# 1) 看有哪些学校（不需要账号）
python -m tsnrun schools --province 广东

# 2) 只看账号状态 + 可复用的母本，不发任何写请求
python -m tsnrun peek -s <学校代号> -u <学号>

# 3) 一条龙（会先打印完整数据与门禁结果，再问你要不要发）
python -m tsnrun run -s <学校代号> -u <学号>
```

`-s` 可以写学校代号（如 `sysu`）也可以写名字片段（如 `大学`）；不写就进入交互式挑选。
密码永远交互输入，不接受命令行明文，也不会写进任何文件。

**网关是自动探测的**：清单里的 `school_url` 有的填的是学校自己的 H5 页面（只认页面不认接口），
`school.resolve_gateway()` 会按「域名根 → `/h5` → 原址」逐个探，判据是登录接口回平台风格的 JSON；
全不通时按 `endpoints.FALLBACK_GATEWAYS` 退回平台侧业务域名。都不行就用 `-g <网关地址>`
手工指定你在抓包里看到的那个。

### 只想看看会传什么

```bash
python -m tsnrun run -s <代号> -u <学号> --dry-run --seed 42
```

输出形如：

```
=== 复用母本 ===
  <记录ID> 2.250 km / 1195 步 / 982 s / 111 点 / 合格

=== 待上传记录 ===
  日期      2026-11-29
  起止      2026-11-29 15:12:43 → 2026-11-29 15:30:20
  时长      1057 s（17.6 分钟）
  里程      2.258 km
  步数      1190（步幅 1.897 m，步频 68 步/分）
  配速      07'48"
  轨迹点    111 个（原始采样间隔，1–66 s 一点）
  分段步数  [98, 73, 141, 102, 119, 106, 45, 0, 0, 0, 103, 79, 131, 68, 125, 0, 0]
  围栏      4 个环

=== 本地门禁 ===
  合格门禁[balanced] 通过：致命 0 警告 0  指标 distance_m=2257.63 ...
```

## 命令一览

| 命令 | 作用 | 是否写库 |
|---|---|---|
| `schools` | 列省份下的学校 | 否 |
| `peek` | 账号信息、累计统计、最近记录、可复用母本 | 否 |
| `run` | 完整一条龙 | 是（除非 `--dry-run`） |

`run` 的关键开关：

| 开关 | 默认 | 说明 |
|---|---|---|
| `--dry-run` | 关 | 只到门禁，不发写请求 |
| `--jitter` | `0.005` | 抖动幅度，0.005 = ±0.5% |
| `--seed` | 随机 | 固定随机种子，便于复现同一份数据 |
| `--yes` | 关 | 跳过确认 |
| `--force` | 关 | 门禁不通过也继续 |
| `--no-face` | 关 | 跳过人脸三连（会被判 `isFaceStatus=0`） |
| `--save FILE` | 关 | 把这次的结果落成 JSON |
| `--redact` | 关 | 输出打码：学校名/代号/昵称/学号/院系/记录 ID 全部遮蔽 |
| `--demo` | 关 | 演示档：学校换成一所知名院校，所有数值换成 `<字段名>` |

退出码：`0` 成功或 dry-run，`1` 参数/网络/协议错误，`2` 门禁不通过，`3` 已上传但未计入成绩，`130` 中断。

### 想截图 / 录屏 / 贴日志

```bash
python -m tsnrun schools --demo
python -m tsnrun run -s <代号> -u <学号> --dry-run --demo --seed 42
```

`--demo` 的输出长这样，可以直接公开：

```
学校：<知名院校>（<代号>，id=<id>，网关=<网关>）

=== 账号 ===
  <知名院校>（<代号>） · 昵称 <昵称> · 学号 <学号> · 院系 <院系>

=== 待上传记录 ===
  里程      <里程_km>
  步数      <步数>（步幅 <步幅_m>，步频 <步频_spm>）
  配速      <配速>
  轨迹点    <轨迹点数> 个
  identify  <identify>
```

两档模式的区别：`--redact` 保留结构、只打掉能指认到人的部分（`XX大学` / `a***` / `张*`）；
`--demo` 连数值都不给，只留字段名，学校换成清单里一所知名院校（同一进程内固定）。
两者都**只替换不改结构**，行数与字段名和真实输出完全一致，可以逐行对照。
也可以用环境变量 `TSN_REDACT=1` / `TSN_DEMO=1`，全局生效。

## 它是怎么工作的

```
schools  →  公开接口拉省份 / 学校清单        （无账号）
login    →  学校网关 + 账号密码 → access_token
harvest  →  listExerciseRecord(status=1) → getExerciseRecord(id)
           拿到轨迹 gitudeLatitude、分段步数、阈值、围栏
reuse    →  平移时间轴 + ±0.5% 抖动 + 重算派生量
gate     →  16 组一致性检查（协议 / 服务端 / 经验 / 画像）
post     →  人脸三连 + addExerciseRecord + getExerciseRecord 回读
```

模块对应：

| 模块 | 职责 |
|---|---|
| `tsnrun/school.py` | 匿名学校发现 + 网关探测/回退 |
| `tsnrun/session.py` | 登录、会话 |
| `tsnrun/harvest.py` | 拉历史合格记录，标准化成 `Reference` |
| `tsnrun/reuse.py` | 时间轴平移、抖动、重算、组包 |
| `tsnrun/gate.py` | 上传前自检 |
| `tsnrun/post.py` | 人脸、上传、回读、判定 |
| `tsnrun/cli.py` | 命令行 |
| `tsnrun/public.py` | 业务接口（加解密、签名） |
| `tsnrun/base.py` / `http.py` | 传输层、公版网关 |
| `tsnrun/crypto.py` / `protocol.py` / `submit.py` / `env.py` | AES·RSA、响应分类、风控位、设备环境 |
| `tsnrun/routes.py` / `endpoints.py` | 路由表、平台常量 |
| `buckets.py` / `geo.py` / `device.py` / `config.py` / `log.py` / `errors.py` / `resilient.py` | 步数分桶、坐标数学、设备画像、配置、日志、错误码、重试 |

离线自检（不需要账号、不联网）：

```bash
python -m pytest tests -q
# 或
python -m tests.test_smoke
```

## 文档

- [docs/FINDINGS.md](docs/FINDINGS.md) —— 协议与判定规则的全部实测结论（**先读这篇**）
- [docs/REUSE.md](docs/REUSE.md) —— 为什么可以复用合格记录、怎么抖、抖哪些
- [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) —— 踩过的坑与报错对照表

## 边界

- 只处理**自己账号**的数据；仓库里没有任何账号、密码、学号、坐标或学校标识。
- 上传成功后回读 `sportStatus != 1`，工具会以退出码 `3` 结束并原样打印服务端的理由，不做重试。
- 频次限制、黑名单等平台侧规则由平台判定，本工具不复刻也不绕过判定逻辑 —— 它只是把数据整理成「自洽」的样子，能不能计入由服务端决定。

## License

MIT
