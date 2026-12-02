/** 管理 Admin 认证凭证及登录前可访问的平台公开档案。 */

import { defineStore } from 'pinia'
import type { BaseProfile, LoginRequest } from '@/api/admin/auth/types'
import BaseInfoApi from '@/api/admin/auth/base-info'
import ExternalLoginApi from '@/api/admin/auth/external-login'
import LoginApi from '@/api/admin/auth/login'
import { useThemeStore } from './theme'
import { useUserStore } from './user'
import { ADMIN_STORAGE_KEY } from '@/constants/storage-key'

interface AuthState {
  baseProfile: BaseProfile | null
  token: string
}

export const useAuthStore = defineStore('auth', {
  state: (): AuthState => ({ baseProfile: null, token: localStorage.getItem(ADMIN_STORAGE_KEY.TOKEN) ?? '' }),

  getters: {
    isAuthenticated: (state) => Boolean(state.token),
    showXpack: (state) => Boolean(state.baseProfile && state.baseProfile.edition !== 'CE'),
    isExpire: (state) => Boolean(state.baseProfile && state.baseProfile.edition !== 'CE' && !state.baseProfile.license_is_valid),
    isCE: (state) => state.baseProfile?.edition === 'CE', // 社区版
    isPE: (state) => state.baseProfile?.edition === 'PE' && state.baseProfile.license_is_valid, // 专业版
    isEE: (state) => state.baseProfile?.edition === 'EE' && state.baseProfile.license_is_valid, // 企业版
  },

  actions: {
    asyncLogin(loginRequest: LoginRequest) {
      return LoginApi.postLogin(loginRequest).then((response) => this.setToken(response.token))
    },

    asyncLdapLogin(loginRequest: LoginRequest) {
      return LoginApi.postLdapLogin(loginRequest).then((response) => this.setToken(response.token))
    },

    /** 使用钉钉扫码授权码登录。 */
    asyncLoginWithDingTalk(code: string) {
      return ExternalLoginApi.getDingTalkCallback(code).then(({ token }) => {
        if (!token) return false
        this.setToken(token)
        return true
      })
    },

    /** 使用钉钉客户端授权码登录。 */
    loginWithDingTalkClient(code: string) {
      return ExternalLoginApi.getDingTalkOauthCallback(code).then(({ token }) => {
        this.setToken(token)
        return token
      })
    },

    /** 使用飞书客户端授权码登录。 */
    loginWithLarkClient(code: string) {
      return ExternalLoginApi.getLarkOauthCallback(code).then(({ token }) => {
        this.setToken(token)
        return token
      })
    },

    /** 加载并缓存登录前所需的平台公开档案。 */
    loadBaseProfile() {
      if (this.baseProfile) return Promise.resolve(this.baseProfile)

      return BaseInfoApi.getBaseProfile().then((baseProfile) => {
        this.baseProfile = baseProfile
        return baseProfile
      })
    },

    /** 加载公开平台档案，并按版本加载服务端主题或恢复默认主题。 */
    loadPlatformProfile() {
      return this.loadBaseProfile().then((baseProfile) => {
        const theme = useThemeStore()
        if (this.isPE || this.isEE) {
          return theme.loadThemeInfo().then(() => baseProfile)
        }

        theme.resetTheme()
        return baseProfile
      })
    },

    /** 加载登录态档案；当前用户始终与基础档案和版本对应的主题一起刷新。 */
    loadAuthBaseProfile() {
      return this.loadBaseProfile().then(() => {
        const currentUserRequest = useUserStore().loadCurrentUser()
        const theme = useThemeStore()
        const themeRequest = this.isPE || this.isEE ? theme.loadThemeInfo() : Promise.resolve(theme.resetTheme())

        return Promise.all([currentUserRequest, themeRequest]).then(([currentUser]) => currentUser)
      })
    },

    /** 保存当前登录凭证。 */
    setToken(token: string) {
      if (token !== this.token) useUserStore().clearCurrentUser()
      this.token = token
      localStorage.setItem(ADMIN_STORAGE_KEY.TOKEN, token)
    },

    /** 清除当前登录凭证。 */
    clearToken() {
      this.token = ''
      localStorage.removeItem(ADMIN_STORAGE_KEY.TOKEN)
      localStorage.removeItem(ADMIN_STORAGE_KEY.WORKSPACE_ID)
      useUserStore().clearCurrentUser()
    },
  },
})
