# coding=utf-8
"""
@project: maxkb
@Author：虎
@file： ts_vecto_util.py
@date：2024/4/16 15:26
@desc:
"""

import re
import time
import unicodedata
from threading import RLock
from typing import Dict, List, Tuple

import jieba
import jieba.posseg
import uuid_utils.compat as uuid
from jieba import analyse

jieba_word_list_cache = [chr(item) for item in range(38, 84)]

for jieba_word in jieba_word_list_cache:
    jieba.add_word("#" + jieba_word + "#")
# r"(?i)\b(?:https?|ftp|tcp|file)://[^\s]+\b",
# 某些不分词数据
# r'"([^"]*)"'
word_pattern_list = [r"v\d+.\d+.\d+", r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}"]

remove_chars = "\n , :'<>！@#￥%……&*（）!@#$%^&*()： ；，/\"./"

jieba_remove_flag_list = ["x", "w"]

tokenizer_cache_ttl = 60 * 60
tokenizer_cache: Dict[Tuple[str, ...], Tuple[float, jieba.Tokenizer]] = {}
tokenizer_cache_lock = RLock()


def get_word_list(text: str):
    result = []
    for pattern in word_pattern_list:
        word_list = re.findall(pattern, text)
        for child_list in word_list:
            for word in child_list if isinstance(child_list, tuple) else [child_list]:
                # 不能有: 所以再使用: 进行分割
                if word.__contains__(":"):
                    item_list = word.split(":")
                    for w in item_list:
                        result.append(w)
                else:
                    result.append(word)
    return result


def replace_word(word_dict, text: str):
    for key in word_dict:
        pattern = "(?<!#)" + re.escape(word_dict[key]) + "(?!#)"
        text = re.sub(pattern, key, text)
    return text


def get_word_key(text: str, use_word_list):
    j_word = next(
        (j for j in jieba_word_list_cache if j not in text and all(j not in used for used in use_word_list)), None
    )
    if j_word:
        return j_word
    j_word = str(uuid.uuid7())
    jieba.add_word(j_word)
    return j_word


def to_word_dict(word_list: List, text: str):
    word_dict = {}
    for word in word_list:
        key = get_word_key(text, set(word_dict))
        word_dict["#" + key + "#"] = word
    return word_dict


def get_key_by_word_dict(key, word_dict):
    v = word_dict.get(key)
    if v is None:
        return key
    return v


def _build_tokenizer(user_words: List[str] = None):
    """创建分词器实例，相同用户词配置缓存 1 小时"""
    cache_key = tuple(word for word in (user_words or []) if word)
    now = time.time()
    with tokenizer_cache_lock:
        cache_value = tokenizer_cache.get(cache_key)
        if cache_value is not None and now - cache_value[0] < tokenizer_cache_ttl:
            return cache_value[1]
        for key, value in list(tokenizer_cache.items()):
            if now - value[0] >= tokenizer_cache_ttl:
                tokenizer_cache.pop(key, None)

    tokenizer = jieba.Tokenizer()
    if user_words:
        for word in user_words:
            if word:
                tokenizer.add_word(word)
    with tokenizer_cache_lock:
        tokenizer_cache[cache_key] = (time.time(), tokenizer)
    return tokenizer


def to_ts_vector(text: str, user_words: List[str] = None):
    # 分词
    tokenizer = _build_tokenizer(user_words) if user_words else jieba
    result = tokenizer.lcut(text, cut_all=True)
    return " ".join(result)


# 疑问词、语气词等，对检索没有区分度
query_stop_words = set(
    "请问 怎么 怎样 如何 什么 为什么 哪些 哪个 是否 能否 可以 一下 我们 你们 他们 这个 那个 哪里 怎么办 多少 应该 "
    "比较 另外 还有 以及 了解 吗 呢 吧 啊 的 了 是 在 和 与 及 或 么 着 过 也 都 就 还 又 很 我 你 他 她 它 有".split()
)
# 低于该 idf 的词视为通用词；低于该 idf 的单字视为常用字，不参与未登录词合并
query_min_idf = 4.0
query_single_min_idf = 4.5
# 条件过多会超出 PG 的解析深度并拖慢检索，术语、编号、普通词分别限制数量，合计不超过 query_max_clauses
query_max_clauses = 30
query_max_terms = 10
query_max_codes = 10
query_max_words = 20
# 短语（编号、未登录词）最多包含的词数
query_max_phrase_words = 8
# PG 单个词上限约 2KB，超长串没有检索意义
query_max_word_length = 100
# 版本号、型号、邮箱等由连接符组成的整体，如 v2.1.2、ERR-1024、user_id
query_code_pattern = re.compile(r"[A-Za-z0-9]+(?:[._\-@:/][A-Za-z0-9]+)+")
# 空格后的 -词 表示排除
query_exclude_pattern = re.compile(r"(?<!\S)-(?=[^\W_])(\S+)")
query_han_pattern = re.compile(r"[\u4e00-\u9fd5]")
# 中文以外的字母和数字，这类词以空格或标点分隔
query_letter = r"[^\W_\u4e00-\u9fd5]"
# PG 会把 1e5v2 解析为数字 1e5 和 v2
query_lexeme_pattern = re.compile(r"\+\d+(?![^\W_])|\d+e\d+(?=[^\W\d_])|[^\W_]+")


def _get_lexemes(text: str) -> List[str]:
    """按 PG simple 配置的规则取词：忽略标点和 ①、½ 等数字符号，统一小写。"""
    text = "".join(" " if unicodedata.category(char) == "No" else char for char in text)
    return [w for w in query_lexeme_pattern.findall(text.lower()) if len(w) <= query_max_word_length]


def get_index_words(text: str) -> List[str]:
    """文本在全文索引中对应的词，与 to_ts_vector 的切分一致，去重并保持原文顺序。"""
    return list(dict.fromkeys(w for token in jieba.lcut(text, cut_all=True) for w in _get_lexemes(token)))


def _quote(word: str) -> str:
    return "'" + word.replace("\\", "\\\\").replace("'", "''") + "'"


def _phrase(words: List[str]) -> str:
    """各词必须按顺序相邻出现"""
    if len(words) == 1:
        return _quote(words[0])
    return "(" + " <-> ".join(_quote(word) for word in words[:query_max_phrase_words]) + ")" if words else ""


def _all_of(words: List[str]) -> str:
    if len(words) == 1:
        return _quote(words[0])
    return "(" + " & ".join(_quote(word) for word in words[:query_max_clauses]) + ")" if words else ""


def _pop_terms(text: str, user_words: List[str] = None):
    """取出文本中的术语。术语可能在分词之后才添加，因此同时匹配完整术语和它的普通分词，兼容未重建的索引。"""
    clauses = []
    for term in sorted({w.strip() for w in user_words or [] if w and w.strip()}, key=len, reverse=True):
        if len(clauses) >= query_max_terms:
            break
        # 英文等术语按整词匹配，避免 AI 命中 email、gpt 拆开 gpt-4
        start = "" if query_han_pattern.match(term[0]) else rf"(?<!{query_letter})(?<!{query_letter}[._\-@:/])"
        end = "" if query_han_pattern.match(term[-1]) else rf"(?![._\-@:/]?{query_letter})"
        pattern = re.compile(start + re.escape(term) + end, re.IGNORECASE)
        words = get_index_words(term)
        if not words or not pattern.search(text):
            continue
        text = pattern.sub(" ", text)
        whole, parts = _phrase(_get_lexemes(term)), _all_of(words)
        clauses.append(f"({whole} | {parts})" if whole and whole != parts else parts)
    return clauses, text


def _pop_codes(text: str):
    """取出编号。索引中 v2.1.2 被切分为相邻的 v2 1 2，要求按顺序相邻命中。"""
    codes = dict.fromkeys(_phrase(_get_lexemes(code)) for code in query_code_pattern.findall(text))
    return [code for code in codes if code][:query_max_codes], query_code_pattern.sub(" ", text)


def _get_key_words(text: str) -> List[str]:
    """提取有区分度的词，数量超出上限时优先保留少见的词，结果保持原文顺序。"""
    idf_freq, median_idf = analyse.default_tfidf.idf_freq, analyse.default_tfidf.median_idf
    words, single_run = {}, []

    def flush_single_run():
        # 未登录词（如人名）在索引中是连续的单字
        if len(single_run) >= 2:
            run = single_run[:query_max_phrase_words]
            words.setdefault(_phrase(run), sum(idf_freq.get(c, median_idf) for c in run) / len(run))
        single_run.clear()

    # HMM=False：保证切出的词都能在全模式构建的索引中找到
    for token in jieba.lcut(text, HMM=False):
        if not query_han_pattern.search(token):
            flush_single_run()
            continue
        idf = idf_freq.get(token, median_idf)
        if len(token) == 1 and token not in query_stop_words and idf >= query_single_min_idf:
            single_run.append(token)
            continue
        flush_single_run()
        if len(token) > 1 and token not in query_stop_words and idf >= query_min_idf:
            words.setdefault(_all_of(_get_lexemes(token)), idf)
    flush_single_run()
    # 其他语言只有全模式的切分与索引一致
    for token in jieba.lcut(text, cut_all=True):
        # 单个字母、数字没有区分度，C++、C# 除外
        if len(token) < 2 or query_han_pattern.search(token):
            continue
        if token.lower() in analyse.default_tfidf.stop_words or token.lower() == "or":
            continue
        for word in _get_lexemes(token):
            words.setdefault(_quote(word), idf_freq.get(word, median_idf))

    if len(words) <= query_max_words:
        return list(words)
    # 词典外的英文词 idf 均为中位数，会整体高于中文词，因此中英文按占比分配名额，组内按 idf 取舍
    keep = set()
    for ascii_group in (True, False):
        group = [word for word in words if word.isascii() == ascii_group]
        quota = round(query_max_words * len(group) / len(words))
        keep.update(sorted(group, key=words.get, reverse=True)[:quota])
    return [word for word in words if word in keep]


def to_tsquery(text: str, user_words: List[str] = None) -> Tuple[str, List[str]]:
    """
    生成 PG tsquery 表达式，命中任意关键词即可，配合 %s::tsquery 使用

    :param text:       查询文本
    :param user_words: 术语
    :return: (查询条件, 各关键词的条件)，后者用于按命中比例算分；没有可检索的词时查询条件为空串，不命中任何数据
    """
    excluded = query_exclude_pattern.findall(text)
    included = query_exclude_pattern.sub(" ", text)
    if not get_index_words(included):
        # 只有排除词时没有可检索的内容，按普通词处理
        excluded, included = [], text
    terms, rest = _pop_terms(included, user_words)
    codes, rest = _pop_codes(rest)
    # 全部是通用词时不再过滤
    clauses = [*terms, *codes, *_get_key_words(rest)] or [_quote(word) for word in get_index_words(included)]
    clauses = clauses[:query_max_clauses]
    if not clauses:
        return "", []
    query = " | ".join(clauses)
    excluded = [_all_of(get_index_words(word)) for word in dict.fromkeys(excluded)]
    excluded = [word for word in excluded if word][:query_max_terms]
    if excluded:
        query = f"({query}) & " + " & ".join(f"!{word}" for word in excluded)
    return query, clauses
