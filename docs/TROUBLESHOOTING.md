# 排错手册

按「你看到的报错」找。所有条目都是实际踩到过的。

---

## 登录阶段

### `接口返回非 JSON（HTTP 405）`

```
TsnProtocolError [10002] getAccessToken: 接口返回非 JSON（HTTP 405，可能被网关/WAF 拦截）
```

学校网关是 `https://h.example.com?school=abc` 这种**带 query** 的形态，
直接 `base + path` 会拼出 `...?school=abc/auth/oauth/token`，路径被吃进 query，nginx 回 405。

**修法**：拼 URL 前用 `urlsplit` 只取 `scheme://netloc+path`，把 query/fragment 剥掉。
`tsnrun/routes.py::normalize_base_url()` 已处理。

### `[428] 验证码不能为空`

直接手搓 OAuth 的 `grant_type=password` 会被要求验证码。
**修法**：走 `TiShiNengSdkPublic.getAccessToken()`，它带了平台要求的附加参数。

### `该学校尚未注册授权`

学校详情/清单接口的参数名只认 `schoolCode`。写 `code` / `id` / `schoolId` 都会得到这个。

### 学校的 `school_url` 打开是个 H5 页面 / 接口一律 403

清单里的 `school_url` 有的填的是 **H5 前端页**（`https://x.edu.cn/h5?school=x`），
只认页面不认接口——访问 `/auth/oauth/token` 会回 nginx 的 HTML 403。

**修法**：`school.resolve_gateway()` 会按「域名根 → `/h5` → 原址」逐个探，
判据是登录接口回**平台风格的 JSON**（`{"code":..,"msg":..}`）而不是 HTML；
全不通时按 `endpoints.FALLBACK_GATEWAYS` 退到平台侧业务域名。
实测：`/h5` 型地址的域名根往往就是真网关；个别学校（自建系统、对自动化请求全 403）
退回平台网关也未必能登录——这取决于该校是否仍托管在平台上。

### `GatewayUnreachable: ... 的网关都连不上`

学校自建域名和平台候选都探不通。可能是该校已下线、只在校园网内可达，或域名迁移。
把 `--gateway`（或 `session.login(gateway=...)`）指到你在抓包里看到的真实地址。

---

## 路由阶段

### `[10000] ... Not Found`

路径里的 `<hash>` 段不对。**但绝大多数接口不需要这个段**：

| 接口族 | 能不能省 |
|---|---|
| `exerciseRecord/*`（列表、详情、统计） | 能 |
| `exerciseRunningFace/*`（人脸） | 能 |
| `exerciseSetting/*/getExerciseStartTime` | 能 |
| `exerciseSetting/*/getSetting` | **不能**，省了会变「APP 版本过低」 |

本工具不调 `getSetting`（阈值和围栏从历史记录详情里取），所以完全绕开了这个问题。

### `[1] 对不起，您的APP版本过低，请下载最新版APP`

说明 `<hash>` 段是空的或错的，请求掉进了另一个入口。同上，别调 `getSetting` 就行。

---

## 数据阶段

### `TypeError: the JSON object must be str, bytes or bytearray, not list`

`getExerciseRecord` 返回的 `gitudeLatitude` 有时是字符串、有时是已经解析好的 list。
**修法**：`harvest.as_points()` 两种都收，别直接 `json.loads`。

### `KeyError: slice(None, 6, None)`

`listExerciseRecord` 返回的是 **dict**，记录在 `records` 键里，不是顶层数组。
写 `rows[:6]` 就会炸。

### 步数/里程都填了，但 `reachRange` 还是 `null`

看 `remark`：

| remark | 含义 |
|---|---|
| `合格10` | 计入成绩 |
| `数据异常-作弊嫌疑…-黑名单15` | 账号级标记，报文再对也不给成绩 |
| `人脸对比超出规定范围-黑名单15` | 人脸没过，先去看看 `isFaceStatus` |
| `运动步数不符合131310` | 步数不够 |
| 空 且 `sportStatus=0` | 未计入，原因未明（先看时间是否跨天） |

### 上传成功但 App 里显示「只跑了 1 秒」/ 轨迹空白

App 明细页渲染的是 `pointList` / `okPointList`，提交时它们是 `"[]"`。
**服务端的 `sportRange` / `step` / `speed` 都是对的**，只是 App 没轨迹可画。
这不是数据只有 1 秒。想让明细页也有轨迹，得把点同时塞进 `pointList`——但真实客户端并不这么做，
塞了反而与真机不一致，所以本工具保持 `[]`。

---

## 上传阶段

### `from-data 请求异常`（宝塔 WAF）

人脸上传时 `key`/`param` 被当成 multipart 的**独立 part**（带各自的 `Content-Type`）会被 WAF 拦。
**修法**：把它们放进普通表单字段，只让 `file` 走 multipart。

### 上传后 `sportStatus=0` 且 `remark` 含「作弊嫌疑」

先确认三件事，再怀疑报文：

1. **停表到上传隔了多久？** 隔几小时/几天必判。实测 5 秒过的、25 秒没过。
2. **账号身上有没有历史处罚记录？** 有的话新记录会被连带判。
3. **今天的日期是不是已经有一条记录了？** 一天一条。

这三条都排除后，报文已经没有可调的地方了——实测里程、步数、配速、人脸、围栏全对也照判。

### `addExerciseRecord` 返回 `id` 但 `getExerciseRecord` 查不到

回读要等 1~2 秒，入库是异步的。`post.READBACK_DELAY_S = 1.5`。别立刻查。

---

## 环境阶段

### Windows 上绑源地址后 `ConnectTimeout`

如果机器上有 TUN 型代理（Clash/mihomo 之类的虚拟网卡抢占默认路由），
`httpx.AsyncHTTPTransport(local_address=...)` 会一直超时，而同步的 `HTTPTransport` 正常。

**修法**：用同步 transport 包一层异步桥（`asyncio.to_thread`）。
`tsnrun/http.py` 用的是普通 `httpx.AsyncClient`，默认不绑源地址，
所以不受影响；只有需要指定出口时才需要这层桥。

### DNS 被代理劫持，解析到 `198.18.x.x`

TUN 会把域名解析成假地址。要么让代理放行该域名，要么自己 pin 真实 A 记录。
本工具默认走系统解析，代理正常放行即可。

---

## 门禁报错对照

| code | 档 | 含义 | 怎么办 |
|---|---|---|---|
| `point_keys` | protocol | 点位的键集合不对 | 用 `harvest.normalize_point()` 过一遍 |
| `point_types` | heuristic | 同一点里字符串与数字混用 | 一般无碍；真实回读是数字，上报是字符串 |
| `empty_points` | protocol | 没有轨迹 | 母本没轨迹，换一条 |
| `t_not_increasing` | protocol | 时间倒退 | 平移时算错了 |
| `step_series` | server | `e` 末值 ≠ 总步数 | 步数曲线没抹平 |
| `step_numbers_sum` | server | 分段求和不等于总步数 | `reuse._redistribute()` 的余数没抹平 |
| `range_low` | server | 里程不够 | 母本本身就不够，换母本 |
| `range_edge` | server | 里程贴边（< +2%） | 同上 |
| `step_setting_low` | server | 步数不够 | 同上 |
| `pace_out_of_rule` | server | 配速不在 180–600 s/km | 母本异常 |
| `pace_format` | protocol | 配速串不是 `MM'SS"` | 用 `reuse.pace_text()` |
| `identify` | server | 不是 UUID | 用 `uuid4()` |
| `chain_short` | server | 链长比上报短 >15% | 坐标被抖散了或母本有问题 |
| `fence_outside` | server | >10% 的点在**所有**围栏外 | 坐标被挪出了校区 |
| `point_count` | server | 点数不在 80–4000 | 母本点数异常 |
| `cross_day` | server | 起终点跨天 | 时长太长，换母本 |
