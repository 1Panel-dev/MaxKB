/** 提供门户的智能体与历史对话接口。 */

import type { ResponsePage } from './core/types'
import type { ChatApplicationProfile, PortalApplicationCategory, PortalApplicationConversations } from '@/api/types'
import { get } from './core/request'

/** 获取当前用户可用的门户智能体分类及各分类的智能体数量。 */
const getPortalApplicationCategories = () => get<PortalApplicationCategory[]>('/v3/portal/application/category')

/** 分页获取门户可访问的智能体，支持按名称和分类筛选。 */
const getPortalApplicationPage = (page: number, size: number, name?: string, categoryId?: string | null) => {
  return get<ResponsePage<ChatApplicationProfile>>(`/v3/portal/application/${page}/${size}`, {
    name: name || undefined,
    category_id: categoryId || undefined,
  })
}

/** 分页获取门户可访问的智能体及各自最近的历史对话。 */
const getPortalConversationPage = (page: number, size: number) => {
  return get<ResponsePage<PortalApplicationConversations>>(`/v3/portal/chat/${page}/${size}`)
}

export default { getPortalApplicationCategories, getPortalApplicationPage, getPortalConversationPage }
