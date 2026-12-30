# Workflow Canvas 目录说明

本文档维护 `src/workflow-canvas/` 的职责、目录边界与开发约定；规则或对外接口变化时同步更新。

## 职责边界

`workflow-canvas` 是基于 LogicFlow 的工作流画布模块，负责：

- 初始化和销毁 LogicFlow，注册节点、边与画布插件。
- 渲染、校验和导出图数据，提供添加节点、清空画布、适应视口等画布操作。
- 提供所有节点共用的容器、级联选择器、连线、快捷键、校验及 Teleport 基础能力。
- 维护节点定义、菜单分组、类型映射、图标和节点内部交互。

画布页面位于 `src/views/workflow/`，负责路由参数、页面头部及加载、保存、发布编排，
详见“View 接入约定”；画布模块不承载路由或 Layout。

## 目录结构

```text
src/workflow-canvas/
├── component/          # NodeAdd、NodeSearch、节点设置及 NodeControl 画布控制栏
├── config/             # 节点数据、映射与常量
├── Execution-details/  # 执行详情：顶层分发入口与公共卡壳，节点内容由 nodes/*/details/ 提供
├── ai-generate/        # 工作流 AI 生成：agent 引擎、画布适配、建图工具、节点配置 agent 与生成面板
├── core/               # 稳定的画布内核与所有节点共用的基础能力
│   ├── edge/           # 普通边、循环边及边删除按钮
│   └── node-container/ # 节点容器、锚点按钮及私有的条件、操作下拉组件
├── icons/              # 节点图标及图标解析工具
├── node-menu/          # 按模式组织基础组件、数据源、工具与智能体菜单
├── nodes/              # 节点的注册文件和 Vue 实现
├── plugins/            # 仅供画布使用的 LogicFlow 插件
├── store/              # 按资源范围适配查询接口，提供缓存及在途请求去重
├── index.vue           # 画布入口组件 WorkflowCanvas
├── style.scss          # 画布内 LogicFlow 全局样式覆盖
├── types.ts            # 画布协议类型和枚举
└── WORKFLOW_README.md  # 本文档
```

### `core/`

`core` 是配置完成后应保持稳定的基础层。`node-container/index.vue` 提供节点的
通用结构与交互能力，属于核心代码；连线、快捷键、公共校验、Teleport 和节点公共工具也放在
这里。`node-container/` 内的条件和操作下拉组件是节点容器的私有实现，不作为画布可复用组件
单独引用；`edge/` 集中维护边的 LogicFlow 注册配置、模型、视图和删除按钮，主画布和循环体均注册
`AppEdge`、`LoopEdge`，默认边为 `app-edge`，`loop-edge` 用于连接循环节点与循环体。只有某项行为是全部或大多数节点
都必须遵守的画布规则时，才修改 `core`。新增普通节点不应要求调整核心层。

节点内需要跟随画布缩放的浮层应保留 `teleported="false"`。如果浮层可能与后绘制的 SVG 锚点
重叠，使用 `core/utils.ts` 的 `createAnchorGuard()`，通过唯一 key 同步各浮层的
`visible-change` 状态，并在节点组件卸载时调用 `reset()`；不要通过 Teleport 到 `body` 或增加
`z-index` 绕过画布的缩放和 SVG 绘制顺序。

节点容器统一通过 `handleNodeWheel()` 隔离滚轮冒泡，保留下拉浮层等内部区域的原生滚动，避免画布处理滚轮并取消默认滚动。

`component/node-cascader/index.vue` 提供上游变量选择，已在内部统一管理下拉层的锚点保护，使用方无需重复接入。
组件在选值回写及 Vue 更新完成后触发表单校验，清空统一回写空数组；`validateEvent` 默认为
`true`，设为 `false` 可关闭自动校验。
上游字段配置变化或展开下拉时刷新选项。图片理解、视频理解、图生视频首帧和文档内容提取复用
同目录 `node-reference.ts` 的 `getRequiredReferenceRules()`。失焦、选值变化和整表校验时，无可用选项统一提示「请选择」，
保留原路径以便来源恢复后回显。
下拉展开时通过 `document` 捕获阶段的 `pointerdown` 处理外部点击，排除组件内部的输入框和
未 Teleport 的下拉面板；关闭及卸载时移除监听。不要移除节点容器的鼠标事件隔离来恢复外部关闭，
以免操作表单时触发画布拖拽。
节点内容区、标题操作区和节点菜单在冒泡阶段拦截 `pointerdown`，避免表单或列表排序同时启动
LogicFlow 的节点拖拽；仅拦截 `mousedown` 无法隔离当前版本的 Pointer Events。不要在捕获阶段
拦截，以免阻断内部排序手柄；也不要拦截 `pointerup`，保留已启动拖拽的结束事件。节点标题区域
继续允许正常拖动节点。
同一节点的多个 `createAnchorGuard()` 实例共享浮层状态，最后一个浮层关闭或卸载后才恢复
节点原本的 `hittable` 状态。

锚点按钮与 `MkTooltip` 集中在 `core/node-container/NodeAnchor.vue`。`workflow-node.ts` 负责
锚点坐标、连接状态，并将 LogicFlow 组件的挂载、Props 更新和卸载同步到现有 Vue Teleport
容器；`teleport.connect()` 的可选第五个参数用于传入组件 Props。节点容器
保留菜单开关与外部点击关闭逻辑，不维护锚点 tooltip 的状态或虚拟触发器。

画布弹窗统一使用 `MkDialog`，由公共组件负责内部内容打开时挂载、关闭动画结束后卸载；
外层节点弹窗的业务实例通常常驻。遵循 `COMPONENT_README.md` 的生命周期规则，
`open()` 回填本次节点配置，`closed` 清理局部草稿和校验，不在两端重复重置。
保留业务 `open()`、`close()` 和 `closed` 流程，不在调用处根据可见状态直接卸载。

### `config/`

`config` 是随业务持续维护的配置层，增加、删除或调整节点时通常会更新：

- `node-data.ts`：节点定义和默认属性；已接入国际化的默认文案使用响应式配置，不在其中编排节点行为。
- `node-mapping.ts`：节点类型到配置数据的映射、模式匹配和默认节点集合。知识库的
  `defaultKnowledgeNodes` 使用本地文件数据源；`defaultApplicationNodes` 使用基本信息与开始，
  `defaultToolNodes` 使用工具基本信息与工具开始，均作为空工作流的初始节点。
- `constants.ts`：比较符选项、开始节点引用与文件引用示例；比较符也供动态表单显隐条件复用。

节点展示配置与已保存图数据分开：共享定义只读，创建节点或复制循环使用 cloneDeep。
菜单、搜索和 AI 目录直接读取同一份 label、text；properties.stepName 和变量引用保留保存值。
不修改 node-data.ts 的结构，不添加翻译 key 属性或独立展示映射。

响应式默认文案、比较符、开始节点引用、默认开场白和控件类型的语言处理统一遵循
[国际化规则](../locales/LOCALE_README.md#工作流)，不在此重复语言 key 清单。
配置行为放在对应职责文件，初始化按当前语言生成普通数据，语言切换不重写节点实例。
FILE_REFERENCE_EXAMPLE 只保存 JSON 示例，字段、地址与文件 ID 保持原样。

### `node-menu/`

`node-menu` 集中维护画布节点选择菜单。`menu.ts` 定义不同画布模式下的基础组件分组；
`BasicNodeMenu.vue` 负责基础组件搜索和列表；`ResourceNodeMenu.vue` 负责工具、数据源与智能体的文件夹、
搜索和资源列表；`index.vue` 只负责 Tabs 和事件汇总。`component/NodeAdd.vue` 负责画布左上角的
悬浮入口与菜单显隐；画布入口传入 `workflowMode` 并完成节点创建。左上角和锚点菜单均支持点击与拖拽添加。
各模式的菜单分组直接显示配置中的 `label`，在 `reactive` 配置中使用 `computed(() => t(...))`，调用方无需 `.value` 或额外映射。菜单与 AI 目录共用分组文案和节点定义；搜索按节点定义的 `label` 匹配，点击与拖拽向外传递原节点定义。

工作流 Store 的 `getToolListWithShared` 用于包含已授权共享工具的选项查询，MCP 节点使用
`tool_type: 'MCP'` 筛选；AI 对话的 `McpSettingDialog` 每次打开通过
`store.force.getToolListWithShared` 刷新同类选项，通过 `loaded`
将工具详情提供给资源区回显；取消不修改已选配置。Workspace 普通目录使用 `store.force.getAllTool` 查询工具。
Workspace 共享画布的 MCP 节点使用工作流保存的工具列表，隐藏获取 MCP 工具入口。
System 资源管理显示当前工作流所属工作空间的文件夹树，选择子文件夹时按该目录筛选工具、数据源或已发布智能体。
工具和数据源通过 `store.force.getAllTool` 查询子文件夹，Store 补充所属工作空间 ID。
工具和数据源的“全部”包含已授权的共享资源，“共享”入口只显示其中的共享资源。
System 共享资源的工具菜单通过 `store.force.getToolListWithShared` 查询，不显示文件夹树。

知识库及知识库循环模式的“数据源”页签复用工具资源菜单和工具文件夹，通过 `dataSource`
区分查询：数据源传 `tool_type: TOOL_TYPE.DATA_SOURCE`，普通工具传
`tool_type_list: [TOOL_TYPE.CUSTOM, TOOL_TYPE.WORKFLOW]`。Workspace 普通目录和共享目录分别使用
`workspace/tool/tool.ts` 和 `workspace/shared/tool.ts` 的 `getAllTool`；菜单只展示启用且类型匹配的资源。
数据源点击和拖拽共用节点构造，使用 `tool-lib-node`，写入 `kind: WorkflowKind.DataSource`、
`condition: 'OR'`、`tool_lib_id` 与输入参数初始值；引用参数初始化为空数组，其余为空字符串。
各资源页签通过独立的 KeepAlive key 保留目录和搜索状态，数据源不会进入智能体查询分支。

基础菜单通过 `getMenuNodes(workflowMode)` 选择，资源页签与基础菜单分别控制：

| 模式                              | 资源页签     | 基础菜单                                                                                            |
| --------------------------------- | ------------ | --------------------------------------------------------------------------------------------------- |
| `Application` / `ApplicationLoop` | 工具、智能体 | 应用节点组；循环模式以 Continue、Break 替代循环节点                                                 |
| `Knowledge` / `KnowledgeLoop`     | 数据源、工具 | 数据源、文档分段、知识库写入等；循环模式以 Continue、Break 替代循环节点                             |
| `Tool` / `ToolLoop`               | 工具         | 普通工具模式含检索和文档分段；循环模式使用独立的 `toolLoopMenuNodes`，含本地/Web 数据源与知识库写入 |

不要从页签是否存在推断节点能否粘贴；粘贴还使用 `config/node-mapping.ts` 的
`workflowModelDict` 过滤资源节点。

智能体菜单通过 `store.force.getAllApplication(folder?.id)` 刷新列表，并排除当前智能体。

### 画布工具与快捷键

左上角工具栏挂载 `NodeAdd` 和 `NodeSearch`。Workspace 共享工作流的主画布和循环体使用 LogicFlow 静默模式，
保留平移、缩放、适应视口、节点搜索、展开收起和自动布局，节点位置允许临时拖动。共享画布隐藏添加节点、锚点、
连线删除、节点操作和提示词生成。节点表单保留滚动、放大查看和临时编辑，修改仅在当前查看会话内生效。
静默画布跳过 `core/shortcut.ts` 的编辑快捷键注册。
搜索按 `properties.stepName` 忽略大小写匹配，
选中并聚焦结果；`Ctrl/Cmd + F` 打开，Enter 或上下按钮循环切换，Escape 关闭并清空选择。
`NodeControl.vue` 挂载在右下角，提供框选/平移切换、撤销、重做、以视口中心缩放、适应画布、
批量展开收起及自动布局。撤销和重做按钮与 `Ctrl/Cmd + Z`、`Ctrl/Cmd + Y` 共用主画布的
LogicFlow 历史记录，监听 `history:change` 同步可用状态，静默模式下隐藏。实例切换或组件卸载时
解绑事件并关闭框选。框选/平移状态由 `core/selection.ts` 按主画布共享，循环体嵌套画布同步切换，
选区只选中起始画布内的元素。自动布局等待循环体布局完成后整理主画布，执行期间禁止重复布局。

主画布与循环体各自维护撤销历史。由 `core/history.ts` 在首次画布交互或程序化编辑前启动
LogicFlow 历史监听，以当时的图为起点，避免将此前的节点初始化、异步回填和高度测量记为编辑。
整图重建后重新建立起点，读取保存快照和调整初始视口时不启动历史监听。

`core/shortcut.ts` 负责复制、粘贴及删除：粘贴针对当前活动画布，重新生成节点、边及锚点关联 ID，
按模式过滤节点，并按鼠标位置平移。Backspace 删除前检查受保护节点并确认，循环辅助边不能单独删除。

### 资源查询（`store/`）

`useWorkflowStore(resourceScope)` 是画布资源接口适配器。它自动收集 `store/api/*/index.ts`，
查询方法按范围、方法与查询参数缓存结果并复用在途请求；`store.force.xxx()` 跳过已完成缓存，仍复用同键在途请求。
`WorkflowCanvas` 卸载时调用 `clearWorkflowStoreCache()` 清空缓存；同一画布内普通查询复用缓存，退出画布后不保留。退出前未返回的请求结果不写回缓存；失败请求不缓存，下次调用重新查询。
`getAllApplication(folderId?)` 查询已发布智能体。Workspace 传入 `folder_id`，未指定目录时使用
`FOLDER_ENTRY_ID.ALL`；System 资源管理传入资源所属空间的 `workspace_id`，所属空间未就绪时返回空数组；
未适配智能体查询的范围返回空数组。
三类工作流及简易智能体设置通过 System 资源管理路由 `/system/resource/workspace/:workspaceId/…` 读取资源所属工作空间。
Store 从当前路由获取 System 资源管理工具查询的 `workspace_id`，并按工作空间区分缓存与在途请求。
工具和智能体菜单在路由中的所属工作空间变化后重新查询。
`postPromptGenerate` 与 `postChatCompletion` 是流式方法，始终直接转发到对应范围的 Model API，不缓存或去重；
通过普通 Store 或 `force` 调用都会发起新请求，返回独立的 Response 流。
模型选项统一调用 `store.getModelListWithShared(query)`，由对应范围 API 查询；Workspace 和
System 资源管理合并普通与共享模型，System 共享范围仅返回标记 `source: 'shared'` 的共享模型。
当前范围未提供模型列表、供应商列表或模型参数表单查询时，对应的 Store 方法返回空数组。
强制刷新使用 `store.force.getModelListWithShared(query)`。动态表单配置器通过
`getSelectModelList` 注入使用该能力，循环体转发同名注入。
主画布从 `resourceScope` 注入读取范围（默认 `workspace`），通过节点上下文传递为 `resourceScope`。

当前 `workspace` 适配智能体列表、模型、供应商、模型参数、MCP 工具、共享工具选项、工具详情和标签查询；
`system-resource` 与 `system-shared` 独立提供系统模型、供应商、参数表单、工具选项与详情、MCP 和标签查询，
两者不继承 Workspace 适配器；`system-resource` 另提供智能体列表查询，其工具和智能体查询需要路由中的资源所属工作空间，`system-shared` 不依赖路由工作空间。System MCP 查询要求部署提供对应
`/system/resource/<resourceType>/<id>/mcp_tools` 或 `/system/shared/<resourceType>/<id>/mcp_tools` 扩展接口，尚未完成运行验证。
`workspace-shared` 仅提供共享知识库查询，其余资源查询未适配。选择弹窗的资源范围和交互以组件文档为准。
节点资源查询可调用此适配器或既有业务 API；工作流加载、保存与发布仍由 View 编排，核心层不承载请求。

### 表格文本省略

`workflow-canvas/` 内所有表格及列禁止使用 `show-overflow-tooltip`（包括 `showOverflowTooltip` 写法）。
需要省略的文本通过列的默认插槽渲染，统一使用 `span.block.truncate` 并绑定原生 `title`；
标题与展示内容使用同一字段或格式化结果，参考 `nodes/base-node/component/user-input/UserInputTable.vue`。

### `nodes/`

每个已实现节点使用一个目录，目录中包含 LogicFlow 注册文件 `index.ts` 和节点视图
`index.vue`。支持 AI 生成的节点另有 `agent.ts`，由 `index.ts` 默认导出的 `agent` 字段注册（见 `ai-generate/`）。节点注册由 `index.vue` 中的 `import.meta.glob('./nodes/**/index.ts')` 自动收集，
不要再维护一份逐项导入列表。

### 通用节点规则

节点自身的表单、状态和专属校验留在节点目录；多个节点共享且属于画布基础协议的能力才上移到
`core`。节点应复用 `core/node-container/index.vue`，需要选择上游节点字段时复用
`component/node-cascader/index.vue`。

复杂节点中的普通表单区块直接放在节点 `index.vue`，避免为简单字段读写增加 Props、Emits 和
中间 computed。独立弹窗、资源选择等具有完整交互边界的能力放在节点目录的 `component/` 下；
节点入口负责统一写回节点属性和执行节点级校验。

固定字段写入统一使用直接赋值，例如 `model.properties.node_data = value`、
`model.validate = validate`，不使用 Lodash `set`。写入嵌套字段前保留必要的父对象初始化；
Vue `computed` 的 `set` 和原生 `Map.set()` 按各自 API 正常使用。

默认值补齐和旧数据兼容在节点初始化阶段执行，`computed` getter 只读取数据，不修改节点属性、
调用会修改数据的归一化方法，或通过 Lodash、类型断言绕过检查。容器私有下拉组件通过类型化的
更新事件通知 `NodeContainer` 写回条件、禁用状态和节点名称，不直接修改 Props 中的字段。
节点表单使用 `defaultForm` 与接口返回的 `savedForm` 一次性生成完整数据；模型来源、数组和嵌套
配置等兼容字段在同一次赋值中显式归一化，不连续修改 `node_data` 的单个字段。
支持直接输出给用户的节点使用 `is_result` 保存“返回内容”开关；该设置只在应用、应用循环、
工具和工具循环模式展示。新节点和旧节点缺失字段时的处理沿用 v2 对应节点行为；AI 对话和
问题优化节点会在旧数据缺少该字段且节点位于流程末尾时启用返回内容。

字段表格通过类型化 `v-model` 编辑列表，负责增删改、排序和重名检查；字段弹窗通过
`submit(data, index?)` 提交，表格或节点写回后调用 `close()`，在 `closed` 时重置编辑状态。
节点入口负责输出字段同步、刷新事件和下游失效引用清理，表格与弹窗不直接读写节点模型。
非登录表单使用 `@submit.prevent`，保存和添加由按钮触发。

设置弹窗 open() 使用 cloneDeep 回填本次草稿，保存后回写，取消不修改节点，closed 清理。
带开关的设置组件由节点入口按开关挂载；通用生命周期遵循组件文档。

### 模型选择

单模型选择复用 `SelectModel` 的 `canEditParams` 和 `v-model:model-params`，由其维护参数按钮、
弹窗及切换模型后的默认值。三类工作流 View 均提供 `getModelParamsForm` 注入接口。Teleport 节点继承
页面上下文，默认模型抽屉单独提供参数接口，核心层不选择业务接口。
AI 对话及基本信息的语音组件通过局部更新事件回写，父节点合并最新数据，避免连续更新被旧 Props 覆盖。
语音输入、播放参数分别使用 `stt_model_params_setting`、`tts_model_params_setting`。

三类工作流页面将详情加载或保存成功后的配置通过 `defaultModelSettings` 传给画布，节点通过
`WorkflowNodeModel.getDefaultModelConfig(type)` 读取；默认配置不使用 `provide/inject`，
不写入节点持久化数据，也不覆盖自定义配置。默认来源显示已保存的模型 ID 和参数，
使用禁用且隐藏参数按钮的 `SelectModel`；自定义来源编辑节点配置，引用来源使用 `NodeCascader`。

AI 对话、意图识别、问题优化、参数提取、图片理解、视频理解、图片生成、文生视频、图生视频、
语音转文本、文本转语音和多路召回复用 `component/node-model-select/index.vue` 的 `NodeModelSelect`：

- 接收 `nodeModel`、只读 `formData`、`modelType`、`label`、`options`、`providerOptions`；
  默认字段为 `model_id_type`、`model_id`、`model_id_reference`、`model_params_setting`，
  语音节点通过类型化 `fields` 映射 STT/TTS 字段。
- 通过 `update` 提交实际字段的局部更新，由节点合并最新数据；初始化、旧数据兼容和选项查询仍归节点。
- 内部表单项加入节点外层表单，节点统一调用 `formRef.validate()`。
- 切换来源清空引用和旧校验，保留自定义模型与参数；来源和模型下拉统一维护锚点保护。
- `canEditParams` 默认 `true`，仅配置参数字段时启用；`canAdd` 默认 `false`，通过 `refresh` 通知重新查询。

多路召回通过 `fields` 映射 `reranker_model_id*`，不配置参数字段，设置 `:can-edit-params="false"`，
保留独立检索参数弹窗；开启 `canAdd`，添加模型后重新查询重排模型，默认模型同样必填。
基本信息中的语音设置和长期记忆保持各自实现，不接入 `NodeModelSelect`。

### 检索范围

知识库检索、文档标签检索与知识库工具的范围区块使用 `component/node-search-scope/index.vue` 的 `NodeSearchScope`。
组件通过 `formData` 接收 `NodeSearchScopeData`、通过 `selectedKnowledge` 接收包含 ID 回退的
知识库快照，`nodeModel` 仅用于变量选择和浮层锚点保护。`update` 提交范围字段的局部变更，
`update:knowledge` 提交选择或移除后的知识库列表；节点保留快照、关联 ID 和不可见关联的清理逻辑。
组件复用 `SelectKnowledgeDialog`，保留相同 Embedding 模型约束。切换范围保留配置，切换知识库/
文档列表清空引用；引用的必填与有效性校验通过组件内的表单项加入节点外层表单，自定义范围不校验
隐藏引用，也不新增知识库必填限制。文档标签的加载与过滤仍归文档标签检索节点。

### 节点专属约定

#### 工具与字段表格

自定义工具的参数列表、Python 代码与返回内容由节点入口维护；
`nodes/tool-custom-node/component/FieldSetting.vue` 封装添加按钮与参数弹窗，编辑入口调用
`open(data, index)`。新增与编辑按来源重置参数值，保留旧节点位于流程末尾时的返回内容兼容逻辑。

工作流工具节点在入口维护输入参数与返回内容，参数定义通过工作流 Store 强制刷新工具详情，
按 `field` 保留已配置来源和值，同步输入、输出标题及最新输出名称；节点卸载后忽略旧响应。
输入参数保留引用与自定义两种来源，切换到引用时重置为空路径，自定义按数据类型初始化，
数组与字典复用 `JsonInput`。节点只在表单项声明必填规则，统一调用 `formRef.validate()`，
由输入组件触发表单项校验，不维护组件 Ref Map 或重复调用组件暴露的校验方法；来源下拉维护锚点保护。
旧节点缺少返回内容开关时继续沿用无后继节点即开启的兼容规则。

字段编辑除通用规则外，保留以下业务约束：

- 基本信息：用户输入与接口传参交叉检查重名，校验显隐引用；删除字段时同步清理直接展示设置。
- 工具基本信息：字段与标题写回 `properties` 顶层，变更后刷新工具开始节点变量并清空下游缓存；
  工具开始保留 `global` / `output` 分组及旧字段 `name` 回退。
- 参数提取：模型引用与输入变量均检查引用有效性；默认模型读取 `LLM`，新节点使用默认来源，
  旧节点缺少来源字段时保留自定义语义。

#### 知识库与数据源

本地文件与 Web 数据源节点使用统一节点模型和容器，输出分别保留 `file_list` 与 `document_list`。
本地文件节点在初始化时补齐文件格式、数量和大小限制，保留自定义格式。表单校验必选格式；数字输入框将上传数量和
文件大小限制为 1–1000 的整数，清空时写入最小值。格式选择器不 Teleport，并接入锚点保护。
Web 节点没有可编辑配置，仅保留输出协议，不改写已有 `node_data`。

知识库写入节点使用统一 `WorkflowNodeModel`、`NodeContainer` 和 `NodeCascader`，保留
`node_data.document_list` 引用协议；必填和引用有效性校验统一由表单执行。初始化补齐引用数组，
仅在旧配置未声明 `is_result` 且节点位于流程末端时设为 `true`，不覆盖已保存的输出设置。

知识库基本信息节点同样由节点入口管理 `properties.user_input_field_list`、`user_input_config`，
`UserInputFieldTable` 通过 `v-model` / `v-model:config` 编辑文档设置和标题，使用 `MkTable` 排序。
字段弹窗复用 `MkDynamicsFormConstructor`，保留原有七种输入类型及旧 input/select/date 字段兼容，
标题和字段弹窗统一使用 `MkDialog`。增删、编辑及排序后同步 `config.globalFields` 并失效下游缓存，
输出固定保留 `global.knowledge`，复制引用使用 `copyText`；输出计算不修改节点数据。

#### 基本信息设置

基本信息节点及其弹窗直接使用当前语言的 `t`；文案复用与文件分配见 [国际化规则](../locales/LOCALE_README.md#工作流)。保留节点名称、变量路径和已保存字段内容，语言切换不重置配置或触发表单校验。

`component/LongTermSetting.vue` 封装长期记忆按钮与弹窗，通过 `v-model` 接收 `LongTermSetting`，
模型与供应商选项由节点传入；保存时仅合并长期记忆配置。

默认来源通过 `defaultModelSetting` 接收保存后的 `LLM` 配置，使用禁用的 `SelectModel` 展示，
默认来源不进行模型必填校验；自定义来源的模型必填，并保留节点自己的模型与参数。
长期记忆触发方式使用 `MkResourceCard` 展示定时与轮次两种单选卡片，仅在选中卡片内展开配置。
周期与执行时间沿用 v2 的联动级联选择器，选项复用 `constants/schedule.ts` 的 `SCHEDULE_OPTION`，
切换按钮在周期设置和 Cron 表达式之间切换；保留每日、每周、每月、
按间隔及按轮次的原有保存协议，轮次输入使用 `el-input-number`，范围为 5–100。
轮次、完整周期及 Cron 表达式均接入表单校验；切换触发方式或周期/Cron 模式后，清理隐藏字段提示并校验当前配置。

`component/FileUploadSetting.vue` 封装文件上传按钮与弹窗，通过 `v-model` 接收
`FileUploadSettingData`，确认时校验上传方式必填；节点写回后发送 `refreshFileUploadConfig`
刷新开始节点文件变量。

文件类型与其他文件选择复用全局组件 `MkCardCheckbox`；扩展名编辑复用非全局组件
`MkTagsEdit`，通过 `v-model` 编辑草稿的 `otherExtensions`，文件类型中已有的扩展名通过
`presetExtensions` 传入用于重复检查。扩展名去除前导点、转大写与重复检查由 `MkTagsEdit` 内部统一处理，
调用方无需传入格式化函数。组件内部阻止点击冒泡，避免增删扩展名时切换文件类型；
输入临时状态随弹窗内容卸载而清理。

#### 表单收集

`component/form-setting/FormSettingTable` 编辑 `FormField[]`，`FormFieldDialog` 复用
`MkDynamicsFormConstructor`，遵循通用表格提交规则。节点入口补齐旧数据、同步输出和下游引用、
校验显隐条件；上游字段及节点 ID、名称通过 Props 传入，弹窗只补充当前编辑字段之前的表单字段。

当前表单的显隐引用使用真实节点 ID，与 v2 的引用路径一致；保留 `self` 标记供动态表单从本地值取数。
节点初始化时将旧 `self-form` 引用转换为当前节点 ID，并为 v2 的当前节点引用补齐 `self`，不改动上游引用。

#### AI 对话与提示词

LLM 节点的工具声明由 `llm-node/component/ToolsSetting.vue` 维护，导入、导出收在更多菜单。
`ToolImportDialog.vue` 负责批量导入的 JSON 解析，通过 `submit` 返回工具数组；
`ToolsSetting.vue` 按同名覆盖规则合并并写回配置后关闭弹窗，取消不修改配置。
`ToolFunctionDrawer.vue` 编辑工具草稿，支持 JSON 解析和参数表格；参数通过
`ToolParameterDialog.vue` 编辑，抽屉检查重名后更新草稿，工具提交后才写回节点。
工具参数沿用 OpenAI 类型名称，不复用工具输入参数的 `int` / `dict` 协议；取消不修改原配置。

AI 对话节点的 `component/resource-setting` 渲染技能卡片内的 MCP、工具、Skills、智能体和知识库分组，
各分组直接在入口使用 `MkCollapse`，普通列表区直接维护，仅选择弹窗独立封装。
确认新增资源或更新自定义 MCP 服务后，自动展开对应分组，其他分组保持原状态。取消、仅移除资源或未更改选择时不改变展开状态。
工具和 Skills 的添加入口复用 `SelectToolDialog`，智能体入口使用 `SelectApplicationDialog`；
资源选择弹窗从 System 资源管理路由读取所属工作空间，简易智能体与 AI 对话节点共用此流程。
System 共享资源不展示智能体分组，也不挂载智能体选择弹窗。
知识库分组位于智能体下方，复用 `SelectKnowledgeDialog` 添加关联知识库。
AI 对话节点和简易智能体通过 `setting` 和 `update` 读写 `skill_knowledge_ids`，不保存回显快照。
AI 对话节点通过 Store 的 `getKnowledgeList` / `getSharedKnowledgeList` 查询自有和共享知识库，简易智能体使用详情返回的列表。
简易智能体的技能区字段与独立知识库设置分开，见[简易智能体设置](../views/VIEW_README.md#简易智能体设置)。
技能区沿用上层注入的 `resourceScope`，在 Workspace 共享画布隐藏添加入口和对应弹窗，保留已选资源的回显。
Skills 仅查询 SKILL 类型，选择器排除当前路由对应的智能体或工具。工具、Skills、智能体和知识库选择确认后只更新关联的
ID 数组，不在节点中保存回显快照；节点加载时清除旧数据遗留的 `tool_list`、`skill_tool_list`、
`skill_knowledge_list`、`application_list`。取消不更新节点。
标题、输出执行过程开关与 `mk-white-card` 由节点入口维护。组件通过 `setting`
读取资源配置、通过 `update` 提交局部变更；资源选项由 Props 传入，未接入数据源时默认为空数组。
工具、Skills、智能体和知识库按 ID 先查资源选项，再查本组件内记住的弹窗返回结果（不写入节点），都缺失时显示 ID。

AI 对话节点的工具和智能体选项来自工作流 Store。`getToolList` / `getSkillToolList`
通过各范围的 `getAllTool` 查询自有工具和 Skills（Workspace 带根目录 `folder_id`，System 资源管理带
`workspace_id`，空间未就绪时返回空数组）；`getSharedToolList` / `getSharedSkillToolList` 通过
`getAllSharedTool` 查询共享目录，仅 Workspace 的专业版和企业版提供，其余返回空数组。
MCP 回显通过 `getToolListWithShared({ tool_type: 'MCP' })` 加载，与 `McpSettingDialog` 的查询范围一致。
智能体选项通过 `getAllApplication()` 查询。自有与共享工具分别缓存和存储，传给资源设置时合并；
节点在资源所属工作空间就绪或切换时重新加载。

AI 对话节点的提示词、历史记录、视觉理解和输出思考表单直接在节点入口维护，统一使用全局
`MdEditorMagnify` 和节点表单样式。AI 对话、LLM、图片理解和视频理解的系统提示词生成统一使用
`workflow-canvas/component/PromptGenerate.vue`，内部复用公共业务组件 `GenerateContent`。
节点只传 `modelId` 并监听 `replace` 回写自己的 `system`；默认模型从当前工作流配置读取，
自定义模型使用节点配置的模型 ID；引用变量无法在编辑时确定模型时，可在生成弹窗中选择。
图片理解和视频理解使用 IMAGE 模型，AI 对话使用 LLM 模型，现有提示词接口支持这两种类型。
共享组件维护提示词模板和请求上下文，不依赖某个节点，也不接收未使用的模型或供应商选项。
组件将画布注入的 `resourceScope` 传给 `useWorkflowStore`，通过 `store.postPromptGenerate` 发起生成；
Store 适配器统一选择 Workspace、System 资源管理或 System 共享资源的 Model API。
循环画布转发同一上下文，组件不自行判断范围；生成请求不缓存或去重。
打开弹窗时优先选中传入的节点模型并复制参数；未传模型 ID 时，按下拉分组顺序选中第一个可用模型并加载默认参数。
输入框底部复用 `SelectModel`，可独立调整本次生成使用的模型和参数，
不回写节点配置。选项通过当前范围 Store 查询 LLM 和 IMAGE 模型，生成请求提交弹窗当前的
`model_params_setting`；未选模型或选项、参数加载期间禁止发送。
主题输入、流式会话、停止、重新生成、键盘与关闭清理统一遵循
[GenerateContent 约定](../components/COMPONENT_README.md#generatecontent)；`replace` 事件由节点回写系统提示词。
AI 对话、图片理解、视频理解及同类入口复用 `component/ThinkingSetting.vue`。
组件通过 `v-model` 接收 `types.ts` 的 `ReasoningSettingData`，由节点的输出思考开关以 `v-if` 挂载，
遵循通用设置弹窗规则；开始、结束标签当前不设必填。

问题优化、图片理解和视频理解节点的系统提示词与用户提示词，以及图片、文生视频和图生视频
节点的正向与负向提示词同样使用 `MdEditorMagnify`，必填字段由所在节点表单统一校验。

#### 检索与文档处理

知识库检索在入口维护范围、参数摘要、问题与图片表单和关联数据；`component/SearchSetting.vue`
封装参数按钮与弹窗，通过 `v-model` 编辑并遵循通用设置弹窗规则。范围引用加入节点表单，
检索问题在表单中可选；移除关联只清理明确取消的 ID，保留当前用户不可见的知识库。
检索模式协议复用 `KNOWLEDGE_SEARCH_MODE`；模式选项与说明复用知识库常量 `KNOWLEDGE_SEARCH_MODE_OPTIONS`，
见 [常量文档](../constants/CONSTANT_README.md)。
“检索图片”位于检索问题下方，通过 `node_data.image_list` 保存可选的上游图片列表引用，
新节点和旧节点缺失该字段时初始化为空数组；启用图片上传后可选择开始节点的“图片”变量。
运行时复用多模态检索，支持上传图片的向量或混合检索，并保留检索范围、停用文档及重新回答的分段排除条件；
未选图片或引用值为空时沿用文本检索。图片查询需要支持图片向量化的模型，不支持关键词检索。

知识库工具节点直接调用 AI 对话节点知识库技能的四个函数（`search_knowledge`、`search_keywords`、
`read_paragraph`、`read_context`）。参数定义集中在节点的 `constant.ts`，须与后端
`knowledge_tool_node/impl/` 各函数的 `params` 一致。`node_data.params` 按参数名保存 `{ source, value }`，
`source` 为 `referencing` 或 `custom`；切换函数时重新生成参数。该节点供智能体调用，只输出 `result`（文本），
执行详情仅保存精简后的副本。`result` 附带检索状态、翻页和下一步提示；参数有误等智能体可自行纠正的错误
以 `error:` 开头写入 `result`，节点不失败，数据库等系统故障仍使节点失败。检索范围复用 `NodeSearchScope`，自定义范围必选知识库，
引用知识库或文档列表时对四个函数同样生效。
`search_knowledge` 的 `query` 与 `image_list` 均选填，都为空时节点不报错，仅在 `result` 返回提示。该节点未接入 AI 生成。

文档内容提取、多路召回和文档标签检索节点使用统一的节点标题、`mk-gray-card`、表单必填标记与
`MkIcon`。多路召回的参数设置按钮与弹窗封装在节点 `component/SearchSetting.vue`，通过
`v-model` 接收检索参数，遵循通用设置弹窗规则，并复用 `MkSlider`。
重排内容使用 `MkFormList` 并隐藏内置添加按钮，由标题栏按钮深拷贝新增空引用，保留至少一行。文档标签检索通过
`NodeSearchScope` 复用知识库选择，保留知识库快照及缺少详情的关联 ID；标签条件使用
`MkFormList` 并设置 `minRows` 为 `0`，节点模型统一将新建及已有节点宽度设为 `455`。
`store/api/workspace/index.ts` 独立维护 `getAllTags(knowledgeIds)`，使用 `knowledge_ids[]` 查询
所选知识库的可读文档标签，返回 `KnowledgeTagGroup[]`。System 资源管理沿用知识库选择器的来源参数，
由服务端按 `application_id`、`knowledge_id` 或 `tool_id` 确定工作空间并筛选共享知识库。
节点调用 Store 的 `getKnowledgeTags(knowledgeIds)`，沿用查询缓存；
需要跳过已完成缓存时使用 `force.getKnowledgeTags(knowledgeIds)`。
多路召回优先使用 `getRerankerModels` 注入，当前页面未提供时回退到
`store.getModelListWithShared({ model_type: 'RERANKER' })`。添加模型后触发 `refreshModels()`，
该回退仍读取缓存，不能视为强制刷新。
关联知识库变化时重新查询标签，并更新节点的标签选项。

文档分段节点使用 `WorkflowNodeModel` / `WorkflowNodeView` 注册，在入口维护智能、高级和问答对
三种策略。保留 `referencing` 来源协议、子分块长度默认 256、分段长度默认 4096，以及高级策略和
问答对策略下的字段显隐。文档与当前可见的配置引用仅在表单项声明数组必填规则，
由 `NodeCascader` 触发表单项校验，节点统一调用 `formRef.validate()`，不维护引用组件校验 Ref；
切换来源或策略保留字段值并清理校验和浮层保护。分段标识选项共用 `@/constants/document` 的
`DOCUMENT_SPLIT_PATTERN_OPTIONS`，文字标签在响应式配置中直接调用 `t`，纯符号及提交的正则值保持原样；
Agent 使用 `DOCUMENT_SPLIT_PATTERNS` 的固定标识识别参数。选项与后端 `DocumentSerializers.SplitPattern` 保持一致，
支持按选择顺序递归分割和添加自定义标识；定义与使用约定见 [CONSTANT_README.md](../constants/CONSTANT_README.md)。

#### 循环画布与导出

`loop-node` 展开后通过 `loop-body-node` 创建嵌套 LogicFlow；循环体继承父画布资源范围、
默认模型读取函数及 `loopWorkflowMode`，并修正坐标转换以计入父画布缩放。
`setLoopBody()` 将循环体位置写入父节点 `node_data.loop`，图数据写入 `node_data.loop_body`。
主画布 `getGraphData()` 先同步循环体，再从顶层结果排除 `LoopBodyNode` 和 `loop-edge`；
保存必须调用此方法，不能直接持久化主画布原始图数据。

循环体验证在节点表单校验后调用循环图校验；知识库循环使用 `KnowledgeWorkFlowInstance`，
其他循环使用 `WorkFlowInstance`。`loop_type === 'LOOP'` 时要求包含 Break，失败时聚焦循环体。

#### 循环控制

Break 和 Continue 节点在各自入口维护 `condition`、`condition_list` 条件表单，复用 `MkFormList`
完成增删，显式设置 `minRows` 为 `0`，保留 v2 的默认空列表及允许删除最后一项的行为。
多条条件时显示“所有／任一”；比较符复用 `config/constants.ts` 的 `compareList`，为空、不为空、
为真、不为真时隐藏比较值并跳过其必填校验，不改写已保存的比较值。节点级校验统一调用外层表单，
比较符和逻辑下拉保持 `teleported="false"`，通过 `createAnchorGuard()` 保护锚点。

### 节点列表排序

`MkFormList` 和 `MkTable` 均为全局自动注册组件，节点模板直接使用，无需手动导入；
组件 API 与注册规则以 `../components/COMPONENT_README.md` 为准。

普通节点列表、表单行和字段表格统一复用 VueDraggablePlus 支撑的共享排序能力：表单行使用
`MkFormList` 的 `sortable` 与稳定 `item-key`，字段表格使用 `MkTable` 的 `sortable` 与
`v-model:data`，其他列表使用 `@/utils/use-sortable`。不要在节点中直接创建 SortableJS 实例、
手动恢复排序 DOM，或在库已更新数组后再次移动数据。

MkFormList 的排序、增删均以 `cloneDeep` 回写；MkTable 保留普通行对象引用，因此工作流节点
在 computed setter 中深拷贝新数组后写回 `model.properties.node_data`，并执行原有字段同步。
带 ID 的新行使用 `default-item` 工厂函数，每次添加生成独立 ID。条件分支等保留锚点 ID、
固定末尾分支的特殊规则不能直接替换成普通列表移动。判断器仅将 IF / ELSE IF 分支放入排序容器，
卡片悬停时显示排序手柄；ELSE 独立渲染并固定末尾。排序后按位置更新分支名称，保留分支 ID，
并同步刷新锚点顺序与连线。

### 执行详情（`Execution-details/`）

执行详情与节点注册共用同一清单，不另建类型映射：

| 文件                        | 职责与接口                                                                                           |
| --------------------------- | ---------------------------------------------------------------------------------------------------- |
| Execution-details/index.vue | 接收 detail、workflowMode，按 index 升序，从 nodes/\*/index.ts 默认导出的 details 分发；未注册则跳过 |
| DetailContainer.vue         | 公共布局，header／默认插槽；showContentOnError 控制失败时保留内容，默认只显示错误日志                |
| BaseHeader.vue              | 节点图标、名称、耗时和状态；show-tokens 控制显示，数值从 data 计算                                   |
| types.ts                    | ExecutionNodeDetail 仅声明外层通用字段，开放索引承载节点动态字段；模式复用 WorkflowMode              |

DetailContainer 默认收起，标题与空白区域切换展开；MkCollapse 的 indicator 独立处理箭头并阻止冒泡。
展开绑定 v-model:expanded，内容以 v-if 卸载；内容区隔离点击，保留链接、表单、轮次和嵌套详情交互。

每个节点的详情入口统一为 `nodes/<node-type>/details/index.vue`，并在该节点 `index.ts` 的默认导出中通过
`details` 字段注册（LogicFlow 注册忽略该额外字段）：

- 内容不随工作流模式变化的节点（如循环），`details/index.vue` 直接就是详情内容。
- 内容随模式不同的节点（如 AI 对话），`details/index.vue` 按 `workflowMode` 用映射分发到同目录下的
  `application.vue`、`knowledge.vue` 等模式文件，其它模式兜底到应用视图；各模式文件各自完整、自包含，
  共用部分不强行抽取。

文件类型图标复用 `@/utils/icon` 的 `getFileIconUrl`。
所有节点执行详情的内容区统一使用 `mk-gray-card-sm` 卡片和 `h6.mb-2` 标题，
标题与正文之间不加分隔线，内容列表使用 8px 间距。展示标签后的冒号统一使用中文 `：`，
不替换实际数据、URL 或代码中的冒号。除下述展示约定外，各模式保留原有字段、显隐条件和专属交互；
检索段落、文档分段等白底子卡片保留层级及元信息分隔线，不引入独立的区块组件。
只读 Markdown 回答复用全局 `MdPreview`，透明背景与自适应高度由全局预览样式统一提供，
节点不重复添加局部覆盖或固定 `editor-id`。
AI 对话、图片理解、视频理解、图片生成、图生视频和文生视频的 AI 回答区域使用 `el-scrollbar`，
最大高度为 500px。LLM 的系统提示词、用户提示词和上下文，变量赋值与变量聚合的输入及输出参数，
以及 AI 对话的系统提示词、本次对话和应用模式的历史记录，正文均使用同样的滚动容器，标题置于容器外。
AI 对话、图片理解和视频理解的应用与知识库模式详情均隐藏思考过程。

循环详情是唯一递归点，负责循环设置和轮次选择，将选中轮次的子节点交给 `ExecutionDetailContent` 排序、分发，
并传 `show-content-on-error`，允许整体失败时查看已执行子节点。递归数据不得包含循环自身；
组件间的循环 import 仅在渲染期使用，不在模块求值期调用。

知识库检索详情按相似度降序展示 `paragraph_list`；多路召回分别展示 `document_list` 和
`result_list`，段落直接在节点详情中渲染并复用 `MdPreview`，不依赖 `ParagraphCard`。
知识库检索的输入图片通过 `query_image_list` 展示，复用 `ImageUploadCard` 支持预览；
它与召回图片输出 `image_list` 分开保存，即使没有命中结果也保留查询图片。
知识库检索详情使用 `document_image_id` 展示图片文档原图，其他文档可展示 `hit_asset.file_id`
对应的命中图片；正文已有同图引用时不重复添加，缩略图支持放大预览。检索输出 `data` 与
`directly_return` 包含相同图片的 Markdown 引用，可直接用于指定回复。
文档标签检索展示知识库、文档名称；表单收集复用只读 `MkDynamicsForm`，并标记未提交状态。

## View 接入约定

- 所有画布路由页面使用 `src/views/workflow/<resource>/index.vue`。
- View 在 `WorkflowCanvas` 外部组织页面头部的保存、发布、调试等页面级操作；添加组件属于画布操作，
  由 `WorkflowCanvas` 内的 `NodeAdd` 统一提供。
- 画布页面需要独立全屏展示时，由 `src/router/admin/workflow/` 配置不挂载业务 Layout 的路由；
  画布模块不处理路由。
- View 通过 Props 或实例方法传入图数据，加载、保存及错误处理由 View 或所属业务层编排；
  当前三个页面加载完成后调用 `render()`，等待 Vue 更新后记录图快照并 `fitView()`。
- View 显式传入成对的 `workflowMode` / `loopWorkflowMode`，分别用于主画布和循环体菜单。
- 页面布局、保存／发布／调试及来源导航见 [VIEW_README.md](../views/VIEW_README.md#工作流页面)。

`WorkflowCanvas` 的 Props：

| Prop                   | 默认值                         | 用途                                                                 |
| ---------------------- | ------------------------------ | -------------------------------------------------------------------- |
| `data`                 | `null`                         | 挂载时的初始图数据；后续变化需显式调用渲染方法，当前没有监听自动重绘 |
| `workflowMode`         | `WorkflowMode.Application`     | 主画布模式                                                           |
| `loopWorkflowMode`     | `WorkflowMode.ApplicationLoop` | 循环体模式，不会根据主模式自动推导                                   |
| `defaultModelSettings` | 未设置                         | 节点按需读取的默认模型配置                                           |

`WorkflowCanvas` 当前对外暴露的方法包括：

| 方法              | 用途                                            |
| ----------------- | ----------------------------------------------- |
| `addNode`         | 在画布中心添加指定节点                          |
| `getLogicFlow`    | 获取主画布 LogicFlow 实例，供 AI 生成适配层使用 |
| `getGraphData`    | 获取规范化后的图数据                            |
| `renderGraphData` | 销毁当前实例后创建新的 LogicFlow 实例并渲染     |
| `render`          | 整图替换，等同 `renderGraphData`                |
| `clearGraphData`  | 清空画布                                        |
| `fitView`         | 调整画布到合适视口                              |
| `validate`        | 并行调用节点校验，返回 Promise                  |
| `onmousedown`     | 启动节点拖拽或执行节点回调                      |

`getGraphData()` 在实例未初始化时返回 `undefined`；`validate()` 此时返回已完成的 Promise，
有实例时调用 `core/validate.ts` 的 `validateWorkflow()` 汇总节点各自的校验，不额外执行顶层图结构校验；
AI 生成的 validate 工具复用同一入口（`collectWorkflowValidationErrors()` 取全部失败原因）。

整图替换（详情加载、版本预览与恢复、应用默认模型）必须重建实例：LogicFlow 按节点 id 复用视图，
节点 Vue 组件在首次挂载时绑定 model，直接在现有实例上 `lf.render()` 会让同 id 节点（如基本信息、
开始节点）继续显示旧数据。重建前销毁上一实例并按 flowId 清理 Teleport；画布卸载时同样清理。
重建会重置撤销历史与视口，调用方按需 `fitView()`。初始视口居中显示画布内容，多节点图的初始缩放最高为 90%，
超出视口时自动缩小。

## 节点维护流程

新增节点时，按实际需要检查以下位置：

1. 在 `types.ts` 的 `WorkflowNodeType` 中声明稳定的 LogicFlow 节点类型值。
2. 在 `config/node-data.ts` 中添加节点静态配置。
3. 在 `config/node-mapping.ts` 中维护节点映射；需要作为初始节点时再加入默认节点集合。
4. 在 `node-menu/menu.ts` 中加入适用画布模式的菜单分组。
5. 在 `nodes/<node-type>/` 中实现注册文件和节点视图，并按需增加 `icons/` 图标。
6. 如需执行详情，在 `nodes/<node-type>/details/index.vue` 中实现，并在 `index.ts` 默认导出中通过
   `details` 字段注册；内容随模式变化时在该目录下按 `workflowMode` 分发到模式文件。
7. 确认节点能被自动注册、从菜单添加、正确连线、校验并导出图数据。

节点协议值统一使用 `WorkflowNodeType` 等枚举或画布常量，不在判断和映射中重复书写
`ai-chat-node`、`tool-custom-node` 等字符串字面量。

## 当前实现边界

以 `nodes/*/index.ts` 的模型和 details 注册判断节点／执行详情是否支持，不以文件存在推断。
文档分段、知识库写入、本地／Web 数据源已注册执行详情；未提供 details 的节点由分发层跳过。
新增节点只维护自身注册，不在文档另存完整支持清单。资源适配器的范围限制见“资源查询”。

知识库页面注入当前路由的 `resourceScope`，画布及循环体沿用对应范围的资源适配器。
`workspace-shared` 适配器仍为空，尚不支持画布辅助资源查询。

页面发布、历史、自动保存、调试和返回确认的当前行为统一见 View 文档，验证规则见
[AGENTS.md](../../AGENTS.md#验证)。

## AI 生成（`ai-generate/`）

生成面板通过必填的 `suggestedRequirements: string[]` 接收示例需求；智能体、知识库、工具的
`ButtonAiGenerate` 分别提供对应业务的响应式翻译文案，面板负责展示与发送。

当前用于应用、知识库、工具三类工作流及其循环体，根据用户需求规划、创建节点、连线与配置字段。
页面通过 WorkflowCanvas.getLogicFlow() 提供画布，生成结果只改图，不自动保存。
模型选择支持参数设置，不提供添加模型入口；优先沿用默认 LLM 的参数，切换模型加载对应默认参数。
模型及参数经 `AgentBindings.getModel` 在每轮补全前读取，父 agent 和委派的子 agent 共用，并通过 `model_params_setting` 传入补全请求；
会话中切换模型保留上下文，下一轮补全即生效；生成运行中模型选择禁用。
AI 生成通过 `useWorkflowStore(resourceScope)` 查询资源，与节点回显、选择弹窗使用同一查询范围。

| 位置            | 职责                                                     |
| --------------- | -------------------------------------------------------- |
| create-agent.ts | 流式补全、工具执行、错误回喂及级联取消                   |
| common.ts       | agent 装配、流式补全、委派与续聊的历史裁剪、调试日志     |
| impl/           | 按画布模式分发的父 agent 与规划器，shared.ts 为共用装配  |
| tools/canvas.ts | 唯一直接读写 LogicFlow 的适配层                          |
| tools/result.ts | 工具结果及 agent 终态                                    |
| tools/node.ts   | 节点 agent 共用能力与配置校验                            |
| panel/          | 将用户需求、文本、思考、工具及委派事件转换为对话内容展示 |

可新增的节点以节点菜单（`node-menu/menu.ts` 的 `getMenuNodes`）为准：节点目录与 add_node 都按画布模式取菜单节点，
另含工具（tool-lib-node）与智能体（application-node，仅应用工作流）两个资源类节点，对应菜单里的资源页签；
菜单新增节点后 AI 侧自动可用。数据源节点（`kind` 为 DataSource）是知识库工作流入口，
新增时不接上游，其余节点必须建即接。停止后续聊会重建父 agent，并沿用裁剪后的历史与首条需求。

资源类节点（tool-lib-node、application-node）的签名取决于新增时绑定的资源，不是静态的：get_tools / get_applications
列出可选资源（自定义工具带 inputs；工作流工具与智能体的签名取决于它们自己声明的参数，成本较高不在列表里带），
add_node 时按 tool_id / application_id 查出真实详情、连同输入输出字段一起写入新节点的 node_data，返回结果里的
`inputs`／`outputs` 就是这份真实签名，不需要再查一次。tool-lib-node 同时覆盖自定义工具与工作流工具（AI 侧只传
这一种 type，按工具类型选择实际的内部节点），application-node 的入参只能引用上游数据，不支持常量。

节点 `agent.ts` 与 `ai-generate/impl/**` 的 agent 内容不做国际化，今后也不补翻译；具体排除范围及与生成面板展示文案的边界遵循 [国际化规则](../locales/LOCALE_README.md#工作流)。

节点配置 agent 位于节点目录的 agent.ts，通过 index.ts 默认导出的 agent 字段注册；
未注册的节点仍进入 AI 可选目录（说明取菜单文案，输出取模板 config.fields），可新增和连线，但不能 AI 配置。NodeAgentModule 使用 JSON Schema 定义 params、config、returns：
params 描述运行时上游引用，config 描述建图时配置，returns 描述固定和动态输出。
x-bind 指定引用写入的 node_data 字段，x-from 描述动态输出来源，函数签名展示不暴露 x- 扩展。
params 实参使用 `[节点ID, 字段]`；带 items 的数组形参可接多个引用，加 x-single 时 items 只描述引用值的元素结构、仍只接一个引用。
带 properties 的对象 schema 在函数签名中逐字段展开，用于描述文档列表等嵌套结构。
配置节点时，框架把已绑定引用的上游结构（argStructures）和直连下游节点的结构化形参（downstream）注入节点 agent，
使产出按下游需要的结构构造（如自定义代码直连知识库写入时返回文档列表）；因此需要先连好链路再配置。
节点 agent 的提示词带上节点现有 node_data，续聊修改在现状上改。画布信息分两层：get_canvas_detail 只给骨架（节点、连线、数据引用），get_node_detail 按节点 id 列表取完整配置。排查问题先诊断后修改，
知识库工作流另有 get_last_run 读最近一次执行详情（store 的 getLatestKnowledgeAction，值标注真实类型），定位到原因后只改出问题的节点。
工具工作流的函数签名由基本信息节点（tool-base-node）的 agent 声明：写入输入 / 输出参数并同步开始节点的全局变量，固定节点可配置但不可增删；返回值只取变量赋值写入 `output` 的值，
validate 额外检查未写入的输出参数和对未声明参数的引用。指引按调用方（智能体 / 工作流节点 / 知识库工作流）设计签名，知识库文档结构取自 knowledge-write-node 的形参声明。
固定输出放在 returns.properties，动态输出由 additionalProperties 描述，无动态输出时设为 false。
父 agent 负责连线与实参有效性，节点 agent 负责配置；写入后调用节点 validate，并核对要求的返回字段，
通过后交付 config.fields。分支变更保留分支 ID 协议，删除分支同时清理出口连线。

执行条件是所有可执行节点共用的顶层属性 `properties.condition`（`'AND'` 所有 / `'OR'` 任一），
由 `config/constants.ts` 的 `supportsExecutionCondition` 统一判定可见与可选（入口、固定、数据源节点除外，
与 `NodeConditionDropdown` 同一份名单）。AI 侧在 `add_node` 与 `configure_node` 接受可选 `condition`
（共用 `ai-generate/tools/execution-condition.ts` 的 schema 与写回），默认 `AND`，并在 `get_canvas_detail` /
`get_node_detail` 回显现状；节点目录末尾追加执行条件说明供建图 agent 判断「所有 / 任一」。

画布使用 lf_id 标识，主画布为 main，循环体为循环节点 ID；循环体通过 getLoopLogicFlow 获取。
属性经 reactive(model) 写回，使节点表单同步；引用字段与 NodeCascader 一致，提示词变量使用
`{{节点名称.字段}}`，全局／会话／循环变量使用 `{{global.字段}}`、`{{chat.字段}}`、`{{loop.字段}}`。
循环变量由循环节点 agent 的 variables 声明，写入循环体 loop-start-node 的 loop_input_field_list，并同步为循环节点的输出字段。

SuccessResult／ErrorResult 回喂模型并继续循环，AgentSuccessResult／AgentErrorResult 结束所在 agent；
同轮终态失败优先。普通值按成功结果处理，异常按可续修错误处理；停止父 agent 时级联取消委派任务。
面板使用 conversation-panel 的 ContentList 展示事件树，委派过程放在 GROUP.children。
调试日志使用 localStorage 的 workflow-ai-generate-debug-log。
