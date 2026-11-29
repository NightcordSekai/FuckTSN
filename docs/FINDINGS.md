# 实测结论汇总（FINDINGS）

本文件记录逆向「阳光跑」公版接口时**验证过**的事实。凡标「实测」的都有对应请求/响应证据；
标「推断」的是从数据形态反推、未直接证实的部分。所有具体学校、学号、坐标、记录 ID 已移除。

---

## 1. 平台结构

公版客户端并不直连学校域名，而是三处分层：

| 层 | 作用 | 是否需要登录 |
|---|---|---|
| 平台网关 `m.boxkj.com` | 省份、学校清单、学校详情 | 否 |
| 业务网关 `h.*` / `a.*` 或学校自建域名 | 登录、跑步、记录 | 登录后 |
| 对象存储 `f.boxkj.com` | 人脸照片等文件直链 | 否（带签名 URL） |

- 学校清单接口返回 **107 所广东高校**，字段含 `schoolCode` / `school_name` / `school_url` / `lan_url` / `sysType`。
- `school_url` **不一定是业务网关**：有的学校填的是自己的 **H5 前端页**（`https://x.edu.cn/h5?school=x`），
  这种地址只认页面、不认接口（访问 `/auth/oauth/token` 会回 nginx 的 HTML 403）。
  `tsnrun/school.py::resolve_gateway()` 会按「域名根 → `/h5` → 原址」逐个探，
  判据是登录接口返回**平台风格的 JSON**（`{"code":..,"msg":..}`）而不是 HTML。
- 学校自建域名全不通时，回退到 `endpoints.FALLBACK_GATEWAYS`
  （`h.*` / `a.*`，实测都能回 JSON）。平台清单网关 `m.boxkj.com` 只提供 `/app/...` 类接口，
  登录与跑步不在它上面（实测 `POST /auth/oauth/token` 回 Tomcat 的 404 页面）。
- `sysType` 当前全是 `'2'`（公版），所以同一套协议通用。
- 学校详情里的 `appIdCode` 在抽查的 8 所学校里**完全相同**，即平台级常量，不是学校级。
- 学校详情**不需要登录**：`GET /upms/sysSchool/getSchoolDetail?schoolCode=XXX`，
  参数名只认 `schoolCode`（写 `code` / `schoolId` 会返回「该学校尚未注册授权」）。

## 2. 路由形态

业务路径形如：

```
exercise/exerciseSetting/<hash>/getSetting
exercise/exerciseRecord/<hash>/addExerciseRecord
exercise/exerciseRecord/<hash>/listExerciseRecord
exercise/exerciseRecord/<hash>/getExerciseRecord
exercise/exerciseRunningFace/<hash>/face
exercise/exerciseSetting/<hash>/getExerciseStartTime
```

`<hash>` 是 8 位小写十六进制，**每所学校不同**。实测结论：

| 接口族 | 缺 `<hash>` 段时 |
|---|---|
| `exerciseRecord/*`（列表、详情、统计） | **仍命中**，段可有可无 |
| `exerciseRunningFace/*`（人脸） | **仍命中**，被当成另一个入口 |
| `exerciseSetting/*/getSetting` | **不命中**，返回「您的 APP 版本过低」 |
| `exerciseSetting/*/getExerciseStartTime` | **仍命中** |

⇒ 唯一必须知道 `<hash>` 的是 `getSetting`（取阈值/围栏）。而**任何一条历史记录的详情里都自带全套阈值与围栏**，
所以本工具干脆不调 `getSetting`，也就完全不需要 `<hash>`。

### `<hash>` 无法从公开数据推导（已穷举）

试过并全部失败：

- 学校所有字段值 × md5 / sha1 / sha256 / sha512 / sha3-256 / blake2b；
- 1904 组两两拼接（7 种分隔符）、10920 组三三拼接；
- Java `String.hashCode()` 的十六进制形态；
- 全部响应 JSON 里搜 8 位十六进制（只搜到日期串）；
- H5 SPA bundle 全文（`index.*.js` 869 KB + `chunk-vendors.*.js` 3.6 MB）——0 处 `schoolHash`；
- 学校后台管理页（是 kboot + Vue 的登录页，不含配置）。

结论：**只能从一次真实抓包里取**。本工具因为不需要它，所以这不是使用门槛。

## 3. 记录字段

### 3.1 列表（`listExerciseRecord`）

返回是 **dict 不是 list**，记录在 `records` 里：

```
count dates isShowExerciseSite isShowFreedom isShowIndoorRun isShowMorningRun
isShowSunRun noSucceed records succeed totalRange totalTime
```

GET 参数名是 `status`（不是 `runStatus`）、`date`（`YYYY-MM-DD`）、`datePageIndex`（从 1 起）。
`status=1` 是「计入成绩」，`status=0` 是「未计入」，两边的记录**不重叠**。

单条记录字段：`id startTime endTime sportTime sportRange reachRange speed avgSpeed step
stepNumbers identify isFaceStatus sportType sportTypeName remark remarkExp status
appVersion brand model system version uploadType okPointList enable va week basUserId basTermId`。

### 3.2 详情（`getExerciseRecord`）

比列表多出**全套判罚阈值与围栏**，这是最有用的部分：

```
rangeSetting stepSetting startQualifiedTimeSetting endQualifiedTimeSetting
limitSpeed limitStride limitStepFrequency
totalRange totalRangeZong qualifyTotalRange qualifyTotalCount
leaveTotalCountZong leaveTotalRangeZong
gitudeLatitude geofence pointList okPointList
calorie stride avgStep avgspeed heartRate addTime sportStatus
```

- `gitudeLatitude` 有时是 JSON **字符串**，有时是已解析的 **list**，两种都得接受。
- `geofence` 是 `[[{"lng":"..","lat":".."} ×4] ×N]`，每个环只有 **4 个点**（矩形），实测有 4 个环，
  分别对应不同校区。**判定要看点是否落在「任意一个环」内**，只看第一个环会误判。
- `pointList` / `okPointList` 恒为 `"[]"`（App 明细页依赖它们，所以网页上看到的是空轨迹）。

### 3.3 轨迹点

回读的 `gitudeLatitude` 里，点是这样的（**8 键、值是 number/bool、`t` 是秒**）：

```json
{"a": 30.0000, "c": 4, "e": 0, "i": false, "l": 1, "o": 120.0000, "s": 0.31, "t": 1793962207}
```

| 键 | 含义 | 备注 |
|---|---|---|
| `a` | 纬度 | 6–15 位小数都有 |
| `o` | 经度 | 同上 |
| `s` | 瞬时速度 m/s | |
| `t` | 时间戳 | **秒**（有的版本是毫秒，用 `>1e11` 判断） |
| `c` | 原始序号 | 会跳号，不是 1..N |
| `e` | 累计步数 | 前几个常是 0 |
| `i` | 是否暂停点 | 实测 111 个点里只有末点 `true` |
| `l` | 保留位 | 恒 1 |
| `m` | 老版本才有 | 新版本已无 |

**采样间隔不是 1 秒**。一条 982 s 的合格记录只有 **111 个点**，`dt` 分布是
`1,2,3,...,17,19,20,24,26,28,31,32,46,49,66` 秒。早期实现按「每秒一点」造 1000+ 点，
形态与真机差一个数量级。

## 4. 判定规则（按实际观察到的顺序）

```
人脸 → 步数 → 轨迹质量 → 成绩换算
```

任何一环不过，后面的都不算，且会叠一条处罚记录。

### 4.1 硬闸门

| 项 | 规则 | 证据 |
|---|---|---|
| 人脸 | `isFaceStatus` 必须为 1，三张（`type` 1/2/3）全部通过 | 「人脸对比超出规定范围」 |
| 步数 | `step >= stepSetting`（默认 1000） | 999 步 → 「运动步数不符合131310」 |
| 里程 | `sportRange >= rangeSetting`（默认 2.000 km） | 2.000 整被判过，**建议 ≥ +2%** |
| 时长 | `[startQualifiedTimeSetting, endQualifiedTimeSetting]` 分钟 | 默认 `[6, 22~24]` |
| 配速 | 180–600 s/km | 10′00″ 整被判过 |
| identify | 必须是 UUID | 传 `"1"` 的记录全被判 |
| 计入 | `reachRange == sportRange` 才算 | `reachRange=null` 即未计入 |

### 4.2 上传时效（**最关键、最容易被忽略**）

服务端拿 `addTime`（入库时间）与 `endTime`（停表时间）比：

| 停表 → 上传 | 结果 |
|---|---|
| 5 秒 | ✅ 计入成绩 |
| 约 25 秒 | ❌ 仍被判「作弊嫌疑」——但该账号身上已挂着历史处罚记录 |
| 数小时 ~ 数天 | ❌ 判「数据异常-作弊嫌疑」 |

⇒ **事后补录历史日期必判**。这也是本工具只做「现在」的原因：`reuse.rebuild()` 把时间轴平移到当下，
`endTime` 就是刚才。

### 4.3 账号级处罚会盖住一切

一旦账号被打了「作弊嫌疑」标记：

- 之后的记录**即使报文完全正确**也照判 `数据异常-作弊嫌疑`，且 `reachRange=null`；
- 里程、步数、配速**都正常落库**（说明协议没问题，只是不给成绩）；
- `getExerciseSetting` 对 `runType=1/2/3` 全部返回 999「已拉入禁跑黑名单」。

⇒ 报文质量与判罚结果在这时已经解耦。本工具能保证的只有「数据自洽」，判定权在服务端。

### 4.4 服务端不看的字段

| 字段 | 结论 |
|---|---|
| `limitStride` / `limitStepFrequency` | 只是回显，不参与判定（合格记录步幅 1.90 m > `limitStride` 2.3 也照收） |
| `pointList` / `okPointList` | 不参与判定，只影响 App 明细页展示 |
| 机型 / 系统 / `appVersion` | 真实合格记录里机型五花八门（OnePlus / PKG110 / Android 16 / 2.0.25），不卡 |
| 轨迹点数上限 | 实测 111 点的记录能过，1000+ 点的也能过 |

### 4.5 派生量的自洽关系

实测一条合格记录：

| 关系 | 值 |
|---|---|
| 弦长（逐段 haversine 求和） ÷ 上报里程 | **0.986**（上报值含 GPS 抖动多算的部分） |
| 相邻点位移 ÷ `s × dt` | 中位 0.97 |
| `step` ÷ `sportTime` × 60 | 76 步/分 |

`reuse.py` 里的 `distance_m = chain_length / 0.986` 就是按这个关系反推的。

## 5. 加解密与签名

- 业务请求体是 **AES/CBC/PKCS7**（key 由 `md5(token + timestamp)[:16]` 派生），
  再用 **RSA/ECB/PKCS1** 分段加密，最后 base64。
- `key` + `param` 走表单字段；人脸上传必须把 `key`/`param` 当**普通表单字段**，
  否则宝塔 WAF 会以「from-data 请求异常」拦掉长加密参数。
- 请求头有 `sign`（md5 排序拼接）与 `uniqueCode`（设备号的 md5）。
- 密码走 query string，用 **AES/ECB/ZeroPadding** 加密，key 与 iv 相同。
- 登录接口在缺 `client` 头时返回 `{"code":1,"msg":"请求头中client信息为空"}`（HTTP 428），
  这个响应正好可以当作「网关是否可用」的探针。

## 6. 待验证 / 已知不确定

- 上传时效的精确阈值（实测 5 s 通过、25 s + 历史处罚记录失败，中间粒度不清楚）。
- `<hash>` 是否对所有学校都只在 `getSetting` 上必需（只抽查了 `exerciseRecord`/`face` 两族）。
- `sysType != '2'` 的学校（本次抽样全是 `'2'`）是否走同一套协议。
- 自建域名的学校（清单里 `school_url` 指向 `*.edu.cn` 的那一类）对自动化请求
  一律 403 / 连不上，回退到平台网关能否登录成功，取决于该校是否仍托管在平台上——
  这一条没法在没有该校账号的情况下验证。
