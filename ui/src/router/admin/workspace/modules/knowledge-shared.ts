import type { RouteRecordRaw } from 'vue-router'
import { KNOWLEDGE_TYPE_KEY } from '@/constants/knowledge'
import { PermissionConstants as P } from '@/permission/core'
import { can } from '@/permission/policy'

/** 工作空间知识库模块下的共享详情路由。 */
export const sharedKnowledgeRoutes: RouteRecordRaw[] = [
  {
    path: 'shared/knowledge/:knowledgeId/:type',
    name: 'workspace-shared-knowledge-detail',
    component: () => import('@/views/knowledge-detail/index.vue'),
    redirect: { name: 'workspace-shared-knowledge-document-list' },
    meta: {
      title: '共享知识库详情',
      hidden: true,
      resourceDetailRoot: true,
      resourceScope: 'workspace-shared',
      activeMenu: 'workspace-knowledge',
    },
    children: [
      {
        path: '',
        name: 'workspace-shared-knowledge-library',
        redirect: { name: 'workspace-shared-knowledge-document-list' },
        meta: { title: 'knowledge.menu.library', icon: 'icon-draft', order: 10 },
        children: [
          {
            path: 'document',
            name: 'workspace-shared-knowledge-document-list',
            component: () => import('@/views/knowledge-detail/library/document/index.vue'),
            meta: {
              title: 'knowledge.document.title',
              order: 10,
              permission: () => can(P.KNOWLEDGE_DOCUMENT_READ),
              next: 'workspace-shared-knowledge-image-list',
             },
          },
          {
            path: 'image',
            name: 'workspace-shared-knowledge-image-list',
            component: () => import('@/views/knowledge-detail/library/image/index.vue'),
            meta: {
              title: 'knowledge.image.title',
              order: 20,
              detailMenuVisible: (params) => params.type === KNOWLEDGE_TYPE_KEY.BASE || params.type === KNOWLEDGE_TYPE_KEY.WORKFLOW,
              permission: () => can(P.KNOWLEDGE_IMAGE_READ),
              next: 'workspace-shared-knowledge-tag',
            },
          },
          {
            path: 'tag',
            name: 'workspace-shared-knowledge-tag',
            component: () => import('@/views/knowledge-detail/library/tags/index.vue'),
            meta: {
              permission: () => can(P.KNOWLEDGE_TAG_READ),
              next: 'workspace-shared-knowledge-workflow',
              title: 'knowledge.tags.title',
              order: 30,
            },
          },
        ],
      },
      {
        path: 'workflow-entry',
        name: 'workspace-shared-knowledge-workflow',
        component: () => import('@/views/knowledge-detail/workflow-transform/index.vue'),
        beforeEnter: (to) => {
          if (to.params.type === KNOWLEDGE_TYPE_KEY.WORKFLOW) {
            return {
              name: 'workspace-shared-workflow-knowledge',
              params: { workspaceId: to.params.workspaceId, knowledgeId: to.params.knowledgeId },
              query: to.query,
              hash: to.hash,
            }
          }
        },
        meta: {
          title: 'workflow.title',
          icon: 'icon_ticket-flow_outlined',
          order: 20,
          permission: () => can(P.KNOWLEDGE_WORKFLOW_READ),
          next: 'workspace-shared-knowledge-hit-test',
        },
      },
      {
        path: 'retrieval',
        name: 'workspace-shared-knowledge-retrieval',
        redirect: { name: 'workspace-shared-knowledge-problem' },
        meta: { title: 'knowledge.menu.retrieval', icon: 'icon_trace_outlined', order: 30 },
        children: [
          {
            path: 'hit-test',
            name: 'workspace-shared-knowledge-hit-test',
            component: () => import('@/views/knowledge-detail/hit-test/index.vue'),
            meta: {
              title: 'knowledge.hitTest.title',
              order: 10,
              permission: () => can(P.KNOWLEDGE_HIT_TEST),
              next: 'workspace-shared-knowledge-problem',
            },
          },
          {
            path: 'problem',
            name: 'workspace-shared-knowledge-problem',
            component: () => import('@/views/knowledge-detail/problem/index.vue'),
            meta: {
              title: 'knowledge.question.title',
              order: 20,
              permission: () => can(P.KNOWLEDGE_PROBLEM_READ),
              next: 'workspace-shared-knowledge-dictionary',
            },
          },
          {
            path: 'dictionary',
            name: 'workspace-shared-knowledge-dictionary',
            component: () => import('@/views/knowledge-detail/termbase/index.vue'),
            meta: {
              title: 'knowledge.termbase.title',
              order: 30,
              permission: () => can(P.KNOWLEDGE_TERMBASE_READ),
              next: 'workspace-shared-knowledge-chat-user',
            },
          },
        ],
      },
      {
        path: 'integration',
        name: 'workspace-shared-knowledge-integration',
        redirect: { name: 'workspace-shared-knowledge-chat-user' },
        meta: { title: 'knowledge.menu.integration', icon: 'icon_personal-privacy_outlined', order: 40 },
        children: [
          {
            path: 'chat-user',
            name: 'workspace-shared-knowledge-chat-user',
            component: () => import('@/views/knowledge-detail/chat-user/index.vue'),
            meta: {
              title: 'authorization.chatUserTitle',
              order: 10,
              permission: () => can(P.KNOWLEDGE_CHAT_USER_READ),
              next: 'workspace-shared-knowledge-external-retrieval',
            },
          },
          {
            path: 'external-retrieval',
            name: 'workspace-shared-knowledge-external-retrieval',
            component: () => import('@/views/knowledge-detail/external-retrieval/index.vue'),
            meta: {
              title: 'knowledge.externalRetrieval.title',
              order: 20,
              permission: () => can(P.KNOWLEDGE_EXTERNAL_SERVICE_READ),
              next: 'workspace-shared-knowledge-setting',
            },
          },
        ],
      },
      {
        path: 'setting',
        name: 'workspace-shared-knowledge-setting',
        component: () => import('@/views/knowledge-detail/setting/base/index.vue'),
        meta: {
          permission: () => can(P.KNOWLEDGE_SETTING_READ),
          next: 'workspace-shared-knowledge-base-setting',
          title: 'common.labels.settings',
          icon: 'icon_setting',
          activeIcon: 'icon_setting_filled',
          order: 50,
          detailMenuVisible: (params) => params.type === KNOWLEDGE_TYPE_KEY.BASE,
        },
      },
      {
        // 设置分组只提供菜单层级，子页面统一使用 setting 前缀。
        path: '',
        name: 'workspace-shared-knowledge-settings',
        redirect: (to) => ({ name: 'workspace-shared-knowledge-base-setting', params: to.params, query: to.query, hash: to.hash }),
        meta: {
          title: 'common.labels.settings',
          icon: 'icon_setting',
          activeIcon: 'icon_setting_filled',
          order: 50,
          detailMenuVisible: (params) => params.type !== KNOWLEDGE_TYPE_KEY.BASE,
        },
        children: [
          {
            path: 'setting/base',
            name: 'workspace-shared-knowledge-base-setting',
            component: () => import('@/views/knowledge-detail/setting/base/index.vue'),
            meta: {
              title: 'knowledge.baseSettings.title',
              order: 10,
              permission: () => can(P.KNOWLEDGE_SETTING_READ),
              next: 'workspace-shared-knowledge-document-strategy',
            },
          },
          {
            path: 'setting/document-strategy',
            name: 'workspace-shared-knowledge-document-strategy',
            component: () => import('@/views/knowledge-detail/setting/document-strategy/index.vue'),
            meta: {
              permission: () => can(P.KNOWLEDGE_DOCUMENT_STRATEGY_READ),
              next: 'workspace-shared-knowledge-scheduled-sync',
              title: 'knowledge.documentStrategy.title',
              order: 20,
              detailMenuVisible: (params) => params.type === KNOWLEDGE_TYPE_KEY.WEB,},
          },
          {
            path: 'setting/scheduled-sync',
            name: 'workspace-shared-knowledge-scheduled-sync',
            component: () => import('@/views/knowledge-detail/setting/scheduled-sync/index.vue'),
            meta: {
              permission: () => can(P.KNOWLEDGE_SCHEDULED_SYNC_READ),
              next: 'workspace-shared-knowledge-document-list',
              title: 'knowledge.scheduledSync.title',
              order: 30,
            },
          },
        ],
      },
    ],
  },
  {
    path: 'shared/knowledge/:knowledgeId/:type/document/:documentId',
    name: 'workspace-shared-knowledge-paragraph',
    component: () => import('@/views/document-detail/index.vue'),
    meta: {
      resourceScope: 'workspace-shared',
      activeMenu: 'workspace-knowledge',
      title: '文档分段',
      hidden: true,
      resourceDetailRoot: true,
    },
  },
]
