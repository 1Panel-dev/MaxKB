type DocxPreviewModule = typeof import('docx-preview')

// docx-preview 体积较大，首次预览时才加载
let docxPreviewLoader: Promise<DocxPreviewModule> | undefined
function loadDocxPreview() {
  docxPreviewLoader ??= import('docx-preview')
  return docxPreviewLoader
}

/**
 * 预览 iframe 的初始文档。iframe 使用 sandbox="allow-same-origin"（不含 allow-scripts）：
 * 父页面可以写入其 DOM，文档内的脚本、javascript: 链接与弹窗均不会执行，文档样式也不会影响父页面。
 */
export const WORD_PREVIEW_SRCDOC = '<!doctype html><html><head><meta charset="utf-8"></head><body style="margin:0"></body></html>'

// 页面四周留白（px），缩放时计入页宽
const WORD_PAGE_GAP = 16

// 覆盖 docx-preview 默认的深灰底色与页面阴影；renderAsync 会清空样式容器，因此在绘制后追加
const WORD_PREVIEW_STYLE = `
html{scrollbar-gutter:stable;overflow-x:hidden}
html,body{margin:0;background:#f5f6f7}
.docx-wrapper{background:#f5f6f7!important;padding:${WORD_PAGE_GAP}px!important}
.docx-wrapper>section.docx{box-shadow:0 1px 4px rgba(31,35,41,.12)!important;margin-bottom:16px!important}
.docx-wrapper>section.docx:last-child{margin-bottom:0!important}
`

// Word 项目符号多用 Symbol / Wingdings 字体的私有区字符，浏览器没有对应字形时显示为方框，替换为等价的 Unicode 符号
const PRIVATE_SYMBOL_PATTERN = /[\uF000-\uF0FF]/g
const BULLET_SYMBOL_MAP: Readonly<Record<string, string>> = {
  '\uF0B7': '•',
  '\uF0A7': '▪',
  '\uF06E': '■',
  '\uF076': '❖',
  '\uF0D8': '➢',
  '\uF0FC': '✓',
}

function normalizeBulletSymbols(target: Document) {
  target.head.querySelectorAll('style').forEach((style) => {
    const css = style.textContent ?? ''
    if (!css.match(PRIVATE_SYMBOL_PATTERN)) return
    style.textContent = css.replace(PRIVATE_SYMBOL_PATTERN, (symbol) => BULLET_SYMBOL_MAP[symbol] ?? '•')
  })
}

/**
 * 把 docx 绘制到预览 iframe 的文档中：按原始页宽与表格列宽排版，图片转为 base64，不渲染内嵌的 HTML 片段（altChunk）。
 * 绘制后需调用 fitWordPages 按面板宽度缩放。
 */
export async function renderWordDocument(target: Document, data: ArrayBuffer) {
  const { renderAsync } = await loadDocxPreview()
  target.body.replaceChildren()
  await renderAsync(data, target.body, target.head, {
    className: 'docx',
    inWrapper: true,
    ignoreWidth: false,
    ignoreHeight: true,
    breakPages: true,
    useBase64URL: true,
    renderAltChunks: false,
  })
  normalizeBulletSymbols(target)
  const style = target.createElement('style')
  style.textContent = WORD_PREVIEW_STYLE
  target.head.appendChild(style)
}

/** 页面宽于预览区域时整体等比缩小，保持原始版式；不放大。预览区域尺寸变化时重新调用。 */
export function fitWordPages(target: Document) {
  const wrapper = target.querySelector<HTMLElement>('.docx-wrapper')
  if (!wrapper) return
  wrapper.style.zoom = ''
  const pages = wrapper.querySelectorAll<HTMLElement>(':scope > section.docx')
  const pageWidth = Math.max(0, ...Array.from(pages, (page) => page.offsetWidth))
  if (!pageWidth) return
  const scale = Math.min(1, target.documentElement.clientWidth / (pageWidth + WORD_PAGE_GAP * 2))
  if (scale < 1) wrapper.style.zoom = String(scale)
}
