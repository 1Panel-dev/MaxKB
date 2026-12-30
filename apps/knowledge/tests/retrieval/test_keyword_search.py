"""全文检索在真实 PostgreSQL 上的命中、排除、长文本，以及重新分词的正确性。"""

from unittest.mock import MagicMock, patch
from uuid import uuid4

from django.contrib.postgres.search import SearchVector
from django.db import connection
from django.db.models import Value
from django.test import TestCase

from common.chunk import text_to_chunk
from common.event.listener_manage import ListenerManagement
from common.utils.ts_vecto_util import to_ts_vector, to_tsquery
from knowledge.models import (
    Document,
    Embedding,
    File,
    Knowledge,
    KnowledgeFolder,
    Paragraph,
    ParagraphAsset,
    Problem,
    ProblemParagraphMapping,
    SearchMode,
    SourceType,
    State,
    Status,
    TaskType,
    Termbase,
)
from knowledge.serializers.paragraph import ParagraphSerializers
from knowledge.services.paragraph_assets import embed_paragraph_assets
from knowledge.vector.milvus_vector import MilvusVector
from knowledge.vector.pg_fulltext import text_rank_by_ids
from knowledge.vector.pg_vector import PGVector

SERIALIZER = "knowledge.serializers.paragraph"


class KeywordSearchTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        KnowledgeFolder.objects.get_or_create(id="default", defaults={"name": "Root"})

    def setUp(self):
        self.knowledge = self.create_knowledge()
        self.model = MagicMock()
        self.model.embed_query.return_value = [1.0, 0.0]
        self.model.embed_documents.side_effect = lambda texts: [[1.0, 0.0] for _ in texts]
        self.model.supports_image_embedding.return_value = False
        store = patch("common.config.embedding_config.VectorStore.get_embedding_vector", return_value=PGVector())
        store.start()
        self.addCleanup(store.stop)

    def create_knowledge(self):
        knowledge = Knowledge.objects.create(name="Keyword search", desc="", workspace_id="default")
        Document.objects.create(knowledge=knowledge, name="Document", char_length=0)
        return knowledge

    def add(self, content, knowledge=None, problems=(), **values):
        """按真实流程写入段落、关联问题和全文索引"""
        knowledge = knowledge or self.knowledge
        document = Document.objects.get(knowledge=knowledge)
        values.setdefault("chunks", text_to_chunk(content))
        paragraph = Paragraph.objects.create(knowledge=knowledge, document=document, content=content, **values)
        for text in problems:
            problem = Problem.objects.create(knowledge=knowledge, content=text)
            ProblemParagraphMapping.objects.create(
                knowledge=knowledge, document=document, problem=problem, paragraph=paragraph
            )
        ListenerManagement.embedding_by_paragraph(str(paragraph.id), self.model)
        self.assertTrue(Embedding.objects.filter(paragraph=paragraph).exists())
        return paragraph

    def search(self, query, mode=SearchMode.keywords, knowledge=None, store=None, **kwargs):
        knowledge_ids = [str(item.id) for item in knowledge or [self.knowledge]]
        hits = (store or PGVector()).hit_test(query, knowledge_ids, [], 10, 0, mode, self.model, **kwargs)
        contents = dict(Paragraph.objects.values_list("id", "content"))
        return [contents[hit["paragraph_id"]] for hit in hits]


class KeywordSearchTests(KeywordSearchTestCase):
    def test_multiple_knowledge_bases_share_one_text_query_per_request(self):
        other = self.create_knowledge()
        ids = [str(self.knowledge.id), str(other.id)]
        Termbase.objects.create(knowledge=self.knowledge, content="智能体平台")
        Termbase.objects.create(knowledge=other, content="知识库")
        first = self.add("智能体平台的知识库介绍")
        second = self.add("知识库与智能体平台", knowledge=other)
        vector = PGVector()
        text = "智能体平台 知识库"
        for mode in (SearchMode.keywords, SearchMode.blend):
            for method in ("query", "hit_test"):
                with (
                    self.subTest(method=method, mode=mode),
                    patch("knowledge.vector.pg_fulltext.to_tsquery", wraps=to_tsquery) as tokenize,
                    self.assertNumQueries(3),  # 一次术语查询，每个知识库各一次召回
                ):
                    if method == "query":
                        hits = vector.query(text, [1.0, 0.0], ids, None, [], [], True, 10, 0, mode)
                    else:
                        hits = vector.hit_test(text, ids, [], 10, 0, mode, self.model)
                    self.assertCountEqual([str(hit["paragraph_id"]) for hit in hits], [str(first.id), str(second.id)])
                    tokenize.assert_called_once()
                    self.assertCountEqual(tokenize.call_args.kwargs["user_words"], ["智能体平台", "知识库"])

    def test_vector_only_requests_do_not_load_terms(self):
        ids = [str(self.knowledge.id), str(self.create_knowledge().id)]
        self.model.supports_image_embedding.return_value = True
        self.model.embed_images.return_value = [[1.0, 0.0]]
        with self.assertNumQueries(2):
            PGVector().query("chart", [1.0, 0.0], ids, None, [], [], True, 10, 0, SearchMode.embedding)
        with self.assertNumQueries(2):
            PGVector().hit_test("", ids, [], 10, 0, SearchMode.blend, self.model, ["image"])

    def test_codes_match_exactly(self):
        docs = ["错误码 ERR-1024 表示连接超时", "错误码 ERR 说明总览", "ERR-2048 磁盘空间不足", "支持 gpt-4 与 gpt-5"]
        docs += ["MaxKB v2.10.3 升级说明", "MaxKB v2.10.4 升级说明", "字段 user_id 用于标识用户", "user 表的 id 说明"]
        for doc in docs:
            self.add(doc)
        for query, expected in {
            "ERR-1024": docs[0],
            "gpt-4": docs[3],
            "v2.10.3": docs[4],
            "user_id": docs[6],
        }.items():
            for store in (PGVector(), MilvusVector()):
                with self.subTest(query=query, store=type(store).__name__):
                    self.assertEqual(self.search(query, store=store), [expected])
        self.assertEqual(self.search("MaxKB v2.10.3 怎么升级")[0], docs[4])

    def test_question_does_not_require_every_word(self):
        target = self.add("重置管理员密码的步骤：进入容器执行命令").content
        self.add("管理员可以创建用户并分配角色")
        self.add("数据库备份与恢复方法")
        self.assertEqual(self.search("如何重置管理员密码？")[0], target)
        self.assertNotIn("数据库备份与恢复方法", self.search("如何重置管理员密码？"))

    def scores(self, query, mode=SearchMode.keywords, store=None):
        hits = (store or PGVector()).hit_test(query, [str(self.knowledge.id)], [], 10, 0, mode, self.model)
        contents = dict(Paragraph.objects.values_list("id", "content"))
        return {contents[hit["paragraph_id"]]: hit["similarity"] for hit in hits}

    def test_more_matched_words_rank_before_repeated_words(self):
        repeated = self.add("密码 " * 30).content
        two = self.add("重置密码").content
        three = self.add("重置管理员密码").content
        # 查询带有任何分段都没有的词时，仍按命中比例排序
        for query in ("如何重置管理员密码", "如何重置管理员密码，浏览器打不开"):
            with self.subTest(query=query):
                self.assertEqual(self.search(query), [three, two, repeated])
        scores = self.scores("如何重置管理员密码")
        self.assertTrue(0.9 < scores[three] < 1)
        self.assertTrue(0.6 < scores[two] < 0.7)
        self.assertTrue(0.3 < scores[repeated] < 0.4)

    def test_blend_text_bonus_is_limited(self):
        repeated = self.add("密码 " * 30).content
        target = self.add("重置管理员密码").content
        excluded = self.add("旧版重置管理员密码").content
        unrelated = self.add("数据库备份").content
        pg = self.scores("重置管理员密码 -旧版", SearchMode.blend)
        # 各分段的语义相似度都是 1
        self.assertTrue(1.18 < pg[target] < 1.2)
        self.assertTrue(1.06 < pg[repeated] < 1.08)
        self.assertEqual((pg[unrelated], pg[excluded]), (1, 1))
        # Milvus 使用相同的文本加分
        ids = dict(Embedding.objects.values_list("paragraph__content", "id"))
        ranks = text_rank_by_ids(list(ids.values()), "重置管理员密码 -旧版", [str(self.knowledge.id)])
        for content, score in pg.items():
            self.assertAlmostEqual(1 + float(ranks[ids[content]]["text_rank"]), score, places=6)

    def test_term_added_later_and_terms_of_other_knowledge_do_not_break_recall(self):
        other = self.create_knowledge()
        old = self.add("飞致云智能体平台介绍").content
        Termbase.objects.create(knowledge=other, content="智能体平台")
        new = self.add("智能体平台部署手册", knowledge=other).content
        self.assertCountEqual(self.search("智能体平台", knowledge=[self.knowledge, other]), [old, new])
        Termbase.objects.create(knowledge=self.knowledge, content="智能体平台")
        self.assertEqual(self.search("智能体平台"), [old])

    def test_title_matches_alone_in_every_mode(self):
        target = self.add("进入系统设置，点击用户管理", title="重置管理员密码").content
        self.add("进入系统设置，点击数据备份", title="备份数据库")
        for store in (PGVector(), MilvusVector()):
            with self.subTest(store=type(store).__name__):
                self.assertEqual(self.search("重置管理员密码", store=store), [target])
        # 标题和正文的命中合并计算
        self.assertGreater(self.scores("重置 用户管理")[target], 0.9)
        self.assertEqual(self.search("如何重置管理员密码", SearchMode.blend)[0], target)

    def test_title_belongs_to_every_chunk(self):
        content = "".join(f"第{i}步检查服务器状态并记录结果。" for i in range(60)) + "最后联系运维值班人员"
        paragraph = self.add(content, title="故障处理流程")
        self.assertGreater(Embedding.objects.filter(paragraph=paragraph).count(), 1)
        self.assertGreater(self.scores("故障处理流程 值班人员")[content], 0.9)

    def test_old_index_without_title_still_works(self):
        paragraph = self.add("进入系统设置", title="重置密码")
        Embedding.objects.filter(paragraph=paragraph).update(
            search_vector=SearchVector(Value(to_ts_vector("进入系统设置")), config="simple")
        )
        self.assertEqual(self.search("系统设置"), [paragraph.content])
        self.assertEqual(self.search("重置密码"), [])
        # 重新分词后补上标题
        ListenerManagement.tokenize_by_paragraph(str(paragraph.id))
        self.assertEqual(self.search("重置密码"), [paragraph.content])

    def test_edited_title_is_searchable_even_with_the_active_state(self):
        paragraph = self.add("进入系统设置", title="重置密码")
        scope = {
            "workspace_id": "default",
            "knowledge_id": str(self.knowledge.id),
            "document_id": str(paragraph.document_id),
            "paragraph_id": str(paragraph.id),
        }
        with (
            patch(f"{SERIALIZER}.get_embedding_model_id_by_knowledge_id", return_value="model"),
            patch(f"{SERIALIZER}.embedding_by_paragraph") as embed,
            patch(f"{SERIALIZER}.enable_embedding_by_paragraph") as enable,
        ):
            embed.side_effect = lambda paragraph_id, _: ListenerManagement.embedding_by_paragraph(
                str(paragraph_id), self.model
            )
            ParagraphSerializers.Operate(data=scope).edit({"title": "找回账号", "is_active": True})
            enable.assert_not_called()
            self.assertEqual(self.search("找回账号"), ["进入系统设置"])
            self.assertEqual(self.search("重置密码"), [])
            # 仅切换启用状态时不重新向量化
            ParagraphSerializers.Operate(data=scope).edit({"is_active": True})
            enable.assert_called_once()
            embed.assert_called_once()

    def test_exclusion(self):
        kept = self.add("MaxKB 使用 podman 安装").content
        self.add("MaxKB 使用 docker 安装")
        self.assertEqual(self.search("MaxKB -docker"), [kept])

    def test_long_and_special_queries_do_not_fail(self):
        target = self.add("错误码 ERR-1024 表示数据库连接超时，请检查防火墙").content
        queries = {
            "long": "日志提示 ERR-1024，" + "".join(f"第{i}项服务器配置异常；" for i in range(6000)),
            "exclusions": "ERR-1024 " + " ".join(f"-w{i}" for i in range(3000)),
            "string": "ERR-1024 " + "aB3" * 2000,
            "punctuation": "ERR-1024 " + "-" * 200 + "'\"\\&|!():*<->",
        }
        for name, query in queries.items():
            for mode in (SearchMode.keywords, SearchMode.blend):
                with self.subTest(name=name, mode=mode):
                    self.assertIn(target, self.search(query, mode))
        for query in ("？！", "-" * 40, "'"):
            with self.subTest(query=query):
                self.assertEqual(self.search(query), [])

    def test_keyword_sql_can_use_the_gin_index(self):
        self.add("重置管理员密码")
        with connection.cursor() as cursor:
            cursor.execute("SET LOCAL enable_seqscan = off")
            cursor.execute("EXPLAIN SELECT id FROM embedding WHERE search_vector @@ %s::tsquery", ["'重置' | '密码'"])
            plan = "\n".join(row[0] for row in cursor.fetchall())
        self.assertIn("embedding_search_vector_gin_idx", plan)


class TokenizeParagraphTests(KeywordSearchTestCase):
    def vectors(self, paragraph):
        return dict(Embedding.objects.filter(paragraph=paragraph).values_list("id", "search_vector"))

    def state(self, paragraph):
        return Status(Paragraph.objects.get(id=paragraph.id).status)[TaskType.TOKENIZE]

    def add_image(self, paragraph, **values):
        # 不需要文件内容，绕过 save 中的存储
        file = File.objects.bulk_create([File(file_name="chart.png")])[0]
        return ParagraphAsset.objects.create(
            knowledge=paragraph.knowledge,
            document=paragraph.document,
            paragraph=paragraph,
            file=file,
            process_status="success",
            **values,
        )

    def expected(self, text, terms=()):
        with connection.cursor() as cursor:
            cursor.execute("SELECT to_tsvector('simple', %s)::text", [to_ts_vector(text, user_words=list(terms))])
            return cursor.fetchone()[0]

    def test_rebuild_keeps_chunks_problems_and_images_apart(self):
        content = "".join(f"第{i}步检查编号{i}的智能体平台服务器状态。" for i in range(60))
        paragraph = self.add(
            content,
            title="巡检步骤",
            problems=["智能体平台打不开怎么办", "如何检查服务器"],
        )
        self.add_image(paragraph, caption="部署架构", description="智能体平台部署在三台服务器", position=0)
        embed_paragraph_assets([paragraph.id], self.model)
        before = self.vectors(paragraph)
        self.assertGreater(len(before), 6)

        # 没有新术语时，重新分词的结果应与入库时完全一致
        ListenerManagement.tokenize_by_paragraph(str(paragraph.id))
        self.assertEqual(self.vectors(paragraph), before)
        self.assertEqual(self.state(paragraph), State.SUCCESS)

        Termbase.objects.create(knowledge=self.knowledge, content="智能体平台")
        ListenerManagement.tokenize_by_paragraph(str(paragraph.id))
        problem = Embedding.objects.get(
            source_type=SourceType.PROBLEM,
            source_id=str(ProblemParagraphMapping.objects.get(problem__content="智能体平台打不开怎么办").id),
        )
        self.assertEqual(problem.search_vector, self.expected("智能体平台打不开怎么办", ["智能体平台"]))
        image = Embedding.objects.get(source_type=SourceType.IMAGE, meta__content_type="image_description")
        self.assertIn("'智能体平台'", image.search_vector)

    def test_markdown_images_use_the_same_chunks_as_vectorization(self):
        content = "".join(f"第{i}步说明。![架构图{i}](./oss/file/{uuid4()})\n" for i in range(20))
        paragraph = self.add(content)
        before = self.vectors(paragraph)
        ListenerManagement.tokenize_by_paragraph(str(paragraph.id))
        self.assertEqual(self.vectors(paragraph), before)
        self.assertEqual(self.state(paragraph), State.SUCCESS)

    def test_image_vectors_without_text_stay_empty(self):
        paragraph = self.add("正文")
        Embedding.objects.create(
            id=str(uuid4()),
            knowledge=self.knowledge,
            document=paragraph.document,
            paragraph=paragraph,
            source_id=str(uuid4()),
            source_type=SourceType.IMAGE,
            embedding="[1, 0]",
            meta={"unit_type": "image"},
        )
        ListenerManagement.tokenize_by_paragraph(str(paragraph.id))
        self.assertEqual(Embedding.objects.get(source_type=SourceType.IMAGE).search_vector, "")
        self.assertEqual(self.state(paragraph), State.SUCCESS)

    def test_changed_content_fails_without_writing(self):
        paragraph = self.add("原来的正文")
        before = self.vectors(paragraph)
        Paragraph.objects.filter(id=paragraph.id).update(chunks=["第一块", "第二块"])
        ListenerManagement.tokenize_by_paragraph(str(paragraph.id))
        self.assertEqual(self.vectors(paragraph), before)
        self.assertEqual(self.state(paragraph), State.FAILURE)

    def test_image_description_uses_terms_when_vectorized(self):
        Termbase.objects.create(knowledge=self.knowledge, content="智能体平台")
        paragraph = self.add("正文")
        self.add_image(paragraph, description="智能体平台架构", position=0)
        embed_paragraph_assets([paragraph.id], self.model)
        self.assertIn("'智能体平台'", Embedding.objects.get(source_type=SourceType.IMAGE).search_vector)
