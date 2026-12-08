import type { RouteRecordRaw } from 'vue-router'

/** 各业务 Workflow 使用独立的全屏画布，不挂载 Workspace 或 System Layout。 */
export const workflowRoutes: RouteRecordRaw[] = [
  {
    path: '/workspace/:workspaceId/application/:applicationId/workflow',
    name: 'workflow-application',
    component: () => import('@/views/workflow/application/index.vue'),
    meta: { title: '智能体工作流', resourceScope: 'workspace' },
  },
  {
    path: '/system/resource/workspace/:workspaceId/application/:applicationId/workflow',
    name: 'system-resource-workflow-application',
    component: () => import('@/views/workflow/application/index.vue'),
    meta: { title: '智能体工作流', resourceScope: 'system-resource' },
  },
  {
    path: '/workspace/:workspaceId/tool/:toolId/workflow',
    name: 'workflow-tool',
    component: () => import('@/views/workflow/tool/index.vue'),
    meta: { title: '工具工作流', resourceScope: 'workspace' },
  },

  {
    path: '/system/resource/workspace/:workspaceId/tool/:toolId/workflow',
    name: 'system-resource-workflow-tool',
    component: () => import('@/views/workflow/tool/index.vue'),
    meta: { title: '工具工作流', resourceScope: 'system-resource' },
  },
  {
    path: '/system/shared/tool/:toolId/workflow',
    name: 'system-shared-workflow-tool',
    component: () => import('@/views/workflow/tool/index.vue'),
    meta: { title: '工具工作流', resourceScope: 'system-shared' },
  },

  {
    path: '/workspace/:workspaceId/knowledge/:knowledgeId/workflow',
    name: 'workflow-knowledge',
    component: () => import('@/views/workflow/knowledge/index.vue'),
    meta: { title: '知识库工作流', resourceScope: 'workspace' },
  },
  {
    path: '/workspace/:workspaceId/shared/knowledge/:knowledgeId/workflow',
    name: 'workspace-shared-workflow-knowledge',
    component: () => import('@/views/workflow/knowledge/index.vue'),
    meta: { title: '知识库工作流', resourceScope: 'workspace-shared' },
  },
  {
    path: '/system/resource/workspace/:workspaceId/knowledge/:knowledgeId/workflow',
    name: 'system-resource-workflow-knowledge',
    component: () => import('@/views/workflow/knowledge/index.vue'),
    meta: { title: '知识库工作流', resourceScope: 'system-resource' },
  },
  {
    path: '/system/shared/knowledge/:knowledgeId/workflow',
    name: 'system-shared-workflow-knowledge',
    component: () => import('@/views/workflow/knowledge/index.vue'),
    meta: { title: '知识库工作流', resourceScope: 'system-shared' },
  },
]
