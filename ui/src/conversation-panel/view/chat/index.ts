import { computed, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { omit } from 'lodash'
import type { ShareLinkStore } from '../../components/message-list/share/index'
import type { ConversationApiAdapter, ConversationAppInfo } from '../../core/types'
import type { GetChatUserProfile, GetFileRequestHeaders } from '../index'
import type { ConversationBundle } from '../types'
import type { LocationQuery } from 'vue-router'
import { FILE_SOURCE_TYPE } from '@/api/enums'
import ApplicationApi from '@/api/chat/application'
import ConversationApi from '@/api/chat/conversation'
import FileApi from '@/api/chat/file'
import { CHAT_API_BASE_PATH } from '@/api/constants'
import { createMessageInputStore } from '../../components/message-input/index'
import { createMessageListStore } from '../../components/message-list/index'
import { createShareLinkStore } from '../../components/message-list/share/index'
import { createConversationListStore } from '../../left-sidebar/conversation-list/index'
import { createRightSidebarStore } from '../../right-sidebar/index'
import { APPLICATION_DISPLAY_SETTING_DEFAULT } from '@/constants/application'
import { t } from '@/locales'
import { useStore } from '@/stores/chat'
import { copyText } from '@/utils/clipboard'
/** chat 模式在通用组件 store 之外提供分享;debug 模式无分享。 */
export interface ChatConversationBundle extends ConversationBundle {
  share: ShareLinkStore
}

/** chat 模式的智能体与会话地址来源；单应用与门户的路由不同，由使用方提供。 */
export interface ChatConversationRouting {
  /** 当前对话的智能体 ID，v3 对话接口按智能体划分路径。 */
  getApplicationId: () => string
  /** 地址中的会话 ID，没有时为空字符串。 */
  getRouteChatId: () => string
  /** 将当前会话写入地址；会话 ID 为空表示新建对话。需保留地址栏参数（接口传参）。 */
  replaceChatId: (chatId: string) => void
  /** 地址栏参数，作为接口传参来源。 */
  getRouteQuery: () => LocationQuery
  /** 从地址中移除指定参数，不新增历史记录。 */
  removeRouteQuery: (key: string) => void
}

/** 单应用对话：智能体 ID 取自守卫写入的应用认证前置配置，会话地址为 /:accessToken/c/:chatId。 */
function useApplicationChatRouting(): ChatConversationRouting {
  const route = useRoute()
  const router = useRouter()
  const { auth } = useStore()

  return {
    getApplicationId: () => auth.applicationId ?? '',
    getRouteChatId: () => (typeof route.params.chatId === 'string' ? route.params.chatId : ''),
    replaceChatId: (chatId) => {
      const { accessToken } = route.params
      const { query } = route
      void router.replace(
        chatId ? { name: 'chat-home-detail', params: { accessToken, chatId }, query } : { name: 'chat-home', params: { accessToken }, query },
      )
    },
    getRouteQuery: () => route.query,
    removeRouteQuery: (key) => void router.replace({ query: omit(route.query, key) }),
  }
}

/** 当前对话用户档案：未加载时按需加载；无用户名（非登录认证）或加载失败返回 null。 */
export function createChatUserProfileGetter(): GetChatUserProfile {
  const { user } = useStore()
  return async () => {
    const profile = user.chatUserProfile ?? (await user.loadCurrentUser().catch(() => null))
    return profile?.username ? profile : null
  }
}

/** 文件请求头取当前对话用户 token，与 Chat API 请求一致。 */
export function createChatFileRequestHeaders(): GetFileRequestHeaders {
  const { auth } = useStore()
  return (): Record<string, string> => (auth.token ? { Authorization: `Bearer ${auth.token}` } : {})
}

/**
 * chat 模式:装配各组件 store。模式差异只在这里的 adapter。
 * 当前会话与地址双向同步，切换智能体时重新加载智能体信息与会话。
 */
export function createChatConversation(routing: ChatConversationRouting = useApplicationChatRouting()): ChatConversationBundle {
  const { getApplicationId, getRouteChatId, replaceChatId, getRouteQuery, removeRouteQuery } = routing
  const { user } = useStore()

  const api: ConversationApiAdapter = {
    feedback: (cid, rid, data) => ConversationApi.putConversationFeedback(getApplicationId(), cid, rid, data),
    // 门户首页尚未确定智能体时没有会话可加载
    pageConversations: (page, size) => {
      const applicationId = getApplicationId()
      return applicationId
        ? ConversationApi.getConversationPage(applicationId, page, size)
        : Promise.resolve({ records: [], current: page, size, total: 0 })
    },
    pageRecords: (cid, p, s) => ConversationApi.getConversationRecordPage(getApplicationId(), cid, p, s),
    recordDetail: (cid, rid) => ConversationApi.getConversationRecordDetail(getApplicationId(), cid, rid),
    remove: (id) => ConversationApi.deleteConversation(getApplicationId(), id),
    clear: () => ConversationApi.clearConversations(getApplicationId()),
    truncate: (cid, rid) => ConversationApi.truncateConversation(getApplicationId(), cid, rid),
    rename: (id, data) => ConversationApi.putConversation(getApplicationId(), id, data),
    chatMessage: (cid, data) => ConversationApi.postConversationMessage(getApplicationId(), cid, data),
    resumeMessage: (cid, rid) => ConversationApi.postResumeConversationMessage(getApplicationId(), cid, rid),
    uploadFile: (file, cid, onProgress) => FileApi.postUploadFile(file, cid, FILE_SOURCE_TYPE.CHAT, onProgress).request,
    cancel: (cid) => ConversationApi.postCancelConversationMessage(cid),
  }

  // 智能体完整信息，由 loadApplicationProfile 加载，注入各组件 store
  const appInfo = ref<ConversationAppInfo | null>(null)

  const list = createConversationListStore({
    pageConversations: api.pageConversations,
    remove: api.remove,
    clear: api.clear,
    rename: api.rename,
    account: computed(() => {
      const profile = user.chatUserProfile
      return profile?.username
        ? { nickName: profile.nick_name, username: profile.username, source: profile.source, token_quota: profile.token_quota }
        : null
    }),
    appInfo,
  })
  const msgs = createMessageListStore({
    feedback: api.feedback,
    pageRecords: api.pageRecords,
    recordDetail: api.recordDetail,
    chatMessage: api.chatMessage,
    resumeMessage: api.resumeMessage,
    cancel: api.cancel,
    truncate: api.truncate,
    uploadFile: api.uploadFile,
    getChatId: () => list.currentChatId.value,
    appInfo,
    speechAutoplay: true,
    textToSpeech: (text) => ConversationApi.postTextToSpeech(getApplicationId(), text),
  })
  list.bindLoader(msgs.load)
  const input = createMessageInputStore({
    conversations: list.conversations,
    getChatId: list.getChatId,
    renameChat: list.renameChat,
    composerResetSignal: list.composerResetSignal,
    messages: msgs.messages,
    truncateMessages: msgs.truncateFrom,
    streamLoading: msgs.streamLoading,
    replacedMessage: msgs.replacedMessage,
    sendMessage: msgs.sendMessage,
    uploadFile: msgs.uploadFile,
    getUrlFile: (url) => FileApi.getUrlFile(getApplicationId(), url),
    stop: msgs.stop,
    speechToText: (data) => ConversationApi.postSpeechToText(getApplicationId(), data),
    appInfo,
    getRouteQuery,
    // 门户首页、全部智能体页尚未确定智能体时禁止发送
    disabled: computed(() => !getApplicationId()),
  })
  const rightSidebar = createRightSidebarStore()
  // 生成分享链接后复制分享页地址(与 v2 一致为 {chat 部署路径}/share/{link})
  const share = createShareLinkStore({
    messages: msgs.messages,
    setShared: list.switchShared,
    share: (chatRecordIds) =>
      ConversationApi.postShareConversation(getApplicationId(), list.currentChatId.value, { chat_record_ids: chatRecordIds }).then(({ link }) =>
        copyText(`${window.location.origin}${CHAT_API_BASE_PATH.replace(/\/api$/, '')}/share/${link}`, t('chat.share.copiedMessage')),
      ),
  })

  // 加载智能体完整信息；切换智能体后旧请求晚到时丢弃
  const loadApplicationProfile = () => {
    const applicationId = getApplicationId()
    if (!applicationId) return
    ApplicationApi.getApplicationProfile(applicationId).then((profile) => {
      if (applicationId === getApplicationId()) appInfo.value = { ...APPLICATION_DISPLAY_SETTING_DEFAULT, ...profile }
    })
  }
  loadApplicationProfile()

  // 切换智能体（门户中打开其他智能体的会话）时停止当前生成，重新加载智能体信息与会话列表。
  // 必须先于会话 ID 监听创建：这里先打开新地址的会话，会话 ID 监听随后比较时即可跳过。
  watch(getApplicationId, () => {
    msgs.cancel()
    appInfo.value = null
    loadApplicationProfile()
    list.loadConversations()
    const chatId = getRouteChatId()
    if (chatId) list.selectConversation(chatId)
    else list.newConversation()
  })

  // 会话与地址同步：会话列表 Store 不感知路由，由 chat 模式在此处理；debug 模式的地址不含会话 ID，无需同步。
  // 新建对话时 currentChatId 置空；首条消息生成 ID 或切换会话时写入会话 ID。
  watch(
    () => list.currentChatId.value,
    (chatId) => {
      if (chatId !== getRouteChatId()) replaceChatId(chatId)
    },
  )
  // 浏览器前进、后退等地址变化时切换到对应会话
  watch(getRouteChatId, (chatId) => {
    if (chatId === list.currentChatId.value) return
    if (chatId) list.selectConversation(chatId)
    else list.newConversation()
  })
  // 地址中带会话 ID 时打开该会话；加载完成时已判断并开始续跑未完成的回答
  const routeConversationLoaded = getRouteChatId() ? list.selectConversation(getRouteChatId()) : undefined

  // 地址带 question 时自动提问一次：先从地址移除，避免写入会话 ID 时保留参数、刷新后重复发送。
  // 等智能体信息与地址会话加载完成，下一帧用户输入参数表单绑定校验后再发送；
  // 未发送（上一个回答仍在生成、必填参数未填等）时填入输入框，由用户手动发送。
  const routeQuestion = getRouteQuery().question
  if (typeof routeQuestion === 'string' && routeQuestion.trim()) {
    removeRouteQuery('question')
    // 构造时智能体信息必定仍在异步加载
    const appInfoLoaded = new Promise<void>((resolve) => {
      const stopAppInfo = watch(appInfo, (info) => {
        if (!info) return
        stopAppInfo()
        resolve()
      })
    })
    void Promise.all([appInfoLoaded, routeConversationLoaded])
      .then(() => nextTick())
      .then(() => input.sendQuestion(routeQuestion))
      .catch(() => false)
      .then((sent) => {
        if (!sent) input.question.value = routeQuestion.trim()
      })
  }

  return { appInfo, list, msgs, input, rightSidebar, share }
}
