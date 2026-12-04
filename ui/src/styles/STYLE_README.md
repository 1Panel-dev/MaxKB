# styles 本地说明

本文维护布局、排版、颜色、主题及 Tailwind／Sass／Element Plus 样式规则，修改样式前先阅读对应章节。

本项目由 Vite 原生处理 Sass，不要添加 Webpack 使用的 `sass-loader`。

## 文件职责与加载顺序

- `tailwind.css`：引入 Tailwind 并映射 Tailwind 主题 Token。
- `index.scss`：仅作为全局 Sass 聚合入口。
- `variables.scss`：统一定义 `--mk-*` 运行时主题变量。
- `element-plus.scss`：配置 Element Plus Sass，并将其 CSS 变量映射到项目主题变量。
- `app.scss`：定义字体、基础元素样式和应用级默认样式。

`tailwind.css` 内部按照 `@import`、`@theme`、`@custom-variant`、`@layer base`、
`@layer components`、`@utility` 的顺序组织；不存在的部分直接省略。`@theme` 内部按照颜色、
背景图片、间距、阴影、排版分组，每组通过注释标明职责，不将不同类型的 Token 混合排序。

Admin 入口先引入 `tailwind.css`，再引入 `index.scss`；后者已按顺序加载第三方 CSS、
Element Plus 覆盖、主题变量和应用样式。Chat 入口还显式引入 Element Plus 官方 CSS。
保持项目覆盖位于官方样式之后，Tailwind 与 Sass 入口分开，不在 Sass 中引入 Tailwind。

## 对话模块公共样式

`src/conversation-panel/index.scss` 是对话模块公共样式入口，由模块内各
`view/*/index.vue` 在 `<style lang="scss">` 中通过
`@use '../../index.scss';` 引入，不在脚本或应用入口重复引入。
仅放置对话模块内复用的样式，公共类名使用 `conversation-panel-` 前缀，标题栏、主面板、侧栏和遮罩
使用 `mk-conversation-` 前缀；其他组件专属布局、定位和交互样式继续保留在所属组件的 scoped
样式中。公共入口不使用 scoped，通过带模块前缀的类名直接匹配子组件，无需 `:deep()`。
不依赖工作流页面的祖先选择器，确保挂载到 body 的 Debug 面板仍能匹配。

对话标题栏统一使用 `mk-conversation-header`，以 N100 为底色，通过同色渐变叠加 5% 主题色。
目前 Debug 标题栏已接入。聊天与只读展示主面板统一使用 `mk-conversation-main`，
复用纵向 Flex 布局、白色背景与溢出裁剪。Layout 的 `main` 插槽不增加包装层，
应传入单个以 `mk-conversation-main` 为根元素的面板。面板通过 `flex: 1` 分配侧栏之间的
剩余宽度，高度由父级 Flex 默认拉伸；内部纵向排列标题、消息列表和输入区。
当前 `overflow: hidden` 已允许面板在 Flex 主轴上收缩，无需重复设置 `min-width: 0`；
也不额外设置 `min-height: 0`、`height: 100%` 或 `max-height: 100%`，消息列表负责内部滚动。

消息列表与底部输入区可共用 `mk-conversation-content`，在对话模块公共样式中统一设置
`border-box`、宽度 100% 和水平居中。调用方配合 `p-4`，最大外宽为
`800px + var(--spacing) * 8`，使正文最大宽度保持 800px，窄容器下连同左右内边距一起收缩。

用户提问容器使用 `mk-conversation-question-content`，在对话模块公共样式中控制靠右、
随内容收缩及最大 85% 宽度。文字气泡使用 `mk-gray-card-lg`，换行规则在模板中组合工具类。
提问附件参考输入区的卡片外观，通过 Flex 按容器宽度自动换行并靠右排列；已发送附件不展示
删除或重试入口，图片支持预览，音视频复用 `MkAudio`、`MkVideo`；普通文件点击卡片即可下载。

左右侧栏统一使用 `mk-conversation-side-panel`，内容容器使用
`mk-conversation-side-panel__inner`。`.left` 引用 `--mk-chat-sidebar-width`，`.right`
引用 `--mk-chat-right-width`，通过侧栏内部变量统一内容固定宽度、push 展开宽度和 drawer
宽度。push 收起时外层宽度为零，drawer 通过位移收起；内容宽度不随开合动画变化。
`ConversationLayout` 可通过 `rightDrawerTarget` 传入 HTMLElement，仅在右侧为 drawer 模式时，
将右侧面板和遮罩一起 Teleport 到该定位容器；不传时保留布局内定位。目标容器需负责定位、
尺寸和溢出裁剪，并与会话共用生命周期。

## 共享输入容器

`mk-input-box` 是对话与内容生成共用的基础样式类，定义在 `app.scss`，负责输入容器的背景、
圆角、内边距及内部 textarea 样式重置。对话输入区叠加 `mk-conversation-message-input`，
作为对话专属样式入口，样式维护在 `conversation-panel/index.scss`。默认边框使用 60% 不透明度
的 N350，`:focus-within` 时切换为 60% 不透明度的主题色，并统一提供边框颜色过渡，
模板无需重复添加 `transition-colors` 或 `focus-within:border-primary`。
生成输入区使用 `mk-input-box`，不叠加对话专属类。

## 带头像的名称表单

32px 头像与名称输入框以 `gap-3` 横向排列时，在所属 `el-form-item` 上添加
`mk-form-item-with-avatar`，由 `element-plus.scss` 统一让校验提示与输入框左边缘对齐。

## 连体表单控件

`app.scss` 中的 `mk-input-group` 用于默认尺寸的两段式控件组合，统一横向布局、外边框、
分隔线和两端圆角。前段 `el-select` 添加 `mk-input-group__prepend`，后段 `el-input`、
`el-select` 或 `el-input-number` 添加 `mk-input-group__content`；两段直接放在组合容器内，
中间不添加间距，单位文字放在容器外。

普通单行组合总高度为 32px，多选内容按需撑高。数值输入使用 `controls-position="right"`
和 `align="left"`，加减按钮随组合内容高度贴合右侧。宽度由调用方通过工具类控制；伸缩场景
可在组合容器和内容控件上添加 `min-w-0 flex-1`，固定宽度的前段添加 `shrink-0`。
样式只负责组合外观，不管理值、选项、联动或搜索事件。

## 基础样式

全局焦点轮廓统一在 `app.scss` 通过 `*:focus-visible { outline: none !important; }` 移除，
Admin 和 Chat 共用。组件不单独恢复焦点 `outline`，包括通过隐藏输入框的焦点为相邻可见元素
绘制轮廓的情况；组件原有的 `border`、`box-shadow` 和焦点行为不受此规则影响。

不要使用全元素 margin／padding 重置，会破坏 Element Plus 组件的默认间距。仅设置必要的基础规则，例如统一 `box-sizing`、清除 `body` 默认外边距和定义应用级布局。

## Markdown 表格

`src/components/global/markdown-editor/md-editor.scss` 的预览 table 样式统一维护
`.mk-markdown-editor .md-editor-preview table`，由同目录 `config.ts` 引入，
覆盖 `MdPreview` 与 `MdEditor` 的渲染预览。表格使用块级容器和 `overflow-x: auto`，
宽度限制在正文区域内，宽表格单独横向滚动，不让整段正文横向滚动。
单元格最小宽度为 120px、最大宽度为 400px，正文正常换行并允许长链接折行；表头不换行，
避免多列时标题和正文被压缩成逐字纵向排列。滚动条沿用 Markdown 主题已有样式。

## 数量徽标

`app.scss` 的 `.mk-badge` 用于行内数量展示，统一提供 16px 高度与最小宽度、水平居中、圆角、
主题色背景和白色小字号文字；是否显示及数量内容由使用方控制。

## 右上角移除按钮

`app.scss` 的 button 分组提供 `.mk-remove-button`，用于图片、附件等内容的右上角移除入口。
父容器设置 `position: relative`；按钮统一使用 N900 的 60% 透明度背景、圆角、内边距及右上角定位，
内部图标大小和颜色由调用方指定。悬停显示按需组合 `group-hover-visible`，禁用状态由使用方控制。

## 默认字号

项目正文和大部分界面文字默认使用 `14px / 22px`（字号/行高），统一由 `variables.scss` 中的 `--mk-font-size-base` 和 `--mk-line-height-base` 提供，`body` 直接使用这两个变量。

Tailwind 在 `tailwind.css` 中显式重写了项目字号及对应行高：

| Tailwind 类 | 字号 | 行高 | 配置来源                                        |
| ----------- | ---- | ---- | ----------------------------------------------- |
| `text-sm`   | 12px | 20px | Tailwind 固定值                                 |
| `text-base` | 14px | 22px | `--mk-font-size-base` / `--mk-line-height-base` |
| `text-lg`   | 16px | 24px | Tailwind 固定值                                 |
| `text-xl`   | 18px | 26px | Tailwind 固定值                                 |

使用字号工具类时会同时应用表中的字号和行高。`text-lg` 等价于 `font-size: 16px; line-height: 24px`。

普通正文直接继承 `body` 的 `14px / 22px`，不需要重复添加 `text-base`。仅在元素需要明确覆盖继承字号或行高时使用以上工具类；如设计稿对行高另有明确要求，再使用 `leading-*` 单独覆盖。

## 标题层级

标题样式在 `app.scss` 定义。按内容层级使用 `h1` 至 `h6`，不重复设置字号、行高和字重：

| 标签 | 设计层级 | 字号/行高 | 字重 |
| ---- | -------- | --------- | ---- |
| `h1` | 一级标题 | 24px/32px | 600  |
| `h2` | 二级标题 | 20px/28px | 500  |
| `h3` | 三级标题 | 18px/26px | 500  |
| `h4` | 四级标题 | 16px/24px | 500  |
| `h5` | 五级标题 | 16px/24px | 400  |
| `h6` | 辅助标题 | 14px/22px | 500  |

标题默认清除浏览器 margin。布局、颜色、省略等非排版需求仍可通过 class 补充。

设计规范中的特大标题为 `30px/38px/600`，仅用于特殊页面级展示，不占用 `h1` 至 `h6`
的常规内容层级。

## 文本省略

使用 `truncate`、`line-clamp-*` 等工具类省略文本时，必须在同一元素补充原生 `title` 属性，
使鼠标悬停时可以查看完整内容。动态文本使用 `:title` 绑定，组合文本应复用同一个格式化结果，
确保页面显示内容与 `title` 完全一致。

## 样式实现优先级

- 业务组件的布局、间距、尺寸、排版、颜色和常见交互状态优先使用 Tailwind 工具类。
- 能直接组合工具类表达时，不要新增仅供单个元素使用的自定义 class，也不要为其新增 `<style>` 规则。
- Element Plus 组件可通过 `class`、`popper-class` 等属性直接传入 Tailwind 工具类；覆盖组件默认样式时按需使用 Tailwind 的 `!` important 修饰符。
- `el-avatar` 内部图片默认宽度为 `100%`；需要改变图片宽度时，统一在 `img` 上使用行内 `style="width: ..."`。
- 仅在 Tailwind 无法清晰表达、必须使用复杂选择器、需要深层穿透，或样式确实会被多处共享时编写 Sass/CSS。此时 class 应使用有业务含义的名称，组件样式默认保持 `scoped`。
- 运行时主题颜色仍以 `variables.scss` 的 `--mk-*` 变量为唯一数据源，并优先使用已映射的 `text-N900`、`text-N600`、`bg-primary` 等语义工具类。
- 只添加会实际改变当前布局、样式或交互的 class。不要习惯性追加无效或重复的工具类；添加前应结合元素默认样式、父级布局和现有 class 判断其是否必要。

CSS／SCSS 用业务注释划分分组，如 /_ button _/、/_ dropdown _/。分组按组件优先级、依赖和既有业务顺序排列，
不按名称排序或因格式化移动。新增样式优先放入已有分组，新分组按业务优先级定位。

同一业务分组内部的选择器按名称字母顺序排列；同一声明块内的属性按属性名字母顺序排列，
CSS 自定义属性同样按变量名排序。嵌套选择器、伪类和媒体查询放在普通属性声明之后。

## 常用布局工具类

稳定重复使用的布局组合统一定义在 `tailwind.css`。当前提供：

| 工具类              | 作用                                              |
| ------------------- | ------------------------------------------------- |
| `absolute-center`   | 绝对定位，相对最近的定位祖先水平和垂直居中        |
| `flex-align-center` | Flex 布局，交叉轴居中，等价于 `flex items-center` |
| `flex-between`      | 横向排列，两侧贴边，并在垂直方向居中              |
| `flex-center`       | 横向排列，在水平和垂直两个方向居中                |
| `flex-col-center`   | 纵向排列，在水平和垂直两个方向居中                |
| `flex-column`       | Flex 布局，纵向排列，等价于 `flex flex-col`       |
| `flex-wrap`         | 横向排列，自动换行，行间距为 8px                  |

普通布局中的 `flex items-center` 统一使用 `flex-align-center`；间距、尺寸继续组合原子类。
该工具类仅设置 `display: flex` 和 `align-items: center`，不设置方向、主轴对齐或间距；
`inline-flex items-center` 保留原写法，不替换为块级 Flex 布局。
仅在布局语义与工具类完全一致时使用。需要覆盖排列方向或对齐方式的响应式布局继续组合 Tailwind
原子类，不为少量差异继续增加相似工具类。

静态纵向 Flex 布局中的 `flex flex-col` 统一使用 `flex-column`，仅设置 `display: flex`
和 `flex-direction: column`；`gap-*`、`flex-1`、`min-h-0` 等按实际需要单独组合。
动态或响应式切换方向继续使用内置 `flex-col`，不改变该类仅设置排列方向的含义；
双轴居中的纵向布局继续使用 `flex-col-center`。

子元素自然按块级纵向排列、仅需要上下间距时，优先使用 `space-y-*`，不额外引入 Flex。
`space-y-*` 通过直接子元素的外边距提供间距，不负责换行、拉伸或剩余高度分配；
有 `flex-1`、`self-*`、滚动高度约束、行内子元素或子元素外边距依赖时，不直接替换
`flex-column gap-*`。条件显隐和第三方组件场景需检查实际渲染结构及间距。

## 常用卡片样式

`el-card` 添加 `has-bottom-arrow` 时，在底部中央显示与卡片背景、边框同色的箭头。

灰色内容卡片统一使用 N100 背景，按尺寸选择以下独立类名，无需叠加 `mk-gray-card`：

| 尺寸       | 类名              | 内边距              | 圆角 |
| ---------- | ----------------- | ------------------- | ---- |
| 大         | `mk-gray-card-lg` | 16px                | 12px |
| 中（默认） | `mk-gray-card`    | 12px                | 6px  |
| 小         | `mk-gray-card-sm` | 上下 8px、左右 12px | 12px |

符合规格的卡片使用对应类名，不叠加重复的内边距或圆角类。
自定义工具的输出参数结果展示保留 6px 圆角，使用 `mk-gray-card-sm rounded-md!`。

白色内容卡片使用 `mk-white-card` 或 `mk-white-card-sm`，内边距和圆角与同尺寸灰色卡片一致。
两种背景的尺寸类均可独立使用，包含对应背景色，无需叠加基础类。

段落卡片使用 `app.scss` 中的 `mk-paragraph-card`，普通模式悬停背景为 N100；多选模式添加
`selectable`，未选中卡片悬停为主题色边框、白色背景。已选卡片添加 `active`，沿用
`MkResourceCard` 的主题色边框和 10% 主题色背景，选中背景在悬停时保留。
禁用样式添加 `disabled`，标题、Markdown 正文和辅助文字使用 N400 浅灰色；此类只改变展示，
悬停时背景和边框不变色，保留选中和操作交互，实际禁用行为由使用方控制。

## 阴影

大号阴影统一由 `variables.scss` 中的 `--mk-box-shadow-lg` 定义，值为
`0 6px 24px 0 rgb(var(--mk-N900-rgb) / 8%)`。`tailwind.css` 将其映射为 `shadow-lg`，
业务模板直接使用该工具类，悬停效果使用 `hover:shadow-lg`。

普通 CSS/SCSS 使用 `box-shadow: var(--mk-box-shadow-lg)`。Element Plus 卡片的常驻、
悬停和焦点阴影复用该变量。现有 `shadow-sm`、`shadow-md` 分别保持映射到
`--el-box-shadow-lighter`、`--el-box-shadow-light`。

## 常用交互工具类

纵向复选框组在 `el-checkbox-group` 上添加 `mk-checkbox-group-vertical`，由 `app.scss` 统一
设置纵向排列、8px 间距、选项整行宽度及长标签省略；标签文本需提供原生 `title`。

纵向单选组在 `el-radio-group` 上添加 `mk-radio-group-vertical`，统一整行宽度、8px 间距及
多行选项的顶部对齐；普通单行和带描述的选项均可使用。

卡片内需要文字居左、单选圆点居右并垂直居中时，在 `el-radio` 上添加 `mk-card-radio`。
该类由 `app.scss` 统一设置整行宽度、自适应高度、文字换行和左右间距；卡片边框与选中状态
仍由外层卡片控制。

`group-hover-visible` 用于列表项、卡片等父级带有 `group` 的悬浮操作区。操作区默认透明且不响应
鼠标事件；距离操作区最近的 `group` 悬浮或内部获得焦点时显示并恢复交互，外层 `group` 不会越过
内层 `group` 触发操作区。该工具类只负责显隐，布局继续由使用方组合。

## 状态圆点

成功与失败状态的圆点样式统一由 `app.scss` 提供。根据业务状态使用 `mk-dot-success` 或
`mk-dot-danger`，文字和圆点的布局继续由使用方通过 Tailwind 组合。

## 进行中动态点

对话加载动画使用 `app.scss` 的 `mk-conversation-loading`，添加到单个空的 `span` 或 `div`
即可显示三个依次明暗、缩放的圆点，无需子节点。默认占位为 26px × 18px，颜色使用 N600。

进行中状态文案使用全局 `mk-dotting` 类，通过 `::after` 生成循环变化的省略号。类名直接放在
文案元素上，不额外添加仅用于点号的空节点；伪元素预留固定宽度，避免动画过程中正文位置抖动。

## Tailwind 中的 `p`（padding）

- Tailwind 默认间距标尺中，`1` 个单位等于 `0.25rem`。
- 在浏览器根字号为默认的 `16px` 时：`0.25rem = 4px`。
- 因此，`p-1` 即 `4px`，`p-2` 即 `8px`。

在 Sass/CSS 中覆盖 Element Plus 等第三方组件时，属性值能够自然对应 Tailwind 4px 基础
间距刻度时使用 `--spacing` 计算，包括 `padding`、`margin`、`gap` 以及基于间距刻度的
宽高。设计稿明确给出的 5px、7px、9px、11px、13px、18px、34px 等非 4px 整数倍值直接
使用 `px`，不要为了使用 `--spacing` 而换算成小数倍数。
圆角、边框宽度、字体尺寸、阴影偏移等不使用 Tailwind spacing scale 的固定尺寸使用 `px`；
零值直接写 `0`，不要写 `0px`。

## 滚动区域

组件内需要展示滚动条时优先使用 Element Plus 的 `el-scrollbar`，保持滚动条样式和交互一致。

页面有独立的内部滚动区时，可在 `MkViewLayout` 正文的根元素上添加 `mk-scrollbar-fill-height`。
该元素须是 `el-scrollbar` 内容层的直接子元素，由 `app.scss` 将内容层高度约束为可用高度。

`el-textarea` 保留原生文本域滚动，由 `element-plus.scss` 统一对齐 `el-scrollbar` 的外观：
Chromium/Safari 使用 6px 滚动条、4px 圆角滑块和透明轨道，滑块复用 Element Plus 滚动条
颜色与透明度变量，默认 30%、悬停 50%。Firefox 使用 `scrollbar-width: thin` 和
`scrollbar-color` 兼容，悬停文本域时加深滑块。原生滚动条的显隐及精确尺寸仍受浏览器和系统影响。

## 布局尺寸

头部高度统一使用 Tailwind 的 `h-header`，侧边栏宽度使用 `w-sidebar` 和
`w-sidebar-expanded`。这些类通过 `tailwind.css` 的 `@theme` 映射到 `variables.scss`
中的布局变量。`h-layout-content` 保留供需要视口减去页头高度的场景使用。

`AppLayout` 使用 `flex-column`，告警和页头不收缩，内容行通过 `flex-1 min-h-0`
占满剩余空间，侧栏和主内容由 Flex 默认拉伸撑满高度，无需设置 `h-layout-content`
或手动扣除告警高度。

侧边栏最窄宽度统一使用 `variables.scss` 中的 `--mk-sidebar-width`，系统侧边栏展开宽度
使用 `--mk-sidebar-expanded-width`。组件中通过对应的语义化 Tailwind 类引用，不要重复
写入 `68px`、`240px` 或对应的 Tailwind 固定宽度类。

Vue/HTML 标签的 `class` 和 `:class` 中禁止出现 `var()` 或基于 `var()` 的任意值写法。
需要引用 CSS 变量时，先在 `tailwind.css` 的 `@theme` 中注册语义化 Token，再使用生成的
Tailwind 类。

## 关于颜色变量

项目颜色变量统一定义在 `variables.scss` 中。业务代码以 `--mk-*` 变量为颜色数据源，不要在 Element Plus、Tailwind 和组件样式中分别维护同一个颜色值。

### 中性色文字 Token

`N900`、`N600` 沿用 Figma 原型中的 代号，代码与设计稿保持一致，不要自行改成其他命名：

| Figma Token | CSS 变量    | Tailwind 类 | 常用语义             |
| ----------- | ----------- | ----------- | -------------------- |
| `N900`      | `--mk-N900` | `text-N900` | 默认文字、主要内容   |
| `N600`      | `--mk-N600` | `text-N600` | 提示、说明和描述文字 |

这里描述的是一般使用原则；如果 Figma 对具体组件给出了明确颜色标注，应以对应原型为准。

### 主题色

首页资源卡片通过各资源的固定 `color` 配置设置图标、背景和悬停边框，不随主题色切换。
颜色配置使用 RGB 通道字符串，模板通过 `rgb()` 设置原色、`rgba()` 设置浅色背景。
卡片背景由上层半透明渐变和下层白色渐变组成，CSS 背景列表中前面的图层位于上方。

默认主题色为 `#3370ff`，渐变终点为 `#7f3bf5`。

修改主题色时，修改 `--mk-primary`。如果代码使用了 RGB 通道变量，也要同步修改 `--mk-primary-rgb`：
`--mk-primary-gradient` 是 CSS 渐变背景入口，`--mk-primary-gradient-end` 是 SVG 渐变终点。

运行时主题统一通过 Theme Store 的 `setTheme()` 更新。默认主题移除运行时的渐变变量覆盖，使用
`variables.scss` 中的蓝紫渐变；非默认主题将 `--mk-primary-gradient` 和
`--mk-primary-gradient-end` 都设为当前主题色，使 CSS 背景和 SVG 渐变统一显示为纯色。业务代码
不要直接写这些变量，也不要绕过项目变量写入 Element Plus 的 `--el-*` 主题变量。Element Plus
色阶继续由 `element-plus.scss` 基于 `--mk-primary` 映射生成。

Chat 的主题能力由独立的 `src/stores/chat/theme.ts` 提供，通过 Chat 的 `useStore().theme`
访问。`setTheme(themeColor)` 接收六位十六进制颜色，空值或非法值回退到默认色；
`resetTheme()` 恢复默认主题。仅显式调用时更新当前文档根节点的项目颜色变量，不持久化，
不加载 Admin 外观配置。Chat Auth Store 的 `fetchAuthProfile()` 在获取或复用认证前置配置后，
显式应用顶层 `custom_theme.theme_color`，登录页和正式对话共用当前认证场景的主题。
对话装配不从智能体 profile 设置主题，门户内切换智能体沿用门户认证配置中的主题。
Admin 不调用该 Store。

普通 CSS 使用 `color: var(--mk-primary)`。

### Tailwind

`tailwind.css` 通过 Tailwind v4 的 `@theme` 将项目颜色变量注册为 Tailwind 颜色。

变量名称与工具类名称的对应关系如下：

| Tailwind Token    | 来源变量       | 工具类后缀 |
| ----------------- | -------------- | ---------- |
| `--color-primary` | `--mk-primary` | `primary`  |

`--color-*` 注册后生成 `text-primary`、`bg-primary`、`border-primary` 等颜色类。

交互状态使用 `hover:`、`focus:` 等 Tailwind 前缀。

在颜色类后添加 `/透明度`，例如 `bg-primary/10`、`border-primary/30`。

任意透明度使用 `bg-primary/[0.08]` 等写法。

业务组件优先使用这些语义类，不要直接写颜色值。

### 默认边框色

Tailwind v4 的 `border` 只设置边框宽度和样式，不提供 `--tw-border-color`。项目在
`tailwind.css` 的 `@layer base` 中，将默认 `border-color` 设置为 Element Plus 的
`--el-border-color`；该变量映射到 `--mk-N350`。

因此单独使用 `border` 时会与 Element Plus 组件保持一致；`border-primary`、
`border-black/15` 等显式颜色类仍会覆盖默认颜色。

### Tailwind 渐变背景

渐变值属于背景图片，不能注册到只接受普通颜色的 `--color-*` 命名空间。需要使用 `--background-image-*`。

`layout-gradient` 当前映射仅为注释，不能当作可用工具类。

`--mk-primary-gradient` 在默认主题下是渐变、非默认主题下是纯色，不能注册为只生成
`background-image` 的 Token。项目通过 `bg-primary-gradient` Utility 的 `background` 简写兼容两种值。

需要主题渐变或主题纯色自动切换的背景统一使用 `bg-primary-gradient`。

### Element Plus

`element-plus.scss` 已将 `--el-color-primary` 映射到 `--mk-primary`，按钮、链接、选中态等 Element Plus 组件会自动使用主题色。

所有 `el-button` 的 `:active` 和 `.is-active` 视觉统一复用各自的 hover 样式，不额外加深背景、
边框或文字颜色；普通、plain、text、link、circle 及各语义类型按钮均遵循该规则。

密码输入框保留 `show-password`，由 `element-plus.scss` 统一替换右侧显隐图标：密文使用
`icon_invisible_outlined`，明文使用 `icon_visible_outlined`。CSS mask 使用 `src/assets/` 下对应的
独立 SVG（来源于同名 iconfont Symbol）；更新这两个 Symbol 时同步 SVG。显隐状态由原生 input
的 `type` 匹配，点击和焦点仍由 Element Plus 处理；升级组件库时核对 `.el-input__password` 结构。

圆形按钮统一使用 `circle`，通过 `size="small"`、默认尺寸、`size="large"` 分别选择
24px、32px、40px，不在业务样式或工具类中重复设置对应的宽高。全局保留
`.el-button.is-circle` 的 `height: var(--el-button-size, var(--el-component-size))`，抵消普通按钮的
`height: auto`。Element Plus 默认尺寸未定义 `--el-button-size`，必须回退到 32px 的
`--el-component-size`，避免高度由内容和内边距撑开；业务需要的内边距和禁用颜色单独保留。

树形 Table 的名称列统一通过 `el-table-column` 的 `class-name="expand-name-column"`
启用同行布局。样式维护在 `element-plus.scss` 的 table 分组，令单元格使用纵向居中的 Flex，
并禁止展开图标、缩进和占位元素收缩，使长名称截断时保持目录层级。
资源授权 `PermissionTable` 和飞书导入表格共用该类，页面不重复覆盖。

Tree 的 `.el-tree-node__content` 统一保留 4px 底部间距，使同级节点及展开后的父子节点行
保持一致间距；规则维护在 `element-plus.scss` 的 tree 分组。

按钮式多选使用 `el-checkbox-group` 和 `el-checkbox-button`，外观与按钮式单选一致：
组容器提供圆角边框、4px 内边距和间距，选中项使用主题色文字与浅色背景，不显示相邻按钮连接阴影。
规则统一维护在 `element-plus.scss` 的 checkbox 分组；仅包含 `el-checkbox-button` 的组容器
应用该布局，普通复选框组不受影响。保留禁用状态，焦点轮廓遵循全局移除规则。

Element Plus 所需的 `light-3` 至 `light-9` 和 `dark-2` 色阶使用 `color-mix()` 根据主题色生成。业务代码通常不需要直接修改 `--el-color-primary-*`。

项目内所有 Select 下拉弹层统一隐藏 Popper 箭头，并将 Element Plus 默认的 `12px` 偏移回收
`8px`，使触发器与弹层保持 `4px` 间距。该规则由 `element-plus.scss` 中的
`.el-select__popper` 统一维护，业务组件不需要重复传入 `show-arrow`、`offset` 或
`popper-class`。

Steps 默认使用数字和标题横向排列，并保留 Element Plus 的 `active` 状态管理。Steps 放在
Drawer 的 `header` 插槽内时，组合 `absolute-center` 和宽度工具类即可相对完整 Header 居中，
不受左侧标题和右侧关闭按钮影响。

图片预览遮罩 `.el-image-viewer__mask` 统一使用 `var(--el-overlay-color-lighter)`，
并将元素 `opacity` 设为 `1`，避免与背景色自身透明度叠加；与媒体预览遮罩保持一致。

`.el-image` 全局仅提供边框、圆角和块级展示，不设置固定宽高。使用处按场景指定尺寸，
普通缩略图使用 `size-8`，头像、上传及召回图片保留各自尺寸。按比例展示且限制最大高度时，
同时约束内部图片的尺寸，避免仅限制外层高度造成裁切；点击放大复用 `preview-src-list` 和 `preview-teleported`。
启用点击预览时统一设置 `:scale="0.8"`，缩放步长和上下限使用 Element Plus 默认值，
不重复声明 `zoom-rate="1.2"`、`max-scale="7"` 和 `min-scale="0.2"`。

### 普通 CSS 中叠加透明度

使用 `color-mix(in srgb, var(--mk-primary) 10%, transparent)`。

RGB alpha 写法使用 `rgb(var(--mk-N600-rgb) / 10%)`。

主题切换通过上述 Theme Store 统一更新，业务组件不重复维护变量。

## 排行名次

`mk-rank` 提供 20px 圆形名次徽标，前三名叠加 `mk-rank-1`、`mk-rank-2`、
`mk-rank-3`，使用固定渐变配色。样式统一维护在 `app.scss`。

## 资源详情导航

`layout/sidebar/ResourceDetailMenu.vue` 统一资源详情的单层与二级菜单样式，供
`ResourceDetailLayout` 使用。分组使用 `MkCollapse`，允许同时展开多个分组；
叶子菜单复用 `MkListItem`，二级项仅缩进内容，选中背景保持整行宽度。
通过 `indicator-position="after"` 将箭头放到右侧，通过 `trigger-class` 统一标题的圆角、
内边距与悬停颜色，标题使用 `label` 插槽；无需额外的深层样式覆盖。
分组首次默认展开，路由切换时展开当前叶子所属分组，普通渲染不重置手动收起状态。
