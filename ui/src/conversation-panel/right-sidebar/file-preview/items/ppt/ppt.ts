import { ref } from 'vue'
import type { PptxViewer } from '@aiden0z/pptx-renderer'
import { t } from '@/locales'

type PptxRendererModule = typeof import('@aiden0z/pptx-renderer')

// pptx-renderer 体积较大，首次预览时才加载
let pptxRendererLoader: Promise<PptxRendererModule> | undefined
function loadPptxRenderer() {
  pptxRendererLoader ??= import('@aiden0z/pptx-renderer')
  return pptxRendererLoader
}

/**
 * PPTX 渲染器：按幻灯片列表绘制为 HTML/SVG，宽度随面板自适应，滚动到附近时才挂载幻灯片。
 * 文件按不可信内容处理：限制 ZIP 解压规模，不请求外部图片与媒体，不加载 PDF 兜底预览；
 * 渲染器只输出内联样式，超链接已过滤 javascript: 等协议。切换文件或销毁时释放 blob 地址与图表实例。
 */
export function createPptRenderer() {
  const loading = ref(false)
  const error = ref('')

  // 每次加载递增，晚到的旧结果丢弃
  let token = 0
  let viewer: PptxViewer | null = null
  let abortController: AbortController | null = null

  const release = () => {
    abortController?.abort()
    abortController = null
    viewer?.destroy()
    viewer = null
  }

  /** target 为放置幻灯片的容器，scrollTarget 为其滚动容器，用于按可见区域挂载幻灯片；headers 随文件请求发送。 */
  async function render(target: HTMLElement, scrollTarget: HTMLElement, url: string, headers?: Record<string, string>) {
    const current = ++token
    release()
    target.replaceChildren()
    scrollTarget.scrollTop = 0
    loading.value = true
    error.value = ''
    const controller = new AbortController()
    abortController = controller
    try {
      const response = await fetch(url, { headers, signal: controller.signal })
      if (!response.ok) throw new Error(String(response.status))
      const [data, { PptxViewer, RECOMMENDED_ZIP_LIMITS }] = await Promise.all([response.arrayBuffer(), loadPptxRenderer()])
      if (current !== token) return
      const openedViewer = new PptxViewer(target, {
        fitMode: 'contain',
        scrollContainer: scrollTarget,
        zipLimits: RECOMMENDED_ZIP_LIMITS,
        externalMedia: 'block',
        pdfjs: false,
      })
      viewer = openedViewer
      await openedViewer.open(data, { renderMode: 'list', listOptions: { windowed: true }, signal: controller.signal })
    } catch {
      if (current === token) error.value = t('chat.filePreview.loadFailedMessage')
    } finally {
      if (current === token) loading.value = false
    }
  }

  function destroy() {
    token++
    release()
  }

  return { loading, error, render, destroy }
}
