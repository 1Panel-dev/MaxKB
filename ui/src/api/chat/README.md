# Chat API

`core/request.ts` 独立维护 Axios、JSON 解包和 `postStream`，通过 `@/stores/chat` 的
`useStore()` 读取当前门户／单应用的 token 和语言，不复用 Admin 客户端。
Axios 非认证接口返回 401 时不弹出通用提示，调用 `@/router/chat` 的 `reauthenticate()` 重新认证。
流式请求返回原始 `Response`；面板负责解析、消息和 loading。

## 对话

`conversation.ts` 维护正式对话、历史记录、截断、语音识别与合成接口，默认导出完整 API 对象；
后端已注册对应的 `resume_chat_message` 续传路由。
`conversation-panel/view/chat/index.ts` 装配正式对话 API，`view/debug/index.ts` 按资源范围选择
Workspace 或 System 资源管理的 Conversation API。

正式对话接口使用后端 `/v3/...` 路由，由请求客户端追加 Chat API 部署前缀；
公开分享读取使用 `/share/<shareId>`，文件上传使用 `/oss/file`，部分认证使用 `/auth/...`，不统一追加 v3。
Axios 请求的通用错误提示使用响应的 `message`；响应为 HTML 时按 HTTP 状态显示通用文案。

接口命名、类型和请求约定统一遵循 [API_README.md](../API_README.md)。

`postTextToSpeech(applicationId, text)` 向 `/v3/application/<applicationId>/text_to_speech`
提交 `{ text }` 并返回音频 Blob；失败抛出后端提示，由朗读流程处理。

## 门户智能体

`portal.ts` 的 `getPortalApplicationCategories()` 请求 `/v3/portal/application/category`，无需查询参数，
返回当前用户可用的分类数组，每项包含 `id`、`name` 和 `total`。首项“全部”的 `id` 为 `null`，
`total` 为可用智能体总数。其余分类按门户配置顺序排列，仅返回有可用智能体的分类及各自的数量。

`getPortalApplicationPage(page, size, name?, categoryId?)` 请求 `/v3/portal/application/<page>/<size>`，
支持同时按 `name` 和 `category_id` 筛选，选择“全部”时省略 `category_id`。分页响应的 `total` 为筛选结果总数。

## 文件上传

`file.ts` 提供通用 `postUploadFile`，通过本应用的 `core/request.ts` 中 `postUpload` 支持
可选进度回调及取消，统一返回 `{ request, abort }`。`request` 解包得到文件地址；
取消仍拒绝 Promise，但不弹出通用错误提示。loading 由调用方管理。

## 认证与用户

`auth.ts` 维护门户与单应用的认证：`getApplicationAuthProfile(accessToken)` 请求 `/v3/profile`，
`getPortalAuthProfile()` 请求 `/v3/portal/profile`，两者返回结构相同的 `AuthProfile`，差异字段在 `meta`。
主题配置位于响应顶层 `custom_theme`，不在 `meta` 内；Chat Auth Store 获取或复用该配置后，
显式应用 `custom_theme.theme_color`，登录页与正式对话共用此主题。
`postAnonymousAuth(accessToken?)` 与 `postLogin(loginRequest, accessToken?)` 传入 accessToken 时为应用认证，
否则为门户认证。`getCaptcha(username, accessToken)` 获取应用登录验证码，后端以 `accessToken`
查询参数接收应用令牌，暂不支持门户。`chat-user.ts` 的 `getChatUserProfile()` 获取当前对话用户。

`chat-user.ts` 的 `postCurrentUserLanguage(language)` 向 `/v3/chat_user/current/language` POST
`{ language }`。账户菜单保存成功后通过 Chat User Store 更新界面语言与用户档案，不写本地语言缓存；失败保留原语言。

`chat-user.ts` 的 `postResetPassword({ encryptedData })` 提交 RSA 加密的 `{ password, re_password }`，
公钥取当前认证配置的 `rsa_key`；成功后当前 token 失效，调用方清理认证状态并重新导航。
`getApiKey()` 与 `postApiKey()` 分别读取、重新生成 `/v3/api_key`，返回 `ChatUserApiKey`。
首次读取由后端创建密钥；每个用户仅保留一个，重新生成后旧密钥立即失效。

### 客户端认证

| 方法                     | 路径                  | 参数                   |
| ------------------------ | --------------------- | ---------------------- |
| getDingTalkCallback      | /auth/dingtalk        | 按扫码回调接口传入     |
| getDingTalkOauthCallback | /auth/dingtalk/oauth2 | code、可选 accessToken |
| getLarkOauthCallback     | /auth/lark/oauth2     | code、可选 accessToken |

均返回 ChatLoginResponse，由认证 Store 按门户／单应用场景保存 token，需部署端提供接口。
/auth/ 与 /v3/auth/ 的 401 直接提示错误，不自动重新认证。

### 退出与文件凭证

账户菜单调用 Chat Auth Store.logout()，由其传入当前 accessToken 请求 postLogout，成功后清除该场景 token。
HttpOnly 的 mk_file_auth 不能由前端清除；退出或修改密码时由后端响应删除对应 cookie。

公开分享与回答反馈统一见主 API 文档的[公开对话分享](../API_README.md#公开对话分享)与
[对话回答反馈](../API_README.md#对话回答反馈)，页面交互见 View 文档。
