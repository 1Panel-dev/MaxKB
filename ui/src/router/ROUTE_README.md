# Router 目录说明

本文维护路由、导航和认证规则；修改路由前先阅读对应章节。

项目包含 Admin 和 Chat 两个独立入口，两者分别创建自己的 Router 实例，不共享路由表。

## 目录职责

- `admin/index.ts`：Router、导航初始化与认证；`types.ts`：RouteMeta；`utils.ts`：导航生成。
- `admin/workspace/modules/`：按业务维护工作空间路由，`workspace/index.ts` 汇总。
- `admin/system/modules/`：System 复用页面；`system/index.ts`：系统导航及汇总。
- `admin/login/`、`admin/workflow/`：无 AppLayout 的登录和全屏画布路由。
- `chat/index.ts`、`chat/routes.ts`：独立认证守卫和单应用／门户路由。

## 路由分类

### Workspace

Workspace 使用 `AppLayout`，左侧导航根据 `scope: 'workspace'` 对应路由的 `children` 自动生成。

Workspace 根地址为 `/admin/workspace/:workspaceId`。`workspaceId` 只以当前路由参数为准。应用根
地址进入 `/admin/workspace/default`。从 Workspace 主动退出时，登录页的 `redirect` 仅记录工作空间首页
路径（如 `/workspace/default`），不携带业务页面路径、查询参数或锚点。从 System 退出时不传 `redirect`。
Admin 登录成功后仅从匹配 `workspace-home` 的 `redirect` 读取工作空间 ID，其他情况使用 `default`。
通过替换导航进入该工作空间首页，由路由守卫按当前用户的工作空间和权限处理后续导航。
工作空间一级菜单沿 `meta.next` 找不到可访问页面时，转到 `/system` 继续查找。
顶部 `LayoutHeader` 切换到 System 时将当前
工作空间 ID 保存到 localStorage 的 `workspaceId`；该组件返回 Workspace 时读取缓存，
无缓存时使用用户首个工作空间或 `default`。退出登录时由 Admin `clearToken()` 清除缓存。
系统用户组与资源授权页通过 `getInitialWorkspaceId(workspaceList)` 初始化工作空间筛选项。在当前用户具有空间管理员角色的
工作空间中优先使用缓存项，其次使用首个有有效 ID 的工作空间，最后回退到 `default`。
Workspace 路由的工作空间上下文以路由参数为准。该缓存的读取仅限顶部 `LayoutHeader` 和上述筛选项初始化。若当前用户
只属于 `workspace_list` 中的部分工作空间且目标 `workspaceId` 不在其中，路由守卫会自动重定向到
其首个可访问工作空间（仅对携带 `workspaceId` 参数的工作空间路由生效）。父路由的 `scope`
会合并到匹配的子路由 `meta` 中。

顶部工作空间切换统一由 `layout/header-workspace-dropdown/index.vue` 处理：选择不同工作空间时，
通过 `router.resolve()` 生成目标地址，再调用 `window.location.assign()` 整页加载，重新初始化
用户资料、权限和页面状态。智能体详情及其子页切换后进入目标工作空间的智能体列表；普通或共享
知识库详情及其子页切换后进入目标工作空间的知识库列表，不携带原详情的资源参数、query 或 hash。
其他页面保留当前路由名称、其他参数、query 和 hash；选择当前工作空间不刷新。
不要改为仅 `router.push()` 或依赖组件 `key` 重建来替代整页加载。

触发器列表地址为 `/admin/workspace/:workspaceId/trigger`，渲染 `views/trigger/index.vue`。

每个业务模块在 `admin/workspace/modules` 中独立维护。模块的列表、创建、详情、编辑等页面默认放在同一个路由文件中；较长的模块可按资源范围拆分。知识库的共享详情维护在 `knowledge-shared.ts`，由 `workspace/index.ts` 与 `knowledgeRoutes` 并列汇总，两个模块共同继承 Workspace 布局；共享详情显式配置资源范围和激活菜单。

### System

System 使用 `AppLayout`，左侧导航根据 `scope: 'system'` 对应路由的 `children` 自动生成。
系统侧栏在进入资源详情页（`resourceDetailRoot`）时默认收起，其他页面默认展开；小屏默认收起。
列表和详情页均保留系统侧栏，并支持手动切换；详情子页之间切换保留当前展开状态。

System 根地址为 `/admin/system`，默认进入首页 `/admin/system/home`。需要复用 Workspace 详情页面时使用独立路由名保留访问来源。System 知识库详情在 `system/index.ts` 的 children 注册，
继承 System 的 AppLayout，在主区展示详情目录和内容区。

对话端管理根地址为 `/admin/system/chat-management`（`system-chat-management`），默认进入
`users`（`system-chat-users`）。子路由还包括 `groups`
（`system-chat-groups`）、`authentication`（`system-chat-authentication`）
和 `portal-setting`（`system-portal-setting`），页面组件统一位于 `views/system/chat-management/`。
门户访问设置渲染 `views/system/chat-management/portal-setting/index.vue`，提供门户访问
配置和右侧界面预览。

各子路由通过 `meta.resource` 向页面传入对应的后端资源类型。

复用路由按模块放在 `admin/system/modules`，文件名与 `admin/workspace/modules` 保持对应；`system/index.ts` 只负责系统导航路由和模块汇总。

有子目录时直接使用 Vue Router 的 `children`，路由层级就是导航层级，不需要额外的分组字段。

### Login 和 Workflow

Login、Workflow 路由没有挂载 `AppLayout`，因此不会出现在左侧导航中：

- `login`：登录及账户相关独立页面。
- `workflow`：集中维护各业务的全屏画布路由，当前包含智能体、工具和知识库工作流，后续其他画布
  继续在 `admin/workflow/index.ts` 中注册。
- Workspace 的全屏 Workflow 路由显式设置 `resourceScope: 'workspace'`，使模型创建等资源操作使用 Workspace API。
- Workflow 路由保留当前 Workspace 和资源标识；智能体工作流地址为
  `/workspace/:workspaceId/application/:applicationId/workflow`，工具工作流地址为
  `/workspace/:workspaceId/tool/:toolId/workflow`。两个页面均可从资源操作入口进入，按住 Ctrl 或
  Command 点击时在新标签页打开。知识库工作流路由名为 `workflow-knowledge`，地址为
  `/workspace/:workspaceId/knowledge/:knowledgeId/workflow`。

登录页面地址为 `/login`；忘记密码使用独立页面 `/forgot-password`，两者均复用登录布局且不挂载 `AppLayout`。

Admin 的 `/404`（路由名 `404`）渲染 `views/error/404.vue`。未知地址由末尾 catch-all
重定向到该页；Admin API 返回需要全局处理的 404 时也进入该页。
`/no-permission`（`no-permission`）仅供 Admin 权限守卫在没有可访问后续页面时使用，渲染
`views/error/NoPermission.vue`。`/no-service`（`no-service`）渲染 `views/error/NoService.vue`，
作为备用入口，不统一拦截接口 500。两者仍需 Admin 登录。

## Admin 导航拦截器

Admin Router 在 `admin/index.ts` 中统一处理导航初始化：

1. 路由 path 变化时调用 `NProgress.start()`；同一路径只更新 query 或 hash 时不启动顶部进度条。
   导航完成或发生路由错误时调用 `NProgress.done()`；统一关闭 Spinner，基础样式由
   `styles/index.scss` 引入 `nprogress/nprogress.css`。
2. `login`、`forgot-password`、`404` 和临时 `details-demo` 为公开路由，不校验登录状态。
3. 访问需认证路由且查询参数包含 `token` 时，写入 Admin 认证 Store 后继续导航，地址栏保留该参数。
4. 访问非公开路由且没有 token 时跳转到 `login`，并透传客户端免登入口参数 `client`、`corpId`、`appId`。
5. token 有效但当前用户尚未加载时，统一加载平台基础档案和当前用户；专业版或
   企业版同时加载服务端外观主题，其他版本恢复默认主题，使刷新页面也能恢复版本、用户和
   外观状态。
6. 档案加载失败交由请求层和路由错误处理；HTTP 401 按请求层规则清除凭据并返回登录页。
7. 导航完成后结束顶部进度条；当前未按路由动态更新浏览器标签标题。

### Chat

Chat 使用独立入口 `src/chat.ts` 和独立 Router，不要把 Chat 路由加入 Admin 路由表。门户与单应用对话
共用这一个入口，门户部署在 `/chat/portal/` 下。

门户路由统一放在 `/portal` 下并配置 `meta.portal: true`：`portal-home`（`/portal`）、
`portal-login`（`/portal/login`）、`portal-application-list`（`/portal/applications`，全部智能体）、
`portal-application`（`/portal/a/:applicationId`，新建对话）、
`portal-application-chat`（`/portal/a/:applicationId/c/:chatId`），
`portal-home` 重定向到 `portal-application-list`（`/portal/applications`），默认展示全部智能体。
`portal-application-list`、`portal-application`、`portal-application-chat` 共用门户对话页 `views/portal/index.vue`。
`portal-login` 与 `chat-login` 共用 `views/chat/login/index.vue`，页面按 Store
当前认证场景显示门户或应用名称，并使用对应场景登录。不要把门户页面放到 `/login` 等一级路径，否则会与 `/:accessToken/` 冲突。

单应用对话路由以 `/:accessToken/` 开头，兼容 v2 对话地址：`chat-home`（`/:accessToken/`）、
`chat-home-detail`（`/:accessToken/c/:chatId`）和 `chat-login`（`/:accessToken/login`）。
嵌入脚本以 iframe 打开带 `mode=embed` 参数的单应用地址，`views/chat/index.vue` 据此改用
`conversation-panel/view/embed/index.vue`；接口与会话地址同步复用 chat 装配，仅头部不同。
静态段 `/portal` 优先于动态参数匹配；后端生成的 accessToken 为 16 位十六进制字符串，不会等于 `portal`。

根路径 `/` 重定向到 `portal-home`；匹配不到的地址由末尾 catch-all 重定向到 `/404`（路由名 `404`），
渲染 Chat 自己的 `views/chat/error/404.vue`。门户、单应用和登录页在认证初始化失败时，直接在原地址展示
`views/chat/error/NoService.vue`（500 图片与“暂时无法访问服务”），刷新后重新尝试初始化。
Chat 不注册 `/no-service` 和无权限页路由。
Router base 优先读取 `window.MaxKB.prefix`（后端按 `CHAT_PATH` 替换），再回退到 `VITE_BASE_PATH`。

认证场景（scope）由路由决定：门户路由为 `PORTAL_AUTH_SCOPE`，单应用路由为其 accessToken。
Chat 的第三方认证回跳若携带 `token`，守卫按目标认证场景保存后移除该参数，以替换导航进入
登录成功后的目标地址或场景首页。其余导航由 `chat/index.ts` 按以下流程处理：

1. `/portal` 下未定义的子路径会被单应用路由匹配为 `accessToken = 'portal'`，重定向到 `portal-home`。
2. 获取目标场景的认证前置配置（`AuthProfile`），与当前场景相同时复用。accessToken 无效、应用已停用或门户
   未开放导致获取失败时，记录失败地址并放行，由页面在原地址展示服务不可用；匿名认证失败时同样处理。
   单应用认证前置配置的 `meta.is_publish` 为 false（应用未发布）时，同样在原地址展示服务不可用，登录页也不放行。
3. 判断时只读取目标场景在本地存储中的 token，不切换 Store 的当前场景。
4. 登录页始终放行：`enable_auth` 为 true 时必须登录；为 false 时匿名用户也可从账户菜单主动登录，
   登录成功后按下述规则跳转，未登录直接返回时回到 `redirect` 记录的原地址。
5. 进入登录页或已有可用 token 时，调用 `auth.activate()` 切换当前场景后放行。`enable_auth` 为 true 时，
   匿名认证颁发的 token（载荷 `login_type` 为 `ANNOTATION`，由 `isAnonymousToken` 判断）不可用，
   即使本地已保存也跳转登录页；该 token 保留在本地存储，登录时携带。
6. `enable_auth` 为 false 时获取匿名 token，切换当前场景后放行。匿名认证与登录都携带该场景本地保存的
   token，后端据此沿用同一对话用户。401 时 token 只在 Store 中清除并标记为失效，本地存储保留以便
   重新认证时携带；退出登录才从本地存储删除。
7. 否则跳转到对应登录页（`portal-login` 或 `chat-login`），并通过 `redirect` 查询参数保留原地址，同时透传客户端免登入口参数 `client`、`corpId`、`appId`。

登录成功后的目标地址由 `getLoginSuccessRoute()` 根据 `redirect` 生成，登录页与第三方认证回跳共用：指定对话
（`chat-home-detail`、`portal-application-chat`）改为当前智能体的新建对话（`chat-home`、`portal-application`），
其他地址不变，地址栏参数始终保留。

当前场景只在放行前切换，请求层直接读取 `auth.token`，导航未完成时不会带上目标场景的 token。

Chat Router 不根据 `route.meta.title` 更新浏览器标题：单应用对话页的标题和图标由后端
`ChatHeadersMiddleware` 替换为应用名称与应用图标，前端不得覆盖。

Axios 请求返回 401（`/auth/`、`/v3/auth/` 认证接口除外）时，请求层调用 `reauthenticate()`：将当前场景的 token 标记为失效（Store 中清除，本地存储保留），并以
`force: true` 重新导航到当前地址，由守卫重新匿名认证或跳转登录页。同一时间只处理一次。

## RouteMeta 字段

路由扩展字段定义在 `admin/types.ts`：

| 字段                 | 类型                                                                        | 说明                                                                      |
| -------------------- | --------------------------------------------------------------------------- | ------------------------------------------------------------------------- |
| `scope`              | `'workspace' \| 'system'`                                                   | 标记生成哪一套框架导航，只配置在布局根路由上                              |
| `resourceScope`      | `'workspace' \| 'workspace-shared' \| 'system-resource' \| 'system-shared'` | 标记页面使用的资源范围，由对应资源父路由配置并向下继承                    |
| `activeIcon`         | `string`                                                                    | 菜单激活状态的 iconfont Symbol ID                                         |
| `activeMenu`         | `string`                                                                    | 进入子页面时需要保持激活的侧栏菜单标识（Workspace 为名称，System 为路径） |
| `resourceDetailRoot` | `boolean`                                                                   | 标记资源详情根，详情容器和独立文档分段页配置，用于目录与工作空间切换      |
| `detailActiveMenu`   | `string`                                                                    | 更深层详情页面需要保持激活的二级菜单路由名称                              |
| `title`              | `string`                                                                    | 页面标题，同时作为导航名称；已迁移模块使用业务翻译 key，其余保留原文案    |
| `icon`               | `string`                                                                    | iconfont Symbol ID，子目录通常可以不配置                                  |
| `order`              | `number`                                                                    | 同级导航排序，数字越小越靠前                                              |
| `hidden`             | `boolean`                                                                   | 设置为 `true` 时不显示在导航中                                            |
| `detailMenuVisible`  | `(params) => boolean`                                                       | 按业务类型过滤详情菜单，不用于权限                                        |
| `canAccess`          | `(params) => boolean`                                                       | 工作流返回详情时的访问判断                                                |
| `permission`         | `(route: { params }) => boolean`                                            | 菜单与导航守卫共用的访问判断                                              |
| `resource`           | `ResourceAuthorizationType`                                                 | 系统资源授权页面当前管理的后端资源类型                                    |

Workspace 和 System 资源知识库的详情子路由使用现有 `meta.permission` 访问判断；二级菜单应用相同判断并隐藏空分组。
Workspace 根据目标路由中的 workspaceId、knowledgeId 判断权限，权限回退保留目标参数、query 和 hash。
`detailMenuVisible` 继续只处理知识库类型。进入详情时优先选择有查看权限的子页，缺少文档权限时不会固定落到文档页。

## 导航生成

用于菜单或页面显示的 `meta.title` 保存对应业务翻译 key，由显示位置调用 `t()`，不在路由模块初始化时翻译。
仅作内部元信息、不实际渲染的标题保留原中文，不为全屏工作流、资源详情父路由、分段页、登录、Chat 或错误页的此类标题单独增加翻译 key。
错误页实际显示的文案共用 `common.error.noPermission`／`noService`，404 数字不翻译。Chat 仍不根据路由标题改写浏览器标题，临时 Demo 保留原文案。

菜单与页面标题共用所属业务的翻译 key；资源管理、共享资源和授权分类复用原业务域，不另建标题。
语言包归属统一见 [国际化规则](../locales/LOCALE_README.md)，路由模块只保存 key，不复制完整文案清单。
两种智能体设置菜单共用 common.labels.settings；对话用户授权与系统对话用户管理使用各自业务标题。
系统分组菜单使用 system.menu，保留路由路径、名称和权限规则。

Workspace、System 侧栏在 computed 中生成菜单，并传入当前应用的标题翻译函数；仅翻译存在的 key，
尚未迁移的中文标题原样展示。导航工具不依赖入口国际化单例，权限判断可省略翻译函数。
这些列表页将已翻译的 title 显式传入布局；共用资源授权页按当前路由解析标题。
菜单 label 仅用于展示，不用作路由标识、排序或权限判断。

`admin/utils.ts` 中的 `getChildRouteList(scope, translateTitle?)` 会：

1. 根据 `scope` 找到 Workspace 或 System 根路由。
2. 读取根路由的 `children`。
3. 使用路由 `name` 作为导航项标识，并根据 `title`、`icon`、`activeIcon` 和 `order` 生成导航项。
4. 递归读取 `children` 生成子目录。
5. 排除没有名称、没有标题或设置了 `hidden: true` 的路由。

一级业务入口即使只有隐藏的列表、详情子路由也保留；隐藏空分组仅适用于详情目录，避免移除知识库、智能体等入口。

`WorkspaceSidebar` 和 `SystemSidebar` 分别调用该方法，不需要在页面组件中维护菜单数组。

资源详情页面统一使用 `ResourceDetailLayout`。`admin/utils.ts` 中的
`getMatchedChildRouteList(route, translateTitle?)` 从 `route.matched` 的记录自身 meta 中查找 `resourceDetailRoot: true`，定位详情父路由，并复用与
`getChildRouteList(scope)` 相同的过滤、排序和菜单字段转换逻辑生成二级导航。详情菜单支持一级入口与二级折叠分组混排，分组直接使用路由 `children`。详情子路由通过
`title`、`icon`、`activeIcon` 和 `order` 配置二级菜单；更深层页面通过
`detailActiveMenu` 指定需要保持激活的二级菜单路由名称，不配置 `parentPath` 或 `parentName`。
`ResourceDetailLayout` 按当前语言解析菜单和页面标题，子页通过 `title` 接收相同的译文；尚未迁移的路由显示原文。
切换二级菜单时保留当前 query；详情容器返回列表时按业务来源状态透传或
重新生成 query。

路由导航图标统一使用 `src/assets/iconfont.js` 中的完整 Symbol ID 字符串，并由
`MkIcon` 的 `name` 属性渲染。需要在菜单激活后切换图标时，通过 `activeIcon` 配置激活状态
的 Symbol ID；未配置时继续使用 `icon`。Router 目录禁止导入或传入 Element Plus 图标组件。

System 侧栏优先使用 `route.meta.activeMenu`，未配置时使用当前页面的 `route.path` 匹配菜单激活项。
资源授权父路由配置 `activeMenu: '/system/identity/authorization'`，各资源类型子页面继承该配置，
直接访问或刷新时保持“资源授权”菜单激活。Workspace 地址包含动态
`workspaceId`，其侧栏使用路由名称匹配；详情、创建和编辑等子页面需要继续高亮所属一级菜单
时，在一级父路由中把该菜单的路由名称配置为 `activeMenu`，由 Vue Router 合并到所有后代
路由的 `meta`。个别子页面需要激活其他菜单时，可在子路由中覆盖 `activeMenu`。Workspace
侧栏跳转必须携带当前路由的 `workspaceId`，不要拼接或写死工作空间路径。

## Scope 来源判断

Layout 对 Workspace、System 模式的判断统一维护在 `src/layout/utils.ts`。

`scope` 来自 Vue Router 合并后的路由 `meta`。Workspace、System 子页面会分别继承根路由的 `workspace`、`system`。

`getChildRouteList` 属于公共路由工具，继续维护在 `admin/utils.ts`；仅供 Layout 使用的模式判断不要放入 Router。

路由对象是响应式的，不要在 setup 顶层解构 `route.meta.scope`，否则切换路由后 Scope 不会更新。需要响应路由变化时，在 `computed` 中读取 `route.meta.scope`。

## 资源范围判断

`application`、`knowledge`、`model`、`tool` 是需要跨资源范围维护的四类特殊资源。
`resourceScope` 只用于区分这四类资源在 Workspace 普通资源、Workspace 共享资源、System 资源管理和 System 共享资源中的接口与
展示差异，不作为所有业务页面的通用模式字段。Workspace 在布局根路由配置 `workspace`；System
的“资源管理”和“共享资源”分别在对应父路由配置 `system-resource`、`system-shared`，子路由通过
Vue Router 的 meta 合并自动继承。Workspace 共享详情父路由覆盖为 `workspace-shared`，布局 `scope` 仍为 `workspace`。

业务页面和组件统一使用 `src/utils/resource-context.ts` 中的 `isWorkspaceResource()`、
`isWorkspaceSharedResource()`、`isSystemResource()` 和 `isSystemSharedResource()` 判断当前资源范围，不根据 path 或路由名称重复
判断。非资源页面不配置 `resourceScope`。

System 资源管理的详情、分段和全屏工作流地址统一以 `/system/resource/workspace/:workspaceId` 开头。
`workspaceId` 为必填参数，表示资源所属工作空间。列表进入时传入资源的 `workspace_id`，详情菜单、工作流跳转和分段来回透传该参数。
组件通过 `getResourceWorkspaceId()` 读取。

`resourceScope` 负责表达当前路由语义，页面据此决定展示和选用哪个业务 API；卡片、Action、
Drawer、Dialog 通常不根据 path、路由名称或 Scope 自行维护 API 映射。
资源授权抽屉 `ResourceAuthorizationDrawer` 例外：由抽屉入口通过 `isSystemResource()`
选择 System 资源管理或 Workspace 用户授权接口，再传给标签子组件。

## 新增与维护

- 路由 name 全局唯一；导航页配置 title、order；详情／创建／编辑父页使用 hidden。
  详情二级菜单中的可见子页保留 title、icon、order，不设置 hidden。
- 层级直接用 children，不增加菜单分组字段。新增 Workspace 模块由 workspace/index.ts 汇总；
  System 复用路由按模块汇总。Admin 和 Chat 不相互引用。
- View 路径、功能登记见 [VIEW_README.md](../views/VIEW_README.md)，不在本文登记业务交互。
- 路由变化更新所属配置及本文的导航规则，不复制完整路由树或记录迁移过程。

## 资源详情与工作流导航

### 知识库

四种来源独立维护 children，不使用共享子路由生成函数；复用相同 View，菜单顺序和类型条件一致。
以下路径相对 Admin base，普通 Workspace 和 System 资源管理详情优先进入有查看权限的页面，共享详情默认进入 `/document`。

| 来源            | 详情路径                                                               | 详情父路由名                        | 全屏工作流名                          |
| --------------- | ---------------------------------------------------------------------- | ----------------------------------- | ------------------------------------- |
| Workspace       | `/workspace/:workspaceId/knowledge/:knowledgeId/:type`                 | `workspace-knowledge-detail`        | `workflow-knowledge`                  |
| Workspace 共享  | `/workspace/:workspaceId/shared/knowledge/:knowledgeId/:type`          | `workspace-shared-knowledge-detail` | `workspace-shared-workflow-knowledge` |
| System 资源管理 | `/system/resource/workspace/:workspaceId/knowledge/:knowledgeId/:type` | `system-resource-knowledge-detail`  | `system-resource-workflow-knowledge`  |
| System 共享     | `/system/shared/knowledge/:knowledgeId/:type`                          | `system-shared-knowledge-detail`    | `system-shared-workflow-knowledge`    |

`type` 由 KNOWLEDGE_TYPE_MAP 转为 BASE／WEB／LARK／WORKFLOW，地址不使用数字枚举；
创建、卡片、设置及返回详情均传 knowledgeId 和字符串类型。全屏工作流不含 type，路径在各来源
知识库 ID 后追加 `/workflow`。System 共享使用统一的 `/system/shared` 前缀。

详情父页配置 hidden、resourceDetailRoot；hidden 仅影响导航菜单，详情页仍保留 AppLayout 的
应用侧栏、头部和详情目录。
Workspace 共享覆盖 resourceScope，保留 Workspace scope 及知识库 activeMenu。

| 菜单       | 路径与条件                                                                                                            |
| ---------- | --------------------------------------------------------------------------------------------------------------------- |
| 资料库     | 空 path 分组；document、image、tag；四种资源范围均在 BASE／WORKFLOW 类型显示图片                                      |
| 工作流     | workflow-entry；WORKFLOW 类型 beforeEnter 重定向对应全屏画布，其他类型显示转换页                                      |
| 检索优化   | retrieval/hit-test、retrieval/question、retrieval/dictionary                                                          |
| 授权与集成 | integration/chat-user、integration/external-retrieval                                                                 |
| 设置       | BASE 单独 setting；WEB 分组含 setting/base、document-strategy、scheduled-sync；LARK／WORKFLOW 含 base、scheduled-sync |

分组不挂 View，直接访问重定向首个子页，保留参数、query、hash。
设置只用 detailMenuVisible 控制菜单类型，不添加类型访问守卫。资料库 View 的目录是 library/tags，URL 仍为 tag。

分段地址在各来源详情后追加 `/document/:documentId`，路由名为 `<resourceScope>-knowledge-paragraph`。
与详情容器同级挂载，使用自身分段目录，并配置 hidden 和 resourceDetailRoot。
文档列表打开分段成功后临时保存分页。分段页返回时优先使用原列表地址，直接打开分段页时按资源范围进入对应列表并透传业务 query。
列表在首次查询前一次性读取并清空从分段返回的分页快照。刷新或从其他页面进入时使用默认分页。
全屏画布直接访问时检查真实知识库类型，非工作流返回转换页；返回导航集中在 workflow/knowledge/navigation.ts。
菜单与路由存在不代表该范围全部 API 已支持，真实接口边界见 API 文档。

### 智能体

Workspace 详情父路由为 workspace-application-detail-layout，详情参数包含 applicationId 与 ApplicationDetail.type。
System 资源管理详情为 `/system/resource/workspace/:workspaceId/application/:applicationId/:type`，父路由名为
`system-resource-application-detail`，默认进入 `system-resource-application-overview`。
配置集中在 `admin/system/modules/application-system-resource.ts`，由 System 路由汇总接入。
两种范围独立维护 children，复用 `application-detail` 页面；System 保留系统侧栏，
不提供 Workspace 共享或 System 共享的智能体详情。System 列表点击名称进入详情。
菜单为概览、设置、发布渠道、对话用户、对话日志；SIMPLE 的 setting 与高级 workflow-entry 互斥显示。
发布渠道使用 access 路径、workspace-application-access 路由名，对应 application-detail/access 页面。
高级设置重定向 workflow-application，保留 workspaceId、applicationId 和 query。
System 高级设置重定向 `system-resource-workflow-application`，地址为
`/system/resource/workspace/:workspaceId/application/:applicationId/workflow`，保留 applicationId、workspaceId 和 query。
对话日志保留 operation-log 路径和 workspace-application-operation-log 名称。

workflow/application/navigation.ts 按详情子路由 order 查找首个有名称、标题、未隐藏且 canAccess 允许的页面。
未配置 canAccess 默认允许；它仅用于返回导航，不替代守卫或后端鉴权。
概览使用 overviewRead，简易设置要求 SIMPLE 与编辑权限，高级设置 canAccess 为 false，避免返回画布。
无可访问详情时返回对应列表，不在导航函数硬编码子页分支。

### 工具

Workspace 工作流为 `/workspace/:workspaceId/tool/:toolId/workflow`；System 两种入口为
`/system/resource/workspace/:workspaceId/tool/:toolId/workflow` 和 `/system/shared/tool/:toolId/workflow`，
名称分别 system-resource-workflow-tool、system-shared-workflow-tool，统一复用 ToolWorkflowView。
工具／模型范围由各路由的 resourceScope 传递。
返回导航集中在 workflow/tool/navigation.ts，Workspace 带可选 folderId，System 返回各自工具列表。

### 文件夹恢复

详情返回列表用资源 folder 写入 folderId query；FolderTree 初始化恢复，切换文件夹只清除旧 query，
不写新的文件夹 ID，进入详情不携带它。Workspace 共享知识库返回 folderId: shared。
该参数不进入详情 path。
