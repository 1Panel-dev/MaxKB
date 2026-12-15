<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import type { DocumentResourceType, KnowledgeTagGroup, KnowledgeTagUpdatePayload } from '@/api/types'
import type { ResourceDetailPageProps } from '@/layout/ResourceDetailLayout.vue'
import type { TableColumnCtx } from 'element-plus'
import { DOCUMENT_RESOURCE_TYPE, KNOWLEDGE_TYPE } from '@/api/enums'
import { useKnowledgeDetailContext } from '@/views/knowledge-detail/context'
import AssociatedResourceDrawer from './AssociatedResourceDrawer.vue'
import ButtonImportTags from './components/ButtonImportTags.vue'
import CreateTagDialog from './components/CreateTagDialog.vue'
import EditTagDialog from './components/EditTagDialog.vue'
import { MsgConfirm, MsgSuccess } from '@/utils/message'
import { isSystemResource, isSystemSharedResource, isWorkspaceSharedResource } from '@/utils/resource-context'
import { perm } from '@/permission'

defineOptions({ name: 'TagManagementView' })
const { t } = useI18n({ useScope: 'global' })
defineProps<ResourceDetailPageProps>()
defineExpose({ customHeader: true })

/**
 * 知识库「标签管理」权限判断
 */
type KnowledgeTagPermissionMethod = 'tagRead' | 'tagCreate' | 'tagEdit' | 'tagDelete'

function knowledgeTagPermission(method: KnowledgeTagPermissionMethod): boolean {
  if (isSystemResource()) return Boolean(perm.knowledge.system[method]())
  if (isSystemSharedResource()) return Boolean(perm.knowledge.share[method]())
  if (isWorkspaceSharedResource()) return false // 共享知识库在工作空间侧只读
  return Boolean(perm.knowledge.workspace[method](knowledgeId.value))
}

interface TagTableRow extends KnowledgeTagUpdatePayload {
  doc_count?: number
  image_count?: number
  rowspan: number
}

const { knowledge, resourceApi } = useKnowledgeDetailContext()
const route = useRoute()
const knowledgeId = computed(() => String(route.params.knowledgeId ?? ''))
const loading = ref(false)
const operationLoading = ref(false)
const tagGroups = ref<KnowledgeTagGroup[]>([])
const searchText = ref('')
const tagPage = ref({ currentPage: 1, pageSize: 20 })
const tagTableRef = ref<{ clearSelection: () => void }>()
const selectedTags = ref<TagTableRow[]>([])
const hoveredTagKey = ref<string | null>(null)

const tagValueCount = computed(() => tagGroups.value.reduce((count, group) => count + group.values.length, 0))
const paginationConfig = computed({
  get: () => ({ ...tagPage.value, total: tagValueCount.value }),
  set: ({ currentPage, pageSize }) => {
    tagPage.value = { currentPage, pageSize }
  },
})
const tagRows = computed<TagTableRow[]>(() => {
  const start = (tagPage.value.currentPage - 1) * tagPage.value.pageSize
  const pageRows = tagGroups.value
    .flatMap((group) => group.values.map((tag) => ({ ...tag, key: group.key, rowspan: 0 })))
    .slice(start, start + tagPage.value.pageSize)

  let rowIndex = 0
  while (rowIndex < pageRows.length) {
    const currentRow = pageRows[rowIndex]
    if (!currentRow) break
    let groupEndIndex = rowIndex + 1
    while (pageRows[groupEndIndex]?.key === currentRow.key) groupEndIndex += 1
    currentRow.rowspan = groupEndIndex - rowIndex
    rowIndex = groupEndIndex
  }
  return pageRows
})

function clearSelection() {
  tagTableRef.value?.clearSelection()
  selectedTags.value = []
  hoveredTagKey.value = null
}

function loadTags() {
  clearSelection()

  loading.value = true
  const keyword = searchText.value.trim()
  const params = {
    ...(keyword && { name: keyword }),
  }
  return resourceApi.tags
    .getKnowledgeTags(knowledgeId.value, params)
    .then((groups) => {
      tagGroups.value = keyword ? groups.filter((group) => group.key.includes(keyword)) : groups
      const lastPage = Math.max(1, Math.ceil(tagValueCount.value / tagPage.value.pageSize))
      tagPage.value.currentPage = Math.min(tagPage.value.currentPage, lastPage)
    })
    .finally(() => {
      loading.value = false
    })
}

function handleSearchChange() {
  tagPage.value.currentPage = 1
  return loadTags()
}

function handleSelectionChange(selection: unknown[]) {
  selectedTags.value = selection as TagTableRow[]
}

// 这里只合并展示单元格，同组选择由 MkTable 的 selectionGroupKey 处理。
function spanMethod({ column, row }: { column: TableColumnCtx<TagTableRow>; row: TagTableRow }) {
  if (column.type === 'selection' || column.property === 'key') return row.rowspan ? [row.rowspan, 1] : [0, 0]
}

function handleCellEnter(row: TagTableRow) {
  hoveredTagKey.value = row.key
}

function handleCellLeave() {
  hoveredTagKey.value = null
}

/* 共用创建、编辑弹窗和关联文档抽屉。 */
const createTagRef = ref<InstanceType<typeof CreateTagDialog>>()
const editTagRef = ref<InstanceType<typeof EditTagDialog>>()
const associatedResourceRef = ref<InstanceType<typeof AssociatedResourceDrawer>>()

function handleOpenCreateTag() {
  createTagRef.value?.open()
}

function handleOpenAddTagValue(row: TagTableRow) {
  createTagRef.value?.open(row.key)
}

function handleOpenEditTag(row: TagTableRow) {
  editTagRef.value?.open(row, 'key')
}

function handleOpenEditTagValue(row: TagTableRow) {
  editTagRef.value?.open(row, 'value')
}

function handleOpenAssociatedResource(row: TagTableRow, resourceType: DocumentResourceType = DOCUMENT_RESOURCE_TYPE.DOCUMENT) {
  associatedResourceRef.value?.open({ id: row.id, key: row.key, value: row.value }, resourceType)
}

/* 删除只确定后提交，标签删除与文档取消关联使用不同接口。 */
// type：key 删除整个标签及其所有值；one 仅删除当前标签值。
function handleDeleteTag(row: TagTableRow, type: 'key' | 'one') {
  const tagName = type === 'key' ? row.key : `${row.key}—${row.value}`
  return MsgConfirm(t('knowledge.tags.delete.title', { name: tagName }), t('knowledge.tags.delete.description')).then(
    () => {
      operationLoading.value = true
      return (
        resourceApi.tags.deleteKnowledgeTag?.(knowledgeId.value, row.id, type).then(() => {
          MsgSuccess(t('common.messages.deleteSuccess'))
          return loadTags()
        }) ?? Promise.resolve()
      ).finally(() => {
        operationLoading.value = false
      })
    },
    () => {},
  )
}

function handleBatchDelete() {
  const tagIds = selectedTags.value.map(({ id }) => id)
  return MsgConfirm(t('knowledge.tags.delete.batchTitle', { count: tagIds.length }, tagIds.length), t('knowledge.tags.delete.description')).then(
    () => {
      operationLoading.value = true
      return (
        resourceApi.tags.putBatchDeleteKnowledgeTags?.(knowledgeId.value, tagIds).then(() => {
          MsgSuccess(t('common.messages.deleteSuccess'))
          return loadTags()
        }) ?? Promise.resolve()
      ).finally(() => {
        operationLoading.value = false
      })
    },
    () => {},
  )
}

onMounted(() => {
  void loadTags().catch(() => {})
})
</script>

<template>
  <Teleport v-if="headerTarget" :to="headerTarget">
    <div class="flex-between gap-4">
      <h4>{{ title }}</h4>
      <div class="flex-align-center">
        <MkSearchInput v-model="searchText" class="mr-3 w-60!" :placeholder="t('common.placeholders.search')" @change="handleSearchChange" />
        <!-- 导入标签，成功后刷新列表 -->
        <ButtonImportTags
          v-if="knowledgeTagPermission('tagCreate')"
          :api="resourceApi.tags"
          :knowledge-id="knowledgeId"
          :disabled="loading || operationLoading"
          @refresh="loadTags"
        />
        <!-- 创建标签 -->
        <el-button v-if="knowledgeTagPermission('tagCreate')" type="primary" :disabled="loading || operationLoading" @click="handleOpenCreateTag">
          <MkIcon name="icon_add_outlined" />
          <span>{{ t('common.actions.create') }}</span>
        </el-button>
      </div>
    </div>
  </Teleport>
  <MkTable
    ref="tagTableRef"
    v-model:pagination-config="paginationConfig"
    v-loading="loading || operationLoading"
    :data="tagRows"
    selection-group-key="key"
    :span-method="spanMethod"
    @selection-change="handleSelectionChange"
    @current-change="clearSelection"
    @size-change="clearSelection"
    @cell-mouse-enter="handleCellEnter"
    @cell-mouse-leave="handleCellLeave"
  >
    <el-table-column type="selection" width="40" v-if="!isWorkspaceSharedResource()" />
    <el-table-column prop="key" :label="t('knowledge.tags.key.label')">
      <template #default="{ row }: { row: TagTableRow }">
        <div class="flex-align-center gap-1">
          <span class="min-w-0 truncate" :title="row.key">{{ row.key }}</span>
          <div v-if="!isWorkspaceSharedResource()" class="flex-align-center shrink-0" :class="{ 'group-hover-visible': hoveredTagKey !== row.key }">
            <!-- 添加标签值 -->
            <MkTooltip v-if="knowledgeTagPermission('tagCreate')" :content="t('knowledge.tags.actions.addValue')" placement="top">
              <el-button type="primary" text @click="handleOpenAddTagValue(row)">
                <MkIcon name="icon_add_outlined" />
              </el-button>
            </MkTooltip>
            <!-- 编辑标签 -->
            <MkTooltip v-if="knowledgeTagPermission('tagEdit')" :content="t('knowledge.tags.actions.edit')" placement="top">
              <el-button type="primary" text @click="handleOpenEditTag(row)">
                <MkIcon name="icon_edit_outlined" />
              </el-button>
            </MkTooltip>
            <!-- 删除整个标签 -->
            <MkTooltip v-if="knowledgeTagPermission('tagDelete')" :content="t('common.actions.delete')" placement="top">
              <el-button type="primary" text @click="handleDeleteTag(row, 'key')">
                <MkIcon name="icon_delete-trash_outlined" />
              </el-button>
            </MkTooltip>
          </div>
        </div>
      </template>
    </el-table-column>
    <el-table-column prop="value" :label="t('knowledge.tags.value.label')" class-name="border-l!" show-overflow-tooltip />
    <el-table-column prop="doc_count" :label="t('knowledge.tags.documents.related')" min-width="140">
      <template #default="{ row }: { row: TagTableRow }">
        <!-- 查看标签关联文档 -->
        <el-button type="primary" link class="mk-link" @click="handleOpenAssociatedResource(row)">
          {{ row.doc_count ?? 0 }}
        </el-button>
      </template>
    </el-table-column>
    <el-table-column
      v-if="knowledge?.type === KNOWLEDGE_TYPE.BASE || knowledge?.type === KNOWLEDGE_TYPE.WORKFLOW"
      prop="image_count"
      :label="t('knowledge.tags.images.related')"
      min-width="140"
    >
      <template #default="{ row }: { row: TagTableRow }">
        <!-- 查看标签关联图片 -->
        <el-button type="primary" link class="mk-link" @click="handleOpenAssociatedResource(row, DOCUMENT_RESOURCE_TYPE.IMAGE)">
          {{ row.image_count ?? 0 }}
        </el-button>
      </template>
    </el-table-column>
    <el-table-column :label="t('common.labels.operation')" width="130" fixed="right" v-if="!isWorkspaceSharedResource()">
      <template #default="{ row }: { row: TagTableRow }">
        <div class="flex-align-center">
          <!-- 编辑标签值 -->
          <MkTooltip v-if="knowledgeTagPermission('tagEdit')" :content="t('knowledge.tags.actions.editValue')" placement="top">
            <el-button type="primary" text @click="handleOpenEditTagValue(row)">
              <MkIcon name="icon_edit_outlined" />
            </el-button>
          </MkTooltip>
          <!-- 删除标签值 -->
          <MkTooltip v-if="knowledgeTagPermission('tagDelete')" :content="t('common.actions.delete')" placement="top">
            <el-button type="primary" text @click="handleDeleteTag(row, 'one')">
              <MkIcon name="icon_delete-trash_outlined" />
            </el-button>
          </MkTooltip>
        </div>
      </template>
    </el-table-column>
    <template #footer-batch-actions>
      <!-- 批量删除标签 -->
      <el-button v-if="knowledgeTagPermission('tagDelete')" type="danger" plain :loading="operationLoading" @click="handleBatchDelete">
        {{ t('common.actions.delete') }}
      </el-button>
    </template>
  </MkTable>
  <CreateTagDialog ref="createTagRef" :api="resourceApi.tags" :knowledge-id="knowledgeId" @refresh="loadTags" />
  <EditTagDialog ref="editTagRef" :api="resourceApi.tags" :knowledge-id="knowledgeId" @refresh="loadTags" />
  <AssociatedResourceDrawer ref="associatedResourceRef" :tags-api="resourceApi.tags" :knowledge-id="knowledgeId" @refresh="loadTags" />
</template>
