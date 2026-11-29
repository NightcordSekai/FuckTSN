# -*- coding: utf-8 -*-
"""平台端点常量。

这里只放「公有版网关」的引导地址：它属于平台，和具体学校无关。
真正的学校地址（`url` / `lan_url`）一律在运行期通过匿名接口
`getSchoolDetail` / `getSchoolDetail` 拉取，不写死在代码里。

覆盖方式（优先级从高到低）：

1. 环境变量 `TSN_GATEWAY` / `TSN_PLATFORM_HOST`
2. 配置文件里的 `base_url`
3. 本模块的默认值
"""
from __future__ import annotations

import os
import urllib.parse

#: 平台公有版网关（引导用：登录前查省份/学校/版本走的都是它）
GATEWAY = 'https://m.boxkj.com'

#: 平台公有版**业务**网关候选。
#: 学校清单里的 `school_url` 有的指向学校自己的 H5 页面（只认页面不认接口），
#: 探不到时就按顺序退到这几个平台侧的业务域名。`m.boxkj.com` 只提供清单类接口
#: （`/app/...`），登录/跑步在 `h.*` / `a.*` 上，所以不在候选里。
FALLBACK_GATEWAYS = (
    'https://h.tsnkj.com',
    'https://a.tsnkj.com',
)

#: HTTP 头里的 Host，必须和当前网关保持同一 netloc，否则服务端 nginx 按 Host 分流会 404
PLATFORM_HOST = os.environ.get('TSN_PLATFORM_HOST', urllib.parse.urlsplit(GATEWAY).netloc)

#: 平台级 appId（所有接入学校共用；运行期可用 getSchoolDetail().appIdCode 覆盖校验）
PLATFORM_APP_ID = 'c9292ee89d2f49492f983f5931af0d09'

#: 公有版签名用的 appId/appSecret（客户端常量，用于 `getSign`）
APP_ID = 'move'
APP_SECRET = 'e8167ef026cbc5e456ab837d9d6d9254'

#: APK 证书 MD5，用作人脸接口的 `v` 字段校验
APP_SIGN_MD5 = '7F:C0:22:E6:7C:7D:2A:CC:C3:C8:77:0A:46:13:8D:C3'

#: 客户端版本画像（服务端会按 versionCode 校验，别乱改）
VERSION_NAME = '3.6.814'
VERSION_CODE = '306814'

#: 登录密码的 AES 固定密钥（客户端硬编码，非账号凭据）
PASSWORD_AES_KEY = 'thanks,pig4cloud'


#: 平台公有版 RSA 公钥（客户端硬编码，用于加密每请求的 AES 会话密钥）
RSA_PUBLIC_KEY_B64 = (
    'MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAgzQ7BYqBZ5LTjoOb9aHO8fI0hbww9YRW2lnqIdDyIjBwmhthTR+EmiKNm4yFKg6Vz2GW5ix3IdUQdaAq3ZZ7se/dCOTpu3dk15ZgkO6ZImUE7gqzSXXJ0NaACudk4yJwk3Q69kB4m3xIKxiOlG2HtbEed01LrUmLag9VOP96BuSao2sP4Als5hA/8C6KqdihTOcZF1RT+lqrT3Qvja7q+qI5QZw9d7NrFFycQs8jk8O49f9mkvLZRZCCWEbwzuCPTlMy/ZNAsMeU/gNSRKUnquOiPboc2KUhsvY4cK0GeuS9vuIrMGE01L/BCc+rUrautq3n3WiIVJwnwWiJtgk33QIDAQAB'
)

def gateway() -> str:
    """当前生效的引导网关。"""
    return os.environ.get('TSN_GATEWAY', GATEWAY).rstrip('/')


__all__ = [
    'GATEWAY', 'FALLBACK_GATEWAYS', 'PLATFORM_HOST', 'PLATFORM_APP_ID', 'APP_ID',
    'APP_SECRET', 'APP_SIGN_MD5', 'VERSION_NAME', 'VERSION_CODE', 'PASSWORD_AES_KEY',
    'RSA_PUBLIC_KEY_B64', 'gateway',
]
