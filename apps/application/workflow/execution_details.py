# coding=utf-8
"""
@project: MaxKB
@file： execution_details.py
@desc: 执行详情精简:只改写写入 chat_record.details 的展示副本,不影响节点运行、上下文与模型输入。
       循环中不断增长的数据(如 Agent 的消息历史)每轮都会在详情里存一份完整拷贝,体积按轮数平方增长。
"""

from common.utils.logger import maxkb_logger
from maxkb.const import CONFIG

# 数组最多保存多少
DEFAULT_MAX_LIST_ITEMS = 10
# 字符串最多保存多少
DEFAULT_MAX_STR_LENGTH = 500
# 字段压缩阈值
DEFAULT_TRIM_THRESHOLD = 500


def _get_positive_int_config(key, default):
    value = CONFIG.get(key, default)
    try:
        count = int(value)
    except (TypeError, ValueError):
        count = 0
    if count <= 0:
        maxkb_logger.warning(f"Invalid {key}: {value}, fallback to {default}")
        return default
    return count


def _remaining(value, budget):
    """
    按字符数估算值的长度并扣减额度,额度用完(<0)立即返回,不再遍历剩余部分。
    判断开销最多约为阈值大小,与值本身有多大无关
    """
    if isinstance(value, str):
        return budget - len(value)
    if isinstance(value, dict):
        for key, item in value.items():
            budget = _remaining(item, budget - len(str(key)))
            if budget < 0:
                return budget
        return budget
    if isinstance(value, (list, tuple)):
        for item in value:
            budget = _remaining(item, budget)
            if budget < 0:
                return budget
        return budget
    # 数字、布尔、None 及其他对象按其字符串形式估算
    return budget - len(str(value))


def _trim(value, max_items, max_str_length):
    if isinstance(value, dict):
        return {key: _trim(item, max_items, max_str_length) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        omitted = len(value) - max_items
        if omitted > 0:
            return [f"<省略前 {omitted} 项>", *(_trim(item, max_items, max_str_length) for item in value[omitted:])]
        return [_trim(item, max_items, max_str_length) for item in value]
    if isinstance(value, str) and len(value) > max_str_length:
        return f"{value[:max_str_length]}…<省略 {len(value) - max_str_length} 字>"
    return value


def trim_for_details(value):
    """
    递归精简详情中的一个值,任意数据类型均可:
    - 字符数不超过阈值(MAXKB_WORKFLOW_DETAILS_TRIM_THRESHOLD,默认 500)原样返回,按字符数估算且超过即停止
    - 列表只保留最后 N 项(MAXKB_WORKFLOW_DETAILS_MAX_LIST_ITEMS,默认 10),开头插入省略项数的占位
    - 字符串只保留前 M 个字符(MAXKB_WORKFLOW_DETAILS_MAX_STR_LENGTH,默认 500),末尾标注省略字数
    - dict 保留全部 key,逐个精简 value;其他类型原样保留
    返回新对象,不修改传入的值
    """
    if value is None or isinstance(value, (bool, int, float)):
        return value
    threshold = _get_positive_int_config("WORKFLOW_DETAILS_TRIM_THRESHOLD", DEFAULT_TRIM_THRESHOLD)
    if _remaining(value, threshold) >= 0:
        return value
    return _trim(
        value,
        _get_positive_int_config("WORKFLOW_DETAILS_MAX_LIST_ITEMS", DEFAULT_MAX_LIST_ITEMS),
        _get_positive_int_config("WORKFLOW_DETAILS_MAX_STR_LENGTH", DEFAULT_MAX_STR_LENGTH),
    )
