import { computed, inject, ref } from 'vue'
import { v7 as uuidv7 } from 'uuid'
import type { SidePanelMode } from '../../core/layout/types'
import type { Conversation, ConversationAccount, ConversationApiAdapter, ConversationAppInfo } from '../../core/types'
import type { ParamsPage } from '@/api/chat/core/types'
import type { InjectionKey, Ref } from 'vue'

export const CONVERSATION_PAGE_SIZE = 50

// 由 Chat / Debug 入口注入本组件需要的会话接口。
export interface ConversationListDeps extends Pick<ConversationApiAdapter, 'pageConversations' | 'remove' | 'clear' | 'rename'> {
  /** 侧栏账户入口展示的当前用户。 */
  account: Readonly<Ref<ConversationAccount | null>>
  /** 当前智能体信息：只读，由 view 加载维护。 */
  appInfo: Readonly<Ref<ConversationAppInfo | null>>
}

/** 管理左侧会话列表、当前会话和侧栏展示状态。 */
export function createConversationListStore(deps: ConversationListDeps) {
  const { pageConversations, remove, clear, rename, account, appInfo } = deps

  // 侧栏开合
  const leftSideOpen = ref(true)

  const toggleLeftSide = () => (leftSideOpen.value = !leftSideOpen.value)

  // 布局模式由 View 创建后绑定，分享入口统一在抽屉模式下收起左栏。
  let leftSideMode: Readonly<Ref<SidePanelMode>> | undefined
  const bindLeftSideMode = (mode: Readonly<Ref<SidePanelMode>>) => (leftSideMode = mode)
  const isShared = ref<boolean>(false)
  const switchShared = (share: boolean) => {
    isShared.value = share
    if (share && leftSideMode?.value === 'drawer') leftSideOpen.value = false
  }

  const conversations = ref<Conversation[]>([])
  const loadConversationPage = ({ currentPage, pageSize }: ParamsPage) => pageConversations(currentPage, pageSize)

  // 加载当前智能体的第一页会话。
  const loadConversations = () =>
    pageConversations(1, CONVERSATION_PAGE_SIZE)
      .then(({ records }) => {
        conversations.value = records
      })
      .catch(() => {})

  // 当前会话与输入区重置
  const currentChatId = ref('')
  const currentConversation = computed(() => conversations.value.find((conversation) => conversation.id === currentChatId.value) || null)
  // 新建或切换会话时递增，由 message-input 监听并清空暂存文件与输入。
  const composerResetSignal = ref(0)

  // View 在两个 Store 创建后绑定加载方法，避免与 message-list 循环初始化。
  let loadMessages: () => void | Promise<void> = () => {}
  const bindLoader = (loader: () => void | Promise<void>) => (loadMessages = loader)

  const resetComposer = () => {
    composerResetSignal.value++
  }

  // 仅在需要时生成会话 ID，保证上传文件的 source_id 与发送消息使用同一 ID。
  const getChatId = () => {
    if (currentChatId.value) return currentChatId.value
    currentChatId.value = uuidv7()
    return currentChatId.value
  }

  // 消息加载会读取 currentChatId，必须先更新 ID 再触发加载。
  const selectConversation = (id: string) => {
    resetComposer()
    currentChatId.value = id
    return loadMessages()
  }

  const newConversation = () => {
    resetComposer()
    currentChatId.value = ''
    loadMessages()
  }

  // 会话维护：请求成功后更新本地列表。
  const deleteChat = async (id: string) => {
    await remove(id)
    const conversationIndex = conversations.value.findIndex((conversation) => conversation.id === id)
    if (conversationIndex >= 0) conversations.value.splice(conversationIndex, 1)

    if (currentChatId.value === id) {
      currentChatId.value = conversations.value[0]?.id || ''
      loadMessages()
    }
  }

  const clearConversations = async () => {
    if (clear) {
      await clear()
      conversations.value = []
      newConversation()
      return
    }

    // 调试端仅支持单条删除，先收集所有 ID，避免边翻页边删除导致漏项。
    const chatIds = new Set<string>()
    for (let page = 1; ; page++) {
      const { records, current, size, total } = await pageConversations(page, CONVERSATION_PAGE_SIZE)
      if (current !== page || (!records.length && total > 0)) return
      for (const { id } of records) chatIds.add(id)
      if (current * size >= total) break
    }
    newConversation()
    for (const id of chatIds) await deleteChat(id)
  }

  const renameChat = async (id: string, name: string) => {
    await rename(id, { abstract: name })
    const conversation = conversations.value.find((conversation) => conversation.id === id)
    if (conversation) conversation.abstract = name
  }

  return {
    isShared,
    switchShared,
    bindLeftSideMode,
    conversations,
    currentChatId,
    currentConversation,
    appInfo,
    account,
    leftSideOpen,
    composerResetSignal,
    loadConversations,
    loadConversationPage,
    resetComposer,
    getChatId,
    bindLoader,
    selectConversation,
    newConversation,
    deleteChat,
    clearConversations,
    renameChat,
    toggleLeftSide,
  }
}

export type ConversationListStore = ReturnType<typeof createConversationListStore>

// 会话视图内共享 Store
export const CONVERSATION_LIST_KEY: InjectionKey<ConversationListStore> = Symbol('conversation-list')

export function useConversationListStore(): ConversationListStore {
  const store = inject(CONVERSATION_LIST_KEY)
  if (!store) throw new Error('useConversationListStore 必须在 ConversationView 内使用')
  return store
}
