import type { LoginMethod, QrCodeProvider } from '@/api/types'
import { LOGIN_METHOD } from '@/api/enums'

export const qrCodeLoginMethods: QrCodeProvider[] = [LOGIN_METHOD.WECOM, LOGIN_METHOD.DINGTALK, LOGIN_METHOD.LARK]
const passwordlessLoginMethods: string[] = [LOGIN_METHOD.CAS, LOGIN_METHOD.OIDC, LOGIN_METHOD.OAUTH2, LOGIN_METHOD.SAML2]

export const isQrCodeLoginMethod = (method?: string) => qrCodeLoginMethods.includes(method as QrCodeProvider)

export const resolveLoginMode = (defaultValue: string | undefined, loginMode?: unknown): 'account' | 'qr-code' => {
  return loginMode === 'manual' || !isQrCodeLoginMethod(defaultValue) ? 'account' : 'qr-code'
}

export const shouldShowLoginModeSwitch = (hasAccountLogin: boolean, hasQrCodeLogin: boolean, loginMode?: unknown) =>
  hasQrCodeLogin && (hasAccountLogin || loginMode === 'manual')

export const hasLocalLoginMethod = (loginMethods: LoginMethod[] = []) => loginMethods.includes(LOGIN_METHOD.LOCAL)

export const resolveAccountLoginMethods = (loginMethods: LoginMethod[], isManualLogin: boolean, allowManualLocalFallback: boolean) => {
  let methods = [...loginMethods]
  if (isManualLogin && allowManualLocalFallback && !methods.includes(LOGIN_METHOD.LOCAL)) {
    methods.unshift(LOGIN_METHOD.LOCAL)
  }
  if (methods.includes(LOGIN_METHOD.LOCAL)) {
    methods = [LOGIN_METHOD.LOCAL, ...methods.filter((method) => method !== LOGIN_METHOD.LOCAL)]
  } else if (methods.includes(LOGIN_METHOD.LDAP)) {
    methods = [LOGIN_METHOD.LDAP, ...methods.filter((method) => method !== LOGIN_METHOD.LDAP)]
  }
  return methods
}

export const resolveInitialAccountLoginMethod = (
  loginMethods: LoginMethod[],
  defaultValue: LoginMethod | undefined,
  isManualLogin: boolean,
  allowManualLocalFallback: boolean,
) => {
  const methods = resolveAccountLoginMethods(loginMethods, isManualLogin, allowManualLocalFallback)
  if (isManualLogin) return methods[0] ?? LOGIN_METHOD.LOCAL
  return (defaultValue && methods.includes(defaultValue) ? defaultValue : undefined) ?? methods[0] ?? LOGIN_METHOD.LOCAL
}

export const shouldShowAccountLoginForm = (method?: LoginMethod) => method === LOGIN_METHOD.LOCAL || method === LOGIN_METHOD.LDAP

export const buildAccountLoginRequest = (username: string, encryptedData: string, isManualLogin: boolean) => ({
  encryptedData,
  username,
  ...(isManualLogin ? { login_mode: 'manual' as const } : {}),
})

const isPasswordlessLoginMethod = (method?: string) => Boolean(method && passwordlessLoginMethods.includes(method))

export const resolveLogoutLoginRoute = (defaultValue: string | undefined, redirect?: string) => {
  const query: Record<string, string> = {}
  if (redirect) query.redirect = redirect
  if (isPasswordlessLoginMethod(defaultValue)) query.login_mode = 'manual'
  return { name: 'login' as const, ...(Object.keys(query).length ? { query } : {}) }
}

export const resolveChatLogoutLoginRoute = (defaultValue: string | undefined, isPortal: boolean, accessToken = '') => {
  const query = isPasswordlessLoginMethod(defaultValue) ? { login_mode: 'manual' as const } : undefined
  return isPortal
    ? { name: 'portal-login' as const, ...(query ? { query } : {}) }
    : { name: 'chat-login' as const, params: { accessToken }, ...(query ? { query } : {}) }
}
