# -*- coding: utf-8 -*-
"""tsnrun —— 校园阳光跑记录复用工具。

分层：

* ``school`` / ``session``   发现学校并登录
* ``harvest`` / ``reuse``    取历史合格记录，平移 + 抖动成「今天刚跑完」
* ``gate``                   上传前的一致性自检
* ``post``                   人脸三连 + 上传 + 回读
* ``cli``                    命令行

底层协议实现：``base`` / ``http`` / ``public`` / ``routes`` / ``endpoints`` /
``crypto`` / ``protocol`` / ``submit`` / ``env`` / ``geo`` / ``buckets`` / ``device``。
"""

__version__ = '0.1.0'
__all__ = ['__version__']
