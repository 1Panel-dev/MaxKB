import { onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import { t } from '@/locales'

/** 下载预览文件，请求失败时抛出异常。 */
export async function fetchPreviewFile(url: string, signal?: AbortSignal) {
  const response = await fetch(url, { signal })
  if (!response.ok) throw new Error(String(response.status))
  return response
}

/**
 * 预览组件的加载状态：挂载时加载一次（面板按文件地址重建预览组件），卸载时中止请求并丢弃之后到达的结果。
 * 加载失败统一显示「文件加载失败」。
 */
export function usePreviewLoader<T>(load: (signal: AbortSignal) => Promise<T>) {
  const data = shallowRef<T>()
  const loading = ref(true)
  const error = ref('')
  const controller = new AbortController()

  onMounted(async () => {
    try {
      const result = await load(controller.signal)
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
