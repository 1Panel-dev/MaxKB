import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { compileFunction } from 'node:vm'
import ts from 'typescript'

function loadModule(path) {
  const { outputText } = ts.transpileModule(readFileSync(new URL(`../src/${path}.ts`, import.meta.url), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  })
  const exports = {}
  compileFunction(outputText, ['require', 'exports'])(() => {
    throw new Error('Unexpected dependency')
  }, exports)
  return exports
}

test('相同钉钉授权码只执行一次完整登录流程', async () => {
  const { createAuthCodeHandler } = loadModule('views/login/scanComponents/dingtalkAuthCode')
  const calls = []
  const handleAuthCode = createAuthCodeHandler(
    async (authCode) => {
      calls.push(`login:${authCode}`)
      await Promise.resolve()
      return true
    },
    async () => {
      calls.push('success')
    },
  )

  await Promise.all([handleAuthCode('same-auth-code'), handleAuthCode('same-auth-code')])
  await handleAuthCode('next-auth-code')

  assert.deepEqual(calls, ['login:same-auth-code', 'success', 'login:next-auth-code', 'success'])
})

test('没有登录 token 时不执行成功跳转', async () => {
  const { createAuthCodeHandler } = loadModule('views/login/scanComponents/dingtalkAuthCode')
  let successCalls = 0
  const handleAuthCode = createAuthCodeHandler(
    async () => false,
    async () => {
      successCalls += 1
    },
  )

  await handleAuthCode('expired-auth-code')

  assert.equal(successCalls, 0)
})
