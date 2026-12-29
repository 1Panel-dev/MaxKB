# coding=utf-8
"""
@project: maxkb
@Author：虎
@file： rsa_util.py
@date：2023/11/3 11:13
@desc:
"""

import base64
import os
import threading
from functools import lru_cache
from hashlib import sha256

from Crypto.Cipher import PKCS1_v1_5 as PKCS1_cipher
from Crypto.PublicKey import RSA
from django.core import cache
from django.db import connection

from common.constants.cache_version import Cache_Version

if os.environ.get("SERVER_NAME") == "local_model":
    from local_model.models.system_setting import SettingType, SystemSetting
else:
    from system_manage.models import SettingType, SystemSetting

lock = threading.Lock()
rsa_cache = cache.cache
cache_version = Cache_Version.SYSTEM.get_version()
# 对密钥加密的密码
secret_code = "mac_kb_password"


def generate():
    """
    生成 私钥秘钥对
    :return:{key:'公钥',value:'私钥'}
    """
    # 生成一个 2048 位的密钥
    key = RSA.generate(2048)

    # 获取私钥
    encrypted_key = key.export_key(passphrase=secret_code, pkcs=8, protection="scryptAndAES128-CBC")
    return {"key": key.publickey().export_key(), "value": encrypted_key}


def key_pair_cache_key():
    # 共用 Redis 的不同数据库各自维护密钥，测试库也必须独立。
    db = connection.settings_dict
    scope = (db["HOST"], db["PORT"], db["NAME"])
    return Cache_Version.SYSTEM.get_key(key="rsa_key:" + sha256(repr(scope).encode()).hexdigest())


def get_key_pair():
    cache_key = key_pair_cache_key()
    rsa_value = rsa_cache.get(cache_key, version=cache_version)
    if rsa_value is not None:
        return rsa_value
    # 当前事务可能创建了尚未提交的密钥，不写共享缓存，也不等待正在取库的线程。
    autocommit = (
        connection.get_autocommit() if connection.connection is not None else connection.settings_dict["AUTOCOMMIT"]
    )
    if connection.in_atomic_block or not autocommit:
        return get_key_pair_by_sql()
    # 持有连接的线程不能等待正在从连接池取连接的线程，否则可能耗尽整个池。
    if not lock.acquire(blocking=connection.connection is None):
        return get_key_pair_by_sql()
    try:
        rsa_value = rsa_cache.get(cache_key, version=cache_version)
        if rsa_value is None:
            rsa_value = get_key_pair_by_sql()
            rsa_cache.set(cache_key, rsa_value, timeout=None, version=cache_version)
        return rsa_value
    finally:
        lock.release()


def get_key_pair_by_sql():
    def new_pair():
        kv = generate()
        return {"key": kv["key"].decode(), "value": kv["value"].decode()}

    # 进程锁不能协调多个 Web 或本地模型进程。主键冲突时取回已落库的同一对密钥。
    system_setting, _ = SystemSetting.objects.get_or_create(type=SettingType.RSA.value, defaults={"meta": new_pair})
    return system_setting.meta


def encrypt(msg, public_key: str | None = None):
    """
    加密
    :param msg:        加密数据
    :param public_key: 公钥
    :return: 加密后的数据
    """
    if public_key is None:
        public_key = get_key_pair().get("key")
    cipher = _get_encrypt_cipher(public_key)
    encrypt_msg = cipher.encrypt(msg.encode("utf-8"))
    return base64.b64encode(encrypt_msg).decode()


def decrypt(msg, pri_key: str | None = None):
    """
    解密
    :param msg: 需要解密的数据
    :param pri_key: 私钥
    :return: 解密后数据
    """
    if pri_key is None:
        pri_key = get_key_pair().get("value")
    cipher = _get_cipher(pri_key)
    decrypt_data = cipher.decrypt(base64.b64decode(msg), 0)
    return decrypt_data.decode("utf-8")


@lru_cache(maxsize=2)
def _get_encrypt_cipher(public_key: str):
    """缓存加密 cipher 对象"""
    return PKCS1_cipher.new(RSA.importKey(extern_key=public_key, passphrase=secret_code))


def rsa_long_encrypt(message, public_key: str | None = None, length=200):
    """
    超长文本加密

    :param message:         需要加密的字符串
    :param public_key   公钥
    :param length:      1024bit的证书用100, 2048bit的证书用 200
    :return: 加密后的数据
    """
    if public_key is None:
        public_key = get_key_pair().get("key")

    cipher = _get_encrypt_cipher(public_key)

    # 按 UTF-8 字节数分段，而不是字符数：PKCS1_v1_5 的单块上限是字节数
    # （2048 位密钥为 245 字节），200 个中文字符编码后是 600 字节，
    # 按字符分段会直接抛 "Plaintext is too long"。
    # 解密端先拼接各块字节再整体解码，因此多字节字符被拆到两块也无妨；
    # ASCII 文本的分段与旧实现完全一致，已存密文不受影响。
    data = message.encode("utf-8")
    rsa_text = [cipher.encrypt(data[i : i + length]) for i in range(0, len(data), length)] or [cipher.encrypt(b"")]
    return base64.b64encode(b"".join(rsa_text)).decode()


@lru_cache(maxsize=2)
def _get_cipher(pri_key: str):
    """缓存 cipher 对象,避免重复创建"""
    return PKCS1_cipher.new(RSA.importKey(pri_key, passphrase=secret_code))


def rsa_long_decrypt(message, pri_key: str | None = None, length=256):
    """
    超长文本解密,优化内存使用
    :param  message:    需要解密的数据
    :param  pri_key:    秘钥
    :param  length :     1024bit的证书用128,2048bit证书用256位
    :return: 解密后的数据
    """
    if pri_key is None:
        pri_key = get_key_pair().get("value")

    cipher = _get_cipher(pri_key)
    base64_de = base64.b64decode(message)

    # 使用 bytearray 减少内存分配
    result = bytearray()
    for i in range(0, len(base64_de), length):
        result.extend(cipher.decrypt(base64_de[i : i + length], 0))

    return result.decode()
