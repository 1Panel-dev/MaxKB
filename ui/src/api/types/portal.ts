import type { Dict, OptionItem } from './common'

/** 门户分类选项及智能体已关联分类。 TODO xinxinwu  */
export interface PortalCategoryOption {
  id: string
  name: string
}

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
