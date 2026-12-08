# 公共组件使用约定

本文档维护公共 UI 与业务组件的选型、接口和使用约束。工作流专属规则见
[WORKFLOW_README.md](../workflow-canvas/WORKFLOW_README.md)，样式规则见
[STYLE_README.md](../styles/STYLE_README.md)。

## 选型与目录

### 公共组件修改边界

没有用户明确要求修改公共组件的指令，不允许修改 `src/components/` 下公共组件的内容，
包括 `global/`、`business/` 及其他共享组件目录中的模板、逻辑、样式和接口。
“参考某组件”“使用某组件”或修改业务页面，不视为授权修改该公共组件。
实现前先使用已有 Props、事件和插槽，在所属 View 或功能目录中完成组合与适配。
确实需要修改公共组件时，先说明具体组件、必要性及影响范围，取得明确指令后再修改。
此约束纳入实现前检查和提交前 diff 检查；已有其他工作留下的公共组件改动不擅自覆盖或回退。

依次检查全局 Mk 组件、业务组件、手动导入的共享 UI，最后使用 Element Plus；已有同类封装时
直接复用，例如 `MkDialog`、`MkDrawer`、`MkDropdown`、`MkIcon`、`MkTable`。先用现有 Props、
事件、插槽和样式适配，无法满足必要行为时再新增组件；无明确需求不引入新 UI 库。

| 位置                                   | 用途                                   | 使用方式         |
| -------------------------------------- | -------------------------------------- | ---------------- |
| `global/`                              | 高频、稳定的基础组件                   | Vue 模板自动注册 |
| `business/<component-name>/`           | 跨页面复用的固定业务组件，不加 Mk 前缀 | 显式导入         |
| `<component-name>/`                    | 尚未纳入全局的共享组合 UI              | 显式导入         |
| `views/<feature>/`、`workflow-canvas/` | 功能或画布专属组件                     | 留在所属功能内   |

Vite 仅扫描 `src/components/global`，当前没有 `globsExclude` 配置；其中的内部组件文件也在
扫描范围内，但使用方仍应通过父组件的插槽使用 `Action`、`ActionDropdown`、`Header`、`Footer`，
不直接依赖内部组件。自动注册仅适用于模板，脚本类型、常量及 Element Plus 图标需显式导入。
`src/components.d.ts` 由 Vite 开发服务或构建生成，不手动修改。

Element Plus 已在 Admin、Chat 入口注册。使用前先检查原生 API，避免重复实现已有能力。
启用 `remote` 的 `el-select` 统一设置 `remote-show-suffix`，保留远程搜索选择器的下拉箭头。

手动组件从具体入口导入；动态表单通过 `@/components/mk-dynamics-form` 的公开入口导入。

## 通用规则

组件内部文案的分类、语言状态和响应式翻译统一见
[国际化规则](../locales/LOCALE_README.md)。本页维护组件接口与交互边界。

- 按钮组件统一使用 `Button` 前缀：操作按钮按 `Button + 动作 + 对象` 命名，例如
  `ButtonAddModel`、`ButtonImportUsers`；功能入口按 `Button + 功能名称` 命名，例如
  `ButtonToolStore`、`ButtonDefaultModelSetting`，不添加表示打开弹窗的 `Open`。
  此规则适用于公共、页面和画布按钮组件；文件名、导入名、模板标签及已有的
  `defineOptions.name` 保持一致，打开方法仍可命名为 `handleOpenXxx`。
- 目录使用 kebab-case，默认入口为 `index.vue`，通过 `defineOptions` 声明 PascalCase 多单词组件名。
  `global/` 下除默认入口 `index.vue` 外，Vue 组件文件统一使用 PascalCase（大驼峰），例如
  `MkDropdownMenu.vue`、`LayoutBatchFooter.vue`，与组件名及导入名保持一致。
  Markdown 编辑器、CodeMirror 和 Logo 按下文的专用入口使用。
- Props、Emits、Slots 保持类型化。类型归属遵循 [API_README.md](../api/API_README.md)，
  API 与组件共用类型从 `@/api/types` 导入。
- 样式默认 `scoped`；组件专属样式留在组件目录，应用级规则放在 `src/styles`。
- 今后新增 Card、`div` 等展示组件或布局元素的循环时，统一使用外层
  `<template v-for="..." :key="...">` 承载循环与唯一键，内部实际标签保留样式、Props、
  事件及内容，避免将循环指令与展示属性混写。此规则适用于页面、公共组件、对话面板、
  布局和工作流画布；已有循环暂不批量改写。
- 不编写 `aria-label`；按钮前添加简短中文用途注释，已有注释不重复添加。
- `<el-button>` 和原生 `<button>` 不设置 `title` 属性，包括 `:title` / `v-bind:title` 动态绑定，避免引入额外的翻译文案。
  适用于页面、共享组件、对话面板和画布。
- `global` 不创建仅用于二次导出的聚合入口。
- `el-input-number` 设置 `controls-position="right"` 时，同时设置 `align="left"`。
- Tooltip、Popover、Popconfirm、Dropdown 的触发插槽只保留一个有实际布局盒的根节点；
  多个元素用 `span` 或 `div` 包裹，不使用 `template` 或 `display: contents` 代替。
- 名称、标题、标签及必填业务文本将 `whitespace: true` 与 `required` 写在同一条规则中，
  统一使用原有“请输入…”提示，不拆分空白校验规则或单独提示空白错误，保留原有 `trim()` 清理逻辑。
  数字、布尔、选择项、数组和允许空白的原始参数值不统一套用；自定义 `validator` 与内置
  必填、空白校验规则分开，避免覆盖内置校验。动态表单仅文本框、文本域的
  默认规则及构造器生成的必填规则启用该检查，密码和服务端显式校验协议保持原有行为。
- 业务弹窗的生命周期按实际挂载方式处理，不在 `open()` 与 `closed` 两端重复重置：
  - 保留业务组件实例时，默认值在声明处初始化，关闭动画结束的 `closed` 统一清理表单、编辑 ID、
    校验和临时状态；`open()` 只回填本次数据、恢复业务缓存、发起必要查询并显示弹窗。
  - 所有调用方均在 `closed` 后卸载整个业务组件时，局部状态由下次挂载重新初始化，`closed` 只通知
    父级卸载；计时器、订阅、流式请求等资源释放仍需保留。
  - 同时存在常驻和按需挂载调用方时，按常驻组件保留关闭清理；`MkDialog` 的 `destroyOnClose`
    只销毁内部内容，不等于销毁外层业务组件，不能据此删除外层状态重置。
  - `close()` 只发起关闭，表单清理放在 `closed`，避免关闭动画中内容跳变；依赖本次参数的默认值、
    编辑快照、动态字段及每次打开必须重新查询的数据仍在 `open()` 初始化。
    父级负责校验或请求时，子组件提交数据后由父级成功调用 `close()`，失败保持打开。
- 仅登录表单及 `MkQuickCreate` 行内快捷创建支持回车提交；其他业务表单使用 `@submit.prevent`，保存、添加由按钮触发。
  自定义 `submit` 事件不等于原生表单提交。

## 全局 UI 组件

### MkHorizontalScroll

位于 `global/mk-horizontal-scroll/index.vue`。默认插槽横向排列、间距 8px，固定宽度子项使用 `shrink-0`。
左右箭头仅在对应方向可滚动时显示，点击滚动可视宽度的 80%；使用 el-scrollbar，保留触控板／触屏滚动。
内容及容器尺寸变化自动更新，外部间距由调用方设置。

### MkAudio、MkVideo

位于 `global/mk-media-preview/`，公开 `MkAudio`、`MkVideo`，不使用内部 `MkMediaPreview`。
必填 `src`、`name`，默认插槽放触发内容；空地址不打开。点击、Enter 或空格打开原生播放器遮罩，
关闭按钮、遮罩和 Esc 关闭；尝试自动播放，浏览器限制时手动播放。
预览 Teleport 到 body，管理遮罩层级、滚动锁定、焦点约束和返回；地址变化或卸载清理播放器。
Object URL 由调用方创建和释放，组件不管理其生命周期。

### MkTooltip

普通提示统一使用 `MkTooltip`，业务代码不直接使用 `el-tooltip`。默认悬停 300ms 后显示，
延迟由 `global/mk-tooltip/constants.ts` 的 `TOOLTIP_SHOW_DELAY` 维护；提前移开时由 Element Plus 取消显示。
项目中所有显式 `show-after` / `showAfter` 配置（包括 Popover）统一引用 `TOOLTIP_SHOW_DELAY`，不写死延迟数值。
`MkTooltip` 的 `showAfter` 默认值使用该常量；其他 Tooltip 属性、事件（包括 `update:visible`）通过 `$attrs` 透传，
支持默认触发插槽和 `content` 插槽，保持原有关闭延迟及可移入行为。
显式控制 `visible` 时，显示时机由调用方负责，`showAfter` 不参与受控显示。
Admin、Chat 共用的 `App.vue` 通过 Config Provider 的 `table.tooltipOptions` 为表格溢出提示
配置同一延迟，不额外开启溢出提示。原生 `title`、未显式配置延迟的浮层、下拉菜单及图表提示保持各自行为。

### MdEditor、MdEditorMagnify、MdPreview

位于 `global/markdown-editor/`，底层 Props、事件通过 `$attrs` 透传；默认语言读取当前应用的 Vue I18n 全局实例，
不直接依赖 Admin 或 Chat Store。语言切换只更新 language 属性，不重建编辑器或改写正文；
language 属性可显式覆盖；繁体 zh-Hant 映射为 zh-TW，外置语言缺少编辑器语言包时回退默认语言。

- `MdEditor` 默认关闭 Prettier，提供 `defFooters` 插槽。
- `MdEditorMagnify` 接收字符串 `v-model` 和 `title`，弹窗确认后回写并触发 `submitDialog`；
  关闭丢弃草稿。通过 `useFormItem()` 触发外层 `change` / `blur` 校验，
  `:validate-event="false"` 可关闭；这一能力不适用于普通 `MdEditor` 或 `MdPreview`。
- `MdPreview` 默认关闭代码折叠，用 `model-value` 传入只读内容。

Markdown 启用原始 HTML 解析，并通过 XSS 插件及编辑器、预览固定绑定的 DOMPurify 清洗最终
HTML；调用方不能通过 `sanitize` 属性替换清洗规则。保留上标引用、视频、SVG 与 MathML，
移除脚本、事件属性、普通 iframe 及表单容器；媒体地址仅允许 HTTP(S)、相对地址与 Blob URL，
禁止自动播放，`preload` 限制为 `none` 或 `metadata`。独立 HTML 内容项的沙箱不受此配置影响。

Admin、Chat 入口调用 `configureMarkdownEditor()` 配置本地高亮、KaTeX、Mermaid、ECharts、
图片裁剪、全屏和 Prettier，避免运行时加载 CDN；图标随依赖打包，不维护旧图标脚本。
共享样式在 `md-editor.scss`，由 `config.ts` 引入；编辑器覆盖限定在 `mk-markdown-editor`，
挂载到 body 的上标浮层使用独立的 `markdown-sup-popover`。
编辑边框复用 Element Plus Input 的悬浮、焦点变量，只读与禁用不触发；滚动条保留编辑器原有
滚动节点，使用 Element Plus Scrollbar 变量和 6px 宽度，不额外隐藏轨道。

### MkCollapse

`trigger` 默认 `header`，点击标题区域切换；设置为 `indicator` 时，仅点击箭头按钮切换，
标题文字和空白区域不触发。箭头按钮支持键盘操作。

标题折叠区，`title` 或 `label` 插槽提供标题，默认插槽提供内容。
`defaultExpanded` 默认 `true`，仅设置初始状态；展开状态通过 `v-model:expanded` 同步。
`indicatorPosition` 默认 `before`，可设为 `after`；`triggerClass`、`triggerStyle` 调整触发区。
默认前置使用 14px 三角图标，后置使用 16px `icon_down_outlined`，保留各自展开时的旋转方式。
需要定制时使用 `indicator` 插槽，通过 `{ expanded }` 获取展开状态；图标、尺寸、颜色及旋转由
调用方设置。插槽仍位于组件的切换按钮内，不需要再绑定点击事件。标题悬停联动可通过
`triggerClass="group"` 配合图标的 `group-hover:` 类实现，label 可独立设置颜色。
内容使用 `v-show`，收起时保留内部组件及表单状态。

### MkEmpty

基于 `el-empty`。`type="default"` 显示“暂无数据”，搜索无匹配使用 `type="search"`。
缺省文案读取当前应用的 common.empty，随语言响应式更新。
`description`、`image`、`image-size` 可覆盖默认值，其他属性及默认、`image`、`description` 插槽透传；
调用方提供的文案与插槽原样保留。

### MkDialog

Dialog 和 Drawer 的 `show-close` 不根据 loading 或提交状态动态判断，默认保留关闭按钮；
业务需要固定隐藏关闭按钮时，可继续使用 `:show-close="false"`。

布尔 `v-model` 控制显示，默认宽度 `600`、水平垂直居中（`align-center`）、挂载到 body、显示关闭按钮、关闭后销毁，
禁止点击遮罩和 Escape 关闭。调用方可通过 `:align-center="false"` 关闭垂直居中。
其余 Dialog 属性、事件通过 `$attrs` 透传。
提供默认、`header`、`subtitle`、`footer` 插槽；`subtitle` 不替代标题，`header` 透出原生关闭与标题参数。
内容由 `el-scrollbar` 包裹，容器为 `px-6 dialog-content`，通过 `contentClass` 调整；
最大高度由全局 Dialog 样式控制。

外壳首次打开才挂载，默认在 `closed` 后卸载。`:destroy-on-close="false"` 可保留首次打开后的实例。
调用方不要用 `v-if="visible"` 提前卸载，避免跳过关闭动画和清理。

### MkDrawer

布尔 `v-model` 控制显示，默认宽度 `700`、挂载到 body、显示关闭按钮、关闭后销毁内容，
禁止点击遮罩和 Escape 关闭；原生属性、事件通过 `$attrs` 覆盖或透传。
小于 `md` 断点（48rem，默认 768px）时，抽屉宽高均为 `100%`，优先于调用方传入的 `size`；
横向和纵向抽屉均全屏展示，桌面端仍使用默认或传入的尺寸。
提供默认、`header`、`footer` 插槽，内容使用 `el-scrollbar` 和 `p-6`，可用 `contentClass` 调整。
全高内容可传 `content-class="h-full p-0"` 并复用 `MkViewLayout`。
Drawer 没有 `MkDialog` 的外壳挂载控制；需要按需挂载时，由业务在 `closed` 后卸载。

### MkComplexSearch

`fields` 使用 `OptionItem<string>`，附加 `multiple`、`remoteMethod`。
文本输入占位使用 `common.placeholders.searchBy`，将当前字段标签作为 `{label}` 传入；选择占位使用 `common.placeholders.select`。语言或搜索字段切换时更新占位，语言切换不清空搜索字段或条件，调用方的字段和选项标签原样展示。
有 `options` 时渲染选择器，否则渲染文本输入；`remoteMethod(query)` 由调用方更新选项，组件管理加载状态。
`change` 返回 `{ [field]: value }`，多选返回数组；清空返回 `undefined`，切换字段仅在原条件非空时通知清空。
组合外观复用 [连体表单控件样式](../styles/STYLE_README.md#连体表单控件)，字段和条件控件的默认宽度
分别为 104px、200px；搜索状态、远程加载和切换字段清空逻辑由组件管理。

### MkDropdown、MkDropdownMenu、MkDropdownItem

`MkDropdown` 默认 `persistent: false`，透传 Dropdown 属性、事件，公开 `handleOpen()`、`handleClose()`。
开启 `persistent` 时仍延迟到首次展开才挂载菜单内容，之后收起保留 Action 及其业务浮层，直到所属
组件卸载；未打开过的菜单不提前挂载。状态由组件内部维护，外部 `visible-change` 事件继续正常触发。
已打开过的多个菜单会分别保留；Dialog、Drawer 仍应点击时挂载并在 `closed` 后卸载。
`dropdown` 插槽内组合 `MkDropdownMenu`、`MkDropdownItem`，不在业务中重复组装底层组件。
菜单项通过 `icon` Prop 传 Element Plus 图标，或使用 `icon` 插槽；`selectable` 预留勾选位，
`selected` 控制选中。`disabled` 禁用菜单项，左侧图标及选中勾使用 N400。触发器遵循单根节点规则。

`hide-when-empty` 默认关闭。开启后检查 `dropdown` 插槽，展开标准 `MkDropdownMenu` 的默认插槽
和 Fragment，忽略注释、空白文本；没有有效 VNode 时不渲染下拉入口，不改变 `persistent`。
业务 Action 的组件 VNode 视为有效内容，不检查其内部的 `v-if`。此能力用于文档批量 More，
表格和卡片 More 保持原有的默认插槽判断。

### MkViewLayout

满高页面布局，`loading` 覆盖整个根节点。`title` 默认读取路由标题，传空字符串隐藏；
提供 `aside` 插槽时才渲染侧栏，`collapsible` 开启内部折叠，`top` 放左右区域上方的内容。

- `resizable` 默认 `false`，显式开启后可拖动侧栏右边界；`minLeftWidth` 默认使用主题展开宽度（240px），
  `maxLeftWidth` 默认 400px，单位为 px。折叠后展开保留本次宽度，关闭开关恢复主题宽度；不持久化。
  工作空间智能体、知识库、工具和模型资源列表显式开启，其他调用方按需配置。
- `aside` 插槽提供 `title`、`Header`；默认插槽提供 `title`、`Header`、`Footer`。
- 未显式渲染 `Header` 时自动显示标题；`Header`、`Footer` 固定，正文由内置 `el-scrollbar` 滚动。
  不重复包裹整个主内容区，局部树、Tabs 等可独立滚动。
- `scroll` 返回 `{ scrollTop, scrollLeft }`；公开 `setScrollTop()`、`getScrollContainer()`。
- 主区水平留白为 24px，滚动容器抵消外层留白后补回内容间距，滚动条贴右边缘。
- `Footer` 无批量插槽时显示普通底栏；提供 `footer-batch-actions` 后复用批量底栏，
  用 `v-model:batch-selection` 绑定唯一值数组，`batch-values` 传当前列表全部值。
  插槽提供 `batchSelection`；取消清空选择并触发 `batch-cancel`。

### MkIcon

`name` 接收完整 SVG Symbol ID，`icon` 接收显式导入的 Element Plus 图标，二选一；
均未提供时显示 `icon-404`。`size` 默认 16，支持 `color`；`gradient` 仅用于 Symbol 主题渐变。
不直接使用 Unicode、Font Class 或裸 `<svg><use>`。`src/assets/iconfont.js` 仅整体替换，
Symbol ID 变化时同步引用。

资源图标使用 `ApplicationIcon`、`KnowledgeIcon`、`ToolIcon`、`TriggerIcon`。
智能体无自定义图标时回退默认图标；知识库兼容数字和字符串类型，通过 `KNOWLEDGE_TYPE_MAP`
映射，未知类型回退默认。触发器 `SCHEDULED` 使用定时图标，其他类型使用事件图标。

`LoadingIcon` 位于 `global/mk-icon/LoadingIcon.vue`，模板中自动注册，显示透明背景的持续加载图标。
`size` 默认 `24`，同步设置容器宽高及
`--el-loading-spinner-size`。数字按 px 处理，字符串需携带 CSS 单位，例如
`<LoadingIcon :size="24" />` 或 `<LoadingIcon size="2rem" />`。

`VoiceWaveIcon` 位于 `global/mk-icon/VoiceWaveIcon.vue`，模板中自动注册，使用纯 CSS 持续循环播放
五根音柱的缩放动画，不依赖录音或播放状态。`size` 默认 `24`，数字按 px 处理，字符串需携带
CSS 单位；`color` 默认继承文字颜色，也可通过 `text-primary` 设置主题色，例如
`<VoiceWaveIcon :size="24" class="text-primary" />`。系统启用减少动态效果时显示静态音柱。

### MkInfiniteScroll

分页列表的滚动触底加载组件，使用 `IntersectionObserver` 监听组件所在滚动区域的底部，不依赖
Element Plus 的 `v-infinite-scroll`。组件通过 `v-model` 管理已经加载的列表数据，通过 `load`
传入按页请求方法，并在内部管理页码、首次加载、数据追加、加载状态、结束状态和过期请求。请求
方法接收 `{ currentPage, pageSize }`，返回包含 `records`、`current`、`size` 和 `total` 的分页结果。
每页数量通过 `pageSize` 配置。组件挂载后自动加载第一页；每页成功加载非空数据后，等待 DOM
更新并重新观察底部哨兵，仍在可视预加载区域内时串行加载下一页，直到哨兵离开或数据加载完毕。
请求失败、空页或响应页码不匹配时不自动续载，避免循环请求；卸载时使未完成请求失效。
查询条件变化时通过组件暴露的 `reset()` 重新加载。
首次加载或 `reset()` 请求第一页时，组件只显示加载状态；第一页完成且列表为空后才渲染 `empty`
插槽，避免请求过程中短暂显示空状态。已有数据时继续渲染默认插槽，并在触底请求期间保留列表。

### MkListItem

统一列表行、选中态及悬浮操作区。仅自定义内容时传 `active` 并监听 `click` 即可。
数据驱动时传 `row`，`labelField` 默认 `name`，`index` 默认 0；默认插槽提供 `{ row, index, active }`。
`action`、`action-dropdown` 提供 `{ row, index }`，有可渲染下拉项时优先下拉，否则显示普通操作。
下拉插槽直接放 `MkDropdownItem`，组件提供 More 触发器并隔离行点击；空菜单不显示入口。
操作区在选中时常显，未选中时悬停或内部聚焦显示。

### MkSearchInput

默认搜索图标，placeholder 读取 `common.placeholders.search` 并跟随界面语言；显式传入的 placeholder（包括空字符串）优先。
固定支持清空。`v-model`、其他 Input 属性和事件透传；
`prefix` 可覆盖图标，`prepend`、`append`、`suffix` 插槽可用。

### MkSlider

全局滑块组件，组合 `el-slider` 和 `el-input-number`，默认显示数值输入框，控制按钮固定在
右侧，输入内容左对齐。输入框的 `controls` 固定为 `true`，始终显示加减按钮；
`show-input-controls` 不作为组件配置使用，调用方无需传入，传入也不会改变按钮显隐。
其余 Element Plus Slider Props 和 `update:modelValue`、`input`、`change` 事件保持可用；
`class`、`style` 作用于外层布局。通过 `:show-input="false"` 隐藏输入框。
`range` 或 `step="mark"` 模式不显示
单值输入框；垂直模式下输入框位于滑块下方。输入框与滑块共用范围、步长、禁用状态，
输入框清空并提交后回退到最小值，表单变更校验由滑块统一触发。

### MkStatusLabel

提供 `success`、`failure`、`loading`、`disabled`、`custom` 五种图标类型，通过 `type + label` 展示业务状态。
组件不依赖 API 状态枚举或业务文案；业务方维护状态与 `{ type, label, icon? }` 的映射。
`StatusLabelType`、`StatusLabelOptions` 从 `global/mk-status-label/types.ts` 导入。
传入 `type` 时使用该类型和外部 `label`，优先于布尔模式，不回退到启用／禁用文案。

未传 `type` 时保留 `active` 便捷模式，默认文案读取 `common.status.enabled` / `common.status.disabled` 并跟随界面语言；
`activeText`、`inactiveText` 可修改文案，包括传入空字符串。
`icon` 接收完整 SVG Symbol ID，在两种模式下均优先替换图标，包括加载图标；不改变状态文案及禁用状态的灰色样式。
未传 `icon` 时，成功使用 `icon_succeed_colorful`，失败使用 `icon_close_colorful`，加载使用 `LoadingIcon`，
禁用使用 `icon_ban_filled`。仅替换未激活图标时，由调用方按 `active` 条件传入 `icon`。
`type="custom"` 使用外部 `label` 与 `icon`，不附加状态颜色，保留图标自带颜色或继承文字颜色；未传 `icon` 时仅显示文案。
接口使用 type／label，未知业务状态由调用方显示原始文案，不伪装成成功或禁用状态。

### MkTable

标准表格组件，组合 Element Plus Table、可选分页、列宽拖拽和批量选择操作栏。`data` 和
`paginationConfig` 由组件接收，其余 Table 属性和事件通过 `$attrs` 传入，列继续使用
`el-table-column`。

`row-click(row, column, event)` 由组件统一转发，保持 Element Plus 的参数。
与 `MkEditName` 配合时，组件在按下阶段识别当前表格内正在编辑的名称输入框；
点击空白使名称失焦保存的同一次点击不发出 `row-click`，下一次正常点击继续转发。
不阻止失焦、勾选和按钮交互，业务页面无需绑定 `pointerdown` 或维护编辑判断。

`body-prepend` 在表头下、数据行前插入独立操作区，仅支持默认的 table-layout="fixed"。
操作区固定在表头下，纵横滚动时保持位置与可视宽度；内容、表单展开和错误提示自然占位，
不设固定高度、不向 data 填占位记录，也不影响选择、排序、分页总数或空态。
表单状态、请求和成功后的刷新由调用方管理，MkTable 不内置业务创建逻辑。

`MkQuickCreate` 位于 `global/mk-table/MkQuickCreate.vue`，自动注册，供 `body-prepend` 插槽组合。
组件只提供行内快速创建交互，不依赖文档 API 或业务 ID。点击创建只发出 `create(name)` 事件，
由页面管理请求、`loading`、成功提示及列表刷新；成功后通过组件 ref 调用 `close()` 清空并收起，失败保留输入。
`text` 默认为“快速创建”，`placeholder` 默认为“请输入名称”，`maxlength` 默认为 256。
默认文字及创建、取消按钮读取 `common` 语言包，随界面语言更新；传入的 `text` 和 `placeholder` 原样展示，包括空字符串。
组件不使用 Form 或表单校验；空名称、纯空白及提交期间禁用创建按钮，提交前 trim。
输入框按 Enter 触发同一创建流程，输入法选词时不提交。
Esc 或取消清理草稿；`loading` 默认为 false，为 true 时禁止创建和取消。组件不等待 Promise，不自动收起。

`paginationConfig` 包含 `currentPage`、`pageSize`、`total` 和可选 `pageSizes`；不传则隐藏分页器，
`pageSizes` 默认 `[10, 20, 50, 100]`。

使用 `v-model:pagination-config` 接收页码和每页数量变化，也可以监听 `current-change` 和
`size-change`。切换每页数量时，组件会同时将 `currentPage` 重置为 `1`，页面只需在
`size-change` 中重新加载数据，不要重复修改页码。

`maxTableHeight` 表示窗口中除表格外需要扣除的高度，默认为 `250`；组件会在窗口尺寸变化时
重新计算 `max-height`。传入 `resizable` 后启用列宽拖拽，并隐藏为拖拽借用的原生边框视觉。
右侧固定列（`fixed="right"`，用于操作栏）统一禁止拖拽调整宽度，其他列保留原有配置。
表格最右侧外边界统一禁止拖拽，即使最后一列不是固定操作列也不开放该边界。
仅开启 `resizable` 时，表头保持单行，拖拽下限按当前标题文字、排序／筛选图标、间距及内边距
计算；拖拽线与最终列宽均不能小于该宽度，原生 `header-dragend` 继续透传。
`resizable` 采用白名单式启用：只有需求明确指定的页面级表格才能开启；未明确指定的表格，以及
Dialog、Drawer、Popover、嵌套区域等其他大、小表格均禁止开启。

传入 `size="small"` 时，组件会为内部 `el-table` 添加 `small` class；组件仅提供该样式钩子，
不内置对应样式。

行拖拽排序通过 `sortable` 按需开启，开启后可从整行任意位置开始拖动，不添加独立的排序图标列。
使用 `v-model:data` 接收新顺序；也可使用 `:data` 和 `@update:data` 自行写回。
`row-key` 支持字段路径或函数，默认为 `id`，排序要求每行键值唯一且
为字符串或数字。

`row-sort-change` 在实际行顺序变化后返回 `{ oldIndex, newIndex, data }`，不要在回调里再次移动数组。
`sort-change` 通过 `$attrs` 透传 Element Plus 原生表头排序参数 `{ column, prop, order }`。
列只需声明 `sortable`，MkTable 在渲染列时统一转换为 `sortable="custom"`，不执行当前页排序；
支持 Fragment、条件／循环列和原生分组列，保留列的插槽、键与引用。页面通过 `toOrderBy` 转换请求字段。
该约定独立于列宽拖拽开关 `resizable`，未开启排序的列保持原样。
分页场景只调整当前传入页的数据，索引从 `0` 开始；跨页位置、接口保存和失败回滚由业务负责。
有活动列排序、表头筛选、展开行或树形数据时暂停拖拽，避免显示行与数据索引不一致。
虚拟表格、跨页和跨列表拖拽不属于该接口。排序工具不会深拷贝普通表格的行对象；工作流使用方应在
数据写回边界自行 `cloneDeep`，保持 LogicFlow 的可观察树约束。

`MkTableFilter` 的公开入口为 `global/mk-table/mk-table-filter/index.vue`，不直接引用内部模式组件。
页面只维护生效条件、业务选项和查询映射，草稿、显隐、提交及重置由组件负责。
内置“全部”、搜索占位、重置与确认按钮使用 `common` 语言包；搜索空状态复用 `MkEmpty` 的默认译文，业务选项和插槽内容由调用方提供。

表头筛选使用 `MkTableFilter`，`label` 设置表头文案，必填 `v-model` 保存已生效的条件。
`mode` 支持以下模式，默认 `multiple`；调用时显式填写 `mode`，便于区分筛选方式：

| 模式       | options / v-model                                         | 生效方式                                                    |
| ---------- | --------------------------------------------------------- | ----------------------------------------------------------- |
| `multiple` | `TableFilterOption[]` / 字符串、数字或布尔值数组          | 打开时复制草稿，确定后提交；重置提交 `[]`；点击外部丢弃草稿 |
| `single`   | `TableFilterOption[]` / 字符串、数字或布尔值，加 `null`   | 点击立即提交并关闭；“全部”提交 `null`                       |
| `cascader` | Element Plus `CascaderOption[]` / 由 `cascaderProps` 决定 | 勾选立即提交；多选保持打开，单选提交后关闭                  |
| `custom`   | 不传 options / 自定义对象                                 | 打开时深拷贝草稿，确定后提交；重置提交 `resetValue`         |

`TableFilterOption` 位于 `global/mk-table/mk-table-filter/types.ts`，包含 `label`、`value` 和可选
`disabled`；扁平选项不使用空字符串作为业务值。`false`、`0` 都是有效筛选条件，正确高亮筛选图标。
多选“全部”只操作可用选项，保留已选禁用项；无草稿选择时仍通过“重置”清空。
过长的扁平选项文案省略，悬停查看完整文案。

多选模式可通过 `filterable` 开启选项搜索，默认关闭，其他模式不受影响。搜索按 `label` 在前端
进行不区分大小写的包含匹配，忽略关键词首尾空格，不请求接口、不提交筛选条件。
搜索框固定在滚动区上方，每次打开清空关键词并回填已生效的勾选；无匹配时展示空状态。
搜索开启后，“全部”仅操作当前匹配的可用选项，保留隐藏的勾选项和已选禁用项；
确定提交完整草稿，重置清空所有勾选，页面的后台查询参数保持原有约定。

级联默认配置为 `{ multiple: true, checkStrictly: true, emitPath: false, showPrefix: false }`，与 v2 文档标签筛选一致：
父子节点独立选择，隐藏节点前的选择框。静态多选时，组件保留面板的原始勾选，
对外将父组递归展开为可用叶子并去重；页面直接使用回写值。
单选、父子联动和懒加载沿用原生返回值；`emitPath: true` 时返回对应叶子的完整路径。
外部模型变更同步面板；自身提交后的模型回写保留原始父组勾选，关闭再打开也保持。
通过 `cascaderProps` 覆盖字段映射、单多选、路径输出及懒加载等原生配置。
级联多选重置为 `[]`，单选重置为 `null`；单选模型需声明可空类型。
`width` 可覆盖弹层宽度，扁平模式默认 192px，级联默认自适应，自定义模式默认 240px。

自定义模式通过默认作用域插槽接收 `{ value }`，`value` 是可编辑的独立对象草稿，字段类型跟随
`v-model` 推断；页面用 `v-model="value.xxx"` 绑定输入，不直接修改页面已生效的筛选。
`resetValue` 传入完整的默认对象，未传时回退 `{}`；固定表单字段应显式传入，避免重置后缺失字段。
重置和确定都关闭浮层、回写模型并触发 `change`；点击外部关闭不提交，再次打开按当前模型回填。
草稿、提交值和默认值之间使用 Lodash 深拷贝隔离，图标按已生效对象是否与 `resetValue` 深度相等决定高亮。
自定义内容使用内置滚动区、浮层状态和重置／确定按钮。

`change(value)` 在写回模型后触发，类型跟随模型；`open` 在每次打开时触发，供页面加载选项。
组件不请求业务接口、不转换查询参数。文档文件状态用唯一选项值映射为 `status` 和 `task_type`，
映射和分页重置由页面负责，切换条件时一起更新这两个参数，避免残留任务类型。

表格操作列需要 More 菜单时使用 `MkTableMoreDropdown`。组件统一提供点击型、右下定位的 More
按钮以及 `MkDropdownMenu`，默认插槽中直接放置 `MkDropdownItem`；插槽为空，或其中的条件菜单项
均未渲染时，不显示 More 触发器。其他 Dropdown 属性和事件通过 `$attrs` 传入，菜单容器样式通过
`menu-class` 设置。默认启用 `persistent`，复用 `MkDropdown` 的首次展开后保留机制，避免收起菜单
销毁 Action 中打开的 Dialog 或 Drawer；无需页面自行监听 `visible-change`。纯操作菜单可显式
传入 `:persistent="false"`，收起后释放菜单内容。

包含 `type="selection"` 的选择列时，选择数据会显示页面底部操作栏。批量按钮放入
`footer-batch-actions` 插槽，当前选择通过 `selection-change` 返回。组件暴露 `tableRef` 和
`clearSelection()`。操作栏与 `MkViewLayout` 复用 `LayoutBatchFooter`，统一全选、半选、数量和
取消行为；它在主内容滚动区域内吸附于页面底部，不随表格内容滚出可视区域。
选中行按实际选择状态统一高亮，包括合并后没有复选框的行和固定列；业务传入的
`row-class-name` 字符串或函数会与内部选中行 class 合并。
分页表格暂不支持跨页勾选，翻页或切换每页条数时统一清空选择。
有轮询刷新的表格选择列配置 `reserve-selection`，按 `row-key` 保留同一页刷新后的勾选；
其他分页表格不配置该属性，不自行实现轮询选择恢复。
非分页表格不受此限制，可按数据刷新、搜索和懒加载需求保留选择。

`selectionGroupKey` 可按需开启同组选择，接受字段路径或返回字符串／数字的函数；不传时保持
原生逐行选择。点击复选框时，同步当前 `data` 中同组记录的选中或取消状态，遵守选择列的
`selectable` 禁用规则；分组值为 null、undefined 或非字符串／数字时，该行保持独立选择。
联动完成后只通过 `selection-change` 通知一次最终结果，底栏仍按实际选中行数统计，不按组计数。
`rowKey` 仍须唯一，不能用重复的分组字段替代；`span-method` 只控制展示合并，不自动开启联动。
该能力用于平面分组表格，不与树形／懒加载选择混用，不主动加载或联动未传入的跨页记录。
原生 `select` 事件仍透传；业务批量操作使用 `selection-change` 的最终结果。
搜索、分页、切换业务对象后的清理以及提交 ID 的业务去重由页面负责。

### MkAction

`global/mk-table/MkAction.vue` 统一单个操作的两种外观，通过 `display="menu"`（默认）或
`display="button"` 显式选择菜单项或带 Tooltip 的图标按钮，不注入或推断展示上下文。
接收 `label`、SVG Symbol 名称 `icon`、`disabled`、`divided`，发出 `click` 并阻止点击冒泡。
`size` 控制两种模式的图标尺寸，沿用 `MkIcon` 的数字或字符串类型，默认 16；例如 `:size="18"`。
`divided` 仅用于菜单模式。页面自行组合外露操作与 `MkTableMoreDropdown`，不自动分配位置。
`type` 沿用 Element Plus Button 类型，仅用于按钮模式，默认 `primary`；传入空字符串使用默认按钮配色。

### MkTagGroup

始终渲染首个标签，更多标签折叠为 `+N`，悬浮展示剩余内容。
`tags` 接收字符串或对象。字符串原样展示，对象通过 `formatLabel` 获取展示文字，未传 `formatLabel` 时跳过对象。
首个标签、悬停标题和折叠浮层共用格式化后的文字，格式化读取的响应式文案随界面语言更新。
`tags` 默认空数组，空数组仍会渲染空标签；无需占位时由调用方控制显隐。
`popoverDisabled` 只禁用浮层，不改变折叠结果。
`type` 沿用 Element Plus Tag 的类型，默认 `info`，仅配置首个标签；`+N` 和浮层内标签保持 `info`。
`size` 沿用 Element Plus Tag 的尺寸类型，统一作用于首个标签、`+N` 和浮层内标签；
传入 `size="small"` 显示小尺寸标签，不传时沿用 Element Plus 的默认尺寸继承行为。

### MkResourceCard

默认创建信息中的“创建于”复用 common.labels.createdOn；标题、创建者与 subtitle 插槽内容保持调用方原值。
等高资源卡片，`title` 必填，`nick_name`、`create_time` 提供创建信息；
`icon`、`title`（透出 `{ title }`）、`subtitle`、`tag` 插槽可覆盖头部，默认插槽放详情。
`footer` 提供常驻内容及 `Action`、`ActionDropdown`：前者是悬浮/焦点操作容器，后者包裹 More 菜单，
内部直接放 `MkDropdownItem`，空菜单隐藏入口。仅需要开关或按钮时使用 `Action` 即可。
无有效 `footer` 内容时不渲染底栏，默认内容区不额外保留底部间距；有底栏时保留 16px 分隔。
`ActionDropdown` 固定 `persistent`，复用 `MkDropdown` 的首次展开后保留机制，不在卡片列表初始化时
提前挂载菜单内容；其管理的业务浮层应打开时挂载、`closed` 后卸载。

`selectable` 开启卡片选择，`selected` Prop 控制选中，`selected` 事件返回新状态。
点击卡片或复选框切换，`Action` 在选择模式下不渲染；页面负责选择集合、批量操作和特殊内容显隐。
`disabled` 只控制指针和阴影，不阻止点击或选择；需要禁用交互时由使用方处理。

### MkFormList

用于多个业务字段组成的动态表单行，负责重复行布局、添加、删除和可选排序，不管理业务字段、校验规则或
选项请求。通过 `v-model` 传入行数据，`defaultItem` 创建新行，`minRows` 默认值为 `1`，控制删除时保留的最小行数；
允许删除到空列表时传入 `:min-rows="0"`。组件不会自动补齐初始行。默认插槽
提供 `item`、`index`，业务组件在插槽中继续声明
`el-form-item`、字段路径和校验规则。

`addText` 设置添加按钮文案，未传时读取 `common.actions.add` 并跟随界面语言，显式空字符串保留。
`showAddButton` 默认为 `true`；添加入口由业务布局单独提供时传入
`:show-add-button="false"`。`firstRowHasLabel` 默认为 `true`：第一行删除按钮使用 `mt-8`，后续行
使用 `mt-0.5`；并列表单项没有 label 时传入 `:firstRowHasLabel="false"`。删除成功后通过
`remove(item, index)` 返回被删除的行数据和原索引，业务组件可处理关联状态，不需要再次修改列表。
增删时使用 Lodash `cloneDeep` 回写独立的行数据，新增行也独立克隆 `defaultItem`，避免共享嵌套
引用及重复挂载 LogicFlow 的 MobX 可观察对象。调用方应使用业务 ID 识别行，不依赖对象引用保持不变。

表单行排序通过 `sortable` 开启，同时必须提供稳定且唯一的 `item-key`（字段名或取键函数）。
组件自带拖拽手柄，添加按钮位于排序容器之外，不需要业务再包拖拽指令或放置手柄。
不足两行或键值无效时禁用拖拽。排序与增删一样深拷贝写回，
`sort-change` 返回 `{ oldIndex, newIndex, data }`。校验规则和字段路径继续由默认插槽提供。

新行包含业务 ID 时，`default-item` 应传工厂函数，在每次点击添加时生成新 ID；普通无 ID 数据
仍可传默认对象。

### MkDateRange

位于 `global/mk-date-range/index.vue`，模板中直接使用；事件类型 `MkDateRangeValue` 从
`@/components/global/mk-date-range/types` 显式导入。

组合日期预设下拉框和自定义日期区间选择器。默认显示“过去 7 天”，仅在用户修改筛选条件时通过
`change` 返回 `{ startTime, endTime }`；组件挂载时不主动触发 `change`。预设日期的 `endTime` 为
当前日期（`YYYY-MM-DD`）；自定义日期缺少结束日期时同样使用当前日期，清空时开始日期为空。组件不绑定具体接口字段，使用方负责初始化
默认查询参数，并将筛选结果映射为业务查询参数。
`defaultValue` 接收 `{ startTime, endTime }`，仅在挂载时回填：匹配预设范围时选中对应预设，
否则显示自定义日期。切换到自定义时保留当前范围，不立即触发查询，选定日期后触发 `change`。
预设标签和日期占位读取 `common.dateRange`；语言切换只更新文案，不重置选中范围或触发查询。

### MkSearchList

位于 `global/mk-search-list/index.vue`，模板中直接使用，放在有明确高度的纵向 Flex 容器中。
`v-model` 为搜索词；`data` 传全量数组，默认按 `name` 忽略大小写与首尾空格过滤，以 `id` 识别行。
`props.label` / `props.value` 可映射字段，唯一值不能重复。`defaultActive` 设置选中值，后续变更也会同步。
设置 `remote` 后不做前端过滤，输入（含清空）停止 300ms 后触发 `search(keyword)`（去除首尾空格），由调用方请求并更新 `data`、管理 loading。
每批渲染 50 条，搜索或数据变化重置滚动位置；这是前端分批渲染，不替代接口分页。

默认插槽提供 `{ row, index, active }`。`action`、`action-dropdown` 的
参数与优先级沿用 `MkListItem`，下拉直接放 `MkDropdownItem`。`click(row, index)` 返回原始行。
`empty` 可自定义空态；无搜索词时优先展示 `emptyText`（包括空字符串），未传时读取 `common.empty.default`；
有搜索词时读取 `common.empty.search`。默认空态文案跟随界面语言。

### MkCardCheckbox

卡片式复选组件，位于 `global/mk-card-checkbox/index.vue`，模板中直接使用。
通过布尔 `v-model` 管理选中状态，`label` 必填并作为复选框的无障碍名称；`disabled` 禁止切换。
默认插槽放置图标、标题、描述等内容。卡片统一维护悬停阴影、选中边框及右侧复选框，
点击卡片或复选框均更新一次 `v-model` 并触发 `change(checked)`；复选框保留原生键盘操作。
插槽中的输入框、按钮等独立交互区域使用 `@click.stop`，避免操作时切换卡片。
其余卡片属性和样式通过 `$attrs` 透传到 `el-card`。
知识库、工具（含 Skills）、智能体选择弹窗，以及动态表单配置器的添加知识库列表统一使用
该组件。集合选择通过 `:model-value` 与 `@update:model-value` 接入原有业务选择逻辑，
保留筛选、跨目录选择和已选快照；不要同时监听 `change` 重复更新同一集合。

### MkEditName（行内编辑名称）

位于 `global/mk-edit-name/index.vue`，模板中直接使用。必填 `v-model` 保存已生效名称，
必填 `save(name): Promise<string>` 由调用方执行业务请求并返回最终保存的名称；失败必须 reject，
不可吞掉错误后当作成功返回。组件不调用业务 API，仅在保存成功后回写模型。

`disabled` 默认为 `false`，为 `true` 时保留名称与前缀展示，隐藏编辑按钮且不触发新保存。
编辑中切换为禁用时退出编辑、丢弃未提交草稿；已经发出的保存请求继续完成。

默认展示名称，`prefix` 插槽放文档等业务图标；长名称省略。悬停或内部获得焦点时
显示编辑按钮，点击后进入输入态并聚焦，光标放在名称末尾。Enter 或失焦保存，Esc 取消；输入法选词不提交。
编辑态仅使用 `el-input`，不包装 Form、FormItem 或错误 Tooltip。保存前清理首尾空格，
空名称或纯空白时阻止保存并通过 `MsgWarning` 提示“请输入名称”；`maxlength` 可限制长度，`validate(name)` 可返回
业务错误文案并通过消息提示，返回 `undefined` 表示通过。名称未变化直接退出，不请求。
名称占位使用 `common.name.placeholder`，空名称提示在保存时读取 `common.name.requiredMessage`。
保存期间输入框只读，失败保留草稿，接口错误由请求层提示，允许重新聚焦后修改、重试或取消。
名称展示区域保留父级点击行为，编辑按钮和输入区域阻止点击冒泡。
编辑期间根节点自动设置内部标记 `data-mk-edit-name-editing`，供 `MkTable` 识别编辑焦点；
退出编辑时移除，调用方无需传入标记或编辑状态。

通过表格列的默认插槽使用，行 key 为资源 ID；该列不启用 `show-overflow-tooltip`，避免编辑时叠加提示。单元格可用宽度控制组件宽度，业务图标在编辑态隐藏。

## 手动导入的共享 UI

### MkEditAvatar（修改头像）

手动导入 `@/components/mk-edit-avatar/index.vue`，不参与全局注册。字符串 `v-model` 为当前
自定义头像 URL，空字符串表示使用默认图标；默认图标通过插槽提供。
`size` 默认为 `32`（px），只设置 `referenceRef` 触发容器的宽高；弹层预览和上传区域固定为 80px。
`disabled` 默认为 `false`，直接传给 `el-popover` 控制禁用，不额外维护禁用状态监听。

必填默认插槽同时渲染触发区和默认头像预览，只透出 `{ icon }`。触发区传入当前头像
（空值转为 `undefined`）；默认预览始终传入 `icon: undefined`。两处容器通过样式让插槽的
直接子元素填满各自宽高，不向插槽传递 `size`，也不修改插槽组件的 Props。
调用方必须使用插槽的 `icon`，由 `PortalIcon`、`ToolIcon` 等资源组件自行展示默认图标，
不要在插槽内直接绑定外部头像值。
触发区由 `MkEditAvatar` 的 `span` 容器承载，统一处理悬停，插槽内只放展示内容。
门户编辑通过此插槽渲染 `PortalIcon`，并将头像绑定到 `portalForm.logo`。

悬停头像打开头像设置，打开后保持显示以便选择本地文件；取消、点击外部或弹层内按 Escape
关闭并丢弃草稿。选择新图片后确定，先将预览地址写入 `v-model`，再触发 `change(file)`；保留已有自定义
头像直接确定时不触发事件。恢复默认时先将 `v-model` 设为空，再触发 `change(null)`。
自定义图片支持 JPG、PNG、GIF，大小不超过 10MB；组件通过 `URL.createObjectURL` 创建预览，
统一释放不再被 `previewIcon` 或 `v-model` 使用的临时地址，卸载时释放剩余地址。
调用方不重复创建或释放预览地址；确认后即可通过插槽展示新头像，关闭弹层不会释放仍在显示的地址。
`blob:` 地址仅供当前组件存续期间预览，不能提交给后端作为持久图片地址。
组件只通过 `change(file)` 通知调用方，不请求接口，也不规定文件何时上传。
调用方按业务流程处理文件，通过 `v-model` 传入用于展示的头像地址。
头像设置、上传说明和图片校验读取 `upload.avatar`，按钮复用 `common.actions`；大小提示与校验使用同一上限。

### MkFilterableDropdown

带搜索过滤和滚动列表的下拉选择。组件不限制选项字段，默认使用 `label` 作为展示和搜索字段、
`value` 作为唯一值；数据结构不同时通过 `props.label` 和 `props.value` 映射，使用方式与
`MkSearchList` 一致。原始选项类型会贯穿 `options`、作用域插槽和 `select` 事件。
`emptyText` 未传时读取 `common.empty.search` 并跟随界面语言；显式传入的文案（包括空字符串）优先。
默认插槽接收 `selectedOption` 和 `text`，`option` 插槽接收
当前原始选项；选择后先更新 `v-model`，再通过 `select` 返回未经转换的原始选项。

### MkTagsEdit

手动导入 `@/components/mk-tags-edit/index.vue`，通过必填的 `string[]` 类型 `v-model`
编辑文件后缀。可选 `presetExtensions` 接收预设文件后缀数组，默认为空。
输入失焦或按回车时，组件内部去除首尾空格和一个前导点，并转为大写，空值不添加；
重复检查对预设后缀与当前列表应用相同规则，兼容已有的小写后缀，重复时提示“文件后缀已存在”。
已有数据不自动改写，新添加的后缀按上述格式保存。添加按钮、输入提示及重复提示读取 `upload.extension`。
组件内部维护输入框显隐与自动聚焦，根节点阻止点击冒泡；外部间距通过 `class` 设置。

### LogoFull、LogoIcon

`LogoFull` 展示带产品名称的完整 Logo，`LogoIcon` 展示不带产品名称的图形 Logo，使用时分别从
`@/components/mk-logo/LogoFull.vue` 和 `@/components/mk-logo/LogoIcon.vue` 显式导入。两个组件在
默认主题下展示内置蓝紫渐变 Logo，自定义主题下使用 Theme Store 中的当前主题色。`LogoFull`
还会优先展示 Theme Store 中配置的 `loginLogo`。两个组件都只接收可选的 `height`，其余主题与
Logo 数据统一从 Theme Store 获取。
`height` 通过 CSS 高度应用到所有图片和 SVG 分支，数字及纯数字字符串按 px 处理，也支持
`24px`、`2rem` 等 CSS 长度；例如 `:height="24"` 和 `height="24"` 均显示为 24px 高。

### MkEchart、MkLineChart

手动导入 `mk-echart/index.vue` 的 `MkEchart` 接收原生 ECharts `option`，负责实例创建、
深层配置更新、容器尺寸监听和卸载销毁。通过元素 Ref 定位，不需要唯一 DOM ID；隐藏容器
有实际尺寸后才初始化。`width` 默认 `100%`，`height` 默认 `200px`，公开 `resize()`。
基础容器注册 Canvas 渲染器，具体图表由对应封装按需注册。

折线图从 `mk-echart/LineCharts.vue` 导入为 `MkLineChart`，接收
`option: { xData, yData }`，类型由同目录 `types.ts` 提供。
`yData` 使用 ECharts 折线系列配置，可传 `name`、`data`、`smooth` 等。默认开启面积填充，
透明度为 `0.05`；`area: false` 可关闭默认填充，显式 `areaStyle` 可覆盖默认配置。尺寸属性与基础容器一致。
标题由页面展示；内置图例、坐标轴与提示，两条及以上系列显示图例，单条隐藏。`valueFormatter` 默认使用 `numberFormat`，Tokens 图表传入 `formatTokenNumber`，当前图表颜色直接使用固定颜色值，不跟随主题切换。

### MkDragUpload

入口 `mk-drag-upload/index.vue`，内部按单／多文件分离实现。`v-model` 为 `DragUploadFile[]`，
兼容 UploadUserFile，支持 file_id、errMsg；类型从组件 `types.ts` 导入。

- `multiple` 默认 false；单文件展示卡片和更换入口，多文件保留拖拽区、文件夹选择与列表。
- 多文件 `mode` 默认 `file`，使用文件图标和上传进度；`mode="image"` 按选择顺序展示 104×104 的
  `el-image` 方块，不使用 Card，不展示汇总、文件名或状态文案。等待时中央显示空进度条，上传时显示实际进度，
  成功或失败后隐藏进度条。右上角提供删除，未上传成功时
  在原图上叠加灰色遮罩，成功后移除；网络失败和大小超限使用红框，失败时中央显示警告图标，
  在其右侧提供重试图标，两个图标整体居中。仅悬停警告图标且有错误信息时通过 MkTooltip
  展示文件名及失败原因，重试图标单独提示“重试”，两个提示均定位到图片上方，图片其他区域不提示。内部仍维护上传状态与 uploadingCount，本地缩略图 URL 在文件移除
  和组件卸载时释放。单文件不使用 mode。
- `accept`、`limit` 控制格式／数量，多文件 `sizeLimit` 默认 100MB；格式、空文件、重复选择移除，
  大小超限保留 fail 文件，图片模式保留原图和红框；所有失败均提供重试，重试仍执行原有文件校验。
  超量发出 exceed，DS_Store 格式不支持时静默移除。
- 默认按钮、拖拽提示、上传状态和校验读取 `upload` 语言包，界面文案随语言切换。`dragText`、`selectText`、`tipText`、`replaceText` 支持调用方传入自定义文案，包括空字符串。download 作用域插槽提供下载操作。
- 多文件通过 `inject('upload')` 获取 `DragUploadHandler`，返回 `{ request: Promise<string>, abort }`。
  change 后等待调用方回写和校验，再上传 ready 文件；响应成功才标记 success 并提取 file_id，100% 仅表示传输完成。
- 未注入请求时只选择文件，重试发出 retry(file)。删除／清空／卸载取消上传；移除有 file_id 的成功文件会调用
  Admin FileApi.deleteFile 删除服务端文件，remove 事件通知业务清理。
  已上传文件仅在服务端删除成功后从列表移除；失败保留文件，重复点击不重复提交。
- 暴露 clearFiles()、handleRemove(file)、响应式 uploadingCount；公开选择状态 ready／uploading／success／fail。
  页面提供具体上传请求与业务校验，不通过展示插槽控制数量限制。

同目录的 `FileUploadCard.vue` 和 `ImageUploadCard.vue` 可显式导入，供上传列表、对话输入与已发送附件复用。
两者接收只读 `UploadCardFile` 展示数据，统一呈现进度和失败红框，通过 `retry`、`remove` 事件通知使用方，
不请求接口、不管理文件或预览 URL 生命周期。`percentage` 可覆盖文件内的进度，
失败时均显示重试入口，`showRemove` 控制删除入口，默认显示；`disabled` 统一禁用操作。
已发送附件传入 success 状态并设置 `showRemove=false`。
文件卡片通过 `description` 覆盖辅助文案，`name`／`description` 作用域插槽可自定义文字内容；
图片卡片的 `size` 控制缩略图宽高（默认 104px），`iconSize` 控制状态图标大小（默认 16px），
`src` 由使用方提供，`showError` 控制失败警告图标，默认显示。
图片卡片可通过 `previewSrcList` 启用图片预览，`initialIndex` 指定初始索引（默认 0），预览挂载到 body。

### PythonCodeEditor

入口 `codemirror-editor/python.vue`。

Python 与 JSON 编辑器通过 `<style lang="scss" scoped src="./style.scss">` 共享组件目录内的
样式，使用 `mk-codemirror` 容器和 `:deep()` 限定 CodeMirror 内部节点的覆盖范围。普通编辑器
与全屏弹窗内容分别提供该容器，默认高度为 `210px`，调用方可通过透传的 `style` 覆盖；全屏
编辑器单独设置高度。不在全局 `app.scss` 中覆盖 `.cm-editor`。

基于 CodeMirror 6 的 Python 代码编辑器，通过 `v-model` 管理代码，并在组件内部调用工具 pylint
接口生成诊断。组件通过资源上下文方法判断当前路由范围，分别选择 Workspace、System 资源管理
或 System 共享资源的工具 API；普通编辑与全屏编辑使用相同的接口选择逻辑。
组件最多展示 50 条诊断，并在代码停止输入 500ms 后检查。编辑器提供内置全屏
入口；全屏确认时更新 `v-model` 并触发 `submit-dialog`，`header-extra` 插槽用于添加全屏标题栏操作。
该插槽提供 `replaceCode(value: string)` 回调，仅替换全屏编辑草稿；点击“确定”后才回写
外层 `v-model`，直接关闭则丢弃草稿。

### JsonInput

入口 `codemirror-editor/Json.vue`。

JSON 专用输入框，通过 `v-model` 接收并回传解析后的 JSON 值，内置 JSON 语法诊断、格式化和全屏
编辑。与 `MdEditorMagnify` 一样，通过 `useFormItem()` 触发外层表单项校验，不在组件内部创建
表单项。内容变化时触发 `change`，失焦和全屏确认后触发 `blur`；`validateEvent` 默认为 `true`，
设为 `false` 可关闭自动触发。无效输入也会触发校验，不能仅监听解析后的 `v-model`。

组件暴露 `format()` 和 `validateRules()`。JSON 语法规则统一由 `validateRules` 校验编辑器原始
文本，空白或无效 JSON 在校验时读取 `common.validation.jsonFormat`；外层 `rules` 接入该方法后，表单提交
也会检查语法。无法解析的输入不会覆盖最后一次有效的 `v-model` 值，不要直接对已经解析的
`value` 再调用 `JSON.parse(value)`。必填等业务规则继续放在外层表单项。

### MkDynamicsForm、MkDynamicsFormConstructor

表单配置加载、字段联动请求与 Tree 懒加载的 loading 由组件在请求前开启，并在 `finally` 中释放；
不向 API 请求方法传递 loading，动态请求脚本不通过 `extra.loading` 获取状态。

动态表单 `Tree` 字段使用 `MkTable` 展示文档与文件夹，复用原生复选列、全选和父子选择联动。
保留 `text_field`、`value_field`、`childrenField` 映射，选中值仍为原始节点对象数组；
已导入节点自动选中且不可取消，`disabled` 节点不可选择。懒加载先查询根目录，展开时通过
原有工具数据源接口提交 `current_node` 查询子节点；非懒加载使用 `option_list`。
知识库调试／导入通过 `provide('loadTreeData', loader)` 注入 `DynamicFormTreeLoader`，
根目录与子目录共用当前范围 API；未注入时保留原工作空间请求协议。

动态表单 `UploadInput` 按附件原顺序使用 Flex 换行展示，不按类型分组。
文件及音视频使用图标和文件名紧凑卡片，文件链接在新标签页打开或下载。
图片使用 `ImageUploadCard`，音视频通过 `MkAudio`、`MkVideo` 打开预览。`inputDisabled` 为真时隐藏
上传和删除入口，保留下载、图片预览和音视频播放；可编辑时允许上传和删除附件。

动态表单 `LocalFileUpload` 字段复用 `MkDragUpload` 的多文件模式，将
`file_type_list`、`file_size_limit`、`file_count_limit` 映射为格式、大小和数量限制。
上传适配兼容上层返回的 Promise 或 `{ request, abort }`，响应支持地址字符串或 `{ data: 地址 }`；
文件夹选择、进度、失败重试、取消和成功文件删除由 `MkDragUpload` 维护，文件值采用
`DragUploadFile[]`，失败状态为 `fail`。

`LocalFileUpload` 和文档上传页共用 `mk-drag-upload/validation.ts` 的文件状态校验，失败统一
使用 `MsgWarning`，文件字段不展示行内错误。存在待上传或上传中文件时阻止继续；必填且没有
成功文件时提示重新上传，非必填字段允许空列表。动态表单保留配置的其他校验规则，文件字段
仅在调用表单 `validate()` 时校验和提示，其他字段的校验展示方式不变。

`MkDynamicsForm` 根据字段配置渲染动态表单，统一维护字段值、默认值、显隐规则和表单校验；
`MkDynamicsFormConstructor` 用于新增或编辑单个字段配置。该组件族位于 `components` 直属目录，
使用方必须从 `@/components/mk-dynamics-form` 手动导入，不安装为 Vue 插件，也不全局注册其内部
字段组件。

组件专用类型和选项常量维护在 `mk-dynamics-form/type.ts` 与 `mk-dynamics-form/constant.ts`，不放入
项目级 `api/types`、`api/enums` 或 `constants`。使用方统一从组件 `index.ts` 获取公开组件、类型
和字段类型选项，不深层导入内部文件。

组件 TypeScript 类型使用 PascalCase 和单数语义，例如 `FormField`、`DynamicFormValue`、
`VisibilityCompareOperator`；数组和集合变量使用复数业务名称。Vue 脚本中的 Props、事件参数和
局部变量使用 camelCase，模板属性使用 kebab-case。`input_type`、`default_value`、
`visibility_rules` 等服务端字段协议保持 snake_case，不在组件边界内改名。

公开入口通过 `DYNAMIC_FORM_TYPES` 提供有序的控件类型定义，每项仅包含 value 和响应式 label；
DynamicFormInputType 与 DynamicFormTypeOption 从该定义派生。配置中直接调用 t，调用方读取 label，
依赖语言的下拉选项在 computed 中生成，不另存固定中文或平行的类型映射。构造器选项的 value
继续追加 Constructor 后缀，保存字段的 input_type 使用原始 value；未知类型显示协议原值。
`FormItem.vue`、`FormItemLabel.vue`、`items/` 和配置器子目录均为内部实现。

字段与标签的 `attrs` 会透传到控件根元素，绑定前统一经 `safe-attrs.ts` 移除 `innerHTML` 等内容属性、
`on*` 事件属性及 `javascript:` URL；字段配置不执行字符串脚本，需要渲染 HTML 的文本先经 DOMPurify 净化。

`MkDynamicsForm` 的主要 Props 为 `modelValue`、`renderData`、`otherParams`、`view`、
`defaultItemWidth` 和 `parentField`，公开 `validate()`、`render()`、`initDefaultData()` 与
`ruleFormRef`。`MkDynamicsFormConstructor` 接收 `modelValue`、`fieldTypeOptions`、
`enableVisibility` 和 `leftOptions`，其中 `leftOptions` 使用 `VisibilityFieldOption[]`；公开
`validate()`、`getData()` 与 `render()`。

启用显隐设置时，配置器将 Tabs 导航与内容分开，只继承容器的最大高度，内容较少时自然撑开。
`el-scrollbar` 及其内部滚动容器使用可收缩的 Flex 布局，并覆盖默认的百分比高度；达到最大高度后
仅内容区滚动，Tabs 保持固定。普通 `MkDialog` 已提供内容最大高度，调用方不设置固定高度。
两个表单通过 `v-show` 切换并保持挂载，确保未选中的页签也能回填、取值和校验。

配置器与运行时控件的固定文案归 `dynamicForm` 命名空间，默认控件类型选项随当前语言更新；
调用方传入的 `fieldTypeOptions` 保留原标签。用户配置的标签、说明、选项及默认值不自动翻译。
切换语言不重新初始化表单、不主动校验；外层表单使用 `validate-on-rule-change=false`。
`getData()` 保留原字段协议和序列化校验消息，不因当前语言改写已保存配置；显式 `err_msg` 和
传入的校验规则优先。通用缺省提示在展示或校验时翻译。引用的选择弹窗、JSON 编辑器和文件上传
组件内部文案由各自组件管理。

字段配置中的动态校验器和表格行表达式属于受信任的服务端协议，只允许加载可信配置；普通业务
输入不得作为脚本传入。

单选、多选、MultiRow、RadioRow 和卡片单选配置器的自定义选项中，标签和选项值的必填校验跟随字段的“是否必填”；每行通过
`option_list.<index>.label`、`option_list.<index>.value` 参与配置表单校验。编辑中的不完整行
保留在表单内，仅两项都填写且非纯空白的选项进入默认值选择区和 `getData()` 返回的 `option_list`。
初始化、空配置回填和切回自定义赋值时保留一行空白选项。卡片单选仅在存在完整选项时显示默认值卡片区。
引用变量模式继续保留变量路径，不应用自定义选项过滤。
JSON 控件的自定义值和引用路径都通过 `default_value` 校验、保存和回填，
由 `default_value_assignment_method` 区分。编辑时切换赋值方式可恢复各自的草稿。
MultiRow、RadioRow 的配置器与运行时复用字段组件，分别使用复选按钮组、单选按钮组，保留原生
禁用、键盘和校验行为；仅展示完整选项，输出仍为 `MultiRow`、`RadioRow`。

动态表单的 Model 字段使用 `SelectModel`，将 `attrs.provider_list` 中的模型快照映射为
扁平 `ModelItem[]`，由选择器统一分组和展示供应商。已有快照未保存状态时保留可选行为，已保存的
状态按 `SelectModel` 的可用性规则处理。切换模型一次性回写 `model_id` 和深拷贝后的
`model_params_setting`；清空时回写空 ID 和空参数，避免修改原配置中的参数对象。
配置器为每个可选模型保存 `model_form_field` 参数表单快照；运行时快照非空时开启 `SelectModel`
参数入口，参数表单与默认值取自快照中的 `model_form_field` 和 `model_params_setting`，不请求接口。

Knowledge 配置器复用 `SelectKnowledgeDialog` 选择可选知识库，沿用文件夹、共享资源查询及
相同 Embedding 模型约束。打开时传入已选快照，确认后回写可选知识库并清理已取消 ID 对应的
默认值；取消不修改配置。

Model 配置器通过 `getSelectModelList(query)` 注入加载可选模型，返回 `Promise<ModelItem[]>`。
上层提供 `ModelApi.getModelListWithShared` 或工作流的 `store.force.getModelListWithShared`；
循环体转发同名注入。该名称用于数据加载能力，与业务 API 方法名区分。

Model 配置器的默认模型也使用 `SelectModel`，仅展示已选的可选模型，并开启参数设置入口。
选择时将模型 ID 转换为包含已配置参数的 `default_value` 对象，清空时重置为空对象；参数弹窗以该模型
快照中的参数为默认值，确认后同时回写 `default_value` 和对应可选模型的 `model_params_setting`。
编辑已有字段时为缺少 `model_form_field` 的可选模型补齐参数表单快照。

## 跨页面业务组件

业务组件显式导入，可调用固定业务 API；页面保留自身的列表查询、路由和保存编排。

### ApiKeyList

手动导入 `business/api-key-list/index.vue`，接收完整的 `api` 对象。Workspace 与 System 资源管理的智能体 API
必须同时传入 `applicationId`；头像菜单的 System API 不传该参数。API 入参类型直接在各使用组件内声明。
组件不读取路由或自行选择接口，智能体概览通过详情上下文的 `resourceApi.apiKey` 传入对应 API。
在弹窗内容中挂载，首次挂载查询，关闭后由外层弹窗销毁，下次打开重新加载。
列表默认每页 20 条，不提供排序、列宽拖拽或批量操作；创建直接生成密钥，删除前确认，
启停成功后刷新，失败保留原状态。查询与列表操作共用 loading，编辑抽屉单独管理保存状态。
密钥默认隐藏，翻页或刷新恢复隐藏，复制始终使用完整值，隐藏状态不通过 Tooltip 暴露明文。

API Key 专属展示文案与有效期选项归 `apiKey`，通用字段和操作复用 `common`。切换语言更新标签、到期提示及校验文案，不重取密钥或重置编辑草稿；已有到期计算函数直接调用 `t()`，不新增翻译辅助函数。

创建入口与结果 Dialog 封装在内部 `create-api-key/index.vue`（`ButtonCreateApiKey`），接收完整 API、
可选 `applicationId`、共享 `v-model:loading` 和异步 `refresh` 回调；创建成功展示密钥，并等待列表回到第一页刷新后释放 loading。
编辑入口与 Drawer 封装在内部 `edit-api-key/index.vue`（`ButtonEditApiKey`），接收完整 API、可选 `applicationId`
和当前 `record`，保存成功通过 `refresh` 事件通知列表。按永不过期、预设有效期或自定义日期编辑，预设有效期
从保存时起算；跨域地址逐行去空白后提交数组。保存失败保留草稿，成功刷新列表。
备注按 `remark` 预留，当前后端尚未持久化。Base URL 或 API 文档地址由调用方在列表外展示。

### GenerateQuestionsDialog

`business/generate-questions/index.vue` 共用关联问题配置，
知识库和文档 Action 显式导入，打开时挂载、`closed` 后卸载，局部状态依赖重新挂载初始化。传入提交
`loading`，通过 `open()` 打开、`close()` 关闭，不传 `modelApi`。
弹窗通过 `isSystemResource()`、`isSystemSharedResource()` 选择 System 资源管理、System 共享资源
或 Workspace Model API，统一查询当前范围的 LLM 选项和模型参数；供应商使用公共 API 查询，
并为 `SelectModel` 提供模型参数查询；支持创建模型后刷新，
下拉使用 `teleported`。模型选项与参数查询共用一个 `modelLoading`，通过 `finally` 释放；
内容遮罩使用 `loading || modelLoading`，模型选择与提交入口保留相应禁用条件；失败提示由请求层处理。
提交请求状态由 Action 传入的 `loading` 管理，表单校验后再次检查状态，避免重复提交。

弹窗只通过资源上下文工具判断范围，不持有知识库/文档/段落 ID，也不调用生成接口。`submit(config, stateList)`
返回 `RelatedQuestionsConfig` 与任务状态数组，由各 Action 补齐目标 ID、提交各自接口、提示、
关闭和刷新。`showParagraphScope` 默认开启，每次打开默认仅处理未成功部分；段落场景传
`false` 隐藏范围，返回空状态数组，调用方只提交配置与段落 ID，不传 `state_list`。

表单状态保留在 Dialog，同目录 `prompt-cache.ts` 负责按用户读取与保存模型、参数、提示词，
不注册专用 Store；每次打开读取缓存，提交时保留其他用户的最新记录。
沿用 v2 的 `localStorage.PROMPT_CACHE` 及 `[{ user, formValue }]` 数组结构，直接读取已有配置，
保存时只替换当前用户记录，同一用户跨工作空间共用配置；不传工作空间 ID。
不保存目标 ID 或分段范围；缓存用 `cloneDeep` 隔离。模型未选择或已失效时，默认选中接口返回的第一个
可用模型并清空旧参数；没有可用模型时保持空选。已有可用选择及参数在加载或刷新后保留。
取消不保存，提交前校验必填与纯空白提示词；提交失败保留表单，缓存不可用不阻止生成。

### GenerateContent

`business/generate-content/index.vue` 封装生成入口按钮和弹窗，供提示词与 Python
代码生成复用，不通过 `mode` 判断业务。`title`、`placeholder`、`emptyText` 提供文案，
`disabled` 统一控制入口、发送和重新生成，生成期间由内部 `loading` 阻止重复提交。
工具侧通过 `generateDisabled` 在模型未就绪时禁止提交，入口仍允许打开选模型。
`request(messages)` 接收 `PromptGenerateMessage[]` 并返回原始 `Promise<Response>`，调用方负责
选择 API、模板和请求参数。公共组件统一使用 `ConversationStream` 处理流式结果、错误、停止、
重新生成和会话清理，不感知工具表单、资源范围或模型接口。

可选 `modelOptions` 启用输入框底部的 `SelectModel`，通过 `v-model:model-id`、
`v-model:model-params` 回写生成模型及参数；`providerOptions` 提供供应商，`modelLoading`、
`modelParamsLoading` 表示模型列表和参数加载状态。调用方提供参数表单查询注入。
`canAddModel` 开启添加模型入口，创建后通过 `refreshModels` 事件通知调用方刷新选项。
`generateDisabled` 只禁用发送和重新生成，允许先打开弹窗选择模型。

`header-extra` 插槽提供 `{ loading }`，用于放置模型选择等业务设置；`open` 事件初始化业务上下文，
`closed` 在关闭动画结束后清理业务状态，`replace(content)` 交由调用方处理结果并回写。
重新生成追加用户消息 `Re generate` 后请求；停止调用当前流的 `cancel()`，保留已生成内容。
输入支持 Enter 发送、Ctrl/Shift/Alt/Meta + Enter 在光标处换行、原生文本粘贴，拒绝纯空白，
输入法组合期间不提交；键盘和粘贴事件停止冒泡，输入上限 100000 字符。
回车与组合键换行复用 `conversation-panel/core/shortcuts.ts` 的 `inputShortcut`，
发送条件由组件保留；该工具不接管原生文本粘贴或附件上传。

### FolderTree

文件夹虚拟树业务组件。默认根据当前工作空间和 `source` 查询文件夹树。在 System 资源管理中，
使用当前智能体、知识库或工具的 ID 查询所属工作空间的目录。组件负责文件夹树搜索、排序、创建、编辑、
移动和删除。通过 `v-model` 控制当前文件夹 ID，首次加载
完成后通过 `loaded` 返回该 ID 对应的完整文件夹，选择文件夹时触发 `select`。传入的 ID 不存在时，
优先回退到“全部”入口，否则回退到首个可用文件夹。`showAll`、`showShared` 分别控制全部和共享入口，
`rootLabel` 可覆盖根入口文案，`disabledFolderIds` 用于只选场景中禁用指定节点。显示“全部”入口的
主目录树初始化时会读取字符串类型的 `folderId` query 并设置当前文件夹；用户选择文件夹时不把
新 ID 写入路由，但会清除已有的 `folderId`，避免刷新页面后恢复到旧文件夹。隐藏“全部”入口的
移动目录树继续以调用方传入的 `v-model` 为准。

文件夹操作和排序使用 folder 语言包，名称与描述的表单提示复用 common.name 和 common.description，分类归属见 [国际化规则](../locales/LOCALE_README.md#文件夹)。
内置入口通过 `loaded` 和 `select` 返回的 FolderItem 在读取 `name` 时使用当前语言；
调用方保留该对象即可同步目录标题。自定义 `rootLabel` 和接口返回的文件夹名称原样展示。

可编辑文件夹的菜单提供“资源授权”，根据对应资源模块的 `folderAuth(folder.id)` 控制入口。
点击后复用 `ResourceAuthorizationDrawer`，传入当前 `source`，通过 `workspaceId` Prop 传入文件夹的 `workspace_id`，调用 `open(folder.id, folder)` 传入
原始完整文件夹子树；搜索过滤不缩减子资源授权范围。只读选择场景不挂载授权抽屉。

页面顶部需要触发根目录创建时，通过页面语义处理方法调用组件暴露的 `openCreate()`；外部数据变化
后可调用 `refresh()` 重新加载文件夹树。
`VirtualizedTree.vue` 基于 `@he-tree/vue` 的 `Draggable` 实现虚拟渲染和拖拽交互，只负责树 UI，
不调用 API；不要替换为 Element Plus `el-tree-v2`。
“全部”入口 ID 使用当前工作空间 ID；未传入 `v-model` 时，在实例创建时读取该 ID 作为默认选择。

### MoveToDialog

可复用的文件夹移动对话框。传入资源 `source` 和请求状态 `loading`，通过组件 Ref 调用
`open(currentFolderId)`。对话框每次打开都会重新查询文件夹树，并复用 `FolderTree` 的搜索与排序；
确认后通过 `submit` 返回目标文件夹 ID，使用方自行维护待移动资源，完成请求后调用 `close()`
关闭弹窗。

### SelectKnowledgeDialog

关联知识库选择弹窗，手动导入 `@/components/business/select-knowledge-dialog/index.vue`。
通过 `open(knowledge)` 传入已选知识库快照，确认后通过 `submit` 返回新的选择；取消不修改调用方
数据，关闭后统一清理临时状态。选择数据直接基于 `KnowledgeItem` 声明为
`(Partial<KnowledgeItem> & { id: string })[]`，保留必需的 ID 并兼容缺少详情的旧数据，
组件采用 `MkViewLayout` 左右布局，搜索栏位于内容区右上角，刷新位于弹窗标题栏。
选项使用紧凑三列布局（窄屏减少列数），左侧图标与省略名称、右侧复选框。点击卡片或复选框
切换选择，始终过滤掉 `embedding_model_id` 为空的知识库；选中后仅展示相同 Embedding 模型的选项，清空后恢复可选范围；悬停展示知识库详情。
System 资源管理的智能体工作流按应用 ID 加载本空间及已授权的共享知识库。名称搜索和刷新重新查询。
切换目录时，“全部”展示两类知识库，“共享”按 `scope` 筛选，具体文件夹按 `folder_id` 展示本空间知识库。
其他页面按工作空间、System 资源管理、System 共享资源选择完整 Knowledge API 的 `getAllKnowledge`，
一次加载当前查询的全部知识库，不使用滚动分页，不增加 Workspace 共享页面来源分支。
普通工作空间和 System 资源管理显示只读 `FolderTree`。System 资源管理显示当前资源所属工作空间的目录，
System 共享资源直接展示列表。普通工作空间和 System 资源管理在 `auth.isEE` 时提供共享入口，选中后查询授权给对应工作空间的共享知识库。
System 资源管理的其他页面从路由读取应用、知识库或工具 ID，后端据此确定所属工作空间。“全部”展示该空间各文件夹的知识库，
“共享”展示授权给该空间的共享知识库。
支持名称搜索和跨目录保留选择，调用方维护最终关联 ID 与快照。
三个资源选择弹窗的文案归属见 [国际化规则](../locales/LOCALE_README.md#资源选择弹窗)。

### SelectApplicationDialog、SelectToolDialog

手动导入 `business/select-application-dialog/index.vue` 和 `business/select-tool-dialog/index.vue`。
两者沿用知识库选择弹窗的目录、名称搜索、三列卡片、悬停详情、跨目录选择和清空交互；
`open()` 接收已选资源对象数组，`submit` 返回深拷贝后的资源对象数组，兼容只有 ID 的旧数据。
打开时回填本次选择并查询资源，临时状态在 `closed` 清理；取消不提交。

智能体按工作空间或 System 资源管理选择 `getAllApplication` 全量查询已发布资源，目录树省略共享入口。
System 共享资源由调用方隐藏智能体选择入口。
工具使用工作空间、System 资源管理或 System 共享资源的 `getAllTool` 查询。普通工作空间和 System 资源管理在 `auth.isEE` 时提供共享入口，
Workspace 使用 Shared API 的 `getAllTool`，System 资源管理使用 `getToolListWithShared` 并按共享范围过滤。
System 资源管理中的智能体和工具选择必须传入资源详情所属空间 `workspaceId`，查询携带 `workspace_id`。
两者等待所属空间加载后查询。弹窗打开期间所属空间变化时，目录回到“全部”并重新加载。Workspace 与 System 共享不使用此参数。
工具仅展示启用的资源。`toolTypes` 默认包含自定义、工作流和内置工具，
Skills 场景传入 `[TOOL_TYPE.SKILL]`，并通过 `title` 指定标题。两者支持 `excludedIds`，
供调用方排除当前智能体或工具，避免直接自引用。弹窗不使用滚动分页。
`SelectToolDialog` 未传入 `title` 时使用随语言更新的默认工具标题；传入时按原文展示，由调用方负责翻译。

### SelectModel

`loading` 默认为 `false`，透传给 `el-select` 展示列表加载状态；模型选项加载使用 `loading`，不因此禁用选择器。
`disabled` 继续表示只读或业务禁用。
默认占位随界面语言显示“请选择模型”。需要指定模型类型时，调用方通过 `placeholder` 传入该场景的译文。

`teleported` 默认为 `false`，画布节点内保留此默认值，使下拉浮层跟随画布。
画布外的表单、Dialog 和 Drawer 显式传入 `teleported`（即 `true`），将下拉浮层挂载到 body，
避免被滚动容器裁剪。动态表单 Model 字段可通过透传属性配置该值。

按供应商分组展示模型，单选 `v-model` 为字符串，`multiple` 模式为字符串数组，变化时触发 `change`。`options` 为
`ModelItem[]`，`providerOptions` 为 `ModelProviderItem[]`，模型列表和供应商列表均由使用方查询。
需要接口加载的模型选项统一使用 `getModelListWithShared`，共享标签读取 `source: 'shared'`。
动态表单运行时的配置快照及默认模型的已选子集继续由上层提供，不额外查询全量模型。

只有 `status === MODEL_STATUS.SUCCESS` 的选项可选，同供应商内可用模型排在前面。
`canEditParams` 默认 `false`，开启且为单选时显示参数按钮；多选不加载或修改参数。
参数按钮位于选择框右侧内部，与选择框共用外边框，并通过短竖线与下拉箭头分隔。
未选择模型或传入 `disabled` 时按钮禁用；点击打开组件内的 `ModelParamsDialog`。
通过 `v-model:model-params` 绑定参数：切换模型时加载默认值，清空模型时清空参数，弹窗确认后
回写配置，取消不修改已保存参数。参数表单依赖上层 `getModelParamsForm(modelId)` 注入；未提供时只得到空配置。
使用方开启参数入口后应绑定对应参数字段，并移除独立的参数按钮、弹窗和默认参数请求。
通过 Props 与事件回写设置的子组件，应分别发送模型 ID 和参数的局部更新，由父级合并，避免
同次交互连续更新时使用旧 Props 覆盖刚选中的模型。

`canAdd` 默认为 `false`，开启后在下拉列表底部显示“添加模型”，复用 `ButtonAddModel` 的
供应商选择和模型创建流程。组件通过 `isWorkspaceResource()`、`isSystemResource()`、`isSystemSharedResource()` 读取
`resourceScope`：Workspace 传入 `ModelApi`，System 资源管理传入 `SystemModelApi`，System 共享资源传入 `SystemSharedModelApi`；
其他范围暂不展示创建入口。创建成功后触发 `refresh`，使用方重新加载原业务范围的模型选项，
不自动替换选中模型。`footer` 插槽仅在 `canAdd` 且当前范围允许创建时生效。

### WorkspaceDropdown

`showRoleTags` 默认为 `true`，控制选项中的小尺寸角色标签组；传入 `:show-role-tags="false"` 隐藏。
角色名称读取 `WorkspaceItem.role_name`，缺省或为空时不展示标签组。长工作空间名称和首个角色标签
在行内省略，悬停查看完整文字；角色标签组最多占行宽的一半，保留 `+N` 浮层入口。

统一工作空间下拉框的图标和触发器布局。通过 `options` 传入工作空间选项，通过 `v-model`
控制选中值，选择后通过 `select` 返回完整选项。组件不读取 Store，也不执行导航；路由切换和
数据刷新由使用方处理。内部显式导入非全局的 `MkFilterableDropdown`，复用搜索与选项渲染能力。

### WorkspaceRelationTags

用于展示标签组，并在悬浮表格中展示每个标签关联的工作空间。
`tags` 控制表格单元格中的折叠标签；`data` 接收关联记录数组，`columns` 按顺序配置
`prop`（字段名）和 `label`（列名），列宽由表格自动分配。组件不转换接口数据结构，
旧对象映射由调用页面转换为行数组。用户组直接传入 `user_group_workspace` 数组，
使用 `workspace`、`user_group_names` 两列；角色映射由用户列表页面转换。
数组单元格以“、”连接，空数组、空字符串、null、undefined 及字符串 `"None"`（含单元素数组）显示 `-`，长文本使用溢出提示。
`data` 为空时禁用关联浮层，保留标签展示；内部 `MkTagGroup` 的标签浮层保持禁用。

### ResourceAuthorizationDrawer

入口 `business/resource-authorization-drawer/index.vue`。传入 `type`、资源实际所属的 `workspaceId`，
通过 `open(id, folder?)` 打开；`isFolder`、`isRootFolder` 标记文件夹范围。工作空间不能从路由回退，
缺少时不挂载授权列表。`closed` 在关闭动画结束、临时状态清理后触发；当前没有对外 `refresh` 事件。

默认“按用户组”，支持名称搜索及查看成员；“按用户”支持姓名、用户名、权限及商业版本角色搜索。
两者支持当前页选择、单项和批量配置，翻页和搜索清空选择；切换标签重新挂载，保存期间禁止切换。
入口统一提交，成功后关闭配置弹窗并刷新当前列表，失败保留配置。
根目录隐藏“不授权”，已有该值按“查看”展示；包含子资源时传入完整文件夹子树，
按资源所属工作空间筛选可管理的文件夹 ID，无可管理目录时禁用该范围。

用户与用户组查询、保存均由入口按 `isSystemResource()` 选择当前范围完整 requestApi，
Workspace 使用 Workspace API，System 资源管理使用 System API；不以路由工作空间代替资源 workspaceId。

标题及生效范围文案归 `authorization.resource`，页签复用 `authorization.byGroup` / `byUser`，权限字段与配置入口归 `authorization.permission`。
按用户授权的角色标签将 `role_info` 传给 `MkTagGroup`，在展示时调用 `getRoleName()`。
内部列表和配置弹窗接收 `RESOURCE_PERMISSION_OPTIONS` 的协议值与响应式文案，直接读取 label 和 description；
搜索选项在 computed 中派生。语言切换保留当前页、搜索条件、选中项及待提交配置，不重新请求授权数据。
用户字段复用 `user`，用户组标签与成员数复用 `userGroup`，通用按钮和结果提示复用 `common`。

### UserGroupMembersDrawer

手动导入 `business/resource-authorization-drawer/user-group/UserGroupMembersDrawer.vue`，通过 `open(userGroup)` 传入
`SystemUserGroup`，按其 `workspace_id` 查询成员。支持姓名、用户名搜索，用户来源表头筛选和分页，角色使用
`MkTagGroup` 展示；供系统资源授权页面和资源授权抽屉共同复用。
用户字段及本地来源复用 `user`，登录方式品牌名复用 `auth.methods`；来源筛选和表格共用响应式标签。
用户组和成员名称使用接口原文。角色标签读取 `role_info`，通过 `getRoleName()` 按 ID 取展示名称。语言切换不重置查询与分页。

### RelatedResourcesDrawer

关联资源专属文案归 `resource.relations`，资源名称与通用字段复用原业务域；语言切换不重新查询、不重置筛选或关系方向，接口返回的资源内容保持原文。

入口 `business/related-resources-drawer/index.vue`。传入完整 `api: typeof RelatedResourcesApi`，
通过 `open(resourceType, resource)` 传入资源快照，`workspace_id` 可选。查询只传资源类型、资源 ID、分页与筛选；
Workspace API 内部使用 `getWorkspaceId()`，System 共享 API 不接收工作空间 ID。
`close()` 关闭，`closed` 在动画结束清理后触发。页面按范围选择真实 API，抽屉不拼接 System URL。

关系页签为“依赖 / 被依赖”，分别查询依赖的资源和引用当前资源的资源；模型、非工作流工具默认被依赖。
切换方向清空搜索、工作空间筛选与分页，资源名称当前仅展示，不提供跳转或相关回调。
抽屉内部通过 `isSystemSharedResource() && (auth.isEE || auth.isPE)` 判断是否显示工作空间列及筛选，
不接收 `showWorkspace` Prop。仅条件成立时查询工作空间选项并传递 `workspace_ids`（JSON 字符串）。
供应商图标由抽屉查询后传给内部 `ResourceIcon`，模型供应商标识来自关系记录的 `icon`。
请求版本控制遵循 [API 文档](../api/API_README.md#请求版本控制)。

工作空间模型、知识库、应用、工具列表已分别通过 `RelatedResourcesModelAction`、
`RelatedResourcesKnowledgeAction`、`RelatedResourcesApplicationAction`、`RelatedResourcesToolAction` 接入。

## 对话模块组件

### RenameConversation（对话模块）

位于 `conversation-panel/components/rename/index.vue`，显式导入并传入
`conversation`。入口维护重命名菜单项，同目录 `RenameDialog.vue` 维护弹窗、标题校验及保存调用，
点击菜单时才挂载弹窗，`closed` 后卸载；放入 Dropdown 菜单时，
调用方开启 `persistent`，确保菜单收起后保留弹窗实例。门户调用方额外传入 `applicationId`，
按所属智能体保存并同步分组及当前会话列表；`renamed(title)` 事件供历史抽屉同步标题。

### ReverseInfiniteScroll（对话模块）

位于 `conversation-panel/core/reverse-infinite-scroll/index.vue`，由对话模块显式导入，
不属于全局组件。内部使用 `el-scrollbar`，父级需要提供受限高度或纵向 Flex 剩余空间，
外层不再额外包裹消息滚动容器。

内容留白通过 `contentClass` 设置，例如 `content-class="p-4"`；该类作用于滚动区域内的内容层，
同时覆盖消息和空状态，使滚动条保持贴近容器边缘。`class` 仍用于组件外壳布局。

传入 `loading`、`hasMore`、`count` 和 `loadMore: () => Promise<boolean>`。页码、请求和
历史数据前插由调用方维护；`loadMore` 在历史数据更新后返回 `true`，失败或没有新增数据返回
`false`。组件不请求首页；首页由调用方加载，首次出现数据时自动定位到底部，距顶部 60px 时
串行加载历史。内容不足一屏时继续补页，失败或未新增数据时停止自动补页。

默认插槽放消息，`empty` 插槽放欢迎语或空状态，加载期间不显示空状态。
`prepend` 插槽放消息与空状态共用的前置内容，位于顶部加载提示之后，首次加载期间隐藏；
是否等待历史全部加载后展示由调用方控制。
首次加载使用整块遮罩；有消息时顶部预留状态行，加载期间使用 `mk-conversation-loading`
展示加载动画。失败后可再次主动上滑重试，流式回复状态由消息列表自行渲染。
历史消息前插后按滚动高度差补偿阅读位置，不要求消息设置额外的 DOM 属性。
`count` 清零会重置定位状态，切换会话时应通过
组件 `key` 重建实例，以隔离未结束的补页与定位操作。

底部定位与跟随复用 `conversation-panel/core/scroll.ts` 的 `Scroll`；其他消息容器也从此文件导入，
容器卸载或替换时调用 `destroy()` 清理监听和动画帧。
公开 `scrollToBottom()` 强制定位到底部、`followBottom()` 仅在用户位于底部附近时跟随。
聊天列表订阅流式进度后调用 `followBottom()`；只读日志无需订阅。
`message-list` 和 `log-message-list` 使用该容器，保留各自的消息正文与底部信息；聊天列表
自行展示流式圆点，开场白放入 `prepend` 插槽，日志空状态放入 `empty` 插槽。日志列表不注入发送能力。
聊天列表 Store 的 `progressContent` 保存当前回答最近收到的完整 `PROGRESS` 分片，流结束时清空。
开启 `show_exec` 时，回答正文上方显示该分片的节点名。
消息 Store 的 `loadMore()` 在新增历史记录时返回 `true`，空页、失败或未执行时返回 `false`，
直接传给滚动容器。新会话及重置时 `hasMore` 为 `false`；已有会话主动加载首页，成功后再更新
`hasMore`。首页失败后通过重新加载首页重试，不从下一页继续。
Chat、Portal 和 Display 面板直接放置消息列表，并以当前会话 ID 为 `key`，不再包裹额外滚动层。

### Question（对话模块）

`conversation-panel/components/content/items/question/index.vue` 负责提问展示、附件和操作入口。
同目录 `QuestionEditor.vue` 接收 `content`、`disabled`，维护本次编辑草稿，通过 `cancel` 和
`send(question)` 通知入口组件；进入时挂载并聚焦，退出时卸载。入口组件负责发送能力与附件传递。

### RightSidebar（对话模块）

`conversation-panel/right-sidebar/index.vue` 放在视图布局的 `#right` 插槽，按当前面板展示执行详情或知识来源，
两者共用右侧位置，后打开的替换当前面板；挤压与抽屉由 `ConversationLayout` 按视图模式处理，面板自身不使用抽屉。
每类面板各自有 `index.ts` 与 `index.vue`：`index.ts` 维护本面板数据，`index.vue` 只负责展示。
`right-sidebar/index.ts` 的 `createRightSidebarStore()` 维护当前面板与右侧开合，并组合
`execution-detail` 与 `knowledge-source` 的面板 store；由各视图创建并 provide `RIGHT_SIDEBAR_KEY`，
组件通过 `useRightSidebarStore()` 获取，面板经其 `executionDetail`、`knowledgeSource` 读取数据。消息底部的执行详情入口调用 `showExecutionDetail`，
知识来源入口在记录含分段（`ChatRecordMeta.paragraphList`）时显示并调用 `showKnowledgeSource`。
`knowledge-source/` 面板与执行详情结构一致：标题栏显示分段数量与关闭，内容区展示分段卡片；
其 `index.ts` 的 `createKnowledgeSourceStore()` 保存分段及正在预览的文档，按相似度从高到低整理分段，兼容字符串 `meta`，
提供召回图片与来源文档的打开方式：知识库文件中的 PDF 在知识来源内预览，其他文件以下载方式获取，
网页来源仅接受 http(s) 地址并在新窗口打开，无可用地址时按下载权限提示；来源文件不交给浏览器原生打开或预览。
文档预览是知识来源的下一级，位于 `knowledge-source/document-preview/`，覆盖在分段列表之上显示，
列表仅隐藏不卸载以便返回时保留滚动位置，打开新的知识来源时回到列表。预览以 pdf.js 把 PDF 逐页绘制为 canvas，不创建文本层与注释层，关闭 XFA，
避免原生预览执行文件内脚本；pdf.js 在首次预览时按需加载，支持返回知识来源、全屏及按宽度重绘；
预览区预留滚动条位置，重绘在后台完成后整体替换并保持滚动比例，不清空已显示页面。

### 分享选择（对话模块）

正式对话的 `message-list` 根据会话 Store 的 `isShared` 展示分享选择态，同轮提问与回答同步选择，
内容只读且选中时显示背景；无记录 ID 的问答不可选。列表底部提供当前已加载轮次的全选、已选数量、
取消及创建链接，创建时按消息顺序提交记录 ID；成功退出分享，失败保留选择。分享期间主面板隐藏输入框，
消息列表卸载时退出分享态。分享入口按 `view/index.ts` 的 `useShowShare()` 显示：Chat、Portal 视图按智能体的
`show_share` provide `SHOW_SHARE_KEY`（门户还要求已选定智能体），调试、日志等视图不提供，即不显示。
门户侧栏与历史对话抽屉的分享入口跨多个智能体，暂不受 `show_share` 控制。
分享选择放在 `message-list/share/`：`index.ts` 的 `createShareLinkStore({ messages, share, setShared })` 维护
已选记录、数量与全选状态、单条切换、全选、进入（`enterShare`）、提交（`copyShareLink`）
及退出（`exitShare`）；提交成功后退出，失败保留选择。分享模式开关仍由会话 Store 的 `isShared` 维护，
Store 经 `setShared` 开关。所有分享入口调用 `enterShare(recordIds?)` 进入：提问与回答的入口传入所属轮次记录 ID
以预先勾选，标题栏、会话菜单与门户历史入口不传；传入的 ID 只保留当前可分享记录。每条消息所属轮次的记录 ID
由消息列表 Store 的 `messageRecordIds` 维护（提问取紧随其后那条回答的记录 ID），与是否提供分享 Store 无关；
`ShareMessageRow` 通过 `message-list/index.ts` 的 `MESSAGE_RECORD_ID_KEY` 逐行提供给消息内容，内容项以
`useMessageRecordId()` 读取，用于分享预先勾选和编辑提问。
同一行还经 `MESSAGE_STREAMING_KEY` 提供该消息是否为 Store 的 `streamingMessage`（正在流式输出的回答），
工具、分组和思考内容以 `useMessageStreaming()` 读取，仅在所属回答输出期间显示运行中；未提供时为 `false`，日志、分析、分享等只读视图不显示。
工具调试结果抽屉与工作流 AI 生成面板按自身执行状态提供该值。
Chat、Portal 视图创建并 provide `SHARE_LINK_KEY`，组件通过 `useShareLinkStoreOptional()` 获取，未提供时不进入选择态。
`ShareMessageRow` 通过插槽承载消息，`ShareFooter` 展示全选、数量、取消与创建链接并在卸载时退出分享态；
两者只绑定 Store 状态与方法，不维护逻辑。`message-list/index.vue` 只组合组件并传入 Store 提供的记录 ID。

### SharePanel（对话模块）

`conversation-panel/main/share-panel/index.vue` 是公开分享页的主面板，展示标题栏并组合
`ShareMessageList`。`conversation-panel/view/share/index.vue` 接收 `shareId`，以
`createSharePanelStore({ shareId })` 创建并 provide `SHARE_PANEL_KEY`，提供 `VIEW_TYPE.SHARE` 与设备类型，
在挂载及分享 ID 变化时调用 `load()`；面板把内部的消息列表 Store 提供给 `ShareMessageList`。
分享面板按 `app_info.chat_background` 渲染聊天背景；分享视图不注入发送能力，表单内容项按只读视图展示。
路由页 `views/chat/share/` 只读取地址中的分享 ID 并渲染该视图。

### ShareMessageList（对话模块）

`conversation-panel/components/share-message-list/` 负责请求公开分享接口并只读展示问答。
`createShareMessageListStore({ shareId })` 提供标题、`appInfo`、消息、加载及失败状态，按记录的
`question`、`messages` 转换消息，不加载原会话历史、不分页；切换分享 ID 后丢弃旧请求结果。组件通过
`SHARE_MESSAGE_LIST_KEY` 注入 Store，按 `appInfo` 渲染智能体与用户头像，失败时在空状态提供重试；
回答复制提取内容项正文，不传递内容数组给剪贴板。

## 文档维护

仅在目录、公开接口或使用规则变化时更新对应组件章节；不登记内部函数和修复过程。
验证规则统一见 [AGENTS.md](../../AGENTS.md)。
