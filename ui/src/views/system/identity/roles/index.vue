<script setup lang="ts">
import { computed, onMounted, ref, useTemplateRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { RoleItem, RoleType, RoleTypeGroup } from '@/api/types'
import RoleApi from '@/api/admin/system/role'
import RoleMemberList from './components/RoleMemberList.vue'
import RolePermissionConfiguration from './components/RolePermissionConfiguration.vue'
import CreateOrUpdateRoleDialog from './dialog/CreateOrUpdateRoleDialog.vue'
import { ROLE_TYPE_LABELS } from '@/constants/auth'
import { MsgConfirm, MsgSuccess } from '@/utils/message'
import { getRoleName } from '@/utils/role-name'
import perm from '@/permission/index.ts'

type RoleDetailTab = 'permission' | 'member'
const { t } = useI18n({ useScope: 'global' })
const currentTab = ref<RoleDetailTab>('permission')

/* 角色列表 */
const loadingRoles = ref(false)
const filterText = ref('')
const roleGroups = ref<RoleTypeGroup[]>([])
const currentRole = ref<RoleItem>()
const expandedRoleTypes = ref<Partial<Record<RoleType, boolean>>>({})

const allRoles = computed(() => roleGroups.value.flatMap(({ role_list }) => role_list))

const filteredRoleGroups = computed(() => {
  const keyword = filterText.value.trim().toLowerCase()
  if (!keyword) return roleGroups.value
  return roleGroups.value
    .map((group) => ({
      ...group,
      role_list: group.role_list.filter(({ id, role_name }) => getRoleName(id, role_name).toLowerCase().includes(keyword)),
    }))
    .filter((group) => group.role_list.length > 0)
})

// 搜索或列表刷新后展开命中分组，避免匹配角色被折叠隐藏。
watch(filteredRoleGroups, (groups) => {
  if (!filterText.value.trim()) return

  groups.forEach(({ role_type }) => {
    expandedRoleTypes.value[role_type] = true
  })
})

function loadRoles(selectedRoleId?: string) {
  loadingRoles.value = true
  return RoleApi.getRoleList()
    .then((groups) => {
      roleGroups.value = groups
      currentRole.value =
        allRoles.value.find(({ id }) => id === selectedRoleId) ?? allRoles.value.find(({ id }) => id === currentRole.value?.id) ?? allRoles.value[0]
      if (currentRole.value) {
        expandedRoleTypes.value[currentRole.value.type] = true
      }
    })
    .finally(() => {
      loadingRoles.value = false
    })
}

function handleRoleSelect(role: RoleItem) {
  currentRole.value = role
}

/* 创建、重命名角色 */
const roleDialogRef = useTemplateRef<InstanceType<typeof CreateOrUpdateRoleDialog>>('roleDialogRef')

function handleOpenRoleDialog(role?: RoleItem) {
  roleDialogRef.value?.open(role)
}

function handleRoleSaved(role: RoleItem) {
  loadRoles(role.id)
}

/* 删除角色 */
function handleDeleteRole(role: RoleItem) {
  MsgConfirm(t('role.delete.title', { name: role.role_name }), t('role.delete.description'))
    .then(() => {
      loadingRoles.value = true
      return RoleApi.deleteRole(role.id).then(() => {
        MsgSuccess(t('common.messages.deleteSuccess'))
        return loadRoles(currentRole.value?.id === role.id ? undefined : currentRole.value?.id)
      })
    })
    .catch(() => {})
    .finally(() => {
      loadingRoles.value = false
    })
}

onMounted(() => loadRoles())
</script>

<template>
  <MkViewLayout :title="t('role.title')" class="system-identity-roles" :loading="loadingRoles">
    <template #aside="{ title, Header }">
      <component :is="Header">
        <h4>{{ title }}</h4>
        <MkTooltip :content="t('role.createTitle')" placement="top" v-if="perm.system.role.create()">
          <!-- 创建角色 -->
          <el-button class="-mr-1" text type="primary" @click="handleOpenRoleDialog()">
            <MkIcon name="icon_add_outlined" :size="18" />
          </el-button>
        </MkTooltip>
      </component>

      <div class="px-4">
        <MkSearchInput v-model="filterText" class="shrink-0" />
      </div>
      <el-scrollbar class="min-h-0 flex-1">
        <div class="px-4 pb-4 pt-2">
          <MkCollapse
            v-for="roleGroup in filteredRoleGroups"
            :key="roleGroup.role_type"
            v-model:expanded="expandedRoleTypes[roleGroup.role_type]"
            :default-expanded="false"
            :title="ROLE_TYPE_LABELS[roleGroup.role_type]"
            trigger-class="text-N500 py-2!"
          >
            <div class="space-y-1">
              <MkListItem
                v-for="(role, roleIndex) in roleGroup.role_list"
                :key="role.id"
                :active="currentRole?.id === role.id"
                :index="roleIndex"
                label-field="role_name"
                :row="role"
                @click="handleRoleSelect(role)"
              >
                <template #default>
                  <span class="min-w-0 truncate" :title="getRoleName(role.id, role.role_name)">
                    {{ getRoleName(role.id, role.role_name) }}
                  </span>
                  <el-tag type="info" size="small" class="ml-[6px]" v-if="role.internal">{{ t('role.internalLabel') }}</el-tag>
                </template>
                <template v-if="!role.internal" #action-dropdown>
                  <!-- 重命名 -->
                  <MkDropdownItem v-if="perm.system.role.edit()" @click="handleOpenRoleDialog(role)">
                    <template #icon><MkIcon name="icon_rename_outlined" /></template>
                    {{ t('common.actions.rename') }}
                  </MkDropdownItem>
                  <!-- 删除 -->
                  <MkDropdownItem v-if="perm.system.role.delete()" @click="handleDeleteRole(role)">
                    <template #icon><MkIcon name="icon_delete-trash_outlined" /></template>
                    {{ t('common.actions.delete') }}
                  </MkDropdownItem>
                </template>
              </MkListItem>
            </div>
          </MkCollapse>
        </div>
      </el-scrollbar>
    </template>

    <template #default="{ Header }">
      <template v-if="currentRole">
        <component :is="Header">
          <div class="flex-align-center min-w-0 flex-1 gap-2">
            <h4 class="min-w-0 truncate" :title="getRoleName(currentRole.id, currentRole.role_name)">
              {{ getRoleName(currentRole.id, currentRole.role_name) }}
            </h4>
            <el-tag type="info" size="small" class="shrink-0">
              {{ currentRole.internal ? t('role.internalLabel') : ROLE_TYPE_LABELS[currentRole.type] }}
            </el-tag>
            <el-divider class="shrink-0" direction="vertical" />
            <span class="flex-align-center shrink-0 text-N500">
              <MkIcon name="icon_member_filled" class="mr-1" />
              {{ currentRole.user_count ?? 0 }}
            </span>
          </div>
          <el-radio-group v-model="currentTab">
            <el-radio-button value="permission" :label="t('role.permission.title')" />
            <el-radio-button value="member" :label="t('system.member.label')" />
          </el-radio-group>
        </component>
        <!-- 权限配置 -->
        <RolePermissionConfiguration v-if="currentTab === 'permission'" :current-role="currentRole" />
        <!-- 成员 -->
        <RoleMemberList v-else :current-role="currentRole" />
      </template>
      <MkEmpty v-else class="flex-1" />
    </template>
  </MkViewLayout>
  <CreateOrUpdateRoleDialog ref="roleDialogRef" @refresh="handleRoleSaved" />
</template>
