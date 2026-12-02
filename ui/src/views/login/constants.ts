import type { QrCodeProvider } from '@/api/types'
import { LOGIN_METHOD } from '@/api/enums'

export const qrCodeLoginMethods: QrCodeProvider[] = [LOGIN_METHOD.WECOM, LOGIN_METHOD.DINGTALK, LOGIN_METHOD.LARK]
const passwordlessLoginMethods: string[] = [LOGIN_METHOD.CAS, LOGIN_METHOD.OIDC, LOGIN_METHOD.OAUTH2, LOGIN_METHOD.SAML2]

export const isQrCodeLoginMethod = (method?: string) => qrCodeLoginMethods.includes(method as QrCodeProvider)

export const resolveLoginMode = (defaultValue: string | undefined, loginMode?: unknown): 'account' | 'qr-code' => {
  return loginMode === 'manual' || !isQrCodeLoginMethod(defaultValue) ? 'account' : 'qr-code'
}

export const shouldShowLoginModeSwitch = (hasAccountLogin: boolean, hasQrCodeLogin: boolean, loginMode?: unknown) =>
  hasQrCodeLogin && (hasAccountLogin || loginMode === 'manual')

export const buildAccountLoginRequest = (username: string, encryptedData: string, isManualLogin: boolean) => ({
  encryptedData,
  username,
  ...(isManualLogin ? { login_mode: 'manual' as const } : {}),
})

const isPasswordlessLoginMethod = (method?: string) => Boolean(method && passwordlessLoginMethods.includes(method))

export const resolveLogoutLoginRoute = (defaultValue: string | undefined) => {
  return isPasswordlessLoginMethod(defaultValue) ? { name: 'login' as const, query: { login_mode: 'manual' as const } } : { name: 'login' as const }
}

export const resolveChatLogoutLoginRoute = (defaultValue: string | undefined, isPortal: boolean, accessToken = '') => {
  const query = isPasswordlessLoginMethod(defaultValue) ? { login_mode: 'manual' as const } : undefined
  return isPortal
    ? { name: 'portal-login' as const, ...(query ? { query } : {}) }
    : { name: 'chat-login' as const, params: { accessToken }, ...(query ? { query } : {}) }
}
