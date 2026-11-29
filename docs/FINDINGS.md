# 协议与判定规则（FINDINGS）

本文记录「阳光跑」公版接口的结构、字段语义与判定行为。文中每条结论均来自对公版客户端请求与响应的实际观测；标注「推断」的部分为依据数据形态反推、未直接验证的结论。涉及具体学校、学号、坐标、记录标识的信息已全部移除。

---

## 1. 平台结构

公版客户端不直连学校域名，调用分为三层：

| 层 | 作用 | 是否需要登录 |
|---|---|---|
| 平台网关（`m.boxkj.com`） | 省份列表、学校清单、学校详情 | 否 |
| 业务网关（`h.*` / `a.*`，或学校自建域名） | 登录、跑步、记录 | 是 |
| 对象存储（`f.boxkj.com`） | 人脸照片等文件直链 | 否（签名 URL） |

- 学校清单接口返回广东省 107 所高校，字段包含 `schoolCode`、`school_name`、`school_url`、`lan_url`、`sysType`。
- `school_url` 不必然是可调用的业务网关。部分学校在该字段填写的是自己的 H5 前端页面（形如 `https://x.edu.cn/h5?school=x`），此类地址只响应页面请求，对 `/auth/oauth/token` 返回 nginx 的 HTML 403。
  `tsnrun/school.py::resolve_gateway()` 按「域名根 → `/h5` → 原址」的顺序逐个探测，判据是登录接口返回平台风格的 JSON（`{"code":..,"msg":..}`）而非 HTML。
- 学校自建域名均不可达时，回退到 `endpoints.FALLBACK_GATEWAYS`（`h.*` / `a.*`，均返回 JSON）。平台清单网关 `m.boxkj.com` 只提供 `/app/...` 类接口，登录与跑步不在其上（`POST /auth/oauth/token` 返回 Tomcat 404 页面）。
- `sysType` 当前全部为 `'2'`（公版），因此同一套协议对所有学校通用。
- 学校详情中的 `appIdCode` 在抽查的 8 所学校中完全一致，属平台级常量，不随学校变化。
- 学校详情接口无需登录：`GET /upms/sysSchool/getSchoolDetail?schoolCode=XXX`。参数名只接受 `schoolCode`，传 `code` 或 `schoolId` 会返回「该学校尚未注册授权」。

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

`<hash>` 为 8 位小写十六进制，每所学校取值不同。省略该段时的路由命中情况：

| 接口族 | 缺 `<hash>` 段时 |
|---|---|
| `exerciseRecord/*`（列表、详情、统计） | 仍命中，该段可省略 |
| `exerciseRunningFace/*`（人脸） | 仍命中，请求被路由到另一入口 |
| `exerciseSetting/*/getSetting` | 不命中，返回「您的 APP 版本过低」 |
| `exerciseSetting/*/getExerciseStartTime` | 仍命中 |

因此唯一必须知道 `<hash>` 的接口是 `getSetting`（用于获取阈值与围栏）。而任意一条历史记录的详情已自带全套阈值与围栏，故本工具不调用 `getSetting`，也就不需要 `<hash>`。

### `<hash>` 无法由公开数据推导

以下途径均已穷举且全部失败：

- 学校全部字段值经 md5 / sha1 / sha256 / sha512 / sha3-256 / blake2b 计算；
- 1904 组两两拼接（7 种分隔符）、10920 组三三拼接；
- Java `String.hashCode()` 的十六进制形态；
- 全部响应 JSON 中检索 8 位十六进制串（仅命中日期串）；
- H5 SPA bundle 全文（`index.*.js` 869 KB 与 `chunk-vendors.*.js` 3.6 MB），`schoolHash` 出现 0 次；
- 学校后台管理页（kboot + Vue 登录页，不含运行时配置）。

结论：该值只能从真实客户端抓包中提取。本工具不依赖它，因此不构成使用门槛。

## 3. 记录字段

### 3.1 列表（`listExerciseRecord`）

返回值为 dict 而非数组，记录位于 `records` 字段：

```
count dates isShowExerciseSite isShowFreedom isShowIndoorRun isShowMorningRun
isShowSunRun noSucceed records succeed totalRange totalTime
```

GET 参数为 `status`（非 `runStatus`）、`date`（`YYYY-MM-DD`）、`datePageIndex`（从 1 起）。`status=1` 表示计入成绩，`status=0` 表示未计入，两类记录不重叠。

单条记录字段：`id startTime endTime sportTime sportRange reachRange speed avgSpeed step stepNumbers identify isFaceStatus sportType sportTypeName remark remarkExp status appVersion brand model system version uploadType okPointList enable va week basUserId basTermId`。

### 3.2 详情（`getExerciseRecord`）

相比列表额外返回全套判定阈值与围栏：

```
rangeSetting stepSetting startQualifiedTimeSetting endQualifiedTimeSetting
limitSpeed limitStride limitStepFrequency
totalRange totalRangeZong qualifyTotalRange qualifyTotalCount
leaveTotalCountZong leaveTotalRangeZong
gitudeLatitude geofence pointList okPointList
calorie stride avgStep avgspeed heartRate addTime sportStatus
```

- `gitudeLatitude` 有时为 JSON 字符串，有时为已解析的数组，两种情况均需兼容。
- `geofence` 结构为 `[[{"lng":"..","lat":".."} ×4] ×N]`，每个环由 4 个点构成矩形，观测到 4 个环，分别对应不同校区。判定需检查点是否落入任一环内；仅检查首环会产生误判。
- `pointList` 与 `okPointList` 恒为 `"[]"`，客户端明细页依赖这两个字段，因此页面上不显示轨迹。

### 3.3 轨迹点

`gitudeLatitude` 中的点结构如下（8 个键，值为 number / bool，`t` 为秒）：

```json
{"a": 30.0000, "c": 4, "e": 0, "i": false, "l": 1, "o": 120.0000, "s": 0.31, "t": 1793962207}
```

| 键 | 含义 | 备注 |
|---|---|---|
| `a` | 纬度 | 小数位 6–15 位不等 |
| `o` | 经度 | 同上 |
| `s` | 瞬时速度 m/s | |
| `t` | 时间戳 | 秒；部分版本为毫秒，可用 `>1e11` 判别 |
| `c` | 原始序号 | 存在跳号，非 1..N 连续 |
| `e` | 累计步数 | 起始若干个点常为 0 |
| `i` | 是否暂停点 | 观测样本中仅末点为 `true` |
| `l` | 保留位 | 恒为 1 |
| `m` | 仅旧版本存在 | 新版本已移除 |

采样间隔不固定。一条 982 s 的合格记录仅含 111 个点，`dt` 分布为 `1,2,3,...,17,19,20,24,26,28,31,32,46,49,66` 秒。按「每秒一点」生成的千点级轨迹与真实客户端相差一个数量级。

## 4. 判定规则

判定按以下顺序执行：

```
人脸 → 步数 → 轨迹质量 → 成绩换算
```

任一环节不通过，后续环节不再计算。

### 4.1 硬性条件

| 项 | 规则 | 触发时的响应 |
|---|---|---|
| 人脸 | `isFaceStatus` 须为 1，三张（`type` 1/2/3）全部通过 | 「人脸对比超出规定范围」 |
| 步数 | `step >= stepSetting`（默认 1000） | 「运动步数不符合131310」 |
| 里程 | `sportRange >= rangeSetting`（默认 2.000 km） | 2.000 整值不足，建议 ≥ +2% |
| 时长 | 落在 `[startQualifiedTimeSetting, endQualifiedTimeSetting]` 分钟内 | 默认 `[6, 22~24]` |
| 配速 | 180–600 s/km | 10′00″ 整值不足 |
| `identify` | 须为 UUID | 非 UUID 的记录不予计入 |
| 计入判定 | `reachRange == sportRange` | `reachRange=null` 表示未计入 |

### 4.2 上传时效

服务端将 `addTime`（入库时间）与 `endTime`（停表时间）作比对：

| 停表至上传的间隔 | 结果 |
|---|---|
| 5 秒 | 计入成绩 |
| 数小时至数天 | 判「数据异常-作弊嫌疑」 |

结论：补录历史日期必然被判异常。本工具只处理当前时刻，`reuse.rebuild()` 将时间轴平移到提交前，`endTime` 即当前时间。

### 4.3 账号级标记

账号存在未解除的处罚标记时：

- 其后的记录即使报文完全合规，仍判「数据异常-作弊嫌疑」且 `reachRange=null`；
- 里程、步数、配速均正常入库，说明协议层无异常，仅不计成绩；
- `getExerciseSetting` 对 `runType=1/2/3` 均返回 999「已拉入禁跑黑名单」。

此时报文质量与判定结果相互独立。本工具负责保证数据自洽，最终判定由服务端完成。

### 4.4 不参与判定的字段

| 字段 | 结论 |
|---|---|
| `limitStride` / `limitStepFrequency` | 仅回显，不参与判定 |
| `pointList` / `okPointList` | 不参与判定，仅影响明细页展示 |
| 机型 / 系统 / `appVersion` | 合格记录的机型与版本分布广泛，不作限制 |
| 轨迹点数 | 111 点与 1000 点以上的记录均可通过 |

### 4.5 派生量的自洽关系

对一条合格记录的测量结果：

| 关系 | 值 |
|---|---|
| 弦长（逐段 haversine 求和）÷ 上报里程 | 0.986（上报值含 GPS 抖动造成的偏高部分） |
| 相邻点位移 ÷ (`s × dt`) | 中位 0.97 |
| `step ÷ sportTime × 60` | 76 步/分 |

`reuse.py` 中的 `distance_m = chain_length / 0.986` 即按该关系反推。

## 5. 加解密与签名

- 业务请求体采用 AES/CBC/PKCS7（key 由 `md5(token + timestamp)[:16]` 派生），分段经 RSA/ECB/PKCS1 加密后 base64。
- `key` 与 `param` 置于表单字段。人脸接口须将 `key` / `param` 作为普通表单字段提交，否则会被 WAF 以「from-data 请求异常」拦截。
- 请求头包含 `sign`（排序拼接后取 md5）与 `uniqueCode`（设备号的 md5）。
- 密码通过 query string 传递，采用 AES/ECB/ZeroPadding，key 与 iv 相同。
- 登录接口在缺少 `client` 头时返回 `{"code":1,"msg":"请求头中client信息为空"}`（HTTP 428），该响应可作为网关可用性的探测依据。

## 6. 未验证项

- 上传时效的精确阈值区间（已知 5 秒通过、数小时以上失败，中间粒度未测）。
- `<hash>` 是否对所有学校都仅在 `getSetting` 上必需（仅抽查 `exerciseRecord` 与 `face` 两族）。
- `sysType != '2'` 的学校是否走同一套协议（当前抽样全部为 `'2'`）。
- `school_url` 指向 `*.edu.cn` 的自建域名学校对自动化请求普遍返回 403 或连接失败，回退至平台网关后能否登录取决于该校是否仍托管于平台，该项在缺少对应账号的情况下无法验证。
