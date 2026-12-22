import type { Dict, OptionItem } from './common'

export interface PortalAuthConfig extends Dict<unknown> {
  type?: string
  login_value?: string[]
  max_attempts?: number
  failed_attempts?: number
  lock_time?: number
  system_options?: OptionItem<string>[]
}

export interface PortalSetting {
  id: string
  name: string
  description: string | null
  logo: string | null
  enable_public_access: boolean
  enable_api: boolean
  enable_agent_mcp_service: boolean
  enable_knowledge_base_api: boolean
  enable_auth: boolean
  auth_config: PortalAuthConfig
  enable_cors: boolean
  cross_domain_list: string[]
}

export type PortalSettingPayload = Partial<Omit<PortalSetting, 'id'>>

/** 门户分类选项及智能体已关联分类。 TODO xinxinwu  */
export interface PortalCategoryOption {
  id: string
  name: string
}

/** 门户智能体分页返回的分类，只有“全部”包含可用智能体总数。 */
export type PortalApplicationCategory = PortalCategoryOption | { id: null; name: string; total: number }

/** 门户分类列表。 */
export interface PortalCategory {
  id: string
  name: string
  sort_order: number
  associated_count: number
  create_time: string
}

/** 门户分类关联智能体列表。 */
export interface PortalCategoryApplication {
  id: string
  name: string
  desc: string | null
  workspace_id: string
  workspace_name: string
  nick_name: string
  create_time: string
}

/** 创建门户分类。 */
export interface PortalCategoryCreatePayload {
  names: string[]
}

/** 门户分类创建结果。 */
export interface PortalCategoryCreateResult {
  created_count: number
  skipped_count: number
}

/** 修改门户分类名称。 */
export interface PortalCategoryRenamePayload {
  name: string
}

/** 批量删除门户分类。 */
export interface PortalCategoryBatchDeletePayload {
  id_list: string[]
}

/** 调整门户分类顺序。 */
export interface PortalCategorySortPayload {
  category_id: string
  target_category_id: string
  position: 'before' | 'after'
}
