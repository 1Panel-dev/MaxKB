/** Chat 与 Portal 入口共用的认证前置配置、登录与对话用户档案类型。 */

import type { ChatUserTokenQuota } from './chat-user'
import type { LoginMethod } from './login'

/** 认证前置配置，应用与门户共用结构，差异字段放在 `meta`。 */
export interface AuthProfile<Meta = Record<string, never>> {
  max_attempts: number
  enable_auth: boolean
  login_value: LoginMethod[]
  /** 单应用实际勾选的登录方式，不包含后端为账号登录补充的 LOCAL。 */
  configured_login_value?: LoginMethod[]
  default_value?: LoginMethod
  rsa_key: string
  logo: string
  custom_theme?: { theme_color?: string; header_font_color?: string } | null
  edition?: string
  /** 当前 license 是否有效；专业版、企业版据此判断授权相关能力。 */
  license_is_valid?: boolean
  meta: Meta
}

export interface ApplicationAuthProfileMeta {
  application_id: string
  application_name: string
  /** 应用是否已发布；未发布的应用不能对话。 */
  is_publish: boolean
  show_login_button?: boolean
}

export interface PortalAuthProfileMeta {
  portal_name: string
}

/** 单应用对话的认证前置配置。 */
export type ApplicationAuthProfile = AuthProfile<ApplicationAuthProfileMeta>

/** 门户的认证前置配置。 */
export type PortalAuthProfile = AuthProfile<PortalAuthProfileMeta>

export interface ChatLoginRequest {
  username: string
  password?: string
  captcha?: string
  encryptedData?: string
}

export interface ChatLoginResponse {
  token: string
}

/** 当前登录的对话用户档案。 */
export interface ChatUserProfile {
  id: string
  username: string
  nick_name: string
  email: string
  language?: string | null
  source: string
  token_quota: Omit<ChatUserTokenQuota, 'period_end'> | null
}
