import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { compileFunction } from 'node:vm'
import ts from 'typescript'

function loadModule(path, dependencies = {}) {
  const { outputText } = ts.transpileModule(readFileSync(new URL(`../src/${path}.ts`, import.meta.url), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  })
  const exports = {}
  compileFunction(outputText, ['require', 'exports'])((id) => {
    assert.ok(Object.hasOwn(dependencies, id), `Unexpected dependency: ${id}`)
    return dependencies[id]
  }, exports)
  return exports
}

const loadLoginConstants = () =>
  loadModule('views/login/constants', {
    '@/api/enums': {
      LOGIN_METHOD: {
        CAS: 'CAS',
        DINGTALK: 'dingtalk',
        LARK: 'lark',
        LDAP: 'LDAP',
        LOCAL: 'LOCAL',
        OAUTH2: 'OAuth2',
        OIDC: 'OIDC',
        SAML2: 'SAML2',
        WECOM: 'wecom',
      },
    },
  })

test('扫码为唯一登录方式时手动登录地址仍选择账号登录', () => {
  const { resolveLoginMode } = loadLoginConstants()

  assert.equal(resolveLoginMode('dingtalk', 'manual'), 'account')
})

test('未携带手动登录参数时保留扫码默认方式', () => {
  const { resolveLoginMode } = loadLoginConstants()

  assert.equal(resolveLoginMode('dingtalk', undefined), 'qr-code')
})

test('手动登录页仍显示扫码切换入口', () => {
  const { shouldShowLoginModeSwitch } = loadLoginConstants()

  assert.equal(shouldShowLoginModeSwitch(false, true, 'manual'), true)
})

test('普通扫码页不显示无账号方式的登录切换入口', () => {
  const { shouldShowLoginModeSwitch } = loadLoginConstants()

  assert.equal(shouldShowLoginModeSwitch(false, true, undefined), false)
})

test('对话手动登录未勾选账号密码时不补回 LOCAL', () => {
  const { resolveAccountLoginMethods } = loadLoginConstants()

  assert.deepEqual(resolveAccountLoginMethods(['OIDC'], true, false), ['OIDC'])
})

test('系统手动登录仍补回 LOCAL', () => {
  const { resolveAccountLoginMethods } = loadLoginConstants()

  assert.deepEqual(resolveAccountLoginMethods(['OIDC'], true, true), ['LOCAL', 'OIDC'])
})

test('对话手动登录勾选账号密码时保留 LOCAL', () => {
  const { resolveAccountLoginMethods } = loadLoginConstants()

  assert.deepEqual(resolveAccountLoginMethods(['LOCAL', 'OIDC'], true, false), ['LOCAL', 'OIDC'])
})

test('对话手动登录未勾选账号密码时不默认选择 LOCAL 表单', () => {
  const { resolveInitialAccountLoginMethod } = loadLoginConstants()

  assert.equal(resolveInitialAccountLoginMethod(['OIDC'], 'OIDC', true, false), 'OIDC')
})

test('对话手动登录仅对 LOCAL 和 LDAP 展示账号密码表单', () => {
  const { shouldShowAccountLoginForm } = loadLoginConstants()

  assert.equal(shouldShowAccountLoginForm('OIDC'), false)
  assert.equal(shouldShowAccountLoginForm('LDAP'), true)
  assert.equal(shouldShowAccountLoginForm('LOCAL'), true)
})

test('手动账号登录请求携带 manual 登录标记', () => {
  const { buildAccountLoginRequest } = loadLoginConstants()

  assert.deepEqual(buildAccountLoginRequest('admin', 'encrypted', true), {
    encryptedData: 'encrypted',
    login_mode: 'manual',
    username: 'admin',
  })
})

test('普通账号登录请求不携带 manual 登录标记', () => {
  const { buildAccountLoginRequest } = loadLoginConstants()

  assert.deepEqual(buildAccountLoginRequest('local-user', 'encrypted', false), {
    encryptedData: 'encrypted',
    username: 'local-user',
  })
})

test('默认登录方式为免密认证时登出进入手动账号登录页', () => {
  const { resolveLogoutLoginRoute } = loadLoginConstants()

  for (const loginMethod of ['CAS', 'OIDC', 'OAuth2', 'SAML2']) {
    assert.deepEqual(resolveLogoutLoginRoute(loginMethod), {
      name: 'login',
      query: { login_mode: 'manual' },
    })
  }
})

test('默认登录方式不是免密认证时登出进入系统默认登录页', () => {
  const { resolveLogoutLoginRoute } = loadLoginConstants()

  for (const loginMethod of ['LOCAL', 'LDAP', 'dingtalk', 'lark', 'wecom']) {
    assert.deepEqual(resolveLogoutLoginRoute(loginMethod), { name: 'login' })
  }
})

test('对话用户使用免密默认登录时退出进入手动登录页', () => {
  const { resolveChatLogoutLoginRoute } = loadLoginConstants()

  for (const loginMethod of ['CAS', 'OIDC', 'OAuth2', 'SAML2']) {
    assert.deepEqual(resolveChatLogoutLoginRoute(loginMethod, false, 'application-token'), {
      name: 'chat-login',
      params: { accessToken: 'application-token' },
      query: { login_mode: 'manual' },
    })
    assert.deepEqual(resolveChatLogoutLoginRoute(loginMethod, true, undefined), {
      name: 'portal-login',
      query: { login_mode: 'manual' },
    })
  }
})

test('对话用户使用非免密默认登录时退出进入系统默认登录页', () => {
  const { resolveChatLogoutLoginRoute } = loadLoginConstants()

  for (const loginMethod of ['LOCAL', 'LDAP', 'dingtalk', 'lark', 'wecom']) {
    assert.deepEqual(resolveChatLogoutLoginRoute(loginMethod, false, 'application-token'), {
      name: 'chat-login',
      params: { accessToken: 'application-token' },
    })
    assert.deepEqual(resolveChatLogoutLoginRoute(loginMethod, true, undefined), {
      name: 'portal-login',
    })
  }
})
