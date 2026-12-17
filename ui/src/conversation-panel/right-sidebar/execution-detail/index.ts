import { ref } from 'vue'
import type { ChatRecordMeta } from '../../core/types'

export type ExecutionDetails = NonNullable<ChatRecordMeta['executionDetails']>

/**
 * 执行详情面板 store：当前展示的执行详情数据与加载状态。
 * 由右侧栏 store 创建并组合，右侧开合与面板切换由右侧栏 store 维护。
 */
export function createExecutionDetailStore() {
  const executionDetails = ref<ExecutionDetails>([])
  const loading = ref(false)
  // 连续点击不同记录时只采用最后一次请求的结果
  let requestSeq = 0

  // 执行详情按需拉取：先清空并显示加载中，返回后写入；失败由请求层统一提示，面板显示空状态
  const loadExecutionDetails = async (load: () => ExecutionDetails | Promise<ExecutionDetails>) => {
    const seq = ++requestSeq
    executionDetails.value = []
    loading.value = true
    try {
      const details = await load()
      if (seq === requestSeq) executionDetails.value = details
    } catch {
      // 请求层统一提示错误
    } finally {
      if (seq === requestSeq) loading.value = false
    }
  }

  return { executionDetails, loading, loadExecutionDetails }
}

export type ExecutionDetailStore = ReturnType<typeof createExecutionDetailStore>
