# MaxKB v3 前端

MaxKB 企业级 AI 智能体平台的前端工程，使用 Vue 3.5、TypeScript 6、Vite 8、Element Plus、
Tailwind CSS 4、Pinia 3 和 Vue Router 5，工作流画布基于 LogicFlow。

项目采用 Admin 和 Chat 双入口。Admin 包含登录、工作空间资源、系统管理和工作流编辑等功能；
Chat 包含单应用与门户认证、智能体列表及正式对话，使用独立的 Router、Pinia 和请求客户端。

## 本地开发

Node.js 版本要求为 `^22.18.0 || >=24.12.0`，以 `package.json` 的 `engines` 为准。
项目使用 npm，仓库忽略 `package-lock.json` 和 `pnpm-lock.yaml`。升级间接依赖时，可在 `package.json` 的 `overrides` 中约束版本，并用 `npm ls <包名> --all` 核对安装结果。
以下命令均在 `ui/` 目录执行：

```bash
npm install
npm run dev
```

Admin 地址为 `http://localhost:3000/admin/`；另开终端运行 `npm run chat`，
访问 `http://localhost:3001/chat/`。两者启用 `strictPort`，端口占用时不自动切换。

### 后端代理与环境变量

公共及 Admin 默认配置在 `env/.env`，Chat 模式通过 `env/.env.chat` 覆盖入口、路径和端口。
本地覆盖可放在 `env/.env.local`，Chat 专属覆盖可放在 `env/.env.chat.local`。

| 变量              | Admin 默认值 | Chat 默认值 | 用途                       |
| ----------------- | ------------ | ----------- | -------------------------- |
| `VITE_APP_NAME`   | `admin`      | `chat`      | 应用名称                   |
| `VITE_BASE_PATH`  | `/admin/`    | `/chat/`    | 路由基础路径与构建输出目录 |
| `VITE_APP_PORT`   | `3000`       | `3001`      | 开发服务端口               |
| `VITE_APP_TITLE`  | `MaxKB`      | `MaxKB`     | HTML 标题                  |
| `VITE_ENTRY`      | `admin.html` | `chat.html` | HTML 入口                  |
| `VITE_API_TARGET` | 未设置       | 未设置      | 覆盖开发代理的后端地址     |

未设置 `VITE_API_TARGET` 时，开发代理使用 `vite.config.ts` 中的 `defaultBackendTarget`
（`http://127.0.0.1:8080/`）。需要连接其他后端时，在 Git 已忽略的本地覆盖文件中设置，
例如在 `env/.env.local` 中配置本地端口：

```dotenv
VITE_API_TARGET=http://127.0.0.1:8081
```

开发代理覆盖 `/admin/api`、`/chat/api`、`/doc`、`/schema`、`/static` 和当前应用基础路径下的
OSS 文件接口。前端业务接口需要可用的后端服务。

## 构建与检查

| 命令                             | 作用                            |
| -------------------------------- | ------------------------------- |
| `npm run dev`                    | 启动 Admin 开发服务             |
| `npm run chat`                   | 启动 Chat 开发服务              |
| `npm run build`                  | 类型检查并构建 Admin            |
| `npm run build-chat`             | 类型检查并构建 Chat             |
| `npm run build-only`             | 仅构建 Admin                    |
| `npm run build-only-chat`        | 仅构建 Chat                     |
| `npm run type-check`             | 使用 `vue-tsc --build` 检查类型 |
| `npm run preview`                | 预览 Admin 构建产物             |
| `npm run preview -- --mode chat` | 预览 Chat 构建产物              |
| `npm run format`                 | 使用 Prettier 格式化 `src/`     |

`npm run lint` 仅调用 `run-s "lint:*"`，尚无对应子脚本。实际检查使用
`npx eslint <文件或目录>`。
需要统一整理导入时，按 [导入顺序约定](AGENTS.md#import-顺序) 处理。

默认构建分别输出 `dist/admin/index.html` 和 `dist/chat/index.html`，HTML 由构建插件统一重命名。
静态资源使用相对路径（`base: './'`）；部署时仍需为 History 路由配置对应入口回退，
并由部署服务转发 API 和文件请求。Vite 的开发代理不会随静态构建产物部署。
外置语言包由部署服务提供，目录和索引格式见[外置语言包](src/locales/LOCALE_README.md#外置语言包)。

## 界面语言

Admin 与 Chat 使用独立 Vue I18n 实例，内置简体、繁体和英文，并支持部署外置语言包。
语言状态、已接入范围及语言包分类见 [国际化规则](src/locales/LOCALE_README.md)，不在业务代码保存翻译后的协议值。

## 开发规则

目录职责、开发约束和专题文档索引统一见 [AGENTS.md](AGENTS.md)。
修改代码前读取对应专题，文档只维护当前实现和使用规则。
