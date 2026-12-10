# tsnrun

校园阳光跑记录复用工具。Python 3.10+，依赖 `httpx` / `pycryptodome` / `loguru`。

它将账号下一条已有的合格记录作为模板：平移时间轴到当前时刻，对坐标、速度、步数施加 ±0.5% 的扰动，重算全部派生字段，经本地一致性检查后提交，并回读服务端判定结果。

处理流程：

```
选学校 → 登录 → 取模板记录 → 重建轨迹 → 本地自检 → 提交 → 回读
```

设计约束：

- 不含任何学校、账号、坐标、UUID 的硬编码值；
- 学校清单取自平台公开接口，广东 107 所高校无需改动即可使用；
- 全流程支持离线预演，`--dry-run` 在执行到自检为止，不发出写请求。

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

## 快速开始

```bash
# 1) 列出某省份的学校，无需账号
python -m tsnrun schools --province 广东

# 2) 查看账号状态与可用模板记录，不发出写请求
python -m tsnrun peek -s <学校代号> -u <学号>

# 3) 完整流程：先打印待提交数据与自检结果，确认后再提交
python -m tsnrun run -s <学校代号> -u <学号>
```

`-s` 接受学校代号（如 `sysu`）、名称片段（如 `大学`），留空则进入交互式选择。
密码通过交互式输入，不接受命令行明文，不写入任何文件。

### 网关探测

学校清单中的 `school_url` 字段并不总是接口地址，部分学校填的是 H5 页面。`school.resolve_gateway()` 按「域名根 → `/h5` → 原址」的顺序逐个探测，判据是登录接口返回平台风格的 JSON；全部不通时按 `endpoints.FALLBACK_GATEWAYS` 回退到平台侧业务域名。如仍无法定位，可用 `-g <网关地址>` 手工指定。

### 预演

```bash
python -m tsnrun run -s <代号> -u <学号> --dry-run --seed 42
```

输出示例：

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

## 命令

| 命令 | 作用 | 是否写库 |
|---|---|---|
| `schools` | 列出省份下的学校 | 否 |
| `peek` | 账号信息、累计统计、最近记录、可用模板 | 否 |
| `run` | 完整流程 | 是（除非 `--dry-run`） |

`run` 的参数：

| 参数 | 默认 | 说明 |
|---|---|---|
| `--dry-run` | 关 | 执行到自检为止，不发出写请求 |
| `--jitter` | `0.005` | 扰动幅度，0.005 表示 ±0.5% |
| `--seed` | 随机 | 固定随机种子，便于复现同一份数据 |
| `--yes` | 关 | 跳过提交前确认 |
| `--force` | 关 | 自检不通过时仍然继续 |
| `--no-face` | 关 | 跳过人脸校验环节（服务端将记为 `isFaceStatus=0`） |
| `--save FILE` | 关 | 将本次结果保存为 JSON |
| `--redact` | 关 | 输出打码：学校名、代号、昵称、学号、院系、记录 ID |
| `--demo` | 关 | 演示档：学校替换为公开示例院校，数值替换为 `<字段名>` |

退出码：`0` 成功或预演完成，`1` 参数、网络或协议错误，`2` 自检不通过，`3` 已提交但未计入成绩，`130` 中断。

### 输出脱敏

两份公开发布用的输出模式，用于截图、录屏与日志分享：

```bash
python -m tsnrun schools --demo
python -m tsnrun run -s <代号> -u <学号> --dry-run --demo --seed 42
```

```
学校：<示例院校>（<代号>，id=<id>，网关=<网关>）

=== 账号 ===
  <示例院校>（<代号>） · 昵称 <昵称> · 学号 <学号> · 院系 <院系>

=== 待上传记录 ===
  里程      <里程_km>
  步数      <步数>（步幅 <步幅_m>，步频 <步频_spm>）
  配速      <配速>
  轨迹点    <轨迹点数> 个
  identify  <identify>
```

两档区别：`--redact` 保留结构与全部数值，仅遮蔽可识别个体的字段（`XX大学` / `a***` / `张*`）；`--demo` 替换学校与所有数值，只保留字段名。两者均只替换内容、不改变结构，行数与字段名同真实输出一致，可逐行对照。环境变量 `TSN_REDACT=1` / `TSN_DEMO=1` 可全局启用。

## 实现结构

```
schools  →  公开接口拉取省份与学校清单      （无需账号）
login    →  学校网关 + 账号密码 → access_token
harvest  →  listExerciseRecord(status=1) → getExerciseRecord(id)
            提取轨迹 gitudeLatitude、分段步数、阈值、围栏
reuse    →  平移时间轴 + ±0.5% 扰动 + 重算派生量
gate     →  16 组一致性检查（协议 / 服务端 / 经验 / 画像）
post     →  人脸校验 + addExerciseRecord + getExerciseRecord 回读
```

| 模块 | 职责 |
|---|---|
| `tsnrun/school.py` | 匿名学校发现、网关探测与回退 |
| `tsnrun/session.py` | 登录与会话 |
| `tsnrun/harvest.py` | 拉取历史合格记录，标准化为 `Reference` |
| `tsnrun/reuse.py` | 时间轴平移、扰动、重算、组包 |
| `tsnrun/gate.py` | 提交前自检 |
| `tsnrun/post.py` | 人脸校验、提交、回读、判定 |
| `tsnrun/cli.py` | 命令行入口 |
| `tsnrun/public.py` | 业务接口（加解密、签名） |
| `tsnrun/base.py` / `http.py` | 传输层、公版网关 |
| `tsnrun/crypto.py` / `protocol.py` / `submit.py` / `env.py` | AES·RSA、响应分类、风控位、设备环境 |
| `tsnrun/routes.py` / `endpoints.py` | 路由表、平台常量 |
| `buckets.py` / `geo.py` / `device.py` / `config.py` / `log.py` / `errors.py` / `resilient.py` | 步数分桶、坐标计算、设备画像、配置、日志、错误码、重试 |

离线自检，无需账号与网络：

```bash
python -m pytest tests -q
```

## 判定与失败处理

- 提交后回读 `sportStatus != 1` 时，工具以退出码 `3` 结束并原样输出服务端返回的理由，不重试。
- 频次限制、黑名单等平台侧规则由平台判定。本工具不复制、不绕过这些规则，仅将数据整理为内部自洽的形态，是否计入由服务端决定。
- 仓库中不包含任何账号、密码、学号、坐标或学校标识；本地运行产生的 `account.txt`、`config.json`、`logs/`、`face.jpg` 等均由 `.gitignore` 排除。

## 文档

- [docs/FINDINGS.md](docs/FINDINGS.md) —— 协议与判定规则的实测结论
- [docs/REUSE.md](docs/REUSE.md) —— 复用合格记录的原理、扰动项与影响面
- [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) —— 常见报错与处理方式

## License

MIT
