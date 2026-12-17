import { inject, ref } from 'vue'
import type { ChatMessage, ChatRecordMeta, ConversationAppInfo } from '../../core/types'
import type { ChatLogRecord } from '@/api/types'
import type { InjectionKey, Ref } from 'vue'

// 只读会话记录(如对话日志):只分页拉取历史记录,不发送、不续跑、不流式。
// 与 message-list 刻意不共用 store 约定,也不注入 MESSAGE_LIST_KEY,表单等内容项因此自动只读。
export interface LogMessageListDeps {
  pageRecords: (chatId: string, page: number, size: number) => Promise<{ records: ChatLogRecord[] }>
  /** 单条记录详情，点击执行详情时按需拉取。 */
  recordDetail: (chatId: string, chatRecordId: string) => Promise<ChatLogRecord>
  getChatId: () => string
  /** 当前智能体信息：只读，由 view 加载维护。 */
  appInfo: Readonly<Ref<ConversationAppInfo | null>>
}

// 从后端 chat_record(reset_chat_record 结构)提取底部信息栏数据
const buildRecordMeta = (raw: ChatLogRecord): ChatRecordMeta => ({
  createTime: raw.create_time,
  messageTokens: raw.message_tokens || 0,
  answerTokens: raw.answer_tokens || 0,
  runTime: raw.run_time || 0,
  paragraphList: raw.paragraph_list || [],
  executionDetails: raw.execution_details,
  feedback: { vote_status: raw.vote_status ?? '-1', vote_reason: raw.vote_reason, vote_other_content: raw.vote_other_content },
})

export function createLogMessageListStore(deps: LogMessageListDeps) {
  const { pageRecords, recordDetail, getChatId, appInfo } = deps

  const messages = ref<ChatMessage[]>([])
  // 保留原始记录，供日志修正功能按 ID 读取问题与标注状态。
  const recordsById = ref<Record<string, ChatLogRecord>>({})
  const loading = ref(false)

  const pageSize = 30
  const currentPage = ref(1)
  const hasMore = ref(false)

  // 接口按最新在前分页:页内 reverse 成正序,更旧的页拼到前面
  const loadMessages = async (cid: string, page = 1) => {
    loading.value = true
    try {
      const res = await pageRecords(cid, page, pageSize)
      const records = [...(res?.records || [])].reverse()
      for (const record of records) recordsById.value[record.id] = record
      const result = records.flatMap((record): ChatMessage[] => [
        { role: 'USER', content: [record.question], id: record.id + '_USER' },
        {
          role: 'ASSISTANT',
          content: record.messages,
          id: record.id + '_ASSISTANT',
          recordId: record.id,
          record: buildRecordMeta(record),
        },
      ])
      messages.value = page === 1 ? result : [...result, ...messages.value]
      currentPage.value = page
      hasMore.value = records.length >= pageSize
      return records.length > 0
    } catch {
      // 静默处理
      return false
    } finally {
      loading.value = false
    }
  }

  // 切换记录时由使用方主动调用。先清空再拉:无消息时的 loading 即首页加载
  const load = async () => {
    const cid = getChatId()
    messages.value = []
    recordsById.value = {}
    currentPage.value = 1
    hasMore.value = false
    if (!cid) return
    await loadMessages(cid, 1)
  }

  const loadMore = async (): Promise<boolean> => {
    const cid = getChatId()
    if (!hasMore.value || loading.value || !cid) return false
    return loadMessages(cid, currentPage.value + 1)
  }

  // 执行详情数据量大，分页不返回：点击时按记录拉取详情并缓存到底部信息栏
  const loadExecutionDetails = async (message: ChatMessage) => {
    const cached = message.record?.executionDetails
    if (cached) return cached
    const cid = getChatId()
    if (!cid || !message.recordId) return []
    const details = (await recordDetail(cid, message.recordId)).execution_details || []
    if (message.record) message.record.executionDetails = details
    return details
  }

  return { appInfo, messages, recordsById, loading, hasMore, load, loadMore, loadExecutionDetails }
}

export type LogMessageListStore = ReturnType<typeof createLogMessageListStore>

export const LOG_MESSAGE_LIST_KEY: InjectionKey<LogMessageListStore> = Symbol('log-message-list')

export function useLogMessageListStore(): LogMessageListStore {
  const store = inject(LOG_MESSAGE_LIST_KEY)
  if (!store) throw new Error('useLogMessageListStore 必须在提供 LOG_MESSAGE_LIST_KEY 的视图内使用')
  return store
}
