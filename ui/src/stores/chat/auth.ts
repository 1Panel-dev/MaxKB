/**
 * 管理对话端的认证前置配置与当前 token。
 *
 * 门户与各单应用是不同的认证场景（scope）：门户为 `PORTAL_AUTH_SCOPE`，单应用为其 accessToken。
 * Store 只保存当前场景的一份 token，各场景的 token 在本地存储中分别保存。
 */

import { defineStore } from 'pinia'
import type { ApplicationAuthProfileMeta, AuthProfile, ChatLoginRequest } from '@/api/types'
import ChatAuthApi from '@/api/chat/auth'
import { CHAT_STORAGE_KEY, getApplicationTokenStorageKey } from './storage-key'
import { useChatThemeStore } from './theme'
import { useChatUserStore } from './user'

/** 门户的认证场景；accessToken 为 16 位十六进制字符串，不会与之重名。 */
export const PORTAL_AUTH_SCOPE = 'portal'

function isPortalScope(scope: string) {
  return scope === PORTAL_AUTH_SCOPE
}

/** 门户场景不向接口传 accessToken。 */
function getAccessToken(scope: string) {
  return isPortalScope(scope) ? undefined : scope
}

function getTokenStorageKey(scope: string) {
  return isPortalScope(scope) ? CHAT_STORAGE_KEY.PORTAL_TOKEN : getApplicationTokenStorageKey(scope)
}

/** 读取本地保存的 token，包括已失效的；匿名认证与登录时携带，后端据此沿用同一对话用户。 */
function getSavedToken(scope: string) {
  return localStorage.getItem(getTokenStorageKey(scope)) || undefined
}

/** 匿名认证颁发的 token 的登录方式。 */
const ANONYMOUS_LOGIN_TYPE = 'ANNOTATION'

/**
 * 判断是否为匿名认证颁发的 token。token 为 Django signing 格式「base64url(JSON):时间戳:签名」，
 * 前端只读取载荷中的 `login_type`，不校验签名；无法解析时视为非匿名，交由后端校验。
 */
export function isAnonymousToken(token: string) {
  const [payload] = token.split(':')
  // 以 . 开头的载荷经过压缩，后端未使用
  if (!payload || payload.startsWith('.')) return false
  try {
    const tokenDetails = JSON.parse(atob(payload.replace(/-/g, '+').replace(/_/g, '/'))) as { login_type?: string }
    return tokenDetails.login_type === ANONYMOUS_LOGIN_TYPE
  } catch {
    return false
  }
}

interface ChatAuthState {
  /** 当前认证场景，只在守卫放行前切换。 */
  scope: string
  token: string
  /** 本次页面中已失效（401）的 token；仍保留在本地存储中，供重新认证时携带。 */
  expiredToken: string
  /** 初始化失败的对话地址；只在该地址展示服务不可用，避免影响其他应用或分享页。 */
  unavailablePath: string
  authProfile: AuthProfile<unknown> | null
}

export const useChatAuthStore = defineStore('chat-auth', {
  state: (): ChatAuthState => ({ scope: '', token: '', expiredToken: '', unavailablePath: '', authProfile: null }),

  getters: {
    isAuthenticated: (state) => Boolean(state.token),
    isPortal: (state) => isPortalScope(state.scope),
    /** 当前单应用的 accessToken；门户场景为 undefined。 */
    accessToken: (state) => getAccessToken(state.scope),
    /** 当前单应用的智能体 ID；门户场景为 undefined，由路由参数提供。 */
    applicationId(state): string | undefined {
      if (isPortalScope(state.scope)) return undefined
      return (state.authProfile?.meta as ApplicationAuthProfileMeta | undefined)?.application_id
    },
    /** 专业版 */
    isPE: (state) => state.authProfile?.edition === 'PE' && Boolean(state.authProfile.license_is_valid),
    /** 企业版 */
    isEE: (state) => state.authProfile?.edition === 'EE' && Boolean(state.authProfile.license_is_valid),
  },

  actions: {
    /** 读取指定场景已保存的有效 token，不改变当前场景；已失效的 token 视为没有。 */
    getStoredToken(scope: string) {
      const token = getSavedToken(scope) ?? ''
      return token === this.expiredToken ? '' : token
    },

    /** 获取并应用指定场景的认证前置主题；与当前场景相同时复用配置。 */
    fetchAuthProfile(scope: string): Promise<AuthProfile<unknown>> {
      const profileRequest =
        scope === this.scope && this.authProfile
          ? Promise.resolve(this.authProfile)
          : isPortalScope(scope)
            ? ChatAuthApi.getPortalAuthProfile()
            : ChatAuthApi.getApplicationAuthProfile(scope)

      return profileRequest.then((authProfile) => {
        useChatThemeStore().setTheme(authProfile.custom_theme?.theme_color)
        return authProfile
      })
    },

    /** 切换当前场景，由守卫在放行前调用。 */
    activate(scope: string, authProfile: AuthProfile<unknown>) {
      if (scope !== this.scope) useChatUserStore().clearCurrentUser()
      this.unavailablePath = ''
      this.scope = scope
      this.authProfile = authProfile
      this.token = this.getStoredToken(scope)
    },

    /** 获取并保存指定场景的匿名访问 token，携带本地保存的 token 以沿用同一对话用户。 */
    postAnonymousAuth(scope: string) {
      return ChatAuthApi.postAnonymousAuth(getAccessToken(scope), getSavedToken(scope)).then((token) => {
        this.setToken(token, scope)
        return token
      })
    },

    /** 使用账号登录当前场景，携带本地保存的 token。 */
    login(loginRequest: ChatLoginRequest) {
      return ChatAuthApi.postLogin(loginRequest, getAccessToken(this.scope), getSavedToken(this.scope)).then(({ token }) => {
        this.setToken(token, this.scope)
        return token
      })
    },

    /** 使用 LDAP 账号登录当前场景，携带本地保存的 token。 */
    ldapLogin(loginRequest: ChatLoginRequest) {
      return ChatAuthApi.postLdapLogin(loginRequest, getAccessToken(this.scope), getSavedToken(this.scope)).then(({ token }) => {
        this.setToken(token, this.scope)
        return token
      })
    },

    /** 使用钉钉扫码授权码登录当前场景。 */
    loginWithDingTalk(code: string) {
      return ChatAuthApi.getDingTalkCallback(code, getAccessToken(this.scope)).then(({ token }) => {
        if (!token) return false
        this.setToken(token, this.scope)
        return true
      })
    },

    /** 使用钉钉客户端授权码进行免密登录。 */
    loginWithDingTalkClient(code: string) {
      const scope = this.scope
      return ChatAuthApi.getDingTalkOauthCallback(code, getAccessToken(scope)).then(({ token }) => {
        this.setToken(token, scope)
        return token
      })
    },

    /** 使用飞书客户端授权码进行免密登录。 */
    loginWithLarkClient(code: string) {
      const scope = this.scope
      return ChatAuthApi.getLarkOauthCallback(code, getAccessToken(scope)).then(({ token }) => {
        this.setToken(token, scope)
        return token
      })
    },

    /** 退出当前场景的登录状态。 */
    logout() {
      return ChatAuthApi.postLogout(this.accessToken).then(() => this.clearToken())
    },

    /** 保存指定场景的 token；是当前场景时同步到 Store。 */
    setToken(token: string, scope: string) {
      localStorage.setItem(getTokenStorageKey(scope), token)
      if (scope !== this.scope) return

      if (token !== this.token) useChatUserStore().clearCurrentUser()
      this.token = token
    },

    /** 当前 token 失效（401）：Store 中清除，本地存储保留，重新认证时携带。 */
    expireToken() {
      this.expiredToken = getSavedToken(this.scope) ?? ''
      this.token = ''
      useChatUserStore().clearCurrentUser()
    },

    /**
     * 清除当前场景本地保存的 token，如退出登录。
     * 文件凭证 cookie（mk_file_auth）为 HttpOnly，前端无法清除，由退出登录、修改密码接口的响应删除。
     */
    clearToken() {
      localStorage.removeItem(getTokenStorageKey(this.scope))
      this.token = ''
      useChatUserStore().clearCurrentUser()
    },
  },
})
