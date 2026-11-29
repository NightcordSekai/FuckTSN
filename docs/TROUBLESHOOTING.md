# 排错手册

按报错信息检索对应条目。

---

## 登录阶段

### `接口返回非 JSON（HTTP 405）`

```
TsnProtocolError [10002] getAccessToken: 接口返回非 JSON（HTTP 405，可能被网关/WAF 拦截）
```

学校网关地址可能带 query，形如 `https://h.example.com?school=abc`。直接拼接 `base + path` 会得到 `...?school=abc/auth/oauth/token`，路径被并入 query，nginx 返回 405。

**处理**：拼接前用 `urlsplit` 只取 `scheme://netloc+path`，剥离 query 与 fragment。`tsnrun/routes.py::normalize_base_url()` 已实现。

### `[428] 验证码不能为空`

直接构造 OAuth 的 `grant_type=password` 请求会被要求验证码。

**处理**：使用 `TiShiNengSdkPublic.getAccessToken()`，其已包含平台要求的附加参数。

### `该学校尚未注册授权`

学校详情与清单接口的参数名只接受 `schoolCode`，传 `code`、`id`、`schoolId` 均返回此错误。

### 学校的 `school_url` 打开是 H5 页面 / 接口一律 403

清单中的 `school_url` 部分填写的是 H5 前端页面（`https://x.edu.cn/h5?school=x`），只响应页面请求，访问 `/auth/oauth/token` 返回 nginx 的 HTML 403。

**处理**：`school.resolve_gateway()` 按「域名根 → `/h5` → 原址」逐个探测，判据是登录接口返回平台风格的 JSON（`{"code":..,"msg":..}`）而非 HTML；全部不通时按 `endpoints.FALLBACK_GATEWAYS` 回退到平台侧业务域名。

`/h5` 型地址的域名根通常即为真实网关；个别学校（自建系统、对自动化请求全量返回 403）即使回退到平台网关也未必能登录，取决于该校是否仍托管于平台。

### `GatewayUnreachable: ... 的网关都连不上`

学校自建域名与平台候选地址均探测失败。可能原因是该校已下线、仅在校园网内可达，或域名已迁移。用 `--gateway`（或 `session.login(gateway=...)`）指向抓包中确认的地址。

---

## 路由阶段

### `[10000] ... Not Found`

路径中的 `<hash>` 段不匹配。多数接口不需要该段：

| 接口族 | 可否省略 |
|---|---|
| `exerciseRecord/*`（列表、详情、统计） | 可 |
| `exerciseRunningFace/*`（人脸） | 可 |
| `exerciseSetting/*/getExerciseStartTime` | 可 |
| `exerciseSetting/*/getSetting` | 不可，省略后返回「APP 版本过低」 |

本工具不调用 `getSetting`（阈值与围栏取自历史记录详情），因此不受此限制影响。

### `[1] 对不起，您的APP版本过低，请下载最新版APP`

`<hash>` 段为空或错误，请求进入了另一入口。同上，不调用 `getSetting` 即可避免。

---

## 数据阶段

### `TypeError: the JSON object must be str, bytes or bytearray, not list`

`getExerciseRecord` 返回的 `gitudeLatitude` 有时是字符串，有时是已解析的数组。

**处理**：使用 `harvest.as_points()`，两种形态均可接受，不要直接调用 `json.loads`。

### `KeyError: slice(None, 6, None)`

`listExerciseRecord` 返回 dict，记录位于 `records` 字段，而非顶层数组。对返回值直接做切片会抛出该异常。

### 步数与里程均已填写，`reachRange` 仍为 `null`

查看 `remark` 字段：

| remark | 含义 |
|---|---|
| `合格10` | 计入成绩 |
| `数据异常-作弊嫌疑…-黑名单15` | 账号级标记，报文合规亦不计成绩 |
| `人脸对比超出规定范围-黑名单15` | 人脸未通过，先检查 `isFaceStatus` |
| `运动步数不符合131310` | 步数不足 |
| 空 且 `sportStatus=0` | 未计入且原因未明，优先检查是否跨天 |

### 提交成功但 App 中显示「只跑了 1 秒」/ 轨迹空白

客户端明细页渲染依赖 `pointList` 与 `okPointList`，提交时这两个字段为 `"[]"`。服务端记录的 `sportRange`、`step`、`speed` 均为正确值，仅明细页无轨迹可绘制。若需明细页显示轨迹，可将点同时写入 `pointList`，但真实客户端并不这样做，写入后与真机不一致，故本工具保持为空。

---

## 上传阶段

### `from-data 请求异常`（WAF）

人脸上传时，若 `key` / `param` 被作为 multipart 的独立 part（各自携带 `Content-Type`）会被 WAF 拦截。

**处理**：将其放入普通表单字段，仅让 `file` 走 multipart。

### 上传后 `sportStatus=0` 且 `remark` 含「作弊嫌疑」

按以下顺序确认，再考虑报文问题：

1. **停表至上传的间隔**：间隔达到小时或天级必然被判异常。
2. **账号是否存在历史处罚记录**：存在时新记录会被连带判定。
3. **当日是否已有记录**：每天仅允许一条。

三项均排除后，报文层面已无可调整之处。

### `addExerciseRecord` 返回 `id` 但 `getExerciseRecord` 查不到

入库为异步操作，回读需等待 1–2 秒。相关常量 `post.READBACK_DELAY_S = 1.5`。

---

## 环境阶段

### Windows 上绑定源地址后出现 `ConnectTimeout`

机器上存在 TUN 型代理（Clash、mihomo 等虚拟网卡占用默认路由）时，`httpx.AsyncHTTPTransport(local_address=...)` 会持续超时，而同步的 `HTTPTransport` 正常。

**处理**：使用同步 transport 包一层异步桥（`asyncio.to_thread`）。`tsnrun/http.py` 使用普通 `httpx.AsyncClient` 且默认不绑定源地址，不受该问题影响；仅在需要指定出口时才需要该层桥接。

### DNS 被代理劫持，解析到 `198.18.x.x`

TUN 型代理会将域名解析为虚拟地址。处理方式：在代理中放行该域名，或自行固定真实 A 记录。本工具默认使用系统解析，代理正常放行即可。

---

## 自检报错对照

| code | 档 | 含义 | 处理 |
|---|---|---|---|
| `point_keys` | protocol | 点的键集合不符 | 经 `harvest.normalize_point()` 处理 |
| `point_types` | heuristic | 同一点内字符串与数字混用 | 一般无影响；回读为数字，上报为字符串 |
| `empty_points` | protocol | 无轨迹 | 模板缺少轨迹，更换模板 |
| `t_not_increasing` | protocol | 时间倒退 | 平移计算有误 |
| `step_series` | server | `e` 末值不等于总步数 | 步数曲线未抹平 |
| `step_numbers_sum` | server | 分段求和不等于总步数 | `reuse._redistribute()` 余数未抹平 |
| `range_low` | server | 里程不足 | 模板本身不足，更换模板 |
| `range_edge` | server | 里程贴边（< +2%） | 同上 |
| `step_setting_low` | server | 步数不足 | 同上 |
| `pace_out_of_rule` | server | 配速不在 180–600 s/km | 模板异常 |
| `pace_format` | protocol | 配速串不是 `MM'SS"` | 使用 `reuse.pace_text()` |
| `identify` | server | 非 UUID | 使用 `uuid4()` |
| `chain_short` | server | 链长比上报值短 15% 以上 | 坐标扰动过大或模板异常 |
| `fence_outside` | server | 超过 10% 的点落在所有围栏之外 | 坐标偏移超出校区范围 |
| `point_count` | server | 点数不在 80–4000 | 模板点数异常 |
| `cross_day` | server | 起终点跨天 | 时长过长，更换模板 |
