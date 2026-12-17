<script setup lang="ts">
import { computed, onActivated, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import type { PortalCategory } from '@/api/types'
import type MkQuickCreate from '@/components/global/mk-table/MkQuickCreate.vue'
import PortalSettingApi from '@/api/admin/system/chat-management/portal-setting'
import ButtonCreatePortalCategory from './components/ButtonCreatePortalCategory.vue'
import { MsgConfirm, MsgSuccess } from '@/utils/message'
import { perm } from '@/permission'

defineOptions({ name: 'PortalApplicationCategory' })

// 分类作为门户智能体列表的筛选维度，数量上限 20
const MAX_CATEGORY_COUNT = 20

const { t } = useI18n({ useScope: 'global' })
const loading = ref(false)
const operationLoading = ref(false)
const searchText = ref('')
const categories = ref<PortalCategory[]>([])
const quickCreateRef = ref<InstanceType<typeof MkQuickCreate>>()
const filteredCategories = computed(() => {
  const keyword = searchText.value.trim().toLowerCase()
  return keyword ? categories.value.filter((category) => category.name.toLowerCase().includes(keyword)) : categories.value
})
const canEditPortal = computed(() => perm.system.portal.edit())
const createDisabled = computed(
  () => !canEditPortal.value || loading.value || operationLoading.value || categories.value.length >= MAX_CATEGORY_COUNT,
)

function loadCategories() {
  loading.value = true
  return PortalSettingApi.getPortalCategories()
    .then((categoryList) => {
      categories.value = categoryList
    })
    .catch(() => {
      // 请求层提示错误，保留当前列表和总数。
    })
    .finally(() => {
      loading.value = false
    })
}

function handleOpenAssociatedApplications() {
  // TODO：关联抽屉待实现 xinxinwu
}

function handleQuickCreate(name: string) {
  if (createDisabled.value) return
  operationLoading.value = true
  return PortalSettingApi.postPortalCategories({ names: [name] })
    .then(() => {
      quickCreateRef.value?.close()
      MsgSuccess(t('common.messages.createSuccess'))
      return loadCategories()
    })
    .catch(() => {
      // 请求层已提示后端返回的错误；同步列表状态，避免分类数量与服务端不一致。
      return loadCategories()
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
      v-loading="loading || operationLoading"
      :data="filteredCategories"
      :max-table-height="284"
      row-key="id"
      :empty-text="searchText.trim() ? t('common.empty.search') : t('portal.applicationCategory.empty', { max: MAX_CATEGORY_COUNT })"
    >
      <template v-if="canEditPortal && categories.length < MAX_CATEGORY_COUNT" #body-prepend>
        <!-- 快速创建分类 -->
        <MkQuickCreate
          ref="quickCreateRef"
          :text="t('portal.applicationCategory.quickCreateCategory')"
          :placeholder="t('portal.applicationCategory.categoryPlaceholder')"
          :maxlength="64"
          :loading="operationLoading"
          @create="handleQuickCreate"
        />
      </template>
      <el-table-column prop="name" :label="t('portal.applicationCategory.categoryName')" min-width="160" show-overflow-tooltip />
      <el-table-column prop="associated_count" :label="t('portal.applicationCategory.relatedApplications')" min-width="240">
        <template #default="{ row }">
          <!-- 查看分类关联智能体 -->
          <el-button type="primary" link class="mk-link" @click="handleOpenAssociatedApplications">
            {{ row.associated_count }}
          </el-button>
        </template>
      </el-table-column>
      <el-table-column :label="t('common.labels.operation')" width="100" fixed="right">
        <template #default="{ row }">
          <!-- 删除分类 -->
          <MkTooltip :content="t('common.actions.delete')" placement="top">
            <el-button type="primary" text :disabled="operationLoading" @click="handleDeleteCategory(row)">
              <MkIcon name="icon_delete-trash_outlined" />
            </el-button>
          </MkTooltip>
        </template>
      </el-table-column>
    </MkTable>
  </div>
</template>
