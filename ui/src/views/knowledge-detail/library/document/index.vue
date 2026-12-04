<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import type { Dict, DocumentHitHandling, DocumentItem, KnowledgeTagGroup, OptionItem } from '@/api/types'
import type MkQuickCreate from '@/components/global/mk-table/MkQuickCreate.vue'
import type { ResourceDetailPageProps } from '@/layout/ResourceDetailLayout.vue'
import type { CascaderOption, TableColumnCtx } from 'element-plus'
import { DOCUMENT_TASK_TYPE } from '@/api/enums'
import CommonSystemApi from '@/api/admin/system/common'
import CommonApi from '@/api/admin/workspace/common'
import { useKnowledgeDetailContext } from '@/views/knowledge-detail/context'
import {
  BatchCancelTaskAction,
  BatchDocumentTagsAction,
  BatchEmbeddingAction,
  BatchExportDocumentAction,
  BatchGenerateQuestionsAction,
  BatchSettingDocumentAction,
  BatchSyncDocumentAction,
  BatchTokenizeAction,
  DeleteDocumentAction,
  DocumentTagsAction,
  DownloadDocumentAction,
  EmbeddingDocumentAction,
  ExportDocumentAction,
  GenerateQuestionsAction,
  MigrateDocumentAction,
  ReplaceDocumentAction,
  SettingDocumentAction,
  SyncDocumentAction,
  TokenizeDocumentAction,
} from './action-dropdown'
import ButtonExecutionRecord from './components/ButtonExecutionRecord.vue'
import DocumentStatus from './components/DocumentStatus.vue'
import DocumentTags from './components/DocumentTags.vue'
import ButtonImportDocument from './import-document/ButtonImportDocument.vue'
import { saveDocumentPagination, takeDocumentPagination } from './pagination-return'
import { DOCUMENT_STATUS_FILTER_OPTIONS, DOCUMENT_STATUS_OPTIONS } from './status'
import ButtonUploadDocument from './upload-document/ButtonUploadDocument.vue'
import { DOCUMENT_HIT_HANDLING_LABELS } from '@/constants/document'
import { KNOWLEDGE_TYPE_KEY } from '@/constants/knowledge'
import { isWorkFlow, toOrderBy } from '@/utils/common'
import { getFileIconUrl } from '@/utils/icon'
import { MsgSuccess, MsgWarning } from '@/utils/message'
import { numberFormat } from '@/utils/number'
import { isSystemResource, isSystemSharedResource, isWorkspaceResource, isWorkspaceSharedResource } from '@/utils/resource-context'
import { datetimeFormat } from '@/utils/time'
import { perm } from '@/permission'

/**
 * 知识库「文档」权限判断
 */
type KnowledgeDocPermissionMethod =
  | 'docCreate'
  | 'docEdit'
  | 'docDelete'
  | 'docSync'
  | 'docExport'
  | 'docDownload'
  | 'docVector'
  | 'docToken'
  | 'docGenerate'
  | 'docMigrate'
  | 'docTag'
  | 'docReplace'

function knowledgeDocPermission(method: KnowledgeDocPermissionMethod): boolean {
  if (isSystemResource()) return Boolean(perm.knowledge.system[method]())
  if (isSystemSharedResource()) return Boolean(perm.knowledge.share[method]())
  if (isWorkspaceSharedResource()) return false // 共享知识库在工作空间侧只读
  return Boolean(perm.knowledge.workspace[method](knowledgeId.value))
}

defineOptions({ name: 'DocumentListView' })
const { t } = useI18n({ useScope: 'global' })
defineProps<ResourceDetailPageProps>()
defineExpose({ customHeader: true })

const route = useRoute()
const router = useRouter()
const knowledgeId = computed(() => String(route.params.knowledgeId ?? ''))
const knowledgeType = computed(() => String(route.params.type ?? ''))
const { knowledge, resourceApi, routeNames, routeParams } = useKnowledgeDetailContext()

/* 文档分段入口：选择列与行内操作继续处理自身交互。 */
function handleOpenParagraph(document: DocumentItem, column?: TableColumnCtx<DocumentItem> | null) {
  if (loading.value || operationLoading.value || column?.type === 'selection') return
  const listLocation = route.fullPath
  const { currentPage, pageSize } = paginationConfig.value
  const detailLocation = {
    name: routeNames.value.paragraph,
    params: { ...routeParams.value, type: knowledgeType.value, documentId: document.id },
    query: route.query,
  }
  void router.push(detailLocation).then((failure) => {
    if (!failure) saveDocumentPagination(router, listLocation, detailLocation, { currentPage, pageSize })
  })
}

/* 文档名称编辑 */
function validateDocumentName(name: string): string | undefined {
  if (/[:\\/?*\[\]]/.test(name)) {
    return `${t('knowledge.document.name.invalidCharactersMessage')}: : \\ / ? * [ ]`
  }
}

function saveDocumentName(documentId: string, name: string): Promise<string> {
  return (
    resourceApi.document.putDocument?.(knowledgeId.value, documentId, { name }).then((document) => {
      // 轮询可能已替换行对象，按 ID 更新当前列表中的名称与更新时间。
      const currentDocument = documentData.value.find(({ id }) => id === documentId)
      if (currentDocument) {
        currentDocument.name = document.name
        currentDocument.update_time = document.update_time
      }
      return document.name
    }) ?? Promise.resolve(documentData.value.find(({ id }) => id === documentId)?.name ?? '')
  )
}

/* 快速创建 */
const showQuickCreate = computed(() => knowledgeType.value === KNOWLEDGE_TYPE_KEY.BASE)
const quickCreateRef = ref<InstanceType<typeof MkQuickCreate>>()

function handleCreateDocument(name: string) {
  const validationMessage = validateDocumentName(name)
  if (validationMessage) {
    MsgWarning(validationMessage)
    return
  }
  loading.value = true
  return (
    resourceApi.document
      .putBatchCreateDocuments?.(knowledgeId.value, [{ name }])
      .then(() => {
        // 创建成功即清理草稿，后续刷新失败不恢复为可重复提交的输入。
        quickCreateRef.value?.close()
        MsgSuccess(t('common.messages.createSuccess'))
        clearDocumentSelection()
        paginationConfig.value.currentPage = 1
        return loadDocuments()
      })
      .catch(() => {
        // 请求层统一提示错误，创建失败时保留输入。
      }) ?? Promise.resolve()
  ).finally(() => {
    loading.value = false
  })
}

/* 文档筛选与分页查询 */
const loading = ref(false)
const documentData = ref<DocumentItem[]>([])
const savedPagination = takeDocumentPagination(router)
const paginationConfig = ref({
  currentPage: savedPagination?.currentPage ?? 1,
  pageSize: savedPagination?.pageSize ?? 20,
  total: 0,
})

const documentQuery = ref<Dict<unknown>>({})
const orderBy = ref<string>()
const creatorOptions = ref<OptionItem<string>[]>([])
const searchFields = computed(() => [
  { label: t('common.name.label'), value: 'name' },
  { label: t('common.labels.creator'), value: 'create_user', options: creatorOptions.value, remoteMethod: loadCreatorOptions },
])

function loadCreatorOptions(keyword: string) {
  const requestCommonApi = isWorkspaceResource() ? CommonApi : CommonSystemApi
  return requestCommonApi.getAllUsers(keyword ? { nick_name: keyword } : undefined).then((users) => {
    creatorOptions.value = users.map(({ id, nick_name }) => ({ label: nick_name, value: id }))
  })
}

/* 过滤项 */
// 文档状态
const selectedDocumentStatus = ref<string | null>(null)
const documentStatusOptions = computed(() =>
  DOCUMENT_STATUS_FILTER_OPTIONS.map(({ value }) => ({ value, label: DOCUMENT_STATUS_OPTIONS[value].label })),
)
const documentStatusFilter = computed(() => DOCUMENT_STATUS_FILTER_OPTIONS.find(({ value }) => value === selectedDocumentStatus.value))

// 启用状态
const documentActiveOptions = computed(() => [
  { label: t('common.status.enabled'), value: true },
  { label: t('common.status.disabled'), value: false },
])
const selectedDocumentActive = ref<boolean | null>(null)

// 召回处理
const documentHitHandlingOptions = computed(() => Object.entries(DOCUMENT_HIT_HANDLING_LABELS).map(([value, label]) => ({ value, label })))
const selectedDocumentHitHandling = ref<DocumentHitHandling | null>(null)

// 标签
const selectedDocumentTags = ref<string[]>([])
const documentTagGroups = ref<KnowledgeTagGroup[]>()
const documentTagOptions = computed<CascaderOption[]>(() =>
  documentTagGroups.value
    ? [
        ...documentTagGroups.value.map((group) => ({
          label: group.key,
          value: `key:${group.key}`,
          children: group.values.map((tag) => ({ label: tag.value, value: tag.id })),
        })),
        { label: t('knowledge.tags.untagged'), value: 'NO_TAG' },
      ]
    : [],
)
const documentTagLoading = ref(false)

function loadDocumentTagOptions() {
  if (documentTagLoading.value) return
  documentTagLoading.value = true
  return resourceApi.tags
    .getKnowledgeTags(knowledgeId.value)
    .then((groups) => {
      documentTagGroups.value = groups
    })
    .finally(() => {
      documentTagLoading.value = false
    })
}

function handleDocumentFilterChange() {
  clearDocumentSelection()
  paginationConfig.value.currentPage = 1
  return loadDocuments()
}

/* 文档列表轮询：后台刷新保留筛选、分页和选择。 */
let pollingTimer: ReturnType<typeof setTimeout> | undefined
let pollingActive = false

function stopPolling() {
  clearTimeout(pollingTimer)
  pollingTimer = undefined
}

function schedulePolling() {
  stopPolling()
  if (!pollingActive) return
  pollingTimer = setTimeout(() => {
    if (loading.value || operationLoading.value) {
      schedulePolling()
      return
    }
    void loadDocuments(false).catch(() => {
      // 请求层统一提示错误，失败后仍由 finally 安排下一次轮询。
    })
  }, 6000)
}

function loadDocuments(showLoading = true): Promise<void> {
  stopPolling()
  if (showLoading) loading.value = true
  return resourceApi.document
    .getDocumentPage(knowledgeId.value, paginationConfig.value, {
      ...documentQuery.value,
      order_by: orderBy.value,
      status: documentStatusFilter.value?.status,
      task_type: documentStatusFilter.value?.task_type,
      is_active: selectedDocumentActive.value ?? undefined,
      hit_handling_method: selectedDocumentHitHandling.value ?? undefined,
      tags: selectedDocumentTags.value.length ? selectedDocumentTags.value : undefined,
    })
    .then((page) => {
      if (!pollingActive) return
      documentData.value = page.records
      paginationConfig.value.total = page.total
      // 删除或迁移最后一页文档后，回到仍有数据的最后一页。
      const lastPage = Math.max(1, Math.ceil(page.total / paginationConfig.value.pageSize))
      if (paginationConfig.value.currentPage > lastPage) {
        clearDocumentSelection()
        paginationConfig.value.currentPage = lastPage
        return loadDocuments(showLoading)
      }
    })
    .finally(() => {
      if (showLoading) loading.value = false
      schedulePolling()
    })
}

function handleSearchChange(query?: Dict<unknown>) {
  clearDocumentSelection()
  documentQuery.value = query ?? {}
  paginationConfig.value.currentPage = 1
  return loadDocuments()
}

/* 表头排序：服务端对完整结果排序，切换时清空选择并回到第一页。 */
function handleSortChange(sort: Parameters<typeof toOrderBy>[0]) {
  orderBy.value = toOrderBy(sort)
  return handleDocumentFilterChange()
}

/* 导入成功后清空查询条件，保留表头排序并重新加载第一页。 */
function handleImportDocumentSuccess() {
  selectedDocumentStatus.value = null
  selectedDocumentActive.value = null
  selectedDocumentHitHandling.value = null
  selectedDocumentTags.value = []
  return handleSearchChange()
}

/* 批量操作 */
const documentTableRef = ref<{ clearSelection: () => void }>()
const selectedDocuments = ref<DocumentItem[]>([])
const selectedDocumentIds = computed(() => selectedDocuments.value.map(({ id }) => id))

function handleSelectionChange(documents: unknown[]) {
  selectedDocuments.value = documents as DocumentItem[]
}

function clearDocumentSelection() {
  documentTableRef.value?.clearSelection()
  selectedDocuments.value = []
}

/* 单项与批量文档操作 */
// 共用操作状态，防止重复提交。
const operationLoading = ref(false)

// 文档启停由服务端结果与列表刷新回显，避免开关提前修改状态。
function handleChangeActive(document: DocumentItem) {
  operationLoading.value = true
  return (
    resourceApi.document
      .putDocument?.(knowledgeId.value, document.id, { is_active: !document.is_active })
      .then(() => {
        MsgSuccess(t('common.messages.operationSuccess'))
        return refreshAfterOperation().then(() => false)
      })
      .catch(() => false) ?? Promise.resolve(false)
  ).finally(() => {
    operationLoading.value = false
  })
}

// 操作成功后清空勾选并刷新文档列表。
function refreshAfterOperation() {
  // 清空勾选会卸载批量 Action，先释放操作状态，避免其 finally 无法回写 loading。
  operationLoading.value = false
  clearDocumentSelection()
  return loadDocuments()
}

onMounted(() => {
  pollingActive = true
  void loadDocuments().catch(() => {})
})

onBeforeUnmount(() => {
  pollingActive = false
  stopPolling()
})
</script>

<template>
  <Teleport v-if="headerTarget" :to="headerTarget">
    <div class="flex-between w-full gap-4">
      <h4>{{ title }}</h4>
      <div class="flex-align-center gap-3">
        <MkComplexSearch :fields="searchFields" @change="handleSearchChange" />
        <!-- 查看工作流执行记录 -->
        <ButtonExecutionRecord v-if="isWorkFlow(knowledgeType) && resourceApi.workflow" :api="resourceApi.workflow" :knowledge-id="knowledgeId" />
        <template v-if="!isWorkspaceSharedResource()">
          <!-- 导入 Web、飞书或工作流文档 -->
          <ButtonImportDocument
            v-if="!showQuickCreate && knowledgeDocPermission('docCreate')"
            :api="resourceApi.document"
            :knowledge-id="knowledgeId"
            :knowledge-type="knowledgeType"
            :folder-token="String(knowledge?.meta?.folder_token ?? '')"
            :workflow="knowledge?.work_flow"
            :workflow-api="resourceApi.workflow"
            @refresh="handleImportDocumentSuccess"
          />
          <!-- 上传文档 -->
          <ButtonUploadDocument
            v-if="showQuickCreate && knowledgeDocPermission('docCreate')"
            :api="resourceApi.document"
            :knowledge-id="knowledgeId"
            :file-count-limit="knowledge?.file_count_limit"
            :file-size-limit="knowledge?.file_size_limit"
            @refresh="handleImportDocumentSuccess"
          />
        </template>
      </div>
    </div>
  </Teleport>
  <MkTable
    ref="documentTableRef"
    v-loading="loading || operationLoading"
    :data="documentData"
    v-model:pagination-config="paginationConfig"
    @current-change="loadDocuments()"
    @size-change="loadDocuments()"
    @selection-change="handleSelectionChange"
    @sort-change="handleSortChange"
    @row-click="handleOpenParagraph"
    row-class-name="cursor-pointer"
    resizable
  >
    <template v-if="showQuickCreate && !isWorkspaceSharedResource()" #body-prepend>
      <!-- 快速创建空白文档 -->
      <MkQuickCreate
        v-if="knowledgeDocPermission('docCreate')"
        ref="quickCreateRef"
        :maxlength="128"
        :text="t('knowledge.document.actions.quickCreate')"
        :placeholder="t('knowledge.document.name.placeholder')"
        @create="handleCreateDocument"
      />
    </template>

    <el-table-column type="selection" width="40" reserve-selection v-if="!isWorkspaceSharedResource()" />

    <el-table-column prop="name" :label="t('knowledge.document.name.label')" min-width="220" show-overflow-tooltip>
      <template #default="{ row }: { row: DocumentItem }">
        <!-- 编辑文档名称 -->
        <MkEditName
          :key="row.id"
          v-model="row.name"
          :maxlength="128"
          :validate="validateDocumentName"
          :save="(name) => saveDocumentName(row.id, name)"
          :disabled="isWorkspaceSharedResource() || !knowledgeDocPermission('docEdit')"
        >
          <template #prefix>
            <img :src="getFileIconUrl(row.name, row.type)" alt="" class="size-5" />
          </template>
        </MkEditName>
      </template>
    </el-table-column>

    <el-table-column min-width="140">
      <template #header>
        <MkTableFilter
          v-model="selectedDocumentStatus"
          mode="single"
          :label="t('knowledge.document.status.label')"
          :options="documentStatusOptions"
          @change="handleDocumentFilterChange"
        />
      </template>
      <template #default="{ row }: { row: DocumentItem }">
        <DocumentStatus :status="row.status" :status-meta="row.status_meta" />
      </template>
    </el-table-column>
    <el-table-column min-width="170">
      <template #header>
        <MkTableFilter
          v-model="selectedDocumentActive"
          mode="single"
          :label="t('common.status.activeLabel')"
          :options="documentActiveOptions"
          @change="handleDocumentFilterChange"
        />
      </template>
      <template #default="{ row }">
        <MkStatusLabel :active="row.is_active" />
      </template>
    </el-table-column>
    <el-table-column prop="char_length" :label="t('knowledge.document.labels.characters')" min-width="120" sortable>
      <template #default="{ row }">
        {{ numberFormat(row.char_length) }}
      </template>
    </el-table-column>
    <el-table-column prop="paragraph_count" :label="t('knowledge.document.labels.paragraphs')" min-width="120" sortable>
      <template #default="{ row }">
        {{ numberFormat(row.paragraph_count) }}
      </template>
    </el-table-column>
    <!-- 标签 -->
    <el-table-column min-width="150">
      <template #header>
        <MkTableFilter
          v-model="selectedDocumentTags"
          mode="cascader"
          :label="t('knowledge.tags.label')"
          :options="documentTagOptions"
          @open="loadDocumentTagOptions"
          @change="handleDocumentFilterChange"
        />
      </template>
      <template #default="{ row }: { row: DocumentItem }">
        <DocumentTags
          :api="resourceApi.tags"
          :knowledge-id="knowledgeId"
          :document="row"
          v-model:loading="operationLoading"
          @refresh="refreshAfterOperation"
          :disabled="!knowledgeDocPermission('docTag')"
        />
      </template>
    </el-table-column>

    <el-table-column min-width="180">
      <template #header>
        <MkTableFilter
          v-model="selectedDocumentHitHandling"
          mode="single"
          :label="t('knowledge.document.hitHandling.label')"
          :options="documentHitHandlingOptions"
          @change="handleDocumentFilterChange"
        />
      </template>
      <template #default="{ row }: { row: DocumentItem }">
        {{ documentHitHandlingOptions.find((option) => option.value === row.hit_handling_method)?.label }}
      </template>
    </el-table-column>
    <el-table-column prop="hit_num" min-width="140" :label="t('knowledge.stats.retrievalCount')" sortable>
      <template #default="{ row }">
        {{ numberFormat(row.hit_num) }}
      </template>
    </el-table-column>
    <el-table-column prop="last_hit_time" :label="t('knowledge.stats.lastRetrievedAt')" width="180" sortable>
      <template #default="{ row }">{{ datetimeFormat(row.last_hit_time) }}</template>
    </el-table-column>
    <el-table-column prop="nick_name" :label="t('common.labels.creator')" min-width="120" show-overflow-tooltip />
    <el-table-column prop="update_time" :label="t('common.labels.updateTime')" width="180" sortable>
      <template #default="{ row }">{{ datetimeFormat(row.update_time) }}</template>
    </el-table-column>
    <el-table-column prop="create_time" :label="t('common.labels.createTime')" width="180" sortable>
      <template #default="{ row }">{{ datetimeFormat(row.create_time) }}</template>
    </el-table-column>
    <el-table-column :label="t('common.labels.operation')" width="160" fixed="right" v-if="!isWorkspaceSharedResource()">
      <template #default="{ row }: { row: DocumentItem }">
        <div class="flex-align-center" @click.stop>
          <!-- 启用或禁用文档 -->
          <el-switch
            :model-value="row.is_active"
            size="small"
            :disabled="operationLoading || !knowledgeDocPermission('docEdit')"
            :before-change="() => handleChangeActive(row)"
          />

          <el-divider direction="vertical" class="ml-3! mr-2!" />

          <div class="flex">
            <!-- 向量化或取消向量化 -->
            <EmbeddingDocumentAction
              :api="resourceApi.document"
              :knowledge-id="knowledgeId"
              :document="row"
              v-model:loading="operationLoading"
              @refresh="refreshAfterOperation"
              v-if="knowledgeDocPermission('docVector')"
            />
            <!-- 分词索引或取消分词索引 -->
            <TokenizeDocumentAction
              :api="resourceApi.document"
              :knowledge-id="knowledgeId"
              v-model:loading="operationLoading"
              :document="row"
              @refresh="refreshAfterOperation"
              v-if="knowledgeDocPermission('docToken')"
            />
            <!-- 更多文档操作 -->
            <MkTableMoreDropdown>
              <!-- 生成或取消生成问题 -->
              <GenerateQuestionsAction
                :api="resourceApi.document"
                v-model:loading="operationLoading"
                :knowledge-id="knowledgeId"
                :document="row"
                @refresh="refreshAfterOperation"
                v-if="knowledgeDocPermission('docGenerate')"
              />
              <!-- 设置当前文档的标签 -->
              <DocumentTagsAction
                :label="t('knowledge.tags.settings')"
                icon="icon_tag"
                :api="resourceApi.tags"
                :knowledge-id="knowledgeId"
                :document="row"
                v-model:loading="operationLoading"
                @refresh="refreshAfterOperation"
                v-if="knowledgeDocPermission('docTag')"
              />
              <!-- 同步 -->
              <SyncDocumentAction
                v-if="knowledgeType !== KNOWLEDGE_TYPE_KEY.BASE && knowledgeDocPermission('docSync')"
                :label="t('knowledge.sync.label')"
                :api="resourceApi.document"
                :knowledge-id="knowledgeId"
                :document="row"
                v-model:loading="operationLoading"
                @refresh="refreshAfterOperation"
              />

              <!-- 文档设置 -->
              <SettingDocumentAction
                :label="t('common.labels.settings')"
                icon="icon_setting"
                :api="resourceApi.document"
                :knowledge-id="knowledgeId"
                :document="row"
                v-model:loading="operationLoading"
                @refresh="refreshAfterOperation"
                v-if="knowledgeDocPermission('docEdit')"
              />

              <!-- 迁移文档 -->
              <MigrateDocumentAction
                :label="t('knowledge.actions.migrate')"
                icon="icon_move2_outlined"
                :api="resourceApi.document"
                :knowledge-id="knowledgeId"
                :document-ids="[row.id]"
                :disabled="operationLoading"
                @refresh="refreshAfterOperation"
                v-if="knowledgeDocPermission('docMigrate')"
              />
              <!-- 导出文档 -->
              <ExportDocumentAction
                v-if="knowledgeDocPermission('docExport')"
                :label="t('common.actions.export')"
                :api="resourceApi.document"
                v-model:loading="operationLoading"
                :document="row"
              />

              <template v-if="knowledgeType === KNOWLEDGE_TYPE_KEY.BASE || isWorkFlow(knowledgeType)">
                <!-- 下载原文档 -->
                <DownloadDocumentAction
                  v-if="knowledgeDocPermission('docDownload')"
                  :api="resourceApi.document"
                  :knowledge-id="knowledgeId"
                  v-model:loading="operationLoading"
                  :document="row"
                />
                <!-- 替换原文档 -->
                <ReplaceDocumentAction
                  :api="resourceApi.document"
                  :knowledge-id="knowledgeId"
                  v-model:loading="operationLoading"
                  :document="row"
                  @refresh="refreshAfterOperation"
                  v-if="knowledgeDocPermission('docReplace')"
                />
              </template>
              <!-- 删除文档 -->
              <DeleteDocumentAction
                icon="icon_delete-trash_outlined"
                :api="resourceApi.document"
                :knowledge-id="knowledgeId"
                v-model:loading="operationLoading"
                :document="row"
                @refresh="refreshAfterOperation"
                v-if="knowledgeDocPermission('docDelete')"
              />
            </MkTableMoreDropdown>
          </div>
        </div>
      </template>
    </el-table-column>
    <template #footer-batch-actions>
      <!-- 批量向量化 -->
      <BatchEmbeddingAction
        :api="resourceApi.document"
        :knowledge-id="knowledgeId"
        :document-ids="selectedDocumentIds"
        v-model:loading="operationLoading"
        @refresh="refreshAfterOperation"
        v-if="knowledgeDocPermission('docVector')"
      />
      <!-- 批量分词索引 -->
      <BatchTokenizeAction
        :api="resourceApi.document"
        :knowledge-id="knowledgeId"
        v-model:loading="operationLoading"
        :document-ids="selectedDocumentIds"
        @refresh="refreshAfterOperation"
        v-if="knowledgeDocPermission('docToken')"
      />
      <!-- 批量生成问题 -->
      <BatchGenerateQuestionsAction
        :api="resourceApi.document"
        v-model:loading="operationLoading"
        :knowledge-id="knowledgeId"
        :document-ids="selectedDocumentIds"
        :disabled="operationLoading"
        @refresh="refreshAfterOperation"
        v-if="knowledgeDocPermission('docGenerate')"
      />
      <!-- 批量文档设置 -->
      <BatchSettingDocumentAction
        :label="t('common.labels.settings')"
        :api="resourceApi.document"
        :knowledge-id="knowledgeId"
        :document-ids="selectedDocumentIds"
        v-model:loading="operationLoading"
        @refresh="refreshAfterOperation"
      />
      <!-- 为选中文档批量添加标签 -->
      <BatchDocumentTagsAction
        :label="t('knowledge.tags.settings')"
        :api="resourceApi.tags"
        :knowledge-id="knowledgeId"
        :document-ids="selectedDocumentIds"
        v-model:loading="operationLoading"
        @refresh="refreshAfterOperation"
        v-if="knowledgeDocPermission('docTag')"
      />

      <!-- 更多批量操作 -->
      <MkDropdown class="ml-3" trigger="click" placement="bottom-end" hide-when-empty persistent>
        <!-- 展开更多批量操作 -->
        <el-button plain type="primary" class="min-w-0! w-8!">
          <MkIcon name="icon_more_outlined" />
        </el-button>
        <template #dropdown>
          <MkDropdownMenu>
            <!-- 批量同步 -->
            <BatchSyncDocumentAction
              v-if="knowledgeType !== KNOWLEDGE_TYPE_KEY.BASE && knowledgeDocPermission('docSync')"
              :label="t('knowledge.sync.label')"
              :api="resourceApi.document"
              :knowledge-id="knowledgeId"
              v-model:loading="operationLoading"
              :document-ids="selectedDocumentIds"
              @refresh="refreshAfterOperation"
            />
            <!-- 批量迁移文档 -->
            <MigrateDocumentAction
              :label="t('knowledge.actions.migrateTo')"
              :api="resourceApi.document"
              :knowledge-id="knowledgeId"
              :document-ids="selectedDocumentIds"
              :disabled="operationLoading"
              @refresh="refreshAfterOperation"
              v-if="knowledgeDocPermission('docMigrate')"
            />

            <!-- 批量导出文档 -->
            <BatchExportDocumentAction
              :label="t('common.actions.export')"
              :api="resourceApi.document"
              v-model:loading="operationLoading"
              :document-ids="selectedDocumentIds"
              v-if="knowledgeDocPermission('docExport')"
            />
            <!-- 批量取消向量化 -->
            <BatchCancelTaskAction
              :api="resourceApi.document"
              :knowledge-id="knowledgeId"
              v-model:loading="operationLoading"
              :document-ids="selectedDocumentIds"
              :task-type="DOCUMENT_TASK_TYPE.EMBEDDING"
              :label="t('knowledge.actions.cancelEmbeddings')"
              @refresh="refreshAfterOperation"
            />
            <!-- 批量取消生成问题 -->
            <BatchCancelTaskAction
              :api="resourceApi.document"
              :knowledge-id="knowledgeId"
              v-model:loading="operationLoading"
              :document-ids="selectedDocumentIds"
              :task-type="DOCUMENT_TASK_TYPE.GENERATE_PROBLEM"
              :label="t('knowledge.generateQuestions.cancel')"
              @refresh="refreshAfterOperation"
            />
            <!-- 批量删除文档 -->
            <DeleteDocumentAction
              :api="resourceApi.document"
              :knowledge-id="knowledgeId"
              v-model:loading="operationLoading"
              :document-ids="selectedDocumentIds"
              batch
              @refresh="refreshAfterOperation"
              v-if="knowledgeDocPermission('docDelete')"
            />
          </MkDropdownMenu>
        </template>
      </MkDropdown>
    </template>
  </MkTable>
</template>
