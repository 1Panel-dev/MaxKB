<script setup lang="ts">
import { computed, onBeforeMount, ref } from 'vue'
import type { RouteLocationRaw } from 'vue-router'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft } from '@element-plus/icons-vue'
import { v7 as uuidv7 } from 'uuid'
import { useI18n } from 'vue-i18n'
import type { ApplicationAuthProfileMeta, LoginConfig, LoginMethod, PortalAuthProfileMeta } from '@/api/types'
import type { LoginService } from '@/views/login/types'
import { LOGIN_METHOD } from '@/api/enums'
import ChatAuthApi from '@/api/chat/auth'
import { CHAT_API_BASE_PATH } from '@/api/constants'
import NoService from '@/views/chat/error/NoService.vue'
import LoginModePanel from '@/views/login/components/LoginModePanel.vue'
import { hasLocalLoginMethod } from '@/views/login/constants'
import { getDingTalkClientAuthCode } from '@/views/login/dingtalk-client-login'
import { getLarkClientAuthCode } from '@/views/login/lark-client-login'
import { getLoginSuccessRoute } from '@/router/chat'
import { useStore } from '@/stores/chat'

defineOptions({ name: 'ChatLogin' })

// 门户登录与单应用登录共用本页，场景由守卫切换到 Store 的当前认证场景
const route = useRoute()
const { t } = useI18n({ useScope: 'global' })
const router = useRouter()
const { auth } = useStore()
const unavailable = computed(() => auth.unavailablePath === route.fullPath)
const isClientLoggingIn = ref(false)
const loginTitle = computed(() => {
  if (auth.isPortal) {
    return (auth.authProfile?.meta as PortalAuthProfileMeta | undefined)?.portal_name || t('portal.loginTitle')
  }
  return (auth.authProfile?.meta as ApplicationAuthProfileMeta | undefined)?.application_name || t('auth.login.label')
})

// 认证前置配置只有可用登录方式，默认登录方式优先取后端配置，再依次回退本地、LDAP、第一个可用方式
const loginConfig = computed<LoginConfig>(() => {
  const loginMethods = auth.authProfile?.login_value?.length ? auth.authProfile.login_value : [LOGIN_METHOD.LOCAL]
  const configuredDefault = auth.authProfile?.default_value
  const defaultLoginMethod =
    (configuredDefault && loginMethods.includes(configuredDefault) ? configuredDefault : undefined) ??
    [LOGIN_METHOD.LOCAL, LOGIN_METHOD.LDAP].find((method) => loginMethods.includes(method)) ??
    loginMethods[0] ??
    LOGIN_METHOD.LOCAL
  return { default_value: defaultLoginMethod, login_methods: loginMethods, max_attempts: auth.authProfile?.max_attempts ?? 1 }
})

/** 第三方认证回调后需要恢复的当前查询参数，如守卫记录的 redirect。 */
const getRouteQueryString = () => {
  const queryParams = new URLSearchParams()
  Object.entries(route.query).forEach(([key, value]) => {
    if (typeof value === 'string') queryParams.append(key, value)
  })
  return queryParams.toString()
}

// 回调地址携带 accessToken 和当前查询参数，后端据此回到对应应用的登录场景
const getExternalLoginUrl = (authType: LoginMethod): Promise<string> => {
  if (![LOGIN_METHOD.CAS, LOGIN_METHOD.OIDC, LOGIN_METHOD.OAUTH2].some((method) => method === authType)) return Promise.resolve('')

  return ChatAuthApi.getExternalAuthSetting(authType).then(({ config }) => {
    if (!config) return ''

    const { accessToken } = auth
    // accessToken 统一放到回调地址的 query 参数中，不再拼接路径段
    const params = new URLSearchParams()
    if (accessToken) params.set('accessToken', accessToken)
    new URLSearchParams(getRouteQueryString()).forEach((value, key) => {
      if (key !== 'accessToken' && key !== 'access_token') params.append(key, value)
    })
    const queryString = params.toString()
    const separator = config.redirectUrl.includes('?') ? '&' : '?'
    const callbackUrl = `${config.redirectUrl}${queryString ? `${separator}${queryString}` : ''}`
    if (authType === LOGIN_METHOD.CAS) {
      if (!config.ldpUri) return ''
      const separator = config.ldpUri.includes('?') ? '&' : '?'
      return `${config.ldpUri}${separator}service=${encodeURIComponent(callbackUrl)}`
    }
    if (authType === LOGIN_METHOD.OIDC) {
      if (!config.authEndpoint || !config.clientId) return ''
      const scope = config.scope || 'openid+profile+email'
      let url = `${config.authEndpoint}?client_id=${config.clientId}&redirect_uri=${encodeURIComponent(callbackUrl)}&response_type=code&scope=${scope}`
      if (config.state) url += `&state=${encodeURIComponent(config.state)}`
      return url
    }

    // OAuth2 通过 state 透传 accessToken
    if (!config.authEndpoint || !config.clientId) return ''
    const state = accessToken ? `${uuidv7()}_${accessToken}` : uuidv7()
    let url = `${config.authEndpoint}?client_id=${config.clientId}&response_type=code&redirect_uri=${config.redirectUrl}&state=${state}`
    if (config.scope) url += `&scope=${config.scope}`
    return url
  })
}

const getLarkRedirectUri = () => {
  const queryParams = new URLSearchParams(getRouteQueryString())
  if (auth.accessToken) queryParams.set('accessToken', auth.accessToken)
  const queryString = queryParams.toString()
  return `${window.location.origin}${CHAT_API_BASE_PATH}/auth/lark${queryString ? `?${queryString}` : ''}`
}

// 守卫或账户菜单记录的站内原地址
const getRedirectPath = () => {
  const { redirect } = route.query
  return typeof redirect === 'string' && redirect.startsWith('/') ? redirect : ''
}

const getHomeRoute = (): RouteLocationRaw => {
  if (auth.accessToken) return { name: 'chat-home', params: { accessToken: auth.accessToken } }
  return { name: 'portal-home' }
}

const loginService: LoginService = {
  get rsaKey() {
    return auth.authProfile?.rsa_key ?? ''
  },
  login: (loginRequest) => auth.login(loginRequest),
  ldapLogin: (loginForm) => auth.ldapLogin(loginForm),
  // 验证码：后端按失败次数决定是否需要，无需时返回空字符串
  getCaptcha: (username) => {
    if (!username.trim()) return Promise.resolve('')
    return ChatAuthApi.getCaptcha(username, auth.accessToken).then(({ captcha }) => captcha)
  },
  getExternalLoginUrl,
  getQrCodeSources: () => ChatAuthApi.getQrCodeSources(),
  loginWithDingTalk: (authCode) => auth.loginWithDingTalk(authCode),
  get larkRedirectUri() {
    return getLarkRedirectUri()
  },
  get wecomState() {
    return auth.accessToken ?? ''
  },
  // 登录成功后不回到指定对话，统一进入新建对话
  onLoginSuccess: () => {
    const redirectPath = getRedirectPath()
    return router.replace(redirectPath ? getLoginSuccessRoute(redirectPath) : getHomeRoute())
  },
}
// 客户端授权期间暂停普通登录，失败后恢复原登录方式。
onBeforeMount(async () => {
  if (unavailable.value) return
  isClientLoggingIn.value = true
  try {
    if (route.query.client === 'lark') {
      const code = await getLarkClientAuthCode(route.query, {
        missingCode: t('auth.larkClient.messages.missingCode'),
        authorizationFailed: t('auth.larkClient.messages.authorizationFailed'),
      })
      if (!code) return
      await auth.loginWithLarkClient(code)
    } else {
      const code = await getDingTalkClientAuthCode(route.query, {
        missingCode: t('auth.dingtalkClient.messages.missingCode'),
        authorizationFailed: t('auth.dingtalkClient.messages.authorizationFailed'),
      })
      if (!code) return
      await auth.loginWithDingTalkClient(code)
    }
    await loginService.onLoginSuccess()
  } catch {
    // 接口错误由请求层提示，保留普通登录入口。
  } finally {
    isClientLoggingIn.value = false
  }
})

const enableAuth = computed(() => {
  return auth.authProfile?.enable_auth
})

const goBack = () => {
  if (enableAuth.value) {
    return
  }
  // 未登录直接返回时用户身份不变，仍回到原地址
  router.replace(getRedirectPath() || getHomeRoute())
}
</script>

<template>
  <NoService v-if="unavailable" />
  <div v-else class="chat-login flex-center flex-col">
    <div class="mb-6 flex-align-center gap-4 max-w-full">
      <ApplicationIcon :icon="auth.authProfile?.logo" :size="32" class="shrink-0" />
      <h2 class="max-w-full truncate" :title="loginTitle">{{ loginTitle }}</h2>
    </div>
    <el-card class="chat-login__card w-100" body-class="flex-column h-full">
      <!-- 返回上一页 -->
      <el-button text v-if="!enableAuth" @click="goBack" class="-ml-1 mb-4 shrink-0 self-start text-N900!">
        <MkIcon :icon="ArrowLeft" />
        <span>{{ t('common.actions.back') }}</span>
      </el-button>
      <div v-if="!isClientLoggingIn" class="min-h-0 flex-1">
        <LoginModePanel
          :allow-manual-local-fallback="hasLocalLoginMethod(loginConfig.login_methods)"
          :login-config="loginConfig"
          :login-service="loginService"
        />
      </div>
    </el-card>
  </div>
</template>

<style scoped lang="scss">
.chat-login {
  background:
    linear-gradient(180deg, rgba(255, 255, 255, 0.05) 0%, rgba(var(--mk-primary-rgb) / 5%) 20%, rgba(var(--mk-primary-rgb) / 10%) 100%),
    var(--mk-N100);
  min-height: 100vh;
  padding: 16px;
}

.chat-login__card {
  --el-card-padding: 40px;
  border: none;
  max-width: 100%;
  position: relative;
}
</style>
