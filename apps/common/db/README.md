# v3.1.0 数据库升级

支持从正式发布的 v2 和 v3.0.0 升级。不支持从已执行开发期过渡迁移的数据库直接升级。
升级前备份数据库和文件存储，在数据库副本上验证迁移、知识库检索和对话。
停止旧版服务和任务进程后，用新版代码执行 `python apps/manage.py migrate`。
从 v2 升级时，Django 会依次执行尚未应用的 v2、v3.0.0 和 v3.1.0 迁移。
从 v3.0.0 升级时，只执行 v3.1.0 迁移。

## v2 → v3.0.0

v3.0.0 保留完整的 v2 迁移链。以下 app 的增量迁移各合并为一个文件。

| app | v3 入口 |
| --- | --- |
| application | `0016_v3_upgrade` |
| knowledge | `0012_v3_upgrade` |
| users | `0002_v3_upgrade` |
| system_manage | `0006_v3_upgrade` |

`models_provider/0002_rename_wenxin_provider_to_qianfan`、
`tools/0009_toolworkflowversion_publish_desc` 和 `portal/0001_initial`
本身各只有一个 v3 迁移，直接保留。

以下 v2 原始迁移按原文件名、原内容保留在各 app 的 `migrations/` 目录。

- `knowledge.0010_publicfileaccess`：`public_file_access` 表。
- `knowledge.0011_knowledgeworkflow_default_model_setting_and_more`：知识库工作流及版本的默认模型配置。
- `application.0015_application_default_model_setting_and_more`：应用及版本的默认模型配置。

知识库在 v2 的 `0011` 后执行 `0012_v3_upgrade`。
应用在 v2 的 `0015` 后执行 `0016_v3_upgrade`。
应用 API Key 的 `remark` 字段包含在 `0016_v3_upgrade` 中。
v3.0.0 保留已有的 `public_file_access` 和 `default_model_setting`，后者仅同步字段显示名称。
新迁移失败时，当前 app 的变更随事务回滚，可修复原因后重新执行 `migrate`。

此迁移不将 PG 向量自动搬到 Milvus，也不转换旧工作流的执行逻辑。

## v3.0.0 → v3.1.0

保留 v3.0.0 已发布的迁移。每个版本中，每个有变更的 Django app 只新增一个迁移文件，
本版统一命名为 `<四位序号>_v3_1_0_upgrade.py`。
执行 `python apps/manage.py migrate` 时，Django 按依赖顺序应用下列迁移。

| app | 迁移 | 变更 |
| --- | --- | --- |
| application | `0017_v3_1_0_upgrade` | 增加对话记录的 `paragraph_list`，回填简易智能体的知识库关联和长期记忆配置，增加技能知识库字段 |
| knowledge | `0013_v3_1_0_upgrade` | 将文档名称长度上限扩展到 256 个字符 |
| portal | `0002_v3_1_0_upgrade` | 增加门户分类及其与智能体的关联 |

为应用增加 `knowledge_ids` 后，按资源映射的创建顺序去重并回填简易智能体的普通知识库。
已发布版本原有的 `knowledge_ids` 保持不变。应用和版本新增的 `skill_knowledge_ids` 默认为空列表。
长期记忆回填仅处理已发布、已开启长期记忆、
发布后未修改且最新版本的五项记忆配置全为默认值的简易智能体。发布后编辑过的草稿需重新发布才能生效。

## 回归验证

```bash
python apps/manage.py test common.tests.test_v2_migrations
python apps/manage.py test application.tests.test_long_term_memory_migration
python apps/manage.py test application.tests.test_simple_application_knowledge
```

迁移回归需要独立的 PostgreSQL 测试实例、创建测试库权限和 `vector` 扩展。
将 `MAXKB_DB_*` 全部指向该测试实例后运行。旧的 `0002_refresh_collation_reindex`
会额外访问配置中的 `DB_NAME` 和 `root` 库，因此不能使用业务库配置执行迁移测试。
回归用例在 Django 创建的测试库中回退并重建迁移状态。
上述三个 v2 原始迁移来自 `origin/v2` 提交 `792a525c5`，应保持原样。
测试用 Django 迁移执行器从不同的 v2 迁移节点升级，验证公共文件授权、默认模型配置、对话、
向量和 Token 数据保留。从 v3.0.0 升级的用例检查三个模块各新增一条迁移记录，重复运行时无待执行迁移。
