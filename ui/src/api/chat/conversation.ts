import type { ResponsePage } from './core/types'
import type { ChatFeedback, ChatLogRecord, ChatShareDetail, ChatShareLink, PortalConversationSummary } from '@/api/types'
import { del, get, post, postStream, put } from './core/request'
import { CHAT_API_BASE_PATH as chatApiBase } from '@/api/constants'
import { t } from '@/locales'

/** v3 对话接口均按智能体划分资源路径。 */
const getApplicationPath = (applicationId: string) => `/v3/application/${applicationId}`

/** 打开对话。 */
const getConversationOpen = (applicationId: string) => get(`${getApplicationPath(applicationId)}/open`)

/** 发送对话消息并返回原始流式响应。 */
const postConversationMessage = (applicationId: string, chatId: string, data: unknown) =>
  postStream(chatApiBase, `${getApplicationPath(applicationId)}/chat/${chatId}/chat_message`, data)

/** 取消对话消息生成。 */
const postCancelConversationMessage = (chatId: string) => post(`/v3/chat_message/${chatId}/cancel`, {})

/** 恢复对话消息流。对话端后端尚未提供该接口，路径与 Admin 调试对话保持一致。 */
const postResumeConversationMessage = (applicationId: string, chatId: string, chatRecordId: string) =>
  postStream(chatApiBase, `${getApplicationPath(applicationId)}/chat/${chatId}/chat_record/${chatRecordId}/resume_chat_message`)

/** 获取历史会话分页。 */
const getConversationPage = (applicationId: string, page: number, size: number) =>
  get<ResponsePage<PortalConversationSummary>>(`${getApplicationPath(applicationId)}/chat/${page}/${size}`)

/** 获取门户单个智能体的历史会话分页（懒加载），仅返回摘要，支持摘要模糊搜索。 */
const getPortalConversationPage = (applicationId: string, page: number, size: number, abstract?: string) =>
  get<ResponsePage<PortalConversationSummary>>(`/v3/portal/chat/${applicationId}/${page}/${size}`, abstract ? { abstract } : undefined)

/** 获取单条会话记录详情(含执行详情 execution_details、知识来源、tokens、耗时)。 */
const getConversationRecordDetail = (applicationId: string, chatId: string, chatRecordId: string) =>
  get<ChatLogRecord>(`${getApplicationPath(applicationId)}/chat/${chatId}/chat_record/${chatRecordId}`)

/** 获取会话记录分页。 */
const getConversationRecordPage = (applicationId: string, chatId: string, page: number, size: number) =>
  get<{ records: ChatLogRecord[] }>(`${getApplicationPath(applicationId)}/chat/${chatId}/chat_record/${page}/${size}`)

/** 截断会话：删除该记录及其之后的全部记录，如编辑提问前清除该轮及之后的对话。 */
const truncateConversation = (applicationId: string, chatId: string, chatRecordId: string) =>
  post(`${getApplicationPath(applicationId)}/chat/${chatId}/chat_record/${chatRecordId}/truncate`, {})

/** 删除会话。 */
const deleteConversation = (applicationId: string, chatId: string) => del(`${getApplicationPath(applicationId)}/chat/${chatId}`)

/** 修改会话信息。 */
const putConversation = (applicationId: string, chatId: string, data: unknown) => put(`${getApplicationPath(applicationId)}/chat/${chatId}`, data)

/** 生成会话记录分享链接，返回编码后的链接标识。 */
const postShareConversation = (applicationId: string, chatId: string, data: { chat_record_ids: string[] }) =>
  post<{ chat_record_ids: string[] }, { link: string }>(`${getApplicationPath(applicationId)}/chat/${chatId}/share_chat`, data)

/** 按对话摘要分页查询当前用户的分享记录。 */
const getShareLinkPage = (applicationId: string, page: number, size: number, abstract?: string) =>
  get<ResponsePage<ChatShareLink>>(`${getApplicationPath(applicationId)}/share_link/${page}/${size}`, abstract ? { abstract } : undefined)

/** 删除分享链接，保留原对话。 */
const deleteShareLink = (applicationId: string, link: string) => del(`${getApplicationPath(applicationId)}/share_link/${encodeURIComponent(link)}`)

/** 保存或撤销当前回答的反馈。 */
const putConversationFeedback = (applicationId: string, chatId: string, recordId: string, data: ChatFeedback) =>
  put(`${getApplicationPath(applicationId)}/chat/${chatId}/chat_record/${recordId}/vote`, data)

/** 获取公开分享的对话记录，无需智能体访问凭证。 */
const getShareConversation = (shareId: string) => get<ChatShareDetail>(`/share/${encodeURIComponent(shareId)}`)

/** 将语音转换为文字。 */
const postSpeechToText = (applicationId: string, data: unknown) => post(`${getApplicationPath(applicationId)}/speech_to_text`, data)

/** 将文字合成语音，返回音频 Blob；后端以 JSON 返回失败信息时抛出该信息，由调用方提示。 */
const postTextToSpeech = async (applicationId: string, text: string) => {
  const response = await postStream(chatApiBase, `${getApplicationPath(applicationId)}/text_to_speech`, { text })
  if (!response.ok || response.headers.get('Content-Type')?.includes('application/json')) {
    const body: { message?: string } | null = await response.json().catch(() => null)
    throw new Error(body?.message || t('chat.voice.synthesisFailedMessage'))
  }
  return response.blob()
}

/** 清空某个智能体的全部历史对话（当前对话用户）。 */
const clearConversations = (applicationId: string) => del(`${getApplicationPath(applicationId)}/chat/clear`)

export default {
  putConversationFeedback,
  getConversationOpen,
  postConversationMessage,
  postCancelConversationMessage,
  postResumeConversationMessage,
  getConversationPage,
  getPortalConversationPage,
  getConversationRecordDetail,
  getConversationRecordPage,
  truncateConversation,
  deleteConversation,
  putConversation,
  postShareConversation,
  getShareLinkPage,
  deleteShareLink,
  getShareConversation,
  postSpeechToText,
  postTextToSpeech,
  clearConversations,
}
