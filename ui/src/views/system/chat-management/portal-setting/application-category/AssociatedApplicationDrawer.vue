<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Dict, OptionItem, PortalCategory, PortalCategoryApplication } from '@/api/types'
import PortalSettingApi from '@/api/admin/system/chat-management/portal-setting'
import SystemCommonApi from '@/api/admin/system/common'
import SystemWorkspaceApi from '@/api/admin/system/workspace'
import { useStore } from '@/stores/admin'
import { MsgSuccess } from '@/utils/message'
import { datetimeFormat } from '@/utils/time'
import perm from '@/permission'

defineOptions({ name: 'AssociatedApplicationDrawer' })
const { t } = useI18n({ useScope: 'global' })
const { auth } = useStore()
const emit = defineEmits<{ closed: []; refresh: [] }>()

const visible = ref(false)
const loading = ref(false)
const currentCategory = ref<PortalCategory>()
const title = computed(() => t('portal.applicationCategory.associationTitle', { name: currentCategory.value?.name ?? '' }))
const activeTab = ref<'linked' | 'unlinked'>('linked')
const searchQuery = ref<Dict<unknown>>({})
const creatorOptions = ref<OptionItem<string>[]>([])
const searchFields = computed(() => [
  { label: t('common.name.label'), value: 'name' },
  { label: t('common.labels.creator'), value: 'create_user', options: creatorOptions.value, remoteMethod: loadCreatorOptions },
])
const workspaceOptions = ref<OptionItem<string>[]>([])
const selectedWorkspaceIds = ref<string[]>([])
const applications = ref<PortalCategoryApplication[]>([])
const paginationConfig = ref({ currentPage: 1, pageSize: 20, total: 0 })
const applicationTableRef = ref<{ clearSelection: () => void }>()
const selectedApplications = ref<PortalCategoryApplication[]>([])

function loadCreatorOptions(keyword: string) {
  return SystemCommonApi.getAllUsers(keyword ? { nick_name: keyword } : undefined).then((users) => {
    creatorOptions.value = users.map(({ id, nick_name }) => ({ label: nick_name, value: id }))
  })
}

function loadApplications(): Promise<void> {
  if (!currentCategory.value) return Promise.resolve()
  clearSelection()
  loading.value = true
  const request =
    activeTab.value === 'linked'
      ? PortalSettingApi.getLinkedPortalCategoryApplicationsPage
      : PortalSettingApi.getUnlinkedPortalCategoryApplicationsPage
  return request(currentCategory.value.id, paginationConfig.value, {
    ...searchQuery.value,
    ...(selectedWorkspaceIds.value.length ? { workspace_ids: JSON.stringify(selectedWorkspaceIds.value) } : {}),
  })
    .then((page) => {
      const lastPage = Math.max(1, Math.ceil(page.total / paginationConfig.value.pageSize))
      if (paginationConfig.value.currentPage > lastPage) {
        paginationConfig.value.currentPage = lastPage
        return loadApplications()
      }
      applications.value = page.records
      paginationConfig.value.total = page.total
    })
    .catch(() => {
      // 请求层提示错误，清空列表避免显示上一页签的数据。
      applications.value = []
      paginationConfig.value.total = 0
    })
    .finally(() => {
      loading.value = false
    })
}

function open(category: PortalCategory) {
  currentCategory.value = category
  visible.value = true
  if (auth.isEE) {
    SystemWorkspaceApi.getSystemWorkspaceList().then((workspaces) => {
      workspaceOptions.value = workspaces.flatMap(({ id, name }) => (id ? [{ value: id, label: name }] : []))
    })
  }
  return loadApplications()
}

function clearSelection() {
  applicationTableRef.value?.clearSelection()
  selectedApplications.value = []
}

function handleSelectionChange(selection: unknown[]) {
  selectedApplications.value = selection as PortalCategoryApplication[]
}

function handleApplicationFilterChange() {
  if (loading.value) return
  paginationConfig.value.currentPage = 1
  return loadApplications()
}

function handleSearchChange(query?: Dict<unknown>) {
  searchQuery.value = query ?? {}
  return handleApplicationFilterChange()
}

function handleTabChange() {
  searchQuery.value = {}
  selectedWorkspaceIds.value = []
  paginationConfig.value.currentPage = 1
  return loadApplications()
}

function handleLinkApplications(applicationIds: string[]) {
  if (loading.value || !currentCategory.value || !applicationIds.length) return
  const unlink = activeTab.value === 'linked'
  loading.value = true
  const request = unlink ? PortalSettingApi.postUnlinkPortalCategoryApplications : PortalSettingApi.postLinkPortalCategoryApplications
  return request(currentCategory.value.id, applicationIds)
    .then(() => {
      MsgSuccess(unlink ? t('common.messages.unrelateSuccess') : t('common.messages.relateSuccess'))
      emit('refresh')
      return loadApplications()
    })
    .finally(() => {
      loading.value = false
    })
}

function handleBatchLinkApplications() {
  return handleLinkApplications(selectedApplications.value.map(({ id }) => id))
}

defineExpose({ open })
</script>

<template>
  <MkDrawer v-model="visible" :title="title" size="840" @closed="emit('closed')">
    <div class="flex-column gap-4" :inert="loading">
      <el-tabs v-model="activeTab" :before-leave="() => !loading" @tab-change="handleTabChange">
        <el-tab-pane :label="t('portal.applicationCategory.relatedApplications')" name="linked" />
        <el-tab-pane :label="t('portal.applicationCategory.unrelatedApplications')" name="unlinked" />
      </el-tabs>
      <div class="flex-between gap-3">
        <!-- 批量关联或取消关联智能体 -->
        <el-button
          plain
          :disabled="!selectedApplications.length || !perm.system.portal.application_category_edit()"
          @click="handleBatchLinkApplications"
        >
          <MkIcon :name="activeTab === 'linked' ? 'icon_unlink_outlined' : 'icon_link-record_outlined'" />
          <span>{{ activeTab === 'linked' ? t('common.actions.unrelate') : t('common.actions.relate') }}</span>
        </el-button>
        <!-- 按名称或创建者搜索智能体 -->
        <MkComplexSearch :key="activeTab" :fields="searchFields" @change="handleSearchChange" />
      </div>
      <MkTable
        ref="applicationTableRef"
        v-model:pagination-config="paginationConfig"
        v-loading="loading"
        :data="applications"
        row-key="id"
        @current-change="loadApplications"
        @size-change="loadApplications"
        @selection-change="handleSelectionChange"
      >
        <el-table-column type="selection" width="40" />
        <el-table-column prop="name" :label="t('common.name.label')" min-width="200" show-overflow-tooltip>
          <template #default="{ row }: { row: PortalCategoryApplication }">
            <div class="flex-align-center gap-2">
              <ApplicationIcon :size="20" class="shrink-0" />
              <span class="truncate">{{ row.name }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="desc" :label="t('common.description.label')" min-width="160" show-overflow-tooltip>
          <template #default="{ row }: { row: PortalCategoryApplication }">{{ row.desc || '-' }}</template>
        </el-table-column>
        <el-table-column v-if="auth.isEE" prop="workspace_name" min-width="160" show-overflow-tooltip>
          <template #header>
            <MkTableFilter
              mode="multiple"
              v-model="selectedWorkspaceIds"
              :label="t('workspace.title')"
              filterable
              :options="workspaceOptions"
              @change="handleApplicationFilterChange"
            />
          </template>
        </el-table-column>
        <el-table-column prop="nick_name" :label="t('common.labels.creator')" min-width="120" show-overflow-tooltip />
        <el-table-column prop="create_time" :label="t('common.labels.createTime')" width="180">
          <template #default="{ row }: { row: PortalCategoryApplication }">{{ datetimeFormat(row.create_time) }}</template>
        </el-table-column>
        <el-table-column :label="t('common.labels.operation')" width="80" fixed="right">
          <template #default="{ row }: { row: PortalCategoryApplication }">
            <!-- 关联或取消关联当前智能体 -->
            <MkAction
              v-if="perm.system.portal.application_category_edit()"
              display="button"
              :label="activeTab === 'linked' ? t('common.actions.unrelate') : t('common.actions.relate')"
              :icon="activeTab === 'linked' ? 'icon_unlink_outlined' : 'icon_link-record_outlined'"
              @click="handleLinkApplications([row.id])"
            />
          </template>
        </el-table-column>
      </MkTable>
    </div>
  </MkDrawer>
</template>
