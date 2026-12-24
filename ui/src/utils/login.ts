/** Admin 与 Chat 共用的免密登录方式判断和登录 SDK 加载。 */
import type { LoginMethod } from '@/api/types'
import { LOGIN_METHOD } from '@/api/enums'
import { t } from '@/locales'

const passwordlessLoginMethods: LoginMethod[] = [LOGIN_METHOD.CAS, LOGIN_METHOD.OIDC, LOGIN_METHOD.OAUTH2, LOGIN_METHOD.SAML2]

/** 判断默认登录方式是否会触发第三方免密登录。 */
export function isPasswordlessLoginMethod(method?: LoginMethod) {
  return method !== undefined && passwordlessLoginMethods.includes(method)
}

/** 按脚本 ID 复用已加载的登录 SDK。 */
export function loadLoginScript(source: string, id: string) {
  return new Promise<void>((resolve, reject) => {
    const existing = document.getElementById(id) as HTMLScriptElement | null
    if (existing?.dataset.loaded === 'true') {
      resolve()
      return
    }
    existing?.remove()
    const script = document.createElement('script')
    script.id = id
    script.src = source
    script.onload = () => {
      script.dataset.loaded = 'true'
      resolve()
    }
    script.onerror = () => reject(new Error(t('auth.login.sdkLoadFailed', { source })))
    document.head.appendChild(script)
  })
}
