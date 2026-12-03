import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { compileFunction } from 'node:vm'
import ts from 'typescript'

function loadWorkspaceSelection() {
  const { outputText } = ts.transpileModule(readFileSync(new URL('../src/utils/workspace-selection.ts', import.meta.url), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  })
  const exports = {}
  compileFunction(outputText, ['require', 'exports'])((id) => {
    assert.equal(id, '@/api/enums')
    return {
      ROLE_TYPE: {
        ADMIN: 'ADMIN',
        USER: 'USER',
        WORKSPACE_MANAGE: 'WORKSPACE_MANAGE',
      },
    }
  }, exports)
  return exports
}

const workspaceManagerRole = {
  role_id: 'workspace-manager-role',
  role_name: '空间管理员',
  role_type: 'WORKSPACE_MANAGE',
}

const userRole = {
  role_id: 'user-role',
  role_name: '普通成员',
  role_type: 'USER',
}

test('缓存工作空间包含空间管理员角色时沿用缓存 ID', () => {
  const { getInitialWorkspaceId } = loadWorkspaceSelection()
  const workspaces = [
    { id: 'workspace-a', name: '空间 A', role_info: [userRole] },
    { id: 'workspace-b', name: '空间 B', role_info: [workspaceManagerRole] },
  ]

  assert.equal(getInitialWorkspaceId('workspace-b', workspaces), 'workspace-b')
})

test('缓存工作空间不是管理员空间时选择第一个管理员空间', () => {
  const { getInitialWorkspaceId } = loadWorkspaceSelection()
  const workspaces = [
    { id: 'workspace-a', name: '空间 A', role_info: [userRole] },
    { id: 'workspace-b', name: '空间 B', role_info: [workspaceManagerRole] },
  ]

  assert.equal(getInitialWorkspaceId('workspace-a', workspaces), 'workspace-b')
})

test('缓存工作空间不在列表中时选择第一个管理员空间', () => {
  const { getInitialWorkspaceId } = loadWorkspaceSelection()
  const workspaces = [
    { id: 'workspace-a', name: '空间 A', role_info: [userRole] },
    { id: 'workspace-b', name: '空间 B', role_info: [userRole, workspaceManagerRole] },
  ]

  assert.equal(getInitialWorkspaceId('missing-workspace', workspaces), 'workspace-b')
})

test('没有管理员空间时回退到 default', () => {
  const { getInitialWorkspaceId } = loadWorkspaceSelection()
  const workspaces = [{ id: 'workspace-a', name: '空间 A', role_info: [userRole] }]

  assert.equal(getInitialWorkspaceId('workspace-a', workspaces), 'default')
  assert.equal(getInitialWorkspaceId(null, undefined), 'default')
})
