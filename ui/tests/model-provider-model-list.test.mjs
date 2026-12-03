import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { compileFunction } from 'node:vm'
import ts from 'typescript'

function loadModelProviderApi(request) {
  const { outputText } = ts.transpileModule(readFileSync(new URL('../src/api/admin/model-provider.ts', import.meta.url), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  })
  const exports = {}
  compileFunction(outputText, ['require', 'exports'])((id) => {
    assert.equal(id, './core/request')
    return request
  }, exports)
  return exports.default
}

test('编辑模型获取基础模型列表时提交 model_id', async () => {
  let requestPayload
  const providerApi = loadModelProviderApi({
    get: () => Promise.resolve([]),
    post: (_path, payload) => {
      requestPayload = payload
      return Promise.resolve([])
    },
  })
  const credential = { api_key: '[API_KEY]' }

  await providerApi.getBaseModelList('test_provider', 'LLM', undefined, credential, 'model-id')

  assert.equal(requestPayload.model_id, 'model-id')
  assert.deepEqual(requestPayload.credential, credential)
})
