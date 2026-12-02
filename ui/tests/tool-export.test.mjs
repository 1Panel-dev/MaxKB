import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { parse } from '@vue/compiler-sfc'
import { compile, createSSRApp, h } from 'vue'
import { renderToString } from 'vue/server-renderer'

const source = readFileSync(new URL('../src/views/tool/index.vue', import.meta.url), 'utf8')
const { template } = parse(source).descriptor
function findExportAction(node) {
  if (node.tag === 'ExportToolAction') return node
  return node.children?.map(findExportAction).find(Boolean)
}
const render = compile(findExportAction(template.ast).loc.source)

test('工具导出菜单按当前工具权限显示，覆盖手工创建和商店安装', async () => {
  for (const templateId of [null, 'store-template']) {
    for (const allowed of [false, true]) {
      const tool = { id: 'installed-tool', template_id: templateId }
      const app = createSSRApp({
        setup: () => ({
          tool,
          ToolApi: {},
          toolOperationLoading: false,
          t: (key) => key,
          perm: { tool: { workspace: { export: (id) => id === tool.id && allowed } } },
        }),
        render,
      })
      app.component('ExportToolAction', () => h('button', 'export'))
      assert.equal((await renderToString(app)).includes('>export</button>'), allowed)
    }
  }
})
