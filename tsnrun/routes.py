from __future__ import annotations

import urllib.parse
from typing import Dict, Optional

# 网关路由表：token(md5) -> 路径。hash 段用 {h} 占位，运行期由 SchoolProfile 填充。
ROUTE_BY_TOKEN: Dict[str, str] = {
    '84e66a8b2fcf9bfd9840bd17a5dd38cb': 'app/sch/listSchoolDatas',
    'd6b92e37a9625a7bc4b4486ecb906b76': 'app/sch/getSchoolById',
    '7d7f2d3627c76f56f26fb6f1e1b8fed1': 'admin/studentAppUpdate/stuAppVersion2',
    'fac59b800623b1146b41984c3c8df858': 'admin/userAppLogFile/addLogData',
    '7ff944758843f909e729065961954713': 'static/user_agreement_info.html',
    'f16f7cfccc6d82a3a6ae248da4d16a1d': 'static/user_agreement.html',
    '7e9c6f977d2da2dbe67cd1005eaaf6e1': 'upms/sysSchool/getAppid',
    'f2cefb5799dbc3a2fca980a7c30b8b09': 'upms/sysSchool/getAppSocketServer',
    '8f27a7ee3082fff7aa759b38c697857a': 'exercise/exerciseRecord/sumExerciseRecord',
    'ea78c742acd5a3b5d88cea8b018ee05e': 'exercise/exerciseSetting/{h}/getSetting',
    '38c9640f6ff5813c5c109acfa894f550': 'exercise/exerciseExplanation/getExerciseExplanationV2',
    'ad93462ddf9ffa8365e94742e8c6f09e': 'exercise/exerciseRecord/{h}/addExerciseRecord',
    '2e3c1cc7b254311b8ad82f2d2d2fb550': 'exercise/exerciseRecord/{h}/listExerciseRecord',
    'e40355ffec0e5271aa3515d1877263e8': 'exercise/exerciseRecord/{h}/getExerciseRecord',
    '70ba21ded261ce2933e968e14b32ef34': 'exercise/exerciseRecord/statisticsExerciseRecord',
    'e813ce47703893c5be40802067a5472b': 'exercise/exerciseFeedback/addExerciseFeedback',
    'e99908106a680b07ef8beee488dcf6cb': 'upms/basUserImage/addUserFace',
    'c395524a1fcdcb89f13a8a352bb8ee7b': 'exercise/exerciseRunningFace/{h}/face',
    'f4f56111c5a9899b708925cd66f39d4e': 'exercise/exerciseSetting/checkTimeOut',
    '42b54ea6aaaf0689c4a35414077d92bc': 'exercise/exerciseRunningFace/faceVer',
    'fdd57c5a055c28fbaf8bdaa034c6cc23': 'exercise/exerciseSetting/{h}/getExerciseStartTime',
    'ac3d2d0b50bcce8adf74696bb7452b52': 'app/stuGymClockRecord/addStuGymClockRecord',
    '785796286eb58ca15168713af4fce70c': 'auth/oauth/token',
    'e5c6b9630a11efdfa31a4cfa4b227688': 'upms/app/listMenu',
    '7299e5cc759387e8eba523ca5ad16b56': 'upms/basUser/getLoginUserInfo',
    'd60d116f2cd0fa1ff936d515b8a55f83': 'auth/token/logout',
    'e8ed1c044ac961926d8f79bd70dee316': 'upms/messageArticle/listByType',
    '7a4b002c14f6cf723035e7ebbb6d91ce': 'upms/basUser/isDefalutPass',
    '21eac57f6453f133c23636f1001cfec5': 'exercise/exerciseFeedback/getFeedbackBalance',
    'c9aab1c07f7f73d7598e9ac13361c663': 'upms/messageNotice/getLatestUnreadNotice',
    'd44b2b293b348070162b31ea5d139130': 'upms/messageNotice/getMessageNoticeVoById',
    '8d4bbeb78ddde6cd39874081d49f1989': 'upms/basUser/getLoginUserInfoThird',
    '5b4b6be878dca78c15579ef99b9fb774': 'upms/messageArticleClickRecord/appClickArticle',
    '746bb441d7c9966c2f2c05284bb4e277': 'exercise/exerciseRecord/checkExerciseRecord',
    '75023684c498bc2726f8e691060ffecb': 'upms/app/getH5Url',
    '16dd77786f3c3e1ac964437c978434ef': 'upms/sysSchool/getSchoolDetail',
    'fa7e67fe9e95d3f60e6195b7e28dd8fd': 'exercise/exerciseSetting/getExerciseQuestion',
    '02941f2e7a00142dbf74699df84b52dd': 'upms/app/getWeather',
    '51f3f9d9b6c4443621b37fa740c82fb8': 'upms/app/saveWeather',
    'f924a2407811f3ba790d8816a27fa03d': 'exercise/exerciseSetting/sendFace2DeviceResult',
}

LOCAL_ROUTES: Dict[str, str] = {
    'listBasUserImageFace': 'upms/basUserImageFace/listBasUserImageFace',
    'loginByPassword': 'auth/oauth/token',
    'getSchoolInfo': 'upms/sysSchool/getSchoolInfo',
}

ROUTE_NAMES: Dict[str, str] = {
    'listSchoolDatas': '84e66a8b2fcf9bfd9840bd17a5dd38cb',
    'getSchoolById': 'd6b92e37a9625a7bc4b4486ecb906b76',
    'stuAppVersion2': '7d7f2d3627c76f56f26fb6f1e1b8fed1',
    'addLogData': 'fac59b800623b1146b41984c3c8df858',
    'getAppid': '7e9c6f977d2da2dbe67cd1005eaaf6e1',
    'getAppSocketServer': 'f2cefb5799dbc3a2fca980a7c30b8b09',
    'sumExerciseRecord': '8f27a7ee3082fff7aa759b38c697857a',
    'getSetting': 'ea78c742acd5a3b5d88cea8b018ee05e',
    'getExerciseExplanation': '38c9640f6ff5813c5c109acfa894f550',
    'addExerciseRecord': 'ad93462ddf9ffa8365e94742e8c6f09e',
    'listExerciseRecord': '2e3c1cc7b254311b8ad82f2d2d2fb550',
    'getExerciseRecord': 'e40355ffec0e5271aa3515d1877263e8',
    'statisticsExerciseRecord': '70ba21ded261ce2933e968e14b32ef34',
    'addExerciseFeedback': 'e813ce47703893c5be40802067a5472b',
    'addUserFace': 'e99908106a680b07ef8beee488dcf6cb',
    'exerciseRunningFace': 'c395524a1fcdcb89f13a8a352bb8ee7b',
    'checkTimeOut': 'f4f56111c5a9899b708925cd66f39d4e',
    'faceVer': '42b54ea6aaaf0689c4a35414077d92bc',
    'getExerciseStartTime': 'fdd57c5a055c28fbaf8bdaa034c6cc23',
    'addStuGymClockRecord': 'ac3d2d0b50bcce8adf74696bb7452b52',
    'oauthToken': '785796286eb58ca15168713af4fce70c',
    'listMenu': 'e5c6b9630a11efdfa31a4cfa4b227688',
    'getLoginUserInfo': '7299e5cc759387e8eba523ca5ad16b56',
    'logout': 'd60d116f2cd0fa1ff936d515b8a55f83',
    'listByType': 'e8ed1c044ac961926d8f79bd70dee316',
    'isDefalutPass': '7a4b002c14f6cf723035e7ebbb6d91ce',
    'getFeedbackBalance': '21eac57f6453f133c23636f1001cfec5',
    'getLatestUnreadNotice': 'c9aab1c07f7f73d7598e9ac13361c663',
    'getMessageNoticeVoById': 'd44b2b293b348070162b31ea5d139130',
    'getLoginUserInfoThird': '8d4bbeb78ddde6cd39874081d49f1989',
    'appClickArticle': '5b4b6be878dca78c15579ef99b9fb774',
    'checkExerciseRecord': '746bb441d7c9966c2f2c05284bb4e277',
    'getH5Url': '75023684c498bc2726f8e691060ffecb',
    'getSchoolDetail': '16dd77786f3c3e1ac964437c978434ef',
    'getExerciseQuestion': 'fa7e67fe9e95d3f60e6195b7e28dd8fd',
    'getWeather': '02941f2e7a00142dbf74699df84b52dd',
    'saveWeather': '51f3f9d9b6c4443621b37fa740c82fb8',
    'sendFace2DeviceResult': 'f924a2407811f3ba790d8816a27fa03d',
    'getSchoolInfo': 'getSchoolInfo',
    'listBasUserImageFace': 'listBasUserImageFace',
    # ---- 别名：调用点按「接口语义」取名，这里统一兜住 --------------
    'getExerciseSetting': 'ea78c742acd5a3b5d88cea8b018ee05e',
    'messageArticleListByType': 'e8ed1c044ac961926d8f79bd70dee316',
    'latestUnreadNotice': 'c9aab1c07f7f73d7598e9ac13361c663',
    'isDefaultPass': '7a4b002c14f6cf723035e7ebbb6d91ce',
    'messageNoticeById': 'd44b2b293b348070162b31ea5d139130',
    'getFeedbackBalance': '21eac57f6453f133c23636f1001cfec5',
}

DEFAULT_BASE_URL = ''

# {h} 是学校路径段占位符；服务端按通配匹配，留空即可，不需要学校专属常量。
_PLACEHOLDERS = ('{h}',)


class UnknownRouteError(KeyError):
    pass


def resolve_token(name_or_token: str) -> str:
    if name_or_token in ROUTE_NAMES:
        return ROUTE_NAMES[name_or_token]
    if name_or_token in ROUTE_BY_TOKEN:
        return name_or_token
    raise UnknownRouteError(f'未知路由: {name_or_token}')


def route(name_or_token: str, school_hash: str = '') -> str:
    token = resolve_token(name_or_token)
    target = ROUTE_BY_TOKEN.get(token)
    if target is None:
        target = LOCAL_ROUTES.get(token)
    if not target:
        raise UnknownRouteError(f'路由未配置 URL: {name_or_token}')
    if '{h}' in target:
        # 路径中间的那一段在服务端是按通配匹配的：留空、省略、或填任意值都能命中，
        # 因此默认直接去掉这一段，不依赖任何学校专属常量。
        target = target.replace('{h}/', school_hash + '/' if school_hash else '')
    return target


def is_absolute(url: str) -> bool:
    return url.startswith('http://') or url.startswith('https://')


def normalize_base_url(url: Optional[str]) -> str:
    """把「学校 URL」收敛成可拼接的根地址。

    学校的下发字段长这样：`https://gw.example.com?school=abc`，
    直接拼路径会变成 `https://gw.example.com?school=abc/auth/oauth/token`，
    路径被吃进 query，服务端一律回 405。所以这里必须剥掉 query 和 fragment。
    """
    candidate = (url or '').strip()
    if not candidate:
        candidate = DEFAULT_BASE_URL
    elif not is_absolute(candidate):
        candidate = 'https://' + candidate.lstrip('/')
    if not candidate:
        return ''
    parsed = urllib.parse.urlsplit(candidate)
    root = f'{parsed.scheme}://{parsed.netloc}{parsed.path}' if parsed.netloc else candidate
    if not root.endswith('/'):
        root += '/'
    return root


def build_url(base_url: str, name_or_token: str, school_hash: str = '') -> str:
    return join_url(base_url, route(name_or_token, school_hash))


def join_url(base_url: str, path: str) -> str:
    if is_absolute(path):
        return path
    base = normalize_base_url(base_url)
    if not base:
        return path.lstrip('/')
    return base.rstrip('/') + '/' + path.lstrip('/')


def all_routes() -> Dict[str, str]:
    return {name: ROUTE_BY_TOKEN[token] for name, token in ROUTE_NAMES.items()}
