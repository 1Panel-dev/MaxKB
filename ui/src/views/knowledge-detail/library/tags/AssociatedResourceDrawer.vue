<script setup lang="ts">
import { computed, ref } from 'vue'
import { cloneDeep } from 'lodash'
import { useI18n } from 'vue-i18n'
import type { Dict, DocumentItem, DocumentResourceType, KnowledgeTagUpdatePayload } from '@/api/types'
import { DOCUMENT_RESOURCE_TYPE } from '@/api/enums'
import { useKnowledgeDetailContext } from '@/views/knowledge-detail/context'
import { getFileUrl } from '@/utils/common'
import { getFileIconUrl } from '@/utils/icon'
import { MsgSuccess } from '@/utils/message'
import { isSystemResource, isSystemSharedResource, isWorkspaceSharedResource } from '@/utils/resource-context'
import { datetimeFormat } from '@/utils/time'
import { perm } from '@/permission'

/**
 * 知识库「文档」权限判断
 */
type KnowledgeDocPermissionMethod = 'docRead' | 'docEdit' | 'docTag'

function knowledgeDocPermission(method: KnowledgeDocPermissionMethod): boolean {
  if (isSystemResource()) return Boolean(perm.knowledge.system[method]())
  if (isSystemSharedResource()) return Boolean(perm.knowledge.share[method]())
  if (isWorkspaceSharedResource()) return false // 共享知识库在工作空间侧只读
  return Boolean(perm.knowledge.workspace[method](props.knowledgeId))
}

defineOptions({ name: 'AssociatedResourceDrawer' })
const { t } = useI18n({ useScope: 'global' })

const props = defineProps<{ knowledgeId: string; tagsApi: ReturnType<typeof useKnowledgeDetailContext>['resourceApi']['tags'] }>()
const emit = defineEmits<{ refresh: [] }>()
const { resourceApi } = useKnowledgeDetailContext()

const visible = ref(false)
const loading = ref(false)
const currentTag = ref<KnowledgeTagUpdatePayload>()
const resourceType = ref<DocumentResourceType>(DOCUMENT_RESOURCE_TYPE.DOCUMENT)
const isImage = computed(() => resourceType.value === DOCUMENT_RESOURCE_TYPE.IMAGE)
const title = computed(() =>
  currentTag.value
    ? `${currentTag.value.key}—${currentTag.value.value}`
    : isImage.value
      ? t('knowledge.tags.images.title')
      : t('knowledge.tags.documents.title'),
)
const activeTab = ref<'linked' | 'unlinked'>('linked')
const searchName = ref('')
const documentActiveOptions = computed(() => [
  { label: t('common.status.enabled'), value: true },
  { label: t('common.status.disabled'), value: false },
])
const selectedDocumentActive = ref<boolean | null>(null)
const documentData = ref<DocumentItem[]>([])
const paginationConfig = ref({ currentPage: 1, pageSize: 20, total: 0 })
const documentTableRef = ref<{ clearSelection: () => void }>()
const selectedDocuments = ref<DocumentItem[]>([])

function getThumbnailUrl(document: DocumentItem) {
  const fileId = document.meta?.source_file_id
  if (!fileId || typeof fileId !== 'string') return undefined
  return `${getFileUrl(fileId)}?variant=thumbnail&v=0`
}

/* 两个页签复用同一文档查询，未关联页通过 tag_exclude 排除当前标签。 */
function loadDocuments(): Promise<void> {
  if (!currentTag.value) return Promise.resolve()
  clearSelection()
  loading.value = true
  const query: Dict<unknown> = {
    resource_type: resourceType.value,
    tags: [currentTag.value.id],
    is_active: selectedDocumentActive.value ?? undefined,
    ...(activeTab.value === 'unlinked' ? { tag_exclude: true } : {}),
    ...(searchName.value.trim() ? { name: searchName.value.trim() } : {}),
  }
  return resourceApi.document
    .getDocumentPage(props.knowledgeId, paginationConfig.value, query)
    .then((page) => {
      const lastPage = Math.max(1, Math.ceil(page.total / paginationConfig.value.pageSize))
      if (paginationConfig.value.currentPage > lastPage) {
        paginationConfig.value.currentPage = lastPage
        return loadDocuments()
      }
      documentData.value = page.records
      paginationConfig.value.total = page.total
    })
    .catch((error) => {
      // 查询失败后不保留上一页签的数据，避免按新的关联方向操作旧记录。
      documentData.value = []
      paginationConfig.value.total = 0
      throw error
    })
    .finally(() => {
      loading.value = false
    })
}

function open(tag: KnowledgeTagUpdatePayload, type: DocumentResourceType = DOCUMENT_RESOURCE_TYPE.DOCUMENT) {
  currentTag.value = cloneDeep(tag)
  resourceType.value = type
  visible.value = true
  return loadDocuments()
}

function clearSelection() {
  documentTableRef.value?.clearSelection()
  selectedDocuments.value = []
}

function handleSelectionChange(selection: unknown[]) {
  selectedDocuments.value = selection as DocumentItem[]
}

function handleDocumentFilterChange() {
  if (loading.value) return
  paginationConfig.value.currentPage = 1
  return loadDocuments()
}

function handleComplexSearchChange(query?: Dict<unknown>) {
  searchName.value = typeof query?.name === 'string' ? query.name : ''
  return handleDocumentFilterChange()
}

function handleTabChange() {
  searchName.value = ''
  selectedDocumentActive.value = null
  paginationConfig.value.currentPage = 1
  return loadDocuments()
}

/* 单个和批量操作共用现有文档标签关联协议。 */
function handleLinkDocuments(documentIds: string[]) {
  if (loading.value || !currentTag.value || !documentIds.length) return
  const unlink = activeTab.value === 'linked'
  loading.value = true
  const request = unlink
    ? props.tagsApi.putUnlinkTagDocuments?.(props.knowledgeId, currentTag.value.id, documentIds)
    : props.tagsApi.postBatchAddDocumentTags?.(props.knowledgeId, documentIds, [currentTag.value.id])
  return (
    request?.then(() => {
      MsgSuccess(unlink ? t('common.messages.unrelateSuccess') : t('common.messages.relateSuccess'))
      emit('refresh')
      return loadDocuments()
    }) ?? Promise.resolve()
  ).finally(() => {
    loading.value = false
  })
}

function handleBatchLinkDocuments() {
  return handleLinkDocuments(selectedDocuments.value.map(({ id }) => id))
}

function resetData() {
  currentTag.value = undefined
  activeTab.value = 'linked'
  searchName.value = ''
  selectedDocumentActive.value = null
  documentData.value = []
  paginationConfig.value = { currentPage: 1, pageSize: 20, total: 0 }
  clearSelection()
  loading.value = false
}

defineExpose({ open })
</script>

<template>
  <MkDrawer v-model="visible" :title="title" size="840" @closed="resetData">
    <div class="flex-column gap-4" :inert="loading">
      <el-tabs v-model="activeTab" :before-leave="() => !loading" @tab-change="handleTabChange">
        <el-tab-pane :label="isImage ? t('knowledge.tags.images.related') : t('knowledge.tags.documents.related')" name="linked" />
        <el-tab-pane :label="isImage ? t('knowledge.tags.images.unrelated') : t('knowledge.tags.documents.unrelated')" name="unlinked" />
      </el-tabs>
      <div class="flex-between gap-3">
        <!-- 批量关联或取消关联文档 -->
        <el-button v-if="knowledgeDocPermission('docTag')" plain :disabled="!selectedDocuments.length" @click="handleBatchLinkDocuments">
          <MkIcon :name="activeTab === 'linked' ? 'icon_unlink_outlined' : 'icon_link-record_outlined'" />
          <span>{{ activeTab === 'linked' ? t('common.actions.unrelate') : t('common.actions.relate') }}</span>
        </el-button>
        <MkComplexSearch :key="activeTab" :fields="[{ label: t('common.name.label'), value: 'name' }]" @change="handleComplexSearchChange" />
      </div>
      <MkTable
        ref="documentTableRef"
        v-model:pagination-config="paginationConfig"
        v-loading="loading"
        :data="documentData"
        @current-change="loadDocuments"
        @size-change="loadDocuments"
        @selection-change="handleSelectionChange"
      >
        <el-table-column type="selection" width="40" />
        <el-table-column prop="name" :label="isImage ? t('knowledge.image.name.label') : t('knowledge.document.name.label')" min-width="200">
          <template #default="{ row }: { row: DocumentItem }">
            <div class="flex-align-center gap-2">
              <el-image
                v-if="isImage"
                class="size-7.5 shrink-0"
                :src="getThumbnailUrl(row)"
                :alt="row.name"
                fit="cover"
                loading="lazy"
                decoding="async"
              />
              <img v-else :src="getFileIconUrl(row.name)" alt="" class="size-5 shrink-0" />
              <span class="truncate" :title="row.name">{{ row.name }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="is_active" width="120">
          <template #header>
            <MkTableFilter
              v-model="selectedDocumentActive"
              mode="single"
              :label="t('common.status.activeLabel')"
              :options="documentActiveOptions"
              @change="handleDocumentFilterChange"
            />
          </template>
          <template #default="{ row }: { row: DocumentItem }">
            <MkStatusLabel :active="row.is_active" />
          </template>
        </el-table-column>
        <el-table-column prop="create_time" :label="t('common.labels.createTime')" width="180">
          <template #default="{ row }: { row: DocumentItem }">{{ datetimeFormat(row.create_time) }}</template>
        </el-table-column>
        <el-table-column :label="t('common.labels.operation')" width="70" fixed="right">
          <template #default="{ row }: { row: DocumentItem }">
            <!-- 关联或取消关联当前文档 -->
            <MkAction
              display="button"
              :label="activeTab === 'linked' ? t('common.actions.unrelate') : t('common.actions.relate')"
              :icon="activeTab === 'linked' ? 'icon_unlink_outlined' : 'icon_link-record_outlined'"
              v-if="knowledgeDocPermission('docTag')"
              @click="handleLinkDocuments([row.id])"
            />
          </template>
        </el-table-column>
      </MkTable>
    </div>
  </MkDrawer>
</template>
