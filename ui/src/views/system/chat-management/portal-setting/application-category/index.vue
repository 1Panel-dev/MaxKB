<script setup lang="ts">
import { computed, nextTick, onActivated, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import type { PortalCategory } from '@/api/types'
import type { SortableChange } from '@/utils/use-sortable'
import type { TableColumnCtx } from 'element-plus'
import PortalSettingApi from '@/api/admin/system/chat-management/portal-setting'
import AssociatedApplicationDrawer from './AssociatedApplicationDrawer.vue'
import ButtonCreatePortalCategory from './components/ButtonCreatePortalCategory.vue'
import { MsgConfirm, MsgSuccess } from '@/utils/message'
import { datetimeFormat } from '@/utils/time'
import { perm } from '@/permission'

defineOptions({ name: 'PortalApplicationCategory' })

// 分类作为门户智能体列表的筛选维度，数量上限 20
const MAX_CATEGORY_COUNT = 20

const { t } = useI18n({ useScope: 'global' })
const loading = ref(false)
const operationLoading = ref(false)
const searchText = ref('')
const categories = ref<PortalCategory[]>([])
const associatedApplicationDrawerRef = ref<InstanceType<typeof AssociatedApplicationDrawer>>()
const associatedApplicationDrawerMounted = ref(false)
const selectedCategories = ref<PortalCategory[]>([])
const categoryTableRef = ref<{ clearSelection: () => void }>()
const filteredCategories = computed(() => {
  const keyword = searchText.value.trim().toLowerCase()
  return keyword ? categories.value.filter((category) => category.name.toLowerCase().includes(keyword)) : categories.value
})
const canCreateCategory = computed(() => perm.system.portal.application_category_create())
const createDisabled = computed(
  () => !canCreateCategory.value || loading.value || operationLoading.value || categories.value.length >= MAX_CATEGORY_COUNT,
)

function clearSelection() {
  selectedCategories.value = []
  categoryTableRef.value?.clearSelection()
}

function handleSelectionChange(selection: unknown[]) {
  selectedCategories.value = selection as PortalCategory[]
}

function loadCategories() {
  loading.value = true
  return PortalSettingApi.getPortalCategories()
    .then((categoryList) => {
      clearSelection()
      categories.value = categoryList
    })
    .catch(() => {
      // 请求层提示错误，保留当前列表和总数。
    })
    .finally(() => {
      loading.value = false
    })
}

function handleOpenAssociatedApplications(category: PortalCategory) {
  associatedApplicationDrawerMounted.value = true
  nextTick(() => associatedApplicationDrawerRef.value?.open(category))
}

function handleCategoryRowClick(category: PortalCategory, column: TableColumnCtx<PortalCategory> | null) {
  if (column?.property !== 'name') return
  handleOpenAssociatedApplications(category)
}

function handleSaveCategory(category: PortalCategory, name: string): Promise<string> {
  operationLoading.value = true
  return PortalSettingApi.putPortalCategory(category.id, { name })
    .then(() => {
      MsgSuccess(t('common.messages.updateSuccess'))
      void loadCategories()
      return name
    })
    .finally(() => {
      operationLoading.value = false
    })
}

function handleCategorySort({ oldIndex, newIndex, data }: SortableChange<PortalCategory>) {
  if (loading.value || operationLoading.value || searchText.value.trim() || oldIndex === newIndex) return
  const previousCategories = categories.value
  const category = previousCategories[oldIndex]
  const targetCategory = previousCategories[newIndex]
  if (!category || !targetCategory) return
  categories.value = data
  clearSelection()
  operationLoading.value = true
  return PortalSettingApi.putPortalCategorySort({
    category_id: category.id,
    target_category_id: targetCategory.id,
    position: oldIndex < newIndex ? 'after' : 'before',
  })
    .then(() => {
      MsgSuccess(t('common.messages.moveSuccess'))
      return loadCategories()
    })
    .catch(() => {
      categories.value = previousCategories
    })
    .finally(() => {
      operationLoading.value = false
    })
}

function handleDeleteCategory(category: PortalCategory) {
  if (loading.value || operationLoading.value) return
  return MsgConfirm(
    t('portal.applicationCategory.deleteTitle', { name: category.name }),
    category.associated_count > 0
      ? t('portal.applicationCategory.deleteDescription', { count: category.associated_count }, category.associated_count)
      : t('common.dialogs.deleteWarning'),
  )
    .then(() => {
      operationLoading.value = true
      return PortalSettingApi.deletePortalCategory(category.id).then(() => {
        MsgSuccess(t('common.messages.deleteSuccess'))
        return loadCategories()
      })
    })
    .catch(() => {
      // 取消或删除失败时保留列表，接口错误由请求层提示。
    })
    .finally(() => {
      operationLoading.value = false
    })
}

function handleBatchDeleteCategories() {
  if (loading.value || operationLoading.value || !selectedCategories.value.length) return
  const selectedCategoryIds = selectedCategories.value.map(({ id }) => id)
  return MsgConfirm(
    t('portal.applicationCategory.batchDeleteTitle', { count: selectedCategoryIds.length }, selectedCategoryIds.length),
    t('common.dialogs.deleteWarning'),
  )
    .then(() => {
      operationLoading.value = true
      return PortalSettingApi.putBatchDeletePortalCategories(selectedCategoryIds).then(() => {
        MsgSuccess(t('common.messages.batchDeleteSuccess'))
        clearSelection()
        return loadCategories()
      })
    })
    .catch(() => {
      // 取消时保留勾选，接口错误由请求层提示。
    })
    .finally(() => {
      operationLoading.value = false
    })
}

onActivated(() => loadCategories())
</script>

<template>
  <div class="flex-column min-h-0 flex-1">
    <div class="flex-between mb-4 gap-4">
      <!-- 创建分类 -->
      <ButtonCreatePortalCategory :disabled="createDisabled" @refresh="loadCategories" />
      <MkSearchInput v-model="searchText" class="w-60!" :placeholder="t('common.placeholders.searchByName')" />
    </div>

    <MkTable
      ref="categoryTableRef"
      v-loading="loading || operationLoading"
      :data="filteredCategories"
      :sortable="perm.system.portal.application_category_edit() && !loading && !operationLoading && !searchText.trim()"
      :max-table-height="284"
      row-key="id"
      :empty-text="searchText.trim() ? t('common.empty.search') : t('portal.applicationCategory.empty', { max: MAX_CATEGORY_COUNT })"
      @selection-change="handleSelectionChange"
      @row-sort-change="handleCategorySort"
      @row-click="handleCategoryRowClick"
    >
      <el-table-column type="selection" width="40" />
      <el-table-column prop="name" :label="t('portal.applicationCategory.categoryName')" min-width="160">
        <template #default="{ row }">
          <!-- 点击名称查看关联智能体，编辑按钮修改分类名称 -->
          <MkEditName
            :disabled="!perm.system.portal.application_category_edit()"
            v-model="row.name"
            class="cursor-pointer"
            :maxlength="64"
            :save="(name) => handleSaveCategory(row, name)"
            :title="row.name"
          />
        </template>
      </el-table-column>
      <el-table-column prop="associated_count" :label="t('portal.applicationCategory.relatedApplications')">
        <template #default="{ row }">
          <!-- 查看分类关联智能体 -->
          <el-button type="primary" link class="mk-link" @click="handleOpenAssociatedApplications(row)">
            {{ row.associated_count }}
          </el-button>
        </template>
      </el-table-column>
      <el-table-column prop="create_time" :label="t('common.labels.createTime')" width="180">
        <template #default="{ row }">{{ datetimeFormat(row.create_time) }}</template>
      </el-table-column>
      <el-table-column :label="t('common.labels.operation')" width="80" fixed="right">
        <template #default="{ row }">
          <!-- 删除分类 -->
          <MkTooltip v-if="perm.system.portal.application_category_delete()" :content="t('common.actions.delete')" placement="top">
            <el-button type="primary" text :disabled="operationLoading" @click="handleDeleteCategory(row)">
              <MkIcon name="icon_delete-trash_outlined" />
            </el-button>
          </MkTooltip>
        </template>
      </el-table-column>
      <template #footer-batch-actions>
        <!-- 批量删除分类 -->
        <el-button
          v-if="perm.system.portal.application_category_delete()"
          type="danger"
          plain
          :disabled="loading || operationLoading"
          @click="handleBatchDeleteCategories"
        >
          {{ t('common.actions.delete') }}
        </el-button>
      </template>
    </MkTable>
    <AssociatedApplicationDrawer
      v-if="associatedApplicationDrawerMounted"
      ref="associatedApplicationDrawerRef"
      @refresh="loadCategories"
      @closed="associatedApplicationDrawerMounted = false"
    />
  </div>
</template>
