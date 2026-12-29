import type { RouteRecordRaw } from 'vue-router'
import { RESOURCE_TYPE } from '@/api/enums'
import { systemResourceApplicationRoutes } from './modules/application-system-resource'
import { systemResourceKnowledgeRoutes } from './modules/knowledge-system-resource'
import { systemSharedKnowledgeRoutes } from './modules/knowledge-system-shared'
import perm from '@/permission/index'
export const systemRoutes: RouteRecordRaw = {
  path: '/system',
  component: () => import('@/layout/AppLayout.vue'),
  redirect: { name: 'system-home' },
  meta: { scope: 'system' },
  children: [
    {
      path: 'home',
      name: 'system-home',
      component: () => import('@/views/system/home/index.vue'),
      meta: {
        title: 'overview.title',
        activeIcon: 'icon_screen_filled',
        icon: 'icon_screen_outlined',
        order: 0,
        permission: perm.system.homepage.read,
        next: 'system-identity',
      },
    },
    {
      path: 'identity',
      name: 'system-identity',
      redirect: { name: 'system-users' },
      meta: {
        title: 'system.menu.identity',
        icon: 'icon_account_outlined',
        activeIcon: 'icon_account_filled',
        order: 10,
        permission: () => {
          return (
            perm.system.user.read() ||
            perm.system.workspace.read() ||
            perm.system.role.read() ||
            perm.system.userGroup.read() ||
            perm.system.authorization.application.read() ||
            perm.system.authorization.knowledge.read() ||
            perm.system.authorization.tool.read() ||
            perm.system.authorization.model.read()
          )
        },
        next: 'system-resource',
      },
      children: [
        {
          path: 'users',
          name: 'system-users',
          component: () => import('@/views/system/identity/users/index.vue'),
          meta: { title: 'user.title', order: 10, permission: perm.system.user.read, next: 'system-roles' },
        },
        {
          path: 'workspace',
          name: 'system-workspace',
          component: () => import('@/views/system/identity/workspaces/index.vue'),
          meta: { title: 'workspace.title', order: 30, permission: perm.system.workspace.read, next: 'system-groups' },
        },
        {
          path: 'roles',
          name: 'system-roles',
          component: () => import('@/views/system/identity/roles/index.vue'),
          meta: { title: 'role.title', order: 20, permission: perm.system.role.read, next: 'system-workspace' },
        },
        {
          path: 'groups',
          name: 'system-groups',
          component: () => import('@/views/system/identity/groups/index.vue'),
          meta: { title: 'userGroup.title', order: 40, permission: perm.system.userGroup.read, next: 'system-authorization' },
        },
        {
          path: 'authorization',
          name: 'system-authorization',
          redirect: { name: 'system-authorization-applications' },
          meta: {
            title: 'authorization.resource.title',
            activeMenu: '/system/identity/authorization',
            order: 50,
            permission: () => {
              return (
                perm.system.authorization.application.read() ||
                perm.system.authorization.knowledge.read() ||
                perm.system.authorization.tool.read() ||
                perm.system.authorization.model.read()
              )
            },
            next: 'system-resource',
          },
          children: [
            {
              path: 'applications',
              name: 'system-authorization-applications',
              component: () => import('@/views/system/identity/resource-authorization/index.vue'),
              meta: {
                title: 'application.title',
                order: 10,
                resource: RESOURCE_TYPE.APPLICATION,
                permission: perm.system.authorization.application.read,
                next: 'system-authorization-knowledge',
              },
            },
            {
              path: 'knowledge',
              name: 'system-authorization-knowledge',
              component: () => import('@/views/system/identity/resource-authorization/index.vue'),
              meta: {
                title: 'knowledge.title',
                order: 20,
                resource: RESOURCE_TYPE.KNOWLEDGE,
                permission: perm.system.authorization.knowledge.read,
                next: 'system-authorization-tools',
              },
            },
            {
              path: 'tools',
              name: 'system-authorization-tools',
              component: () => import('@/views/system/identity/resource-authorization/index.vue'),
              meta: {
                title: 'tool.title',
                order: 30,
                resource: RESOURCE_TYPE.TOOL,
                permission: perm.system.authorization.tool.read,
                next: 'system-authorization-models',
              },
            },
            {
              path: 'models',
              name: 'system-authorization-models',
              component: () => import('@/views/system/identity/resource-authorization/index.vue'),
              meta: {
                title: 'model.title',
                order: 40,
                resource: RESOURCE_TYPE.MODEL,
                permission: perm.system.authorization.model.read,
                next: 'system-resource',
              },
            },
          ],
        },
      ],
    },
    {
      path: 'resource',
      name: 'system-resource',
      redirect: { name: 'system-resource-applications' },
      meta: {
        title: 'system.menu.resourceManagement',
        icon: 'icon_project-settings-outlined',
        activeIcon: 'icon_project-settings-filled',

        order: 20,
        resourceScope: 'system-resource',
        permission: () => {
          return perm.application.system.read() || perm.knowledge.system.read() || perm.tool.system.read() || perm.model.system.read()
        },
        next: 'system-shared',
      },
      children: [
        {
          path: 'applications',
          name: 'system-resource-applications',
          component: () => import('@/views/system/resource-management/application/index.vue'),
          meta: { title: 'application.title', order: 10, permission: perm.application.system.read, next: 'system-resource-knowledge' },
        },
        {
          path: 'knowledge',
          name: 'system-resource-knowledge',
          component: () => import('@/views/system/resource-management/knowledge/index.vue'),
          meta: { title: 'knowledge.title', order: 20, permission: perm.knowledge.system.read, next: 'system-resource-tools' },
        },
        {
          path: 'tools',
          name: 'system-resource-tools',
          component: () => import('@/views/system/resource-management/tool/index.vue'),
          meta: { title: 'tool.title', order: 30, permission: perm.tool.system.read, next: 'system-resource-models' },
        },
        {
          path: 'models',
          name: 'system-resource-models',
          component: () => import('@/views/system/resource-management/model/index.vue'),
          meta: { title: 'model.title', order: 40, permission: perm.model.system.read, next: 'system-shared' },
        },
      ],
    },
    ...systemResourceApplicationRoutes,
    {
      path: 'shared',
      name: 'system-shared',
      redirect: { name: 'system-shared-knowledge' },
      meta: {
        title: 'system.menu.sharedResources',
        icon: 'icon_folder-share_outlined',
        activeIcon: 'icon_folder-share_filled',
        order: 30,
        resourceScope: 'system-shared',
        permission: () => {
          return perm.knowledge.share.read() || perm.model.share.read() || perm.tool.share.read()
        },
        next: 'system-chat-management',
      },
      children: [
        {
          path: 'knowledge',
          name: 'system-shared-knowledge',
          component: () => import('@/views/system/shared-resources/knowledge/index.vue'),
          meta: { title: 'knowledge.title', order: 10, permission: perm.knowledge.share.read, next: 'system-shared-tools' },
        },

        {
          path: 'tools',
          name: 'system-shared-tools',
          component: () => import('@/views/system/shared-resources/tool/index.vue'),
          meta: { title: 'tool.title', order: 20, permission: perm.tool.share.read, next: 'system-shared-models' },
        },
        {
          path: 'models',
          name: 'system-shared-models',
          component: () => import('@/views/system/shared-resources/model/index.vue'),
          meta: { title: 'model.title', order: 30, permission: perm.model.share.read, next: 'system-chat-management' },
        },
      ],
    },
    ...systemResourceKnowledgeRoutes,
    ...systemSharedKnowledgeRoutes,
    {
      path: 'chat-management',
      name: 'system-chat-management',
      redirect: { name: 'system-chat-users' },
      meta: {
        title: 'system.menu.chatManagement',
        icon: 'icon_contacts_outlined',
        activeIcon: 'icon_contacts_filled',
        order: 40,
        permission: () => {
          return perm.system.chatUser.read() || perm.system.chatUserGroup.read() || perm.system.chatAuth.read() || perm.system.portal.read() || perm.system.portal.application_category_read()
        },
        next: 'system-settings',
      },
      children: [
        {
          path: 'users',
          name: 'system-chat-users',
          component: () => import('@/views/system/chat-management/users/index.vue'),
          meta: { title: 'chatUser.title', order: 10, permission: perm.system.chatUser.read, next: 'system-chat-groups' },
        },
        {
          path: 'groups',
          name: 'system-chat-groups',
          component: () => import('@/views/system/chat-management/user-groups/index.vue'),
          meta: {
            title: 'system.menu.chatUserGroup',
            order: 20,
            permission: perm.system.chatUserGroup.read,
            next: 'system-chat-authentication',
          },
        },
        {
          path: 'authentication',
          name: 'system-chat-authentication',
          component: () => import('@/views/system/chat-management/authentication/index.vue'),
          meta: { title: 'system.menu.chatUserAuthentication', order: 30, permission: perm.system.chatAuth.read, next: 'system-portal-setting' },
        },
        {
          path: 'portal-setting',
          name: 'system-portal-setting',
          component: () => import('@/views/system/chat-management/portal-setting/index.vue'),
          meta: { title: 'portal.title', order: 40, permission: () => perm.system.portal.read() || perm.system.portal.application_category_read(), next: 'system-settings' },
        },
      ],
    },
    {
      path: 'settings',
      name: 'system-settings',
      redirect: { name: 'system-login-authentication' },
      meta: {
        title: 'system.menu.settings',
        icon: 'icon_setting',
        activeIcon: 'icon_setting_filled',
        order: 50,
        permission: () => {
          return perm.system.loginAuth.read() || perm.system.appearance.read() || perm.system.email.read()
        },
        next: 'system-logs',
      },
      children: [
        {
          path: 'authentication',
          name: 'system-login-authentication',
          component: () => import('@/views/system/settings/authentication/index.vue'),
          meta: { title: 'system.menu.userAuthentication', order: 10, permission: perm.system.loginAuth.read, next: 'system-theme' },
        },
        {
          path: 'theme',
          name: 'system-theme',
          component: () => import('@/views/system/settings/theme/index.vue'),
          meta: { title: 'appearance.title', order: 20, permission: perm.system.appearance.read, next: 'system-email' },
        },
        {
          path: 'email',
          name: 'system-email',
          component: () => import('@/views/system/settings/email/index.vue'),
          meta: { title: 'email.title', order: 30, permission: perm.system.email.read, next: 'system-logs' },
        },
      ],
    },
    {
      path: 'logs',
      name: 'system-logs',
      component: () => import('@/views/system/operate-logs/index.vue'),
      meta: {
        title: 'operateLog.title',
        icon: 'icon_logs_outlined',
        activeIcon: 'icon_logs_filled',
        order: 60,
        permission: perm.system.operationLog.read,
        next: 'system-home',
      },
    },
  ],
}
