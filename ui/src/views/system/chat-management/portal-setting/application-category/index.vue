<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { perm } from '@/permission'

defineOptions({ name: 'PortalApplicationCategory' })

interface PortalApplicationCategory {
  id: string
  name: string
  application_names: string[]
}

// 分类作为门户智能体列表的筛选维度，数量上限 20
const MAX_CATEGORY_COUNT = 20

const { t } = useI18n({ useScope: 'global' })
const loading = ref(false)
const searchText = ref('')
const categories = ref<PortalApplicationCategory[]>([])

const filteredCategories = computed(() => {
  const keyword = searchText.value.trim().toLowerCase()
  return keyword ? categories.value.filter((category) => category.name.toLowerCase().includes(keyword)) : categories.value
})
const canEditPortal = computed(() => perm.system.portal.edit())
const createDisabled = computed(() => !canEditPortal.value || categories.value.length >= MAX_CATEGORY_COUNT)
</script>

<template>
  <div class="flex-column min-h-0 flex-1">
    <div class="flex-between mb-4 gap-4">
      <!-- 创建分类 -->
      <el-button type="primary" :disabled="createDisabled">{{ t('common.actions.create') }}</el-button>
      <MkSearchInput v-model="searchText" class="w-60!" :placeholder="t('common.placeholders.searchByName')" />
    </div>

    <MkTable
      v-loading="loading"
      :data="filteredCategories"
      row-key="id"
      :empty-text="searchText.trim() ? t('common.empty.search') : t('portal.applicationCategory.empty', { max: MAX_CATEGORY_COUNT })"
    >
      <el-table-column prop="name" :label="t('portal.applicationCategory.categoryName')" min-width="160" show-overflow-tooltip />
      <el-table-column :label="t('portal.applicationCategory.relatedApplications')" min-width="240">
        <template #default="{ row }: { row: PortalApplicationCategory }">
          <MkTagGroup v-if="row.application_names.length" :tags="row.application_names" />
          <span v-else>-</span>
        </template>
      </el-table-column>
      <el-table-column :label="t('common.labels.operation')" width="100" fixed="right">
        <template #default>
          <!-- 编辑分类 -->
          <MkTooltip :content="t('common.actions.edit')" placement="top">
            <el-button type="primary" text>
              <MkIcon name="icon_edit_outlined" />
            </el-button>
          </MkTooltip>
          <!-- 删除分类 -->
          <MkTooltip :content="t('common.actions.delete')" placement="top">
            <el-button type="primary" text>
              <MkIcon name="icon_delete-trash_outlined" />
            </el-button>
          </MkTooltip>
        </template>
      </el-table-column>
    </MkTable>
  </div>
</template>
