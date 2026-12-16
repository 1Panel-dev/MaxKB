# 知识库外部检索服务

「知识库 → 授权与集成 → 外部检索服务」页面提供配置查询、开关保存、API 示例与 MCP 配置复制。
MCP 沿用智能体的 Django HTTP 入口与 ToolHandler 结构，
支持 Streamable HTTP 的 JSON 响应；不新增服务进程、队列或生产依赖，不改动 ChatUserApiKey。

## 配置

知识库「设置 → 其他设置」从知识库详情读取 `meta.authentication`。
通过知识库编辑接口（飞书使用专用编辑接口）提交 `{"meta":{"authentication":true}}` 或 `{"meta":{"authentication":false}}` 即可保存。
对话用户授权和外部服务均默认关闭。缺少 `meta.authentication` 时，检索按关闭处理。编辑请求省略该字段会保留当前设置。

管理接口使用现有管理员 Token 和各范围的知识库读/编辑权限：

| 资源范围        | 接口                                                                                          | 方法    |
| --------------- | --------------------------------------------------------------------------------------------- | ------- |
| Workspace       | `/admin/api/workspace/{workspace_id}/knowledge/{knowledge_id}/external_service`               | GET/PUT |
| Workspace 共享  | `/admin/api/system/shared/workspace/{workspace_id}/knowledge/{knowledge_id}/external_service` | GET     |
| System 资源管理 | `/admin/api/system/resource/knowledge/{knowledge_id}/external_service`                        | GET/PUT |
| System 共享资源 | `/admin/api/system/shared/knowledge/{knowledge_id}/external_service`                          | GET/PUT |

外部服务 PUT 只接受 `enabled`，例如 `{"enabled":true}`。提交 `authentication` 会返回参数错误。
查询与保存均返回 `enabled`、`api_url`、`api_example`、`mcp_url`、`mcp_config`。
地址与 curl 示例使用当前部署前缀；无论对话用户授权是否开启，API 示例和 MCP 配置均包含 Authorization，
使用 `<CHAT_USER_API_KEY>` 占位符。页面按资源范围选择接口，Workspace 共享只读；加载失败可重试，保存失败保留原值。

外部服务关闭时，两种入口都返回 404。外部服务开启后，无论对话用户授权是否开启，
都需要有效且启用的对话用户 API Key 和启用的用户；缺少或无效 Key 返回 401。
对话用户授权开启时，额外检查现有用户/用户组知识库授权，无权限返回 403；关闭时不检查知识库授权，不允许匿名访问。
Key 创建、查询、删除仍用原有 `/chat/api/v3/api_key` 接口。检索期间再次检查撤权及服务关闭。

对话用户授权开关同样覆盖应用内知识库检索、文档检索和工具工作流。身份取自后端认证结果，
不使用 `form_data.asker`，子工具参数不能覆盖它。匿名会话没有对话用户授权，只能检索未开启对话用户授权的知识库，
该限制同样传递到子工具。已登录的对话用户按知识库开关检查授权，管理员调试仍检查后台资源权限。
匿名会话不能用于外部 REST/MCP 检索，外部入口始终要求有效的对话用户 API Key。
外部服务开关不影响内部检索。

## REST

`POST /chat/api/v3/knowledge/{knowledge_id}/retrieve`

```bash
curl "$BASE_URL/chat/api/v3/knowledge/$KNOWLEDGE_ID/retrieve" \
  -H "Authorization: Bearer $CHAT_USER_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"query_text":"如何使用知识库？","top_number":5,"similarity":0,"search_mode":"embedding"}'
```

Authorization 必须携带有效的对话用户 API Key。文本最长 8000 字符，top_number 为 1–50（默认 5），
similarity 为 0–1（默认 0），search_mode 支持 embedding、keywords、blend（默认 embedding）。
多模态向量模型支持纯图片和图文混合查询。传入 `image_list` 时可以省略 `query_text`，
并选择 `embedding` 或 `blend`。每次最多 10 张图片，每张最大 20 MiB。
使用与 API Key 对应的对话用户上传的聊天附件，`file_id` 取自上传结果。纯图片请求体示例：

```json
{"image_list":[{"file_id":"<已上传图片的 UUID>"}],"top_number":5,"search_mode":"embedding"}
```

工作流的 MCP 调用节点刷新工具后，可将开始节点的图片列表变量直接绑定到 `image_list`。
已有应用 MCP 的外部客户端也可以使用其 `upload_file` 工具上传图片，再将返回的 `file_id`
传给知识库检索工具。附件中的 `name` 和 `url` 可随原始对象一并传入，服务端按文件 ID 读取图片。

检索限定当前知识库，返回 `knowledge_id` 和 `hits`，命中包含段落正文（最多 8000 字符）、
分数、来源与 `citation`（知识库、文档、段落 ID 和名称）；不生成回答。
每个命中同时包含 `knowledge_type`（KnowledgeType 数字枚举）、`document_resource_type`（`image` 或 `document`）
和 `document_image_id`。图片文档的 `document_image_id` 为文档原图文件 ID，普通文档或缺少原图引用时为 `null`；
这些字段与命中向量类型独立，REST 与 MCP 返回相同结果结构。
过滤跨库、停用或失效段落，仅对实际返回命中累计原有召回统计。正文中的附件沿用现有文件访问规则。

请求体最大 64 KiB。400 为参数错误、401 为缺少/无效凭据、403 为无权限/不允许的 Origin、
404 为服务不可用、413 为请求超限、415 为媒体类型错误、503 为检索依赖失败。
错误不会返回内部异常或模型凭据。响应设置 `Cache-Control: no-store`。

## MCP

`POST /chat/api/v3/knowledge/{knowledge_id}/mcp`，与智能体 `/chat/api/v3/mcp` 并存。
工具名为 `knowledge_{knowledge_id}`，输入与 REST 相同，返回文本 content 内的同一份 JSON 结果。
配置接口返回的 `mcp_config` 可直接用于 MaxKB 的 MCP 工具配置，使用前必须替换 Key 占位符。

```json
{
  "knowledge_example": {
    "url": "https://example.com/chat/api/v3/knowledge/KNOWLEDGE_ID/mcp",
    "transport": "streamable_http",
    "headers": { "Authorization": "Bearer <CHAT_USER_API_KEY>" }
  }
}
```

遵循 [Streamable HTTP](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports)：
客户端发送 `Accept: application/json, text/event-stream`、`Content-Type: application/json`；
初始化后携带协商的 `MCP-Protocol-Version`。支持 2025-03-26、2025-06-18、2025-11-25，
提供 initialize、ping、tools/list、tools/call；通知返回 202，不执行工具。不建立持久会话，
GET/DELETE 返回 405。不提供旧 SSE 或 OAuth 自动发现。带 Origin 的请求须与当前服务同源。

在 MaxKB 的 AI 对话节点中，同一次节点执行对每个 MCP 服务只初始化一次客户端会话，
工具发现和后续调用共用该会话。启用沙箱时也复用对应的代理进程。节点结束或取消后释放会话，
不同节点执行之间不共享会话。知识库服务仍会对每个请求独立鉴权。
单次节点执行对每个服务默认最多同时调用 4 次，超出的调用排队等待。
部署时可通过配置项 `MCP_MAX_CONCURRENT_CALLS`（环境变量 `MAXKB_MCP_MAX_CONCURRENT_CALLS`）设置正整数上限。
该上限只约束单次节点执行，不限制同时发起检索的用户数。

沙箱代理遇到传输故障时，只向仍在等待响应的请求回传脱敏错误。已完成或已取消的请求不再接收响应，
代理也不会自动重试工具调用。排查时可结合下方的服务端日志区分 HTTP 503 和检索工具本身的错误。

工作流等待节点输出、AI 节点等待模型或工具调用、知识库等待嵌入模型时，当前线程会先归还
处于自动提交状态的空闲数据库连接，后续查询按需重新获取。事务中的连接保留到事务结束。
命中问题和图片时，每类来源批量查询一次，逐项核对知识库、文档和段落归属。检索前后仍校验权限。
多个检索结果重叠时，召回统计按段落、文档、问题、图片的顺序更新，每张表内按主键顺序锁行。

聊天流和续传流空闲 15 秒时发送 SSE 注释 `: ping`，不写入消息历史、不推进续传 ID，也不延长续传超时。
心跳不会延长客户端设置的请求总时限。客户端应忽略注释行，收到 `[DONE]` 后还要检查是否有失败消息以及工具结果是否有效。

排查知识库 MCP 的 HTTP 503 时，可按 Web 进程 PID 查看 `Knowledge MCP HTTP 503` 日志。
`read_request` 包含请求解析和鉴权，`dispatch` 包含工具发现和调用。若异常为
`sqlalchemy.exc.TimeoutError` 且耗时接近连接池超时值，优先核对该进程的连接池占用。
若工具请求返回 HTTP 200 且 `isError=true`，可查找 `Knowledge MCP tool error` 定位检索依赖异常。
两类日志只记录进程号、阶段、异常类型和耗时，不输出请求内容、凭据或异常原文。

## 验证

`python apps/manage.py test application.tests.test_workflow_connections common.tests.test_rsa_cache chat.tests.test_stream_heartbeat`
覆盖工作流等待时归还连接、事务保护、线程清理、RSA 密钥缓存的读写与失效，以及聊天流保活和续传超时。

`python apps/manage.py test application.tests.test_agent_mcp common.tests.test_workflow_mcp_backend`
使用内存 HTTP 和管道验证会话复用、并发限制、取消清理、代理退出及脱敏错误。Linux 沙箱隔离和部署容量需要另行验证。

`python apps/manage.py test knowledge.tests.retrieval.test_external_retrieval` 包含两个开关的组合和缺省值、
原有 Key、所有授权模式下的必填 Key 校验、授权撤销、跨库过滤、管理员调试、JSON-RPC 和真实 MCP Python SDK 的内存 HTTP 往返测试。
`knowledge.tests.retrieval.test_external_image_retrieval` 使用 PostgreSQL/pgvector 与固定的测试向量，
覆盖 REST、单知识库 MCP 和全局 MCP 的图片检索、图文混合查询与上传文件权限。
部署验收可使用实际的多模态向量模型和外部客户端复测。
