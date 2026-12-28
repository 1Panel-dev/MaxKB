"""全文检索查询条件的生成规则，不依赖数据库。"""

from django.test import SimpleTestCase

from common.utils.ts_vecto_util import get_index_words, query_max_clauses, to_tsquery


class ToTsqueryTests(SimpleTestCase):
    def assert_queries(self, cases, **kwargs):
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(to_tsquery(text, **kwargs)[0], expected)

    def test_question_keeps_only_distinctive_words(self):
        self.assert_queries(
            {
                "如何重置管理员密码？": "'重置' | '管理员' | '密码'",
                "张三的请假": "('张' <-> '三') | '请假'",
                "C++ 语言": "'语言' | 'c'",
                "T恤尺码": "'t恤' | '尺码'",
                "Привет мир": "'привет' | 'мир'",
            }
        )

    def test_code_is_an_adjacent_phrase_instead_of_a_negation(self):
        self.assert_queries(
            {
                "ERR-1024": "('err' <-> '1024')",
                "v2.10.3": "('v2' <-> '10' <-> '3')",
                "user_id": "('user' <-> 'id')",
                "2026-12-28": "('2026' <-> '12' <-> '28')",
            }
        )

    def test_term_matches_index_built_before_or_after_it_was_added(self):
        self.assert_queries(
            {
                "智能体平台怎么用": "('智能体平台' | ('智能' & '体平' & '平台'))",
                "gpt-4": "('gpt' <-> '4')",
                "email": "'email'",
                "AI": "'ai'",
            },
            user_words=["智能体平台", "gpt", "AI", "", "  "],
        )

    def test_exclusion_requires_a_leading_space(self):
        self.assert_queries(
            {
                "MaxKB -docker": "('maxkb') & !'docker'",
                "-docker": "'docker'",
                "MaxKB - docker": "'maxkb' | 'docker'",
            }
        )

    def test_only_common_words_or_no_words(self):
        self.assert_queries({"如何": "'如何'", "？！ -- '": "", "": "", "-" * 40: "", "a" * 3000: ""})

    def test_special_characters_are_quoted(self):
        self.assertEqual(to_tsquery("重置' | !密码 & (管理员:*) \\")[0], "'重置' | '密码' | '管理员'")

    def test_long_text_is_limited_and_keeps_terms_and_codes(self):
        text = "数据库连接超时，防火墙检查失败，日志提示 ERR-1024，智能体平台无法访问。" + "".join(
            f"第{i}项：服务器端口 port{i} 配置 KEY-{i} 异常；" for i in range(3000)
        )
        query, words = to_tsquery(text, ["智能体平台"])
        self.assertLessEqual(len(words), query_max_clauses)
        self.assertIn("智能体平台", query)
        self.assertIn("('err' <-> '1024')", query)
        self.assertLess(len(query), 5000)

    def test_words_are_returned_for_scoring(self):
        self.assertEqual(
            to_tsquery("ERR-1024 重置密码 -旧版"),
            ("(('err' <-> '1024') | '重置' | '密码') & !'旧版'", ["('err' <-> '1024')", "'重置'", "'密码'"]),
        )
        self.assertEqual(to_tsquery("？"), ("", []))

    def test_index_words_are_normalized(self):
        self.assertEqual(get_index_words("MaxKB，管理员 maxkb"), ["maxkb", "管理", "管理员"])
        # 与 PG 的解析规则一致
        self.assertEqual(get_index_words("①½ 1e5v2 +86"), ["1e5", "v2", "86"])
