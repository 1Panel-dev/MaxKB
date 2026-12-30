import { createRouter, createWebHistory } from 'vue-router'
import type { ApplicationAuthProfileMeta, AuthProfile } from '@/api/types'
import type { RouteLocationNormalized } from 'vue-router'
import { chatRoutes } from './routes'
import { useStore } from '@/stores/chat'
import { PORTAL_AUTH_SCOPE, isAnonymousToken } from '@/stores/chat/auth'

const CHAT_BASE_PATH = window.MaxKB?.prefix || import.meta.env.VITE_BASE_PATH || '/chat/'

const chatRouter = createRouter({ history: createWebHistory(CHAT_BASE_PATH), strict: true, routes: chatRoutes })

const LOGIN_ROUTE_NAMES = new Set(['portal-login', 'chat-login'])

/** 根据路由得到认证场景：门户路由为门户场景，单应用路由为其 accessToken。 */
function getAuthScope(to: RouteLocationNormalized) {
  if (to.meta.portal) return PORTAL_AUTH_SCOPE

  const { accessToken } = to.params
  return typeof accessToken === 'string' && accessToken ? accessToken : undefined
}

/** `/portal` 下未定义的子路径会被单应用路由匹配为 accessToken = 'portal'。 */
function isUnknownPortalPath(to: RouteLocationNormalized) {
  return !to.meta.portal && to.params.accessToken === PORTAL_AUTH_SCOPE
}

function getLoginRoute(scope: string, to: RouteLocationNormalized) {
  const query = { redirect: to.fullPath, client: to.query.client, corpId: to.query.corpId, appId: to.query.appId }
  return scope === PORTAL_AUTH_SCOPE ? { name: 'portal-login', query } : { name: 'chat-login', params: { accessToken: scope }, query }
}

/**
 * 登录成功后的目标地址：指定对话改为当前智能体的新建对话，避免切换账号后打开不属于自己的会话。
 * 其他地址不变，地址栏参数（如 mode=embed、接口传参）始终保留。
 */
export function getLoginSuccessRoute(redirect: string) {
  const { name, path, params, query, hash } = chatRouter.resolve(redirect)
  if (name === 'chat-home-detail') return { name: 'chat-home', params: { accessToken: params.accessToken }, query, hash }
  if (name === 'portal-application-chat') return { name: 'portal-application', params: { applicationId: params.applicationId }, query, hash }
  return { path, query, hash }
}

chatRouter.beforeEach(async (to) => {
  if (isUnknownPortalPath(to)) return { name: 'portal-home', replace: true }

  const scope = getAuthScope(to)
  if (!scope) return true

  const { auth } = useStore()

  // 三方登录回调：后端重定向回本地址时通过 query 携带会话 token，这里保存后移除 token 并进入登录成功后的目标地址
  const callbackToken = typeof to.query.token === 'string' ? to.query.token : ''
  if (callbackToken) {
    const { token, redirect, ...query } = to.query
    auth.setToken(callbackToken, scope)
    if (typeof redirect === 'string' && redirect.startsWith('/')) {
      const successRoute = getLoginSuccessRoute(redirect)
      return { ...successRoute, query: { ...successRoute.query, ...query }, replace: true }
    }
    return scope === PORTAL_AUTH_SCOPE
      ? { name: 'portal-home', query, replace: true }
      : { name: 'chat-home', params: { accessToken: scope }, query, replace: true }
  }

  // accessToken 无效、应用已停用或门户未开放时，认证前置配置与匿名认证会失败，在原地址展示服务不可用页面
  let authProfile: AuthProfile<unknown>
  try {
    authProfile = await auth.fetchAuthProfile(scope)
  } catch {
    auth.unavailablePath = to.fullPath
    return true
  }

  // 单应用未发布时不能对话，同样在原地址展示服务不可用页面
  if (scope !== PORTAL_AUTH_SCOPE && (authProfile.meta as ApplicationAuthProfileMeta | undefined)?.is_publish === false) {
    auth.unavailablePath = to.fullPath
    return true
  }

  // 登录页始终放行：开启认证时必须登录，未开启认证时匿名用户也可主动登录
  const isLoginRoute = LOGIN_ROUTE_NAMES.has(String(to.name))

  // 判断时只读取目标场景已保存的 token，放行前再切换当前场景，避免导航未完成时请求带上目标场景的 token
  // 开启认证后，此前保存的匿名 token 不再放行，需要登录；本地存储保留，登录时携带以沿用同一对话用户
  const storedToken = auth.getStoredToken(scope)
  const canUseStoredToken = Boolean(storedToken) && !(authProfile.enable_auth && isAnonymousToken(storedToken))
  if (isLoginRoute || canUseStoredToken) {
    auth.activate(scope, authProfile)
    return true
  }

  if (!authProfile.enable_auth) {
    try {
      await auth.postAnonymousAuth(scope)
    } catch {
      auth.unavailablePath = to.fullPath
      return true
    }
    auth.activate(scope, authProfile)
    return true
  }

  return getLoginRoute(scope, to)
})

let isReauthenticating = false

/**
 * token 失效（401）时将当前场景的 token 标记为失效，并重新导航到当前地址，由守卫决定匿名认证或跳转登录页。
 * 同一时间只处理一次，避免并发请求重复触发导航。
 */
export function reauthenticate() {
  if (isReauthenticating) return

  isReauthenticating = true
  useStore().auth.expireToken()
  chatRouter.replace({ path: chatRouter.currentRoute.value.fullPath, force: true }).finally(() => {
    isReauthenticating = false
  })
}

export default chatRouter
