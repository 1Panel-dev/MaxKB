<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import type { LayoutMode } from './types'
import { CHAT_API_BASE_PATH } from '@/api/constants'
import LogoFull from '@/components/mk-logo/LogoFull.vue'
import AvatarDropdown from './avatar-dropdown/index.vue'
import HeaderWorkspaceDropdown from './header-workspace-dropdown/index.vue'
import { isSystem, isWorkspace } from './utils'
import { ADMIN_STORAGE_KEY } from '@/constants/storage-key'
import { Compare, Role, RoleConstants, hasPermission } from '@/permission/core'
import { useStore } from '@/stores'
import { getWorkspaceId } from '@/utils/resource-context'
import perm from '@/permission/index.ts'

const { t } = useI18n({ useScope: 'global' })

const router = useRouter()
const props = withDefaults(defineProps<{ mode?: LayoutMode; preview?: boolean }>(), { mode: 'workspace', preview: false })

const { user, auth } = useStore()

// 命中 "X" / "X:..." / "X:w:..."（系统模式下没有 workspaceId，仍能匹配 EXTENDS_*）
function hasRolePrefix(name: string) {
  for (const role of user.roleSet) {
    if (role === name || role.startsWith(`${name}:`)) return true
  }
  return false
}

// 系统管理员：内置 ADMIN 或自定义 ADMIN 类型（EXTENDS_ADMIN 无 :w: 后缀）
const canManageSystem = computed(() => hasPermission([RoleConstants.ADMIN, RoleConstants.EXTENDS_ADMIN], Compare.OR))

// 工作空间管理员：内置 WORKSPACE_MANAGE 或自定义 EXTENDS_WORKSPACE_MANAGE
const isWorkspaceManager = computed(() => {
  const workspaceId = getWorkspaceId()
  return (
    hasPermission([RoleConstants.WORKSPACE_MANAGE, new Role(RoleConstants.WORKSPACE_MANAGE.name, workspaceId)], Compare.OR) ||
    hasRolePrefix(RoleConstants.EXTENDS_WORKSPACE_MANAGE.name) ||
    hasRolePrefix(RoleConstants.WORKSPACE_MANAGE.name)
  )
})

// 普通用户：内置 USER 或自定义 EXTENDS_USER
const isOrdinaryUser = computed(() => {
  const workspaceId = getWorkspaceId()
  return (
    hasPermission([RoleConstants.USER, new Role(RoleConstants.USER.name, workspaceId)], Compare.OR) ||
    hasRolePrefix(RoleConstants.EXTENDS_USER.name) ||
    hasRolePrefix(RoleConstants.USER.name)
  )
})

// 「返回工作空间」：工作空间管理员或普通用户
const canReturnWorkspace = computed(() => isWorkspaceManager.value || isOrdinaryUser.value)

function switchMode() {
  if (isWorkspace(props.mode)) {
    const workspaceId = getWorkspaceId()
    if (workspaceId) localStorage.setItem(ADMIN_STORAGE_KEY.WORKSPACE_ID, workspaceId)
    router.push({ name: 'system-home' })
    return
  }
  // 缓存的工作空间仅用于从系统管理返回工作空间。
  const workspaceId = localStorage.getItem(ADMIN_STORAGE_KEY.WORKSPACE_ID) || user.userInfo?.workspace_list?.[0]?.id || 'default'
  router.push({ name: 'workspace-home', params: { workspaceId } })
}

const portalAccessUrl = new URL(`${CHAT_API_BASE_PATH.replace(/\/api$/, '')}/portal`, window.location.origin).href

function toUrl(url?: string) {
  if (!url) return
  window.open(url, '_blank')
}
</script>

<template>
  <header class="flex-between h-header px-6">
    <div class="flex-align-center">
      <LogoFull class="shrink-0" />
      <div v-if="!preview" class="flex-align-center gap-5 ml-5">
        <el-divider direction="vertical" />
        <!-- 企业版: 工作空间下拉框 -->
        <HeaderWorkspaceDropdown v-if="isWorkspace(mode) && auth.isEE" />
        <span v-if="isSystem(mode)">{{ t('system.title') }}</span>
      </div>
    </div>

    <div class="flex-align-center gap-5">
      <span class="-mr-1">
        <!-- 访问智能体门户 -->
        <el-button v-if="perm.system.other.portal()" text @click="toUrl(portalAccessUrl)">
          <MkIcon name="icon_chat_outlined" />
          <span>{{ t('portal.label') }}</span>
        </el-button>
      </span>

      <!-- 社区版访问升级价格页 -->
      <el-button v-if="!preview && (auth.isCE || auth.isExpire)" class="bg-primary-gradient" round @click="toUrl('https://maxkb.cn/price')">
        <MkIcon name="icon_launch_outlined" />
        <span>{{ t('layout.upgrade') }}</span>
      </el-button>
      <el-divider direction="vertical" />
      <!-- 保存当前工作空间并进入系统管理 -->
      <el-button v-if="isWorkspace(mode) && (isWorkspaceManager || canManageSystem)" class="-mx-1" text @click="switchMode">
        <MkIcon name="icon_admin_outlined" />
        <span>{{ t('system.title') }}</span>
      </el-button>
      <!-- 返回进入系统管理前的工作空间 -->
      <el-button v-if="isSystem(mode) && canReturnWorkspace" class="-mx-1" text @click="switchMode">
        <MkIcon name="icon_left_outlined" />
        <span>{{ t('layout.returnWorkspace') }}</span>
      </el-button>
      <AvatarDropdown><!-- 头像  --></AvatarDropdown>
    </div>
  </header>
</template>
