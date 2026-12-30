# 页面职责与组织

本文维护页面边界、目录和业务约束。请求协议见
[API_README.md](../api/API_README.md)，路由与导航见
[ROUTE_README.md](../router/ROUTE_README.md)，公共组件接口与生命周期见
[COMPONENT_README.md](../components/COMPONENT_README.md)，画布内部规则见
[WORKFLOW_README.md](../workflow-canvas/WORKFLOW_README.md)。

## 功能本地组织

- 路由页使用 `views/<feature>/index.vue`；多个独立页面按业务职责拆分子目录，不平铺无关页面。
- 普通子组件放在功能的 `components/`；Drawer 留在所属流程目录，命名 `XxxDrawer.vue`；
  Dialog 命名 `XxxDialog.vue`。按钮命名遵循组件文档，不把 Dialog 与 Drawer 混用。
- 完整业务流程可使用 `create-application/` 等目录，入口、浮层及配套逻辑一起维护。
- 单页类型、常量、函数留在功能内；同一功能复用代码放在最近共同目录。跨功能复用再按专题规则提升。
- TypeScript 文件名表达具体职责，顶部注明用途；注释解释业务约束和执行顺序。
- 脚本按列表查询、批量操作等业务流程组织状态和方法，较长流程在确认、请求、刷新等关键点添加备注。
- 模板不直接调用浮层 Ref 的 `open()`，通过 `handleOpenXxx` 语义方法打开。
- 用户交互触发的联动优先使用 `change` 等事件；父级 Props、异步配置或多个来源的变化才使用 `watch`。
- 创建、保存、提交使用内容容器或按钮 loading，不逐字段禁用，也不设置提交态的 `el-form.disabled`。
  入口保留重复提交保护，关闭、取消、步骤切换可按提交状态禁用；只读、权限、字段联动和选项加载禁用保留。
- 新功能权限边界遵循 [AGENTS.md](../../AGENTS.md)，创建或导入后原有用户基础资料刷新保留。
- 顶部、行内、菜单和批量操作前添加中文用途注释，批量操作明确标注“批量”。
- 菜单内含自带浮层的 Action 时复用组件的 `persistent`，不自行维护菜单挂载状态。
  常驻浮层与关闭后卸载浮层的清理遵循组件文档。

`action-dropdown/` 优先用于 application、knowledge、model、tool 四类跨范围资源。
文档和分段按现有需求使用各自 `action-dropdown/`，不据此扩展到所有普通页面。
单文件 Action 平铺，多文件流程放在职责明确的子目录；公共浮层才提升到最近共同功能目录。

## 页面功能索引

新增、移动、重命名或改变路由页职责时更新本表。路径均相对 `src/views/`；同一行列出的子目录
各自以 `index.vue` 为入口，不登记内部组件或函数。

| 功能目录                                                                              | 当前职责                                     |
| ------------------------------------------------------------------------------------- | -------------------------------------------- |
| `home/`、`system/home/`                                                               | 工作空间／系统首页统计、资源概况和排行       |
| `application/`、`knowledge/`、`model/`、`tool/`                                       | 工作空间资源列表、创建及维护                 |
| `application-detail/`                                                                 | 智能体详情上下文与资源详情布局               |
| `application-detail/overview/`、`setting/`                                            | 概览、简易智能体设置                         |
| `application-detail/chat-user/`、`chat-log/`                                          | 对话授权、日志与标注                         |
| `application-detail/access/`                                                          | 发布渠道配置、启停与回调地址                 |
| `knowledge-detail/`                                                                   | 四范围知识库详情、菜单与上下文               |
| `knowledge-detail/library/document/`、`tags/`                                         | 文档及标签维护                               |
| `knowledge-detail/library/image/`                                                     | 图片列表，复用文档操作                       |
| `knowledge-detail/hit-test/`                                                          | 召回测试参数、文本／图片查询及结果展示       |
| `knowledge-detail/problem/`                                                           | 问题查询、维护与分段关联                     |
| `knowledge-detail/termbase/`                                                          | 知识库自定义分词维护                         |
| `knowledge-detail/chat-user/`、`external-retrieval/`                                  | 对话授权与外部检索配置                       |
| `knowledge-detail/setting/base/`、`document-strategy/`、`scheduled-sync/`             | 基础设置、文档策略、定时同步与日志           |
| `knowledge-detail/workflow-transform/`                                                | 非工作流知识库转换说明与确认                 |
| `document-detail/`                                                                    | 四范围文档分段查询、详情及可管理范围维护     |
| `workflow/application/`、`tool/`、`knowledge/`                                        | 全屏画布、加载、保存、发布、历史、模板与调试 |
| `trigger/`                                                                            | 触发器列表、任务配置、启停及执行记录         |
| `system/resource-management/application/`、`knowledge/`、`model/`、`tool/`            | 跨工作空间资源管理                           |
| `system/shared-resources/knowledge/`、`model/`、`tool/`                               | System 共享资源管理                          |
| `system/identity/users/`、`groups/`、`roles/`、`workspaces/`                          | 用户、用户组、角色与工作空间管理             |
| `system/identity/resource-authorization/`                                             | 分类资源授权                                 |
| `system/chat-management/users/`、`user-groups/`、`authentication/`、`portal-setting/` | 对话用户、组、认证和门户设置                 |
| `system/settings/theme/`、`authentication/`、`email/`                                 | 外观、登录认证与邮件设置                     |
| `system/operate-logs/`                                                                | 操作日志与清除策略                           |
| `login/`、`login/forgot-password/`                                                    | Admin 登录与找回密码                         |
| `chat/`、`portal/`                                                                    | 单应用与门户对话                             |
| `chat/share/`                                                                         | 公开分享链接的只读问答展示与失败重试         |
| `chat/login/`、`chat/error/`                                                          | Chat 登录、独立 404 与服务不可用展示         |
| `error/404.vue`、`error/NoPermission.vue`、`error/NoService.vue`                      | Admin 页面不存在、无访问权限与服务不可用展示 |
| `details-demo/`                                                                       | 临时执行详情预览                             |

## 资源列表与详情

四类资源的范围定义由路由文档维护，完整 API 选择规则由 API 文档维护。
资源卡片放在基础资源目录 `<resource>-card/`，System 页面复用，不复制展示实现。
卡片只负责展示、选择和操作插槽；页面按场景组合 Action，传入展示用 `label`、资源及完整 API。
已接入国际化的页面按当前语言传入 `label`。
跨范围 Action 留在基础资源目录，仅 System 使用的 Action 留在对应 System 功能目录。

- 单项移动复用 `MoveToDialog`，具体目录转出后局部移除，“全部”目录保留；批量移动和删除由页面管理。
- 切换文件夹退出批量模式，搜索／刷新清空选择；创建或导入成功保留资料刷新和原有导航。
- 普通 Workspace 详情返回列表时恢复所属 `folderId`；共享知识库返回 `folderId: 'shared'`。
  文件夹地址同步与工作空间切换规则见路由文档。
- `application-detail/context.ts` 提供只读详情、替换和刷新；完整响应局部替换，部分响应重新查询。
  通过 `provideApplicationDetailContext`／`useApplicationDetailContext` 统一提供 `applicationId`、
  `resourceApi`、`listRouteName` 与 `routeParams`，仅支持 Workspace 和 System 资源管理。
  `resourceApi.application / apiKey / chatUser / overview / access / chatLog / workflow` 按范围选择完整 API，
  不包含 Workspace 共享或 System 共享，不将缺失方法回退到 Workspace。
  切换二级菜单不重复挂载详情容器。
- 创建模型入口接收完整 Model API；创建成功刷新基础资料后通知调用方刷新选项。
  选择供应商时将模型类型同步到创建抽屉的供应商筛选；未传类型时默认“全部模型”。
- 工具表单按类型放在 `tool-form/`，共用参数及 Python 设置放在 `tool-form/component/`。
  创建和编辑复用同一表单，不把不同类型字段合并成通用表单。
- `ToolCard` 点击工作流进入画布，其他类型与编辑菜单共用页面级 `EditToolForm` 实例，
  不依赖下拉菜单挂载或维护逐卡片 Action Ref；`EditToolAction` 复用相同表单调度组件。
  表单按类型打开，关闭动画后卸载具体表单；编辑、启停成功局部更新。
  工具商店列表由页面加载，卡片和版本更新按钮不重复查询。
- 智能体的 Workspace 卡片与 System 资源列表复用门户上下架和导出 Action；门户入口按 `is_portal`
  显示“上架到门户／从门户下架”，通过当前范围 API 保存，成功后刷新列表以同步门户状态和关联分类 ID，失败保留原状态。
  `application/application-card/action-dropdown/` 下的 `portal-status-action/` 负责上下架，`edit-portal-category-action/` 负责编辑上架分类。
  两个目录各自包含单项与批量操作，统一从 `action-dropdown/index.ts` 导出。
  上架和编辑分类共用 `application/components/PortalCategoryDialog.vue`，支持多选和搜索，上架时默认不选。
  弹窗在每次打开时通过 Action 传入的范围 API 加载分类选项，加载成功前或失败时禁用提交，避免误清空原有分类；搜索在前端匹配；Action 负责提交。空分类不阻断上架，空选择提交 `category_ids: []`，提交失败保留选择。
  Workspace 与 System 已上架智能体共用 `EditPortalCategoryAction` 编辑分类，从列表行的 `category_ids` 回显到同一弹窗，不单独查询已关联分类；通过传入的范围 API 保存完整分类集合后刷新列表，System 保留当前分页和筛选；清空分类不改变上架状态。
  Workspace 批量上架使用 `BatchPortalUpAction`，沿用现有批量选择，不增加数量上限；打开时固定所选 ID，分类默认不选，提交全部所选 ID 和分类集合。结果使用 toast：全部成功提示已上架数量，存在失败项时提示已上架数量及失败智能体数量，不展示结果弹窗；收到结果后退出批量选择并刷新列表，请求失败保留选择。
  Workspace 批量下架使用 `BatchPortalDownAction`，通过 `MsgConfirm` 确认所选数量后提交全部所选 ID；由后台跳过无需下架的项，结果提示和列表刷新沿用批量上架方式，取消或请求失败保留原选择。
  Workspace 批量编辑分类使用 `BatchEditPortalCategoryAction`，共用分类弹窗，默认不选且不查询当前关联；保存时提交全部所选 ID 和完整分类集合，允许空分类，不新增数量限制或覆盖说明。结果提示和列表刷新沿用批量上架方式，请求失败保留草稿。
  编辑上架分类使用独立权限：单项入口为 `portalCategory`（Workspace 按智能体 ID、System 全局判定），Workspace 批量入口为 `batchPortalCategory`，与上架、下架权限互不包含。
  未上架时仅 `is_publish` 为 true 才显示并允许上架；已上架时保留下架入口，下架不修改发布状态。
  导出使用二级菜单，包含“导出为 Skills”和“导出智能体”；Skills 当前调用 mock 接口并明确提示
  尚未生成文件，智能体沿用现有文件导出。
- 工具头像由 `MkEditAvatar` 暂存文件，校验后先上传再保存；上传成功后清理暂存文件，避免保存失败后重复上传。
- Python 生成入口由 `CodeGenerate` 选择 Tool／Model API，复用 `GenerateContent`；全屏替换只修改草稿，确认后回写。
  数据源生成读取工具表单中的脚本、名称、描述和参数定义，不传启动参数值或字段默认值。全屏草稿确认后才参与生成。
  提示词区分直接返回文档和逐项下载文件两种工作流调用方式，编辑已有脚本时保留其入口和表单回调。
- System 模型／工具使用表格，保留既有权限、引用数量删除提示和末页回退；不新增不存在的创建／导入能力。
  工作空间列与选项仅企业版显示，筛选 `workspace_ids` 使用 JSON 数组字符串。
- System 资源管理智能体列表支持发布时间、创建时间排序；知识库、工具、模型列表支持更新时间、创建时间排序。
  通过 `toOrderBy` 将时间列转换为 `order_by` 查询参数，切换排序回第一页；搜索、筛选及分页保留排序，取消排序不传值。
- Workspace 共享知识库只读；System 共享资源页面按自身 API 维护，不组合 Workspace 文件夹移动等操作。
- System 共享知识库、模型、工具菜单复用功能本地 `authorized-workspace-action/index.vue`，打开同目录的
  `AuthorizedWorkspaceDialog` 配置工作空间白名单／黑名单；保留弹窗实例，关闭动画结束后清空本次数据，
  保存失败保留草稿。

资源授权和关联资源入口按需挂载公共抽屉，关闭动画结束后卸载。授权使用资源数据的
`workspace_id`；关联资源抽屉的查询与工作空间展示规则见组件和 API 文档。

## 详情布局与知识库上下文

`layout/ResourceDetailLayout.vue` 提供侧栏和固定标题栏。子页声明 `ResourceDetailPageProps`，
普通页使用默认标题；`defineExpose({ customHeader: true })` 配合 Teleport 到 `headerTarget`
自定义标题、搜索及操作；`hideHeader: true` 隐藏整个标题栏且优先于自定义标题。
不嵌套页面布局，不另建 Header 注入或路由字段。

`knowledge-detail/context.ts` 仅通过 `provideKnowledgeDetailContext` 和
`useKnowledgeDetailContext` 公开详情、更新能力、ID、来源导航及完整 API。
`resourceApi.knowledge / scheduledSync / document / paragraph / image / tags / termbase / problem / chatUser / externalRetrieval` 按当前范围响应式读取，无需 `.value`，
不要在 setup 时解构具体 API。`workflow` 由 Workspace、System 资源管理及 System 共享提供，Workspace 共享不装配；缺失模块不回退。
共有查询方法必填，部分范围缺失的方法可选调用；未发请求时不提示成功、不关闭、不刷新或修改快照，loading 正常清理。
不增加查询／维护双入口、接口别名或专属 Context hook，也不以方法存在性新增操作显隐规则。

仅支持部分来源的消费方可传 `useKnowledgeDetailContext({ resourceScopes: [...] })`，
由上下文统一校验并返回来源文档页，保留类型、query 和 hash。未约定接口或返回结构先与用户确认。
基础设置、文档策略、定时同步及转换说明允许 Workspace 共享访问；本地设置可编辑，仅隐藏保存／转换按钮，
提交入口同时阻止共享写入。System 文档、标签与分段 API 已装配，具体服务能力仍需对应部署支持。
知识库全屏工作流按范围选择 API，具体接入差异统一见“工作流页面”，不由详情上下文代为装配。

### 智能体发布渠道

智能体发布渠道位于 `application-detail/access/`，支持企业微信智能机器人、企业微信应用、钉钉、
公众号、飞书和 Slack。平台字段、连接方式与后台链接在功能本地 `platforms.ts` 维护；界面文案及后台路径指引按国际化文档维护。卡片按配置状态显示
启停开关，保存状态成功后更新显示。配置抽屉按需挂载并在关闭动画后卸载，每次打开重新查询，
保存失败保留草稿。公众号提供认证开关，飞书 URL 回调模式要求填写 Verification Token；回调 URL 只读并支持复制。

### 简易智能体设置

`application-detail/setting/` 使用可折叠配置表单和调试对话双栏布局；设置区块复用 `MkCollapse`，
默认展开，由组件内部管理切换状态。
页面整体使用 `conversation-panel/view/simple-debug/index.vue`，与工作流调试共用 Admin 调试装配，
执行已保存、未发布的配置；页面传入已保存详情，草稿与详情不一致时通过 `notice` 插槽提示先保存。
未保存状态以本次详情回填后的配置快照为基准；默认内容按初始化时的语言生成，切换语言保留草稿和快照。
设置表单放入 `setting` 插槽，作为对话布局左栏：面板宽度不小于 1000px 时以 520px 挤压展开，
更窄时改为抽屉并默认收起；收起时保留表单实例，保存、发布校验失败时调用 `openSetting()` 展开。
执行详情与设置使用相同模式，宽度 420px；挤压态放不下两侧和 400px 对话区时，后展开的一侧收起对侧。
标题栏提供设置收起／展开、新建对话和历史对话浮层（切换、重命名、删除、清空）。通过详情上下文按
Workspace／System 资源管理范围保存、发布，发布前先保存当前配置；草稿独立深拷贝，保存失败
保留输入，保存成功后用返回详情回填。详情返回的模型别名统一回填，空语音模型 ID 提交
`null`，简易设置不提交详情中的画布或只读字段，保留范围外配置。

知识库、智能体、技能和工具复用公共资源选择弹窗，保留未能查询到的关联 ID；智能体排除自身。
知识库设置由页面直接挂载 `SelectKnowledgeDialog` 和 `ButtonKnowledgeSetting`，管理关联知识库、检索参数、无引用处理和问题优化。
技能区复用 AI 对话节点的 `ResourceSetting`，统一选择、移除及 MCP 来源配置。知识库分组单独使用 `SelectKnowledgeDialog`
管理关联，仅提交关联 ID，使用详情实时返回的列表回显，字段见 [API 文档](../api/API_README.md#简易智能体设置)。
保存时剔除工具、Skills、智能体和知识库的回显快照。
详情回填时，有关联智能体 ID 才查询智能体列表，
有工具、Skills 或 MCP ID 才查询工具列表，用于补全名称和图标。长期记忆使用功能本地 `ButtonLongTermSetting`，沿用工作流的轮次、周期和 Cron 交互，
直接选择模型与参数，不提供默认模型选项；打开时若未配置模型，选中首个可用模型，
选项异步返回后同样补选，已有选择不覆盖。简易接口提交具体模型 ID。语音输入直接选择模型，语音播放提供浏览器播放和自定义模型，
不提供默认语音模型选项；启用后显示自动发送／播放，关闭时清空对应模型，播放恢复浏览器方式。输出思考复用工作流的 `ThinkingSetting`，确认时合并思考字段并保留系统和用户提示词。
模型使用当前范围的共享模型查询和参数接口。系统提示词生成复用
工作流的 `PromptGenerate`，由页面注入 `resourceScope`，使用当前模型与参数生成后回填草稿。

### 知识库权限

Workspace 和 System 资源管理的图片操作分别使用 `$perm.knowledge.workspace.image`、`$perm.knowledge.system.image`，与文档权限分别授权；
上传、编辑、生成问题、向量化、迁移、标签、下载、替换、分词和删除入口分别校验对应权限。
召回结果按资源类型检查查看权限。分段详情的正文编辑入口校验文档编辑权限，关联问题按各自操作权限显示。
基础设置、文档策略、定时同步及外部服务按各自查看／编辑权限显示菜单、保存按钮或开关。
Workspace 和 System 资源管理详情根据页面发送 `section=setting/document_strategy` 获取被授权的设置；共享范围保持原接口行为。
MCP 配置入口使用独立权限。导出 Skills 权限已定义，知识库未提供对应功能入口。

### 创建与设置

四类知识库创建入口集中在 `knowledge/create-knowledge/`：`BaseKnowledgeDialog`、
`WebKnowledgeDrawer`、`LarkKnowledgeDialog`、`WorkflowKnowledgeDialog`。
`KnowledgeBaseForm` 负责名称、描述及 Embedding 选择，内部按范围查询模型；`mode` 默认为 `create`，
未选择时默认首个可用模型，刷新不覆盖用户选择；基础设置传入 `mode="setting"`，不自动选择模型，保留详情空值。
基础设置在详情回填后单独校验向量模型，未配置时立即显示必填提示。
创建浮层接收完整 Knowledge API，工作流创建使用其 `postKnowledgeWorkflow`。
导入创建成功后先刷新基础资料权限与列表，再提示设置向量模型并向量化文档；确认后按知识库类型进入当前范围的基础设置页，关闭提示保留在当前页。
“导出知识库”先弹窗确认是否同时导出源文件，默认不勾选；确认后通过当前范围 API 导出，成功关闭、失败保留选项，关闭后清理选择。文档 Excel、ZIP 仍直接导出。
通用和工作流知识库的导出菜单还提供“导出图片 ZIP”，按当前范围直接下载图片列表中的原图、标题和分段正文。
工作空间、System 资源管理与 System 共享知识库的整库同步菜单仅 Web 类型显示；文档级同步规则见下文。

`DocumentStrategyForm` 由 Web 创建、文档上传及策略设置复用；视觉增强仅在启用、切换策略或回填启用配置时
查询对应模型／工具，刷新模型不请求工具。Web 创建两步，策略设置回填独立草稿并单独保存 `doc_strategy`，下次同步生效。
在 System 资源管理中，策略表单等知识库详情返回所属工作空间后，再用该 `workspace_id` 查询视觉模型和工具，包含授权给该空间的共享资源。
基础设置保留未编辑的来源 `meta` 和顶层上传限制；更换向量模型先确认、保存，再向量化。
向量化失败保留原比较基准以便重试；Workspace 飞书使用专用保存，System 使用通用保存。

定时同步提供设置与日志；查询成功后才允许保存，成功以规范化响应更新草稿和详情。
复用周期及同步方式常量，支持日、周、月、间隔和 Cron，间隔至少 5 分钟；完整 Cron 由后台校验。
日志页按需挂载 `SyncLogTable`，传完整 API，不轮询；记录范围见 [定时同步 API](../api/API_README.md#知识库定时同步)，跳过执行展示原因。

### 召回测试

`hit-test/` 提供参数／输入与结果两栏，标题位于左栏，右侧结果面板贴合内容区的顶部、底部和右边缘。通过详情上下文选择 Workspace、
System 资源管理或 System 共享 Knowledge API 的 `postKnowledgeHitTest`；Workspace 共享缺少对应接口时
由上下文返回文档页，不回退其他范围。
两栏高度使用内容区布局尺寸，分别通过 `el-scrollbar` 独立滚动；左栏包含标题、参数和输入区，右栏包含本次查询与结果。
默认向量检索、相似度 0.600、TOP K 5；切换全文检索重置相似度为 0，其余模式为 0.6。
文本和图片至少提供一项，空白文本不可提交；仅 BASE 通用知识库支持图片查询，其他类型隐藏图片上传入口并禁止选择、拖拽和粘贴图片。
图片上传不受检索模式限制，已有图片不限制检索模式切换。
图片通过 Admin File API 上传为 120 分钟临时文件，仅提交上传成功的文件引用；数量和单文件大小读取知识库
`file_count_limit`、`file_size_limit` 配置；召回测试输入另设最多 50 张限制，缺省为 50 张、每张 100MB。
支持 JPG、JPEG、PNG、WEBP、BMP，文件选择、格式校验和提示使用一致的类型配置。
召回测试与对话输入共用 `conversation-panel/core/input-events.ts` 的选择文件、拖拽、粘贴和提交快捷键。
`HitTestInput` 管理文本、图片上传与提交校验，在输入框下方提供整行测试按钮。父页面传入测试请求的加载状态；
按钮与回车通过 `submit` 一次性提交文本和已上传图片，由父页面执行测试。
输入容器接收文件拖入和剪贴板附件，纯文本及混合内容中的文本保留原生粘贴；各入口使用相同的上传禁用条件。
桌面 Enter 提交，Ctrl／Shift／Alt／Meta + Enter 换行，输入法组合期间不提交；移动端 Enter 换行，文本上限 100000 字符。
输入区通过 `ImageUploadCard` 展示图片进度、失败重试和删除，不提供点击预览。上传中或存在失败图片时禁测试，
失败图片可直接重新上传或移除。移除与卸载释放本地预览并取消未完成上传。
测试期间冻结参数与输入；结果使用 `MkResourceCard` 展示分段、得分、文档名称及命中图片，Markdown 只读。
点击结果卡片按需挂载 `ParagraphDialog`，按命中分段的知识库和文档 ID 加载详情，关闭动画后卸载；保存正文后同步当前结果，保留检索得分。
“本次查询”展示成功请求的文本与图片快照，图片位于文本上方，缩略图自动换行并支持预览，不使用横向滚动。
初始与无命中分别展示空态；请求失败由请求层提示，保留输入与已有结果供重试。

### 文档列表与导入

`library/document/index.vue` 管理查询、分页、选择、启停及刷新；Action 管理各自请求和浮层。
`library/image/index.vue` 使用独立列表入口，复用 `document/` 的状态、展示组件及 Action，
查询与操作沿用 Document API；图片列表的查询参数差异见 [API 文档](../api/API_README.md#文档与分段)。
文本、表格、QA 与图片上传抽屉的数量提示和控件限制均使用知识库 `file_count_limit`，未配置时默认 50，
不额外设置 50 张上限；预览和导入均按知识库配置校验数量。
图片列表按需加载最长边 64 像素的缩略图。点击图片行通过 `resourceApi.paragraph.getParagraphPage` 查询首个分段，
使用 `ParagraphDialog` 展示原图与分段详情。弹窗按需挂载，关闭动画结束后卸载。
图片上传独立放在 `image/upload-image/`，`ButtonUploadImage` 管理入口与按需挂载，
`UploadImageDrawer` 分为上传图片、图片处理两步，复用 `MkDragUpload` 的多文件图片模式暂存文件；
`ImageProcessingForm` 管理视觉增强策略及模型／工具选项，不展示文档分段与索引设置。
生成预览时按当前策略提交原图，预览直接展示生成接口返回的数据，不单独查询或轮询。
开始导入以 `previewVisible` 区分：已预览提交文件 ID 和当前分段草稿，未预览校验处理策略后直接提交上传成功的图片 ID 和当前策略，
不自动请求生成预览；成功通知列表刷新，失败保留文件和策略供重试。
图片上传入口接收 `resourceApi.image`；Workspace、System 资源管理和 System 共享提供生成预览及批量添加，
Workspace 共享保持只读。
通用知识库和工作流知识库复用上述图片上传流程；图片单项和批量迁移只提供这两类目标知识库。
替换图片原文件使用知识库图片扩展名过滤与校验；普通文档替换保持原有类型范围，服务端验证图片真实内容。
类型统一读取路由 `type`，使用 `KNOWLEDGE_TYPE_KEY`，不逐层传递类型 Prop。
挂载时查询并启动 6 秒轮询，请求结束后安排下一次；静默刷新保留筛选、页码和当前页选择，
操作中推迟轮询，卸载后停止。创建者选项打开或远程搜索时加载，不在页面进入时预查。

- 文档和图片名称使用 `MkEditName`，与快速创建的文档名一样最长 256，禁止 `: \ / ? * [ ]`；成功按 ID 更新名称与时间。
- 文件状态、启用、命中处理用 `MkTableFilter single`，标签用 `cascader`；改变条件回第一页并清空选择，保留其他条件。
  状态查询同步更新 `status` 与 `task_type`；布尔 false 保留，“全部”省略条件；标签传叶子 ID 或 `NO_TAG`。
- 字符数、分段数、召回次数、最后一次召回时间、创建者、创建时间和更新时间使用服务端表头排序，通过 `toOrderBy` 更新独立的 `orderBy`，请求时作为 `order_by` 传入；切换排序回第一页并清空选择，
  取消排序恢复后端默认顺序。搜索、筛选、分页和轮询保留当前排序，导入成功清空搜索及筛选时也保留排序。
- 任务解析及筛选统一在 `document/status.ts`，展示由 `DocumentStatus.vue` 负责；不复用执行记录状态。
  汇总优先级为取消中、执行中、排队中、失败、取消完成、成功；忽略未知和 n，保留取消完成显示成功的既有规则。
- 文档 Action 按 embedding、generate-questions、setting、setting-tags、tokenize、export、sync、migrate 等职责分组，
  通过 `action-dropdown/index.ts` 导出。打开前快照目标，单项和批量使用真实对应接口，共用页面操作 loading。
- 删除和同步先确认；成功清空选择刷新，导出／下载保留选择。启停成功后才回显，不在请求前改变状态。
- 图片列表批量删除和向量化分别向 `DeleteDocumentAction`、`BatchEmbeddingAction` 传入图片资源类型，打开操作时固定所选 ID 与类型；文档列表使用默认文档类型。
- 生成问题复用 `GenerateQuestionsDialog`，向量化与生成可选分段状态范围，分词处理全部状态。
- 单项 Web 设置保留来源 meta，批量隐藏地址／选择器并使用顶层 `allow_download`。
- Web、飞书提供同步；工作流仅 Web 来源文档支持单项同步，本地上传文档不提供；文档级手动同步不写定时日志。
- 批量 More 使用 `hide-when-empty` 判断标准插槽，浮层生命周期遵循公共菜单保留规则。
- Workspace 共享隐藏选择、操作和批量入口，名称只读；标签加号保留禁用展示，不探测 API 方法控制显隐。

通用知识库通过 `MkTable.body-prepend` 组合 `MkQuickCreate`；页面创建请求成功才调用 `close()`，失败保留草稿。
快速创建不插入占位数据，也不计入分页与选择。

通用上传由 `upload-document/` 管理，Web／飞书／工作流导入由 `import-document/` 管理独立 Drawer。
复用 `MkDragUpload` 和 `DocumentStrategyForm`，传完整 Document API；使用成功文件 ID，不二次上传。
文本直接导入提交文件 ID 与策略；生成预览才携带文件 ID 与策略请求 split_by_file_ids，预览可本地编辑／删除，最终创建使用编辑后结果。
`document/components/DocumentImportPreview.vue` 提供文档与图片导入的左右预览布局；
组件统一使用 DocumentSplitResult 的文档列表与分段页面，不按图片类型区分展示。
图片生成结果直接传入预览组件，正文按接口返回的 content 展示，不转换或拼接；图片导入提交原始文件 ID 和编辑后的 content，
标题、正文及关联问题随导入保存，导入前只维护本地草稿。文档分段编辑与删除保留原有行为。
图片预览中任一图片的分段被删除或预览列表为空时，禁用开始导入并阻止提交；返回重新生成有效预览后恢复。
预览编辑复用 `ParagraphForm`、`ParagraphQuestions`，不传已有分段 ID，不即时写入问题关联。
表格／QA 支持模板下载；飞书懒加载仅展开时查子目录，已导入项不可取消，不在前端递归展开文件夹。
工作流导入执行已发布版本，复用知识库调试的 DataSource、KnowledgeBase、Result 三步流程。
导入抽屉由调用方显式传入当前范围的工作流 API，数据源表单、导入及结果轮询共用该 API；
不依赖详情页上下文，以支持详情文档页与全屏工作流页复用。
详情上下文为 Workspace、System 资源管理和 System 共享分别装配对应的 Workflow API；
Workspace 共享保持只读，不装配导入 API。System 请求不依赖路由中的 workspaceId。
数据源的目录选择通过 `loadTreeData` 注入当前 Workflow API，根目录与展开子目录请求保持同一资源范围。
本地文件校验上传成功及 `file_id`，远程工具数据源保留其文件／目录协议。
导入成功清空搜索、筛选并回第一页，失败保留文件、选择与策略。
点击导入结果中的“前往文档”时，详情文档页关闭抽屉并刷新当前列表，
全屏工作流页直接进入当前资源范围内该知识库的文档列表。

### 标签管理

`library/tags/` 按标签值前端分页，当前页内按标签组展开并合并展示；`MkTable.selectionGroupKey="key"`
联动当前页内同组选择，统计与删除按实际标签值数量。普通查询将名称传后端，共享无参数查询后本地筛选。
`CreateTagDialog` 创建多行组合或为 `open(key)` 添加值；`EditTagDialog` 只重命名或编辑单值，
保留完整 id、key、value，不模拟多行保存。名称／值上限 64／128，提交清理可编辑文本并检查重复。
`ButtonImportTags` 内聚 XLS／XLSX 导入及模板下载，失败保留文件。

`AssociatedResourceDrawer` 从上下文读取 Document API，按已关联／未关联切换，搜索与布尔启用筛选可组合；
文档和图片数量入口共用该抽屉，`open(tag, resourceType)` 默认文档，图片传 `image`，文案与查询类型同步切换。
切换、分页和搜索清空选择，变更刷新数量，末页为空回退。
文档 `DocumentTags`、标签 Drawer 和批量 Action 各自维护添加弹窗；添加候选仅取前 100 组并本地搜索，
不禁选已关联值，后台去重。创建候选成功重载但不自动选择。删除仅解除文档关联，不删除知识库标签。

### 问题管理

`problem/` 使用 `resourceApi.problem`，默认每页 20 条，搜索将 content 传给后端。
关联分段数、召回次数、最近一次召回时间、创建时间和更新时间使用 `order_by` 表头排序；切换排序清空选择并查询第一页，搜索和分页保留排序。
`ButtonCreateProblem` 内聚创建按钮和多行输入弹窗；快捷创建使用 `MkQuickCreate`，每个问题最多 256 字符。
单项与批量删除直接提交，删除后末页为空时回退到最后有效页；名称编辑复用 `MkEditName`。
点击数据行打开 `ProblemDetailDrawer`，勾选、名称编辑和操作按钮不触发行详情。
详情支持问题名称快捷编辑、关联分段卡片和跨页上一个／下一个；卡片复用 `.mk-paragraph-card` 样式，
点击打开已有 `ParagraphDialog`，悬浮取消关联按钮仅解除当前关联，成功刷新卡片与列表计数。
分段详情关闭后重查关联，保持编辑与解除关联后的数据一致。关联卡片按接口来源字段显示图片、Web 或文件图标，
图片原图引用同时传给分段详情；请求失败由请求层统一提示，保留当前关联内容。抽屉暴露 `refresh()`，由问题页在批量关联成功后刷新当前关联分段。
单项、批量、详情的“关联分段”入口统一使用 `AssociateParagraphDialog`，勾选仅维护本次选择，
跨文档、图片类型及搜索保留选择；单个问题打开时查询已有关系并回填勾选，所有选项均可切换，批量问题打开时只维护新增选择。
确认后通过 `putBatchAssociateProblems` 一次提交问题与新增分段列表；单个问题取消已有勾选时，
通过 Paragraph API 的 `putUnassociateParagraphProblem` 逐项解除关联，支持全部取消；没有变更时直接关闭。
成功关闭并刷新问题列表，失败保留选择与已完成操作的关系快照，重试仅提交剩余差异；取消不提交。
Workspace 共享只展示和搜索问题列表，不显示维护入口，也不打开缺少查询接口的问题详情。

## 文档分段

`document-detail/context.ts` 装配四范围完整 Document／Paragraph／Problem API 和返回导航，
无注入时按当前路由创建上下文，供导入预览复用。页面提供上下文；Action 接收选定 Paragraph API，
`paragraph-dialog/` 直接读取上下文，不透传 API。共有查询必填，维护方法按真实差异可选。
Workspace 共享只读，隐藏创建、编辑、排序、关联修改及批量操作；缺少详情接口保留默认标题，不回退。

主区通过 `MkInfiniteScroll` 加载分段，侧栏定位已加载卡片并同步高亮；全选只覆盖已加载数据，追加保留选择。
搜索／新增／删除／迁移通过 `refreshParagraphs()` 回第一页并清理选择；编辑与启停按 ID 局部替换，
不匹配筛选时刷新。不补偿分页偏移或改写服务端总数。

`action-dropdown/move/useParagraphSort.ts` 统一两侧 `useSortable`、位置请求、快照恢复和 loading。
菜单及拖拽共用 `putParagraphPosition`；成功本地同步受影响位置，失败恢复顺序，不重载分页。
普通 DOM 承载排序，不叠加 TransitionGroup；目录链接禁原生拖动但不阻断 Sortable。
拖拽仅覆盖已加载数据，保留原生链接／按钮交互；批量、加载、浮层、确认或位置保存中禁用。
菜单方向类型留在 move 目录，上下移动使用相邻真实位置，置顶为 1，置底以末段位置和总数兜底。

迁移和生成问题各维护独立单项与批量 Action，打开时固定目标，浮层关闭后卸载。
迁移允许同知识库其他文档，排除当前文档；成功刷新分段。生成问题隐藏状态范围，提交后仅清空选择，不重载列表。
批量删除留在页面，确认前快照目标；取消或失败保留选择。更多菜单展开状态只控制操作区显隐，挂载仍由 persistent 管理。

`paragraph-dialog/` 使用 `CreateParagraphDialog` 和 `ParagraphDialog`（详情／编辑），组合
`ParagraphForm`、`ParagraphPreview`、`ParagraphQuestions`。创建可指定插入位置；正文表单支持 Markdown 和知识库图片上传。
`ParagraphDialog` 的 `title` 可自定义详情标题，默认“分段详情”，图片列表传入“图片详情”；编辑模式标题为“编辑”。
图片列表将行数据的 `meta.source_file_id` 通过 `ParagraphDialog.sourceFileId` 传入，预览合并为分段的 `source_file_id`；
仅存在文件 ID 时展示图片，图片与 Markdown 正文共用滚动区域，保存正文后保留图片。
问题区使用远程候选和即时关联／解除，不删除问题本身；无分段 ID 时保存本地问题草稿，随新增提交。
正文保存不提交或回填 `problem_list`，避免覆盖并行关联操作；取消编辑不撤销问题修改。
问题区请求状态独立，不阻止正文保存／关闭；共享模式只展示，不查询可关联候选。
详情查询失败可重试，失败保留草稿；标题最多 256，正文界面最多 100000 字符。

## 工作流页面

三个入口均为 `views/workflow/<resource>/index.vue`，使用 `WorkflowViewLayout`。
View 负责路由、资源与模式、图加载、保存／发布／调试编排；画布公开接口及节点行为见画布文档。
整条页面操作共用一个 loading，最外层 finally 释放，内部保存／加载只返回 Promise。

- 自动保存默认关闭，按 `workflowAutoSave:<resource>:<id>` 独立记录；key 由 `workflow/storage-key.ts`
  的 `getWorkflowAutoSaveStorageKey` 统一生成，三类编辑页引用；开启后每 60 秒保存未提交修改。
  加载、保存、发布、历史和退出确认中跳过；成功只更新本次快照，请求期间继续编辑仍算未保存；失败留待重试。
- 保存使用规范化 `getGraphData()`；默认模型与图一起持久化，失败回滚已保存配置并保持抽屉编辑草稿。
- 默认模型抽屉接收完整 Model API；“应用到所有节点”递归修改图，保留自定义配置及禁用功能，不自动提交模型草稿。
- 发布历史入口各自查询版本，共用纯 UI `publish-history/`；第一次预览保存草稿，关闭恢复，恢复版本只回编辑态，后续保存。
  版本缺少默认模型时保留当前配置；更新说明后端支持情况见 API 文档。
- 智能体、工具和知识库发布先校验，再关闭调试并打开共用发布内容表单，提交先保存再发布；失败保留表单。
  知识库工作流发布时，主画布至少要有一个数据源节点，可以使用本地文件、Web 站点或数据源工具。
- 模板中心共享 UI 在 `workflow/components/template-store/`，业务入口查模板，View 确认覆盖、提交并重载详情和保存基准。
  创建模板由资源创建流程负责，取消／失败保留模板中心。
- 智能体、工具和知识库工作流每次打开调试都先校验画布，通过后按需保存未提交修改；校验或保存失败不打开调试。
  导出先保存未提交修改，保存失败不继续；打开历史、模板或默认模型时按原流程关闭调试。
- 智能体页面专属按钮组件放在 `workflow/application/components/`。
  `ButtonDebug` 组合调试按钮与对话模块 DebugPanel，通过页面传入的改动检查、画布校验、保存方法和共享 loading
  完成上述调试前校验与保存流程；公开 `close()` 供页面其他操作关闭调试。
  `ButtonAiGenerate` 组合 AI 生成按钮与生成面板；生成面板复用 `MkDrawer`，与默认模型设置、发布历史一致，
  右侧贴边并在顶部避开工作流工具栏；关闭保留会话记录，生成中禁止关闭。
  智能体工作流页面通过 `label` 传入 AI 生成、模板中心、默认模型设置、调试和发布历史入口文案。
  工具使用 debug Drawer、SSE 和执行详情；知识库保留任务轮询与导入 Action。
  智能体画布及 DebugPanel 按 Workspace／System 资源管理选择对应业务 API。
  客户端停止读取不等于服务端停止任务。
- 工具工作流的 `workflow/tool/components/ButtonDebug.vue` 组合调试按钮与 `debug/DebugDrawer.vue`，接收页面的校验、改动检查、保存及图数据获取方法，
  共用页面 loading，通过 `close()` 保留其他操作关闭调试的联动；页面保留入口权限与 API 范围选择，抽屉内部参数表单和运行结果独立管理。
  `workflow/tool/components/ButtonTemplateStore.vue` 组合模板中心按钮与共用模板弹窗，负责模板查询和搜索，使用模板由页面确认、保存并刷新画布。
  同目录的 `ButtonPublishHistory.vue` 负责版本查询、编辑及预览／恢复事件转发，复用公共历史抽屉。
- 知识库工作流入口页按四种资源范围选择工作流 API，通过 `api` Props 向调试、历史与执行记录组件逐层传递；详情查询与画布范围同步路由，
  System 模型使用对应范围接口，Workspace 共享暂沿用 Workspace 模型设置接口，画布辅助资源查询尚未适配。
  Workspace 共享工作流保留节点内容的查看和临时编辑，跳过保存和自动保存，点击返回时直接离开。
  `workflow/knowledge/components/ButtonDebug.vue` 组合调试按钮与 `debug/DebugDrawer.vue`，接收页面的校验、改动检查、保存及图数据获取方法，
  共用页面 loading，画布未就绪时直接返回；通过 `close()` 保留页面其他操作关闭调试的联动，抽屉内部执行步骤与轮询独立管理。
  `workflow/knowledge/components/ButtonPublishHistory.vue` 组合发布历史入口与共用历史抽屉，负责版本查询、编辑提交及预览／恢复事件转发。
  同目录的 `ButtonTemplateStore.vue` 组合模板中心按钮与共用模板弹窗，负责模板查询和搜索，使用模板仍由页面确认、保存并刷新画布。
  `workflow/knowledge/execution-record/ButtonExecutionRecord.vue` 组合执行记录菜单入口与同目录的 `ExecutionRecordDrawer.vue`，透传当前范围 API 和知识库 ID，管理抽屉按需挂载及关闭后卸载。
- 知识库导出仅工作流 `.kbwf`；导入确认覆盖后直接上传，不先保存旧草稿，成功重载；取消／失败保留图。
  正式导入文档要求已发布；转换使用 Knowledge API，保留已有文档，不能用保存代替转换。
- 返回方法集中在各资源 `navigation.ts`；历史模式先退出预览，编辑态保留保存并退出／直接退出确认。
  当前没有通用路由离开或浏览器关闭守卫。
- 工具、知识库执行记录抽屉按需挂载，关闭后卸载；知识库记录每 6 秒刷新，关闭停止。
  执行时间列声明 `sortable`，独立 `orderBy` 通过 `toOrderBy` 添加 `ett.` 前缀，以 `order` 查询参数传入。
  切换排序回第一页；搜索、筛选、分页与轮询保留排序，重新打开时恢复默认排序。

## 其他页面约束

### 账户入口

- 头像菜单的系统 API Key 弹窗位于 `layout/avatar-dropdown/ApiKeyDialog.vue`，与同目录的修改密码弹窗一起由菜单入口打开。
  顶部 API 文档地址使用 Admin 部署前缀，列表传入完整 System API Key API；与智能体概览分别维护弹窗，
  仅复用 `business/api-key-list/` 及其内部编辑抽屉。

### 首页统计

- 首页组件位于 `home/components/`，排行位于 `components/ranking/`。完整 Homepage API 和 workspaceId 由 View 传入。
  智能体筛选只影响趋势；日期复用 MkDateRange，默认过去 7 天；占比使用工作空间同期总量，累计活跃人次为每日人数之和。
  失败不伪装成零。快捷创建复用资源入口，`fitTriggerWidth` 仅显式开启时测量触发器。

### 智能体概览

- `HomeStatistics` 接收完整的 Workspace Homepage、System Homepage 或 Overview API。
  智能体概览通过 `hideHeader: true` 隐藏详情布局标题栏，保留内容内的监控与排行标题。
  基本信息直接在概览页 `application-detail/overview/index.vue` 中组织 Web 访问与后端 API 访问卡片；
  Web 链接通过当前范围的 Application API 查询访问凭证，使用当前域名、Chat 部署前缀与访问凭证生成，不追加工作流输入参数；
  API 文档地址为 Chat 部署前缀下的 `/api-doc/`。两个地址使用只读输入框展示并支持复制；链接重置先确认，
  成功后用返回的访问凭证更新链接，失败保留原链接。Web 访问开关查询后回填 `is_active`，
  保存成功后按响应回显、失败保留原状态；开关保存与链接重置共用 loading，操作期间禁用开关，重置按钮显示 loading。
  后端 API 访问开关从同次查询的 `enable_api_key` 回填，通过当前范围的 `putEnableApiKey` 独立保存；
  保存期间仅禁用右侧开关，成功按响应回显，失败保留原状态，不影响 Web 访问与链接重置。
  “去对话”按钮直接在概览页维护；其余四个按钮流程分别放在 `embed-third-party/`、`access-restriction/`、
  `display-setting/`、`api-key/`，入口和对应弹窗同目录维护。API Key 弹窗通过 `resourceApi.apiKey` 传入当前范围的完整 API 与智能体 ID，
  复用 `business/api-key-list/`，Base URL 使用 Chat API 部署前缀加智能体 ID；
  Workspace 与 System 资源管理共用智能体弹窗，分别使用各自接口，不回退或使用头像菜单的全局系统 API Key。
  嵌入第三方弹窗接收概览已有的 Web 链接与访问凭证，不额外请求接口；按全屏、浮窗、移动端单选切换并复制代码，
  关闭后恢复全屏模式。iframe 沿用 Web 链接，移动端增加 `mode=mobile`；浮窗使用 Chat API 前缀下的
  `/embed`，携带协议、主机和访问凭证；若传入链接含查询参数则一并保留，生成 HTML 时转义属性值。无访问凭证时禁用入口。
  显示设置入口按 `auth.isCE` 选择社区版 `DisplaySettingDialog.vue`，其他版本使用
  `XpackDisplaySettingDialog.vue`；每次打开通过当前范围的 Application API 查询访问配置。
  社区版只编辑语言、知识来源与执行详情，使用 `putAccessToken` 保存；Xpack 版支持主题色、语言、五类图片、
  头像与对话展示开关、浮窗位置及免责声明，本地草稿实时预览。恢复默认仅改草稿，保存成功关闭，
  失败保留输入；图片限 JPG／PNG／GIF、10 MB，替换、恢复默认、关闭及卸载时释放临时 URL。
  预览组件位于 `display-setting/components/`，通过 Props 接收名称、展示草稿和临时图片地址，
  在组件内部合并图片地址；临时 URL 的创建和释放由弹窗负责。
  展示配置保存协议及后端支持情况见 API 文档。
  访问限制位于本地 `access-restriction/AccessRestrictionDrawer.vue`，按需挂载，关闭动画后卸载。
  每次打开通过当前范围 Application API 查询配置；支持提问次数、登录认证及嵌入白名单，开关只修改草稿，保存时统一提交。
  社区版身份认证只有开关，不查询登录方式、不生成登录配置字段，保存时保留已有认证配置。
  Xpack 版可用登录方式查询 `/chat_user/auth/types`，开启认证时至少选一种；从已选登录方式中选择默认方式，取消对应选项时同步调整默认值。
  账号登录的验证码阈值、锁定次数和锁定时长分别由数字输入框限制为 -1～10、-1～100 和 1～1440 分钟的整数。
  前端开放认证配置，不因字段缺失或旧版密码模式禁用；保留已有认证类型，字段生效能力由后台联调确认。
  查询与保存共用 loading，请求期间阻止重复提交；不提供失败空态或重试按钮，提交失败保留草稿。
  白名单逐行去空白，保存时保留原语言和其他认证字段。
  三类场景统一调用 `getMonitoring(workspaceId, range, applicationId)`；全部智能体使用空 ID，
  两类首页不提交智能体筛选，概览传当前智能体 ID。页面直接传入完整 API，不包装接口。
  排行由概览本地 `components/ApplicationRanking.vue` 调用 Overview API，展示用户 Tokens 消耗与提问次数两类 TOP5。
  应用排行复用首页 `RankingCard`，TOP5 请求第一页 5 条，占比使用独立查询的当前智能体同期总量。
  两类卡片详情共用概览本地排行抽屉，标题为“排行榜详情”，两个用户排行页签默认选中入口对应类型。
  打开时继承概览日期，抽屉内日期独立筛选；用户名搜索、分页与导出走当前资源范围的 Overview API，默认每页 20 条。
  搜索与日期变更回第一页，切换页签保留日期、清空搜索并回第一页；导出当前筛选下的全部记录。
  表格展示排名、用户、当前指标、占比、另一指标及均 Tokens/次，排名跨页连续；搜索不改变同期占比分母。
  两类排行均需返回用户 Tokens 和对话次数，不按用户名合并数据；新接口约定待后台对齐，见 API 文档。

### 触发器

- 智能体、工具的资源触发器 Action 与列表弹窗分别放在各自的 `action-dropdown/trigger-action/`，
  创建／编辑表单继续共用 `trigger/trigger-form/TriggerFormDrawer.vue`。

- 触发器执行记录的执行时间列使用服务端排序，独立 `orderBy` 经 `toOrderBy` 添加 `ett.` 前缀，
  通过查询参数 `order` 传入。切换排序回第一页；搜索、分页和详情跨页保留排序，重新打开抽屉恢复默认排序。
- 触发器列表的下次执行时间、创建时间使用 `order_by` 表头排序，切换时清空选择并回到第一页；搜索、筛选和分页保留排序。
- 触发器表单共用创建／编辑，保留任务 ID 和参数；资源模式固定单任务，完整输入定义不足时补查详情。
  智能体资源入口显式传入所属范围的 Application API，列表、弹窗和表单逐层透传，System 不读取路由 workspaceId。
  保存校验全部折叠任务；参数初始化不覆盖已配置值，移除事件引用时恢复自定义默认值。

### 对话用户授权

- 智能体／知识库对话用户页使用双栏布局和当前页授权；智能体从 context 取 Workspace／System 资源管理 ChatUser API，知识库取四范围 API。
  自动授权立即保存，手动保存只提交当前页；请求共用 loading 与 inert，失败保留勾选。
  授权人数取 `authorized_count`，不以分页勾选推算。

### 智能体对话日志

- 对话日志筛选、导出使用同组查询；无勾选导出筛选结果，日期清空禁用导出。
  对话次数、对话用户、最近对话时间使用 `order_by` 表头排序，用户列映射为 `username`；切换时清空选择并回到第一页，筛选、分页和导出保留排序。
  清除策略通过当前范围 ChatLog API 保存、使用弹窗自身 loading；添加知识库固定所选对话 ID，选项使用当前范围 Knowledge／Document API。
  `ChatLogDetailDrawer` 向 `LogConversation` 传入当前范围的 ChatLog API，展示只读历史对话与执行详情；上一条／下一条与跨页由页面管理。
  抽屉通过 `content-class` 提供全高内容区，消息列表内部滚动；切换日志时以日志 ID 重建
  `LogConversation`，隔离分页状态和未结束的请求，重置阅读位置与执行详情。
  日志通过 `LogConversation.rightDrawerTarget` 将当前抽屉外壳传给会话布局，执行详情及遮罩
  覆盖整个抽屉，包括标题与翻页区；关闭执行详情后返回原日志，详情内容独立滚动。

日志回答的修正入口与弹窗位于 `conversation-panel/components/log-message-footer/improve/`，
未标注时回填当前问答，选择知识库及文档后保存；已有标注时展示标注图标，支持查看、编辑及删除首条标注。
System 资源管理的修正内容与添加知识库选项仅包含当前智能体所属工作空间的知识库，不依赖管理员当前工作空间。
保存与删除后同步当前记录的标注状态；接口由 `LogConversation.chatLogApi` 按当前资源范围提供。

### 外部检索服务

- 外部检索页从 context 读取四范围 ExternalRetrieval API；Workspace 共享只读，禁用开关并阻止提交。
  查询失败展示重新加载入口，不展示默认开关；保存期间使用 loading 与 inert，失败保留已保存配置。
  知识库或资源范围变化时重新查询；API 调用示例与 MCP 服务配置来自响应，只读展示／复制。
  外部检索页和知识库卡片 MCP 配置统一将端点的协议、域名和端口对齐浏览器访问入口，保留部署路径、鉴权头和请求体，
  避免 HTTPS 反向代理返回内部 HTTP 地址后触发重定向；不重新拼装 API 请求参数，API 服务地址不单独展示。

### 门户设置

- `portal-setting/index.vue` 以 Tabs 组合 `setting/`（门户基本信息与访问设置，按钮与预览组件在其 `components/`）和 `application-category/`（智能体分类）。
- 门户设置已通过 Portal API 持久化，JSON 保存开关、认证及 `cross_domain_list`，FormData 保存名称／Logo。
  成功以完整响应回显，保留现有编辑权限；认证选项来自门户配置的 `auth_config.system_options`，
  默认登录方式仅展示草稿中已选的 `login_value`；跨域地址按行清理，取消不回写。
- 智能体分类列表不分页，Tab 激活时加载全部分类，前端按名称模糊搜索；刷新后保留搜索条件，刷新清空勾选。
- 创建按钮与弹窗位于 `application-category/components/ButtonCreatePortalCategory.vue`，每行一个分类，忽略空行，成功提示实际创建数量。
  创建沿用门户编辑权限；分类达到 20 条时禁用创建按钮，提交数量由后端校验。
- 分类名称使用 `MkEditName` 原位编辑，去首尾空格、长度 1–64；保存成功后刷新，失败保留草稿；名称列点击复用表格行点击事件打开关联抽屉，编辑及失焦保存不触发打开。
- 分类名称与关联数打开 `application-category/components/AssociatedApplicationDrawer.vue`，默认展示已关联智能体，支持切换未关联列表。
  两个列表查询已发布且已上架的智能体，默认每页 20 条并展示总数；抽屉关闭动画结束后卸载。
  搜索复用单个 `MkComplexSearch`，支持名称／创建者查询；工作空间筛选沿用系统资源管理的可搜索多选。
  沿用标签关联抽屉的切换交互：切换页签清空搜索和筛选、回到第一页；查询和筛选变更也回到第一页。
  创建者沿用智能体卡片列表的远程搜索下拉；请求协议见 API 文档。
  单个及当前页批量关联／取消关联成功后清空勾选，刷新当前列表及外部分类关联数；失败保留勾选。
  切换页签、筛选和翻页时清空勾选，批量操作无勾选时禁用；请求期间沿用抽屉 loading 阻止重复操作。当前页超出总页数时回到最后一页重新查询。
- 单个删除使用 `MsgConfirm`：标题包含分类名称，有关联时提示关联数及取消关联，无关联时使用通用删除警告。
- 批量删除使用表格底部操作栏，确认标题展示选中数量，正文统一使用通用删除警告；调用批量删除接口，成功后清空勾选并刷新，失败保留勾选。
- 分类支持 `MkTable` 整行拖拽排序，按目标分类的前／后位置保存；行内编辑、搜索及请求期间暂停拖拽，成功刷新列表，失败恢复原顺序。

### 系统管理

- 用户导入、改密、批量角色／配额流程留在各自业务目录；工作空间成员按用户联动角色行选择，
  删除按 `user_relation_id` 去重，不按用户 ID 丢弃角色记录。
- 系统用户列表的创建时间、对话用户列表的 Tokens 使用量和创建时间使用服务端表头排序。
  切换排序清空选择并回到第一页，搜索、筛选和分页保留排序；取消排序恢复后端默认顺序。
  排序参数见 API 文档。
- 系统操作日志的操作时间使用服务端表头排序，切换后回到第一页，保留搜索及筛选条件。
  分页和导出沿用当前排序条件，取消排序不传排序值。切换界面语言时重新加载日志列表和操作菜单选项，保留当前筛选、排序与页码，工作空间选项不重复查询。

### 登录

- 登录页使用 `formEl.validate` 回调和清晰的 LDAP／本地分支，不额外抽象或改写提交控制流程。
  Admin 与 Chat 登录页共用 `login/components/LoginModePanel.vue` 及其账号／扫码登录组件，
  组件不直接引用某个入口的 Store 或 API；接口、回调地址与登录后跳转由页面传入的 `LoginService` 提供。
- 账号登录组件和两个入口的账户菜单共用[免密登录方式判断](../utils/UTILS_README.md#登录)。
  默认使用免密登录时，退出后进入登录页携带 `login_mode=manual`，避免立即再次跳转到第三方登录。
- Admin 与 Chat 登录页通过 `login/dingtalk-client-login.ts` 处理 `client=dingtalk&corpId=...`
  的钉钉客户端免密入口，按需加载 SDK 获取授权码，再调用各入口认证 Store 的
  `loginWithDingTalkClient(code)`；页面统一使用 async／await 完成授权、登录和成功跳转，失败恢复普通登录。
  客户端免登不在登录服务或扫码组件中触发，避免外观预览发起授权。
  飞书免登使用同目录 `lark-client-login.ts`，识别 `client=lark&appId=...`，通过 SDK 获取授权码，
  优先 requestAccess，错误码 103 或方法缺失时回退 requestAuthCode，再调用各入口 Store 的
  `loginWithLarkClient(code)`；SDK 不可用、授权失败或超时后恢复普通登录。
  Admin 登录成功使用替换导航进入工作空间首页，工作空间选择与权限回退见[路由规则](../router/ROUTE_README.md#workspace)。
  Chat 登录成功使用替换导航，优先进入 `redirect` 记录的站内地址（指定对话改为当前智能体的新建对话），没有时进入对应场景首页。

### 历史对话列表

单应用、嵌入及工作流调试侧栏与简易调试历史浮层各自使用 `MkInfiniteScroll`，
由组件发起首页请求并滚动分页，每页 50 条。简易调试首次打开时挂载列表，
再次打开时刷新首页。单条删除只移除对应会话，保留当前滚动位置。
清空历史使用[各入口的对话接口](../api/API_README.md#对话接口)，调试端先查齐会话 ID 再逐条删除。

### 正式对话与门户

单应用历史侧栏使用 `MkInfiniteScroll` 自带的加载提示，门户历史侧栏首次查询使用列表骨架。
`ReverseInfiniteScroll` 在正在加载且没有消息时
统一展示默认文本骨架，适用于对话、分享记录及日志详情。新建对话、流式生成与向上加载历史
不使用骨架；骨架不参与消息计数和历史分页。

同一回答的续传只保留最新页面，不同回答互不影响；被接管的页面收到 `REPLACED` 内容项后停在未完成状态，
在回答末尾显示状态条和“继续查看”，期间禁止发送和重新生成，输入框占位文字说明原因；该内容项不参与导出。“继续查看”重新加载会话，不自动重连，避免多个页面互相接管。

`conversation-panel/components/message-input/url-upload/` 维护 URL 附件浮层：开启 URL 上传时，附件按钮打开浮层，按启用的文件类型选择分类、逐行输入 HTTP／HTTPS 地址。通过当前入口的文件 API 获取远程内容，校验响应状态、MIME 类型和大小，并补齐无扩展名的文件名；图片、视频保留原地址，文档、音频和其他文件转换为 File 后复用附件上传流程。URL 与本地文件共用附件总数限制，远程读取及转上传完成前禁止发送。本地上传开启时，允许输入区拖拽、文件粘贴上传，并通过浮层底部按钮选择文件；关闭本地上传时禁用这些入口。仅本地上传模式沿用原有直接选择入口。

- Chat／Portal 页面以 auth token 为面板 key，token 变化重建并加载用户档案；路由认证见路由文档。
  会话装配在 conversation-panel，列表 Store 不感知 Router；门户复用 chat 装配，保留各智能体最近会话分组。
  账户菜单位于 `conversation-panel/left-sidebar/account-menu/index.vue`，单应用与门户共用。
  退出时先返回当前场景首页，再调用 Chat Auth Store 的 `logout()`，成功后进入对应登录页，避免以匿名身份请求上一用户的会话。
  同目录的 `UserPwdDialog.vue` 修改当前对话用户密码，`ApiKeyDialog.vue` 展示门户地址及用户唯一 API Key，支持复制完整密钥和重新生成；密钥在界面中仅显示末四位。
  `ShareHistoryDrawer.vue` 展示当前用户的分享记录，支持按摘要搜索、滚动分页、打开分享页、复制和删除链接。单应用查询当前智能体，门户可切换智能体，未选定时默认展示首个可用智能体的分享记录。
  门户首页默认进入全部智能体列表，不自动选择智能体；没有当前智能体时不查询其信息／会话、禁用输入，无可用智能体显示空态。
  全部智能体页和选择智能体抽屉复用分类栏、查询逻辑和智能体卡片，各自维护筛选条件和结果。返回列表或重新打开抽屉时清空搜索词并查询“全部”。
  两处使用 `MkInfiniteScroll` 滚动分页，每页请求 100 条。翻页沿用当前分类和已提交的搜索词，提交搜索或切换分类后从第一页重新加载。
  `conversation-panel/components/portal-application-categories/` 使用 `MkHorizontalScroll` 展示可选分类，仅有“全部”时隐藏分类栏。
  只有当前选中的分类（包括“全部”）在名称后显示智能体数量，取自分类接口的 `total`，不随搜索词变化。
  切换分类保留搜索词并刷新智能体卡片，不影响侧栏历史分组。
  门户历史侧栏仅展示有历史的智能体；对话总数不超过 20 条时展示全部，超过 20 条时每个智能体展示最近 5 条，
  分组超过 5 条才显示“查看更多”，剩余数量取分组总数；“查看更多”打开历史对话抽屉，
  支持切换智能体、摘要搜索、滚动分页及打开／删除会话，删除后同步刷新侧栏。

Chat 标题栏的新建对话按钮独立展示，不参与操作计数和收纳。分享、导出及默认插槽操作由功能本地 `header/header-actions/index.vue` 统一展示：移动端且操作超过一个时全部收进更多菜单，
其余情况直接显示图标按钮，禁用操作仍计数。移动端通过现有 `useDeviceType()` 判断，收纳条件通过 `collapse` 传入，容器不依赖设备或侧栏 Store。Chat／Portal 标题栏默认插槽直接传入 `MkAction` 或接收 `display` 的操作组件，与内置操作
一起计数；显示条件写在操作节点上，容器统一覆盖 `display`。支持 Fragment，不检查业务组件内部的显示条件。
Embed 标题栏在所有设备上展示分享、导出及默认插槽操作，通过 `alwaysCollapse` 始终收进更多菜单，不受操作数量影响。

### 对话导出

Chat／Portal 标题栏通过 `header/header-actions/export/ExportAction.vue` 导出当前已加载消息，不自动补查历史，
无消息、加载或生成中禁用。桌面为图标格式菜单，移动端收纳后为“更多 → 导出 → 格式”；子菜单优先向左展开并对齐导出行，
右侧作为空间不足时的回退，支持悬停和点击打开，展开时保留导出行高亮。
Markdown／HTML 从消息数据生成，跳过思考与工具参数；HTML 下载前清洗，HTML 与图表内容项以代码保留。
PDF／图片读取所属主面板的消息区生成预览，排除消息操作栏；沙箱 iframe 通过已有 snapshot 协议截图，
失败提示重试，不静默导出空白内容。PDF 逐页裁切下载，预览支持 PNG 下载。
导出逻辑与截图依赖按需加载；更多菜单保留已挂载操作，避免关闭菜单时销毁预览。

### 对话分享

单应用历史列表、门户分组历史列表与历史抽屉支持先激活所选会话、等待消息加载后进入分享；
门户支持跨智能体激活，标题栏也可分享当前对话。
无消息或回答生成中不可分享；会话分享默认全选当前已加载的可分享记录，内容入口仅选中对应问答记录。
门户复用 Chat 分享 Store，抽屉点击分享后关闭并进入消息选择模式。
Chat／Portal 视图将左栏布局模式绑定到会话列表 Store；开启分享时，抽屉模式自动收起左栏。

### 对话消息操作

消息 Footer 在复制后提供重新生成和朗读内容入口。列表 Store 的 `regenerate(message)` 沿用
原问题与记录 ID，生成中及历史加载中禁用；收到首个分片后替换原回答，请求失败前保留原内容。
朗读入口随智能体的语音播放开关显示，与自动播放共用消息列表状态；按配置使用浏览器或模型语音，
只读取回答正文。点击在朗读、暂停、继续间切换；浏览器继续时从当前句开头重读，模型语音从暂停位置继续。
Chat／Portal 开启自动播放时随流式回答分段朗读；新发送、切换会话或离开时停止，Footer 卸载不打断播放。
模型语音由视图注入合成接口；未提供时使用浏览器语音，不支持时禁用朗读。

### 对话消息反馈

`conversation-panel/components/message-footer/feedback/` 内的 `ButtonFeedback.vue` 和 `FeedbackCard.vue`
分别维护满意／不满意按钮与内联原因面板，由消息 Footer 管理草稿、提交状态和保存请求，
将按钮组合到操作栏、面板组合到操作栏下方；时间保持在操作栏内。
正式单应用、门户对话通过可选的 `ConversationApiAdapter.feedback` 接入保存，调试端未装配时
不展示入口。反馈提交成功后更新消息记录，失败保留草稿；已评价按钮支持撤销，再评价需先撤销。
未评价时展示两个反馈入口，提交成功后仅展示对应的彩色撤销按钮，撤销成功后恢复两个入口。
反馈面板高度变化时由 Footer 通知消息列表复用底部跟随；用户在底部附近时随展开动画滚动，
已上滑离开底部时保留阅读位置。
日志消息继续使用独立日志 Footer，`log-message-footer/feedback/` 根据记录的反馈状态只读展示
对应的彩色禁用按钮，并在操作栏下方通过本地 `FeedbackCard.vue` 展示已保存原因与补充内容。
原因、输入框和操作按钮全部禁用；未评价时不展示反馈区域，不发起提交或撤销请求。

## 登录界面语言

Admin 登录及找回密码使用 auth 语言包，LoginLayout 提供本地语言切换；外观预览隐藏
语言操作入口，品牌名称与平台自定义标语不翻译。账号与扫码组件通过当前入口的 useI18n
读取语言，可同时复用于 Chat；切换语言不重建表单，也不主动刷新已有校验错误；下次校验使用当前语言。
语言分类与状态约定见 [LOCALE_README.md](../locales/LOCALE_README.md)。
