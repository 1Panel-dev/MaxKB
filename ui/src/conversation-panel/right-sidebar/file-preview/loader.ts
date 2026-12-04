import { onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import { useFileRequestHeaders } from '../../view/index'
import { t } from '@/locales'
import { downloadByURL } from '@/utils/common'

/** 取回文件内容，请求失败时抛出异常。 */
export async function fetchPreviewFile(url: string, init?: RequestInit) {
  const response = await fetch(url, init)
  if (!response.ok) throw new Error(String(response.status))
  return response
}

/**
 * 下载对话中的文件。有请求头凭证时先取回再保存，不依赖 iframe 中可能被拦截的跨站 cookie；
 * 没有请求头凭证或取回失败时退回链接下载。
 */
export async function downloadChatFile(url: string, name: string, headers: Record<string, string>) {
  if (!Object.keys(headers).length) {
    downloadByURL(url, name)
    return
  }
  let objectUrl: string
  try {
    objectUrl = URL.createObjectURL(await (await fetchPreviewFile(url, { headers })).blob())
  } catch {
    downloadByURL(url, name)
    return
  }
  const link = document.createElement('a')
  link.href = objectUrl
  link.download = name
  document.body.appendChild(link)
  link.click()
  link.remove()
  // 留出浏览器开始保存的时间再释放
  window.setTimeout(() => URL.revokeObjectURL(objectUrl), 60_000)
}

/**
 * 预览组件的加载状态：挂载时加载一次（面板按文件地址重建预览组件），卸载时中止请求并丢弃之后到达的结果。
 * load 通过 fetchFile 取文件，自动带上对话视图提供的请求头与中止信号。加载失败统一显示「文件加载失败」。
 */
export function usePreviewLoader<T>(load: (fetchFile: (url: string) => Promise<Response>) => Promise<T>) {
  const data = shallowRef<T>()
  const loading = ref(true)
  const error = ref('')
  const controller = new AbortController()
  const getFileRequestHeaders = useFileRequestHeaders()
  const fetchFile = (url: string) => fetchPreviewFile(url, { headers: getFileRequestHeaders(), signal: controller.signal })

  onMounted(async () => {
    try {
      const result = await load(fetchFile)
      if (!controller.signal.aborted) data.value = result
    } catch {
      if (!controller.signal.aborted) error.value = t('chat.filePreview.loadFailedMessage')
    } finally {
      if (!controller.signal.aborted) loading.value = false
    }
  })
  onBeforeUnmount(() => controller.abort())

  /** 加载成功后的后续步骤（如绘制）失败时调用 */
  const fail = () => {
    if (!controller.signal.aborted) error.value = t('chat.filePreview.loadFailedMessage')
  }

  return { data, loading, error, fail, signal: controller.signal }
}
