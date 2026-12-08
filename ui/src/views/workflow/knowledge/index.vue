<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, provide, ref, useTemplateRef } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { cloneDeep } from 'lodash'
import { useI18n } from 'vue-i18n'
import type {
  DefaultModelSettingPayload,
  KnowledgeDetail,
  KnowledgeWorkflowDetail,
  WorkflowStoreTemplate,
  WorkflowVersion,
  WorkflowVersionPayload,
} from '@/api/types'
import type LogicFlow from '@logicflow/core'
import type { Action, UploadFile, UploadInstance } from 'element-plus'
import { KNOWLEDGE_TYPE } from '@/api/enums'
import SystemKnowledgeApi from '@/api/admin/system/resource-management/knowledge/knowledge'
import SystemWorkflowApi from '@/api/admin/system/resource-management/knowledge/workflow'
import SystemModelApi from '@/api/admin/system/resource-management/model'
import SharedKnowledgeApi from '@/api/admin/system/shared-resources/knowledge/knowledge'
import SystemSharedWorkflowApi from '@/api/admin/system/shared-resources/knowledge/workflow'
import SharedModelApi from '@/api/admin/system/shared-resources/model'
import WorkspaceKnowledgeApi from '@/api/admin/workspace/knowledge/knowledge'
import WorkspaceWorkflowApi from '@/api/admin/workspace/knowledge/workflow'
import WorkspaceModelApi from '@/api/admin/workspace/model'
import WorkspaceSharedKnowledgeApi from '@/api/admin/workspace/shared/knowledge/knowledge'
import WorkspaceSharedWorkflowApi from '@/api/admin/workspace/shared/knowledge/workflow'
import WorkflowImportDocumentDrawer from '@/views/knowledge-detail/library/document/import-document/WorkflowImportDocumentDrawer.vue'
import { defaultKnowledgeNodes } from '@/workflow-canvas/config/node-mapping'
import WorkflowCanvas from '@/workflow-canvas/index.vue'
import { WorkflowKind, WorkflowMode, WorkflowNodeType } from '@/workflow-canvas/types'
import WorkflowViewLayout from '../components/WorkflowViewLayout.vue'
import ButtonDefaultModelSetting from '../components/default-model-setting/ButtonDefaultModelSetting.vue'
import EditPublishVersionDialog from '../components/publish-history/EditPublishVersionDialog.vue'
import { showWorkflowValidateError } from '../components/validate-error'
import { getWorkflowAutoSaveStorageKey } from '../storage-key'
import ButtonAiGenerate from './components/ButtonAiGenerate.vue'
import ButtonDebug from './components/ButtonDebug.vue'
import ButtonPublishHistory from './components/ButtonPublishHistory.vue'
import ButtonTemplateStore from './components/ButtonTemplateStore.vue'
import ButtonExecutionRecord from './execution-record/ButtonExecutionRecord.vue'
import { goBack } from './navigation'
import { KNOWLEDGE_TYPE_MAP } from '@/constants/knowledge'
import { MsgConfirm, MsgError, MsgSuccess, MsgWarning } from '@/utils/message'
import { getResourceScope, isSystemResource, isSystemSharedResource, isWorkspaceSharedResource } from '@/utils/resource-context'
import perm from '@/permission/index.ts'

type KnowledgeWorkflowPermissionMethod = 'workflowEdit' | 'publish' | 'workflowExport' | 'docCreate'

function knowledgeWorkflowPermission(method: KnowledgeWorkflowPermissionMethod): boolean {
  if (isSystemResource()) return Boolean(perm.knowledge.system[method]())
  if (isSystemSharedResource()) return Boolean(perm.knowledge.share[method]())
  if (isWorkspaceSharedResource()) return false // 工作空间侧共享知识库只读
  return Boolean(perm.knowledge.workspace[method](knowledgeId))
}

defineOptions({ name: 'KnowledgeWorkflowView' })
const { t } = useI18n({ useScope: 'global' })

const requestApi = isSystemResource()
  ? SystemWorkflowApi
  : isSystemSharedResource()
    ? SystemSharedWorkflowApi
    : isWorkspaceSharedResource()
      ? WorkspaceSharedWorkflowApi
      : WorkspaceWorkflowApi

// 页面请求和画布辅助查询保持当前路由的资源范围。
const KnowledgeApi = isSystemResource()
  ? SystemKnowledgeApi
  : isSystemSharedResource()
    ? SharedKnowledgeApi
    : isWorkspaceSharedResource()
      ? WorkspaceSharedKnowledgeApi
      : WorkspaceKnowledgeApi
const ModelApi = isSystemResource() ? SystemModelApi : isSystemSharedResource() ? SharedModelApi : WorkspaceModelApi
provide('resourceScope', getResourceScope())

// 为画布节点中的 SelectModel 提供参数表单接口。
provide('getModelParamsForm', ModelApi.getModelParamsForm)

const DEFAULT_WORKFLOW: LogicFlow.GraphConfigData = {
  nodes: cloneDeep(defaultKnowledgeNodes),
  edges: [],
}

const route = useRoute()
const router = useRouter()
const knowledgeId = route.params.knowledgeId as string

const workflowRef = useTemplateRef<InstanceType<typeof WorkflowCanvas>>('workflowRef')

/* 默认模型设置：抽屉提交后保存，失败时恢复上次已保存的配置。 */
const defaultModelSetting = ref<DefaultModelSettingPayload>({})
const savedDefaultModelSetting = ref<DefaultModelSettingPayload>({})

function handleApplyDefaultModelToAll(graphData: LogicFlow.GraphData) {
  workflowRef.value?.renderGraphData(graphData)
}

function handleSaveDefaultModelSetting(settings: DefaultModelSettingPayload) {
  defaultModelSetting.value = cloneDeep(settings)
  return handleSave()
}

/* 知识库工作流加载与保存 */
const knowledgeDetail = ref<KnowledgeDetail>()
provide(
  'resourceWorkspaceId',
  computed(() => knowledgeDetail.value?.workspace_id),
)
const loading = ref(false)
const savedWorkflow = ref<LogicFlow.GraphData>()
const saveTime = ref<Date | string>()

function getGraphData() {
  return workflowRef.value?.getGraphData()
}

function setSavedWorkflow(graphData: LogicFlow.GraphData) {
  savedWorkflow.value = cloneDeep(graphData)
}

function hasUnsavedChanges() {
  const graphData = getGraphData()
  if (!graphData || !savedWorkflow.value) return false

  return JSON.stringify(graphData) !== JSON.stringify(savedWorkflow.value)
}

function saveKnowledgeWorkflow(graphData = getGraphData(), showMessage = false) {
  if (isWorkspaceSharedResource() || !graphData || historyVisible.value) return Promise.resolve<KnowledgeWorkflowDetail | undefined>(undefined)

  const workflowSnapshot = cloneDeep(graphData)

  return requestApi
    .putKnowledgeWorkflow(knowledgeId, {
      work_flow: workflowSnapshot,
      default_model_setting: cloneDeep(defaultModelSetting.value),
    })
    .then((knowledgeWorkflow) => {
      defaultModelSetting.value = cloneDeep(knowledgeWorkflow.default_model_setting ?? {})
      savedDefaultModelSetting.value = cloneDeep(defaultModelSetting.value)
      saveTime.value = knowledgeWorkflow.update_time || new Date()
      setSavedWorkflow(workflowSnapshot)
      if (showMessage) MsgSuccess(t('common.messages.saveSuccess'))
      return knowledgeWorkflow
    })
    .catch((error) => {
      defaultModelSetting.value = cloneDeep(savedDefaultModelSetting.value)
      throw error
    })
}

function handleSave() {
  if (loading.value || historyVisible.value) return
  loading.value = true
  return saveKnowledgeWorkflow(undefined, true).finally(() => {
    loading.value = false
  })
}

/* 自动保存：一分钟周期，按资源类型和知识库独立记录开关。 */
const AUTO_SAVE_INTERVAL = 60_000
const autoSaveStorageKey = getWorkflowAutoSaveStorageKey('knowledge', knowledgeId)
const autoSaveEnabled = ref(localStorage.getItem(autoSaveStorageKey) === 'true')
let autoSaveTimer: ReturnType<typeof setInterval> | undefined

function stopAutoSave() {
  if (autoSaveTimer !== undefined) clearInterval(autoSaveTimer)
  autoSaveTimer = undefined
}

function startAutoSave() {
  stopAutoSave()
  if (isWorkspaceSharedResource()) return

  autoSaveTimer = setInterval(() => {
    if (loading.value || historyVisible.value || !hasUnsavedChanges()) return
    loading.value = true
    saveKnowledgeWorkflow()
      .catch(() => {
        // 保存失败保留改动，下个周期继续尝试。
      })
      .finally(() => {
        loading.value = false
      })
  }, AUTO_SAVE_INTERVAL)
}

function handleAutoSaveChange() {
  if (autoSaveEnabled.value) {
    startAutoSave()
    localStorage.setItem(autoSaveStorageKey, 'true')
  } else {
    stopAutoSave()
    localStorage.removeItem(autoSaveStorageKey)
  }
}

/* 模板中心：确定后由服务端替换工作流，再刷新画布与保存基准。 */
const templateStoreButtonRef = useTemplateRef<InstanceType<typeof ButtonTemplateStore>>('templateStoreButtonRef')

function handleUseTemplate(template: WorkflowStoreTemplate) {
  if (loading.value || historyVisible.value) return

  return MsgConfirm(t('common.dialogs.notice'), t('workflow.layout.overwriteMessage', { name: template.name }), {
    confirmButtonText: t('common.actions.comfirm'),
    confirmButtonType: 'primary',
  })
    .then(() => {
      loading.value = true
      return requestApi.putKnowledgeWorkflow(knowledgeId, { work_flow_template: cloneDeep(template) }).then(() => {
        return loadKnowledgeWorkflow().then(() => {
          templateStoreButtonRef.value?.close()
          MsgSuccess(t('workflow.layout.applySuccess'))
        })
      })
    })
    .catch(() => {
      // 取消或请求失败时保留模板中心，接口错误由请求层提示。
    })
    .finally(() => {
      loading.value = false
    })
}

/* 发布历史：预览保留原草稿，恢复后交由页面保存流程持久化。 */
const historyVisible = ref(false)
const previewVersion = ref<WorkflowVersion>()
let workflowBeforePreview: LogicFlow.GraphData | undefined

function handlePreviewVersion(version: WorkflowVersion) {
  if (loading.value) return
  if (!previewVersion.value) workflowBeforePreview = cloneDeep(getGraphData())
  previewVersion.value = version
  workflowRef.value?.render(cloneDeep(version.work_flow))
  nextTick(() => workflowRef.value?.fitView())
}

// 抽屉显隐和页面返回统一处理预览；恢复版本时提前清空草稿快照。
function handleHistoryVisibleChange(visible: boolean) {
  historyVisible.value = visible
  if (visible) return
  if (workflowBeforePreview) workflowRef.value?.render(cloneDeep(workflowBeforePreview))
  workflowBeforePreview = undefined
  previewVersion.value = undefined
}

function handleRestoreVersion(version = previewVersion.value) {
  if (!version || loading.value) return
  workflowRef.value?.render(cloneDeep(version.work_flow))
  workflowBeforePreview = undefined
  handleHistoryVisibleChange(false)
  nextTick(() => workflowRef.value?.fitView())
}

/* 调试入口 */
const debugButtonRef = useTemplateRef<InstanceType<typeof ButtonDebug>>('debugButtonRef')

function validateWorkflow() {
  return workflowRef.value?.validate()
}

function closeDebug() {
  debugButtonRef.value?.close()
}

/* 发布工作流：先校验画布，再填写发布内容，提交后保存并发布。 */
const publishDialogRef = useTemplateRef<InstanceType<typeof EditPublishVersionDialog>>('publishDialogRef')

function handleOpenPublish() {
  if (!workflowRef.value || loading.value || historyVisible.value) return
  const hasDataSource = getGraphData()?.nodes.some(
    (node) =>
      node.type === WorkflowNodeType.DataSourceLocalNode ||
      node.type === WorkflowNodeType.DataSourceWebNode ||
      (node.type === WorkflowNodeType.ToolLib && node.properties?.kind === WorkflowKind.DataSource),
  )
  if (!hasDataSource) {
    MsgWarning(t('knowledge.workflow.publishDataSourceRequiredMessage'))
    return
  }
  loading.value = true
  return workflowRef.value
    .validate()
    .then(() => {
      closeDebug()
      publishDialogRef.value?.open()
    })
    .catch(showWorkflowValidateError)
    .finally(() => {
      loading.value = false
    })
}

function handlePublish(payload: WorkflowVersionPayload) {
  if (!workflowRef.value || loading.value || historyVisible.value) return
  loading.value = true
  return saveKnowledgeWorkflow()
    .then(() => requestApi.putKnowledgeWorkflowPublish(knowledgeId, payload.name, payload.publish_desc))
    .then(() => KnowledgeApi.getKnowledgeDetail(knowledgeId))
    .then((knowledge) => {
      knowledgeDetail.value = knowledge
      saveTime.value = knowledge.update_time || saveTime.value
      publishDialogRef.value?.close()
      MsgSuccess(t('common.messages.publishSuccess'))
    })
    .finally(() => {
      loading.value = false
    })
}

/* 导入文档：使用已发布工作流，复用文档页的正式导入抽屉。 */
const importDocumentDrawerMounted = ref(false)
const importDocumentDrawerRef = useTemplateRef<InstanceType<typeof WorkflowImportDocumentDrawer>>('importDocumentDrawerRef')

function handleImportDocument() {
  if (loading.value || historyVisible.value || importDocumentDrawerMounted.value || !knowledgeDetail.value) return
  if (!knowledgeDetail.value.is_publish) {
    MsgWarning(t('knowledge.workflow.documentImportUnavailableMessage'))
    return
  }
  closeDebug()
  importDocumentDrawerMounted.value = true
  return nextTick(() => importDocumentDrawerRef.value?.open(cloneDeep(savedWorkflow.value ?? knowledgeDetail.value?.work_flow)))
}

/* 导入工作流：选择 kbwf 文件，确认覆盖后重新加载服务端图及默认模型配置。 */
const workflowUploadRef = useTemplateRef<UploadInstance>('workflowUploadRef')

function handleImportWorkflow(uploadFile: UploadFile) {
  const file = uploadFile.raw
  workflowUploadRef.value?.clearFiles()
  if (!file || loading.value || historyVisible.value) return
  if (!file.name.toLowerCase().endsWith('.kbwf')) {
    MsgWarning(t('workflow.layout.importFormatMessage', { format: '.kbwf' }))
    return
  }
  closeDebug()
  // 确认期间暂停自动保存，避免覆盖流程与旧草稿保存并发。
  loading.value = true
  return MsgConfirm(t('common.dialogs.notice'), t('workflow.layout.overwriteMessage', { name: file.name.replace(/\.kbwf$/i, '') }), {
    confirmButtonText: t('common.actions.comfirm'),
    confirmButtonType: 'primary',
  })
    .then(() => {
      return requestApi.importKnowledgeWorkflow(knowledgeId, file).then(() => {
        return loadKnowledgeWorkflow().then(() => MsgSuccess(t('common.messages.importSuccess')))
      })
    })
    .catch(() => {
      // 取消不修改草稿，接口错误由请求层提示。
    })
    .finally(() => {
      loading.value = false
    })
}

/* 导出服务端工作流，先保存当前未提交的画布改动。 */
async function handleExportWorkflow() {
  if (!knowledgeDetail.value || loading.value || historyVisible.value) return
  loading.value = true
  try {
    if (hasUnsavedChanges()) await saveKnowledgeWorkflow()
    await requestApi.exportKnowledgeWorkflow(knowledgeId, knowledgeDetail.value.name)
  } catch {
    MsgError(t('workflow.layout.exportFailedMessage'))
  } finally {
    loading.value = false
  }
}

function loadKnowledgeWorkflow() {
  return KnowledgeApi.getKnowledgeDetail(knowledgeId).then((knowledge) => {
    // 直接访问画布时也先转换非工作流知识库，不为原类型初始化或保存工作流。
    if (knowledge.type !== KNOWLEDGE_TYPE.WORKFLOW) {
      return router.replace({
        name: `${route.meta.resourceScope}-knowledge-workflow`,
        params: {
          ...(route.meta.resourceScope === 'workspace' || route.meta.resourceScope === 'workspace-shared'
            ? { workspaceId: route.params.workspaceId }
            : {}),
          knowledgeId,
          type: KNOWLEDGE_TYPE_MAP[knowledge.type],
        },
        query: route.query,
      })
    }
    knowledgeDetail.value = knowledge
    defaultModelSetting.value = cloneDeep(knowledge.default_model_setting ?? {})
    savedDefaultModelSetting.value = cloneDeep(defaultModelSetting.value)
    saveTime.value = knowledge.update_time

    const workflow = knowledge.work_flow?.nodes?.length ? knowledge.work_flow : DEFAULT_WORKFLOW
    workflowRef.value?.render(cloneDeep(workflow))

    return nextTick().then(() => {
      const graphData = getGraphData()
      if (graphData) setSavedWorkflow(graphData)
      workflowRef.value?.fitView()
    })
  })
}

/* 退出知识库工作流 */
function handleBack() {
  if (loading.value) return
  if (historyVisible.value) {
    handleHistoryVisibleChange(false)
    return
  }
  if (isWorkspaceSharedResource() || !hasUnsavedChanges()) {
    goBack(knowledgeId, knowledgeDetail.value?.type)
    return
  }

  // 保存失败时保留当前页面，避免丢失尚未写入服务端的画布数据。
  loading.value = true
  MsgConfirm(t('common.dialogs.notice'), t('workflow.layout.unsavedExitMessage'), {
    cancelButtonText: t('workflow.layout.exitDirectly'),
    confirmButtonText: t('workflow.layout.saveAndExit'),
    confirmButtonType: 'primary',
    distinguishCancelAndClose: true,
  })
    .then(() => {
      return saveKnowledgeWorkflow(undefined, true).then(() => goBack(knowledgeId, knowledgeDetail.value?.type))
    })
    .catch((action: Action) => {
      if (action === 'cancel') goBack(knowledgeId, knowledgeDetail.value?.type)
    })
    .finally(() => {
      loading.value = false
    })
}

onMounted(() => {
  if (autoSaveEnabled.value) startAutoSave()
  loading.value = true
  loadKnowledgeWorkflow()
    .catch(() => {})
    .finally(() => {
      loading.value = false
    })
})
onBeforeUnmount(stopAutoSave)
</script>

<template>
  <WorkflowViewLayout
    :loading="loading"
    :title="knowledgeDetail?.name"
    :save-time="saveTime"
    :history-visible="historyVisible"
    :can-restore-version="!!previewVersion"
    @back="handleBack"
    @restore-version="handleRestoreVersion()"
  >
    <template #icon>
      <KnowledgeIcon :type="knowledgeDetail?.type ?? KNOWLEDGE_TYPE.WORKFLOW" :size="24" class="shrink-0" />
    </template>
    <template #actions>
      <!-- AI 生成工作流 -->
      <ButtonAiGenerate
        :label="t('workflow.layout.aiGenerate')"
        :disabled="loading || historyVisible"
        :get-logic-flow="() => workflowRef?.getLogicFlow()"
        :default-model-settings="defaultModelSetting"
        @open="closeDebug"
        v-if="!isWorkspaceSharedResource()"
      />
      <!-- 模板中心 -->
      <ButtonTemplateStore
        :label="t('resource.templateStore.title')"
        ref="templateStoreButtonRef"
        v-model:loading="loading"
        @open="closeDebug"
        @use="handleUseTemplate"
        v-if="!isWorkspaceSharedResource()"
      />
      <!-- 默认模型设置 -->
      <ButtonDefaultModelSetting
        :model-value="defaultModelSetting"
        :model-api="ModelApi"
        :get-graph-data="getGraphData"
        :disabled="loading"
        @open="closeDebug"
        @save="handleSaveDefaultModelSetting"
        @apply-to-all="handleApplyDefaultModelToAll"
        :can-edit="knowledgeWorkflowPermission('workflowEdit')"
        v-if="!isWorkspaceSharedResource()"
      />

      <!-- 调试知识库工作流 -->
      <ButtonDebug
        ref="debugButtonRef"
        v-model:loading="loading"
        :label="t('common.actions.debug')"
        :api="requestApi"
        :knowledge-id="knowledgeId"
        :disabled="historyVisible"
        :has-unsaved-changes="hasUnsavedChanges"
        :validate-workflow="validateWorkflow"
        :save-workflow="saveKnowledgeWorkflow"
        :get-graph-data="getGraphData"
        v-if="knowledgeWorkflowPermission('workflowEdit')"
      />

      <!-- 保存 -->
      <MkTooltip v-if="knowledgeWorkflowPermission('workflowEdit')" :content="t('common.actions.save')" placement="bottom">
        <el-button plain :disabled="loading" @click="handleSave" class="w-8! min-w-8!">
          <MkIcon name="icon_save_outlined" />
        </el-button>
      </MkTooltip>
      <!-- 发布 -->
      <el-button v-if="knowledgeWorkflowPermission('publish')" type="primary" :disabled="loading" @click="handleOpenPublish">
        {{ t('common.actions.publish') }}
      </el-button>
      <!-- 更多操作 -->
      <MkDropdown trigger="click" placement="bottom-end" class="ml-2" persistent v-if="!isWorkspaceSharedResource()">
        <el-button text class="h-7! w-7! px-0!">
          <MkIcon name="icon_more_outlined" class="rotate-90" :size="20" />
        </el-button>
        <template #dropdown>
          <MkDropdownMenu>
            <!-- 导入工作流文档 -->
            <MkDropdownItem v-if="knowledgeWorkflowPermission('docCreate')" :disabled="loading" @click="handleImportDocument">
              <template #icon><MkIcon name="icon_import_outlined" /></template>
              <span>{{ t('knowledge.document.import.title') }}</span>
            </MkDropdownItem>
            <!-- 导入工作流 -->
            <el-upload
              ref="workflowUploadRef"
              accept=".kbwf"
              :auto-upload="false"
              :show-file-list="false"
              class="mk-import-button"
              :limit="1"
              :disabled="loading || historyVisible"
              :on-change="handleImportWorkflow"
              v-if="knowledgeWorkflowPermission('workflowEdit')"
            >
              <MkDropdownItem :disabled="loading" class="w-full">
                <template #icon><MkIcon name="icon_import_outlined" /></template>
                <span>{{ t('workflow.layout.importWorkflow') }}</span>
              </MkDropdownItem>
            </el-upload>
            <!-- 导出工作流 -->
            <MkDropdownItem v-if="knowledgeWorkflowPermission('workflowExport')" @click="handleExportWorkflow">
              <template #icon><MkIcon name="icon_export_outlined" /></template>
              <span>{{ t('workflow.layout.exportWorkflow') }}</span>
            </MkDropdownItem>
            <!-- 查看执行记录 -->
            <ButtonExecutionRecord
              v-if="knowledgeWorkflowPermission('docCreate')"
              :label="t('execution.records.title')"
              :api="requestApi"
              :knowledge-id="knowledgeId"
            />
            <!-- 发布历史 -->
            <ButtonPublishHistory
              :label="t('workflow.publishHistory.title')"
              :api="requestApi"
              :visible="historyVisible"
              @update:visible="handleHistoryVisibleChange"
              :knowledge-id="knowledgeId"
              :selected-id="previewVersion?.id"
              :disabled="loading"
              @open="closeDebug"
              @preview="handlePreviewVersion"
              @restore="handleRestoreVersion"
            />

            <!-- 自动保存 -->
            <MkDropdownItem v-if="knowledgeWorkflowPermission('workflowEdit')" @click.stop>
              <template #icon><MkIcon name="icon_save_outlined" /></template>
              <span>{{ t('workflow.layout.autoSave') }}</span>
              <el-switch v-model="autoSaveEnabled" class="ml-auto" size="small" @click.stop @change="handleAutoSaveChange" />
            </MkDropdownItem>
          </MkDropdownMenu>
        </template>
      </MkDropdown>
    </template>

    <!-- 主画布：历史预览期间禁止编辑。 -->
    <div class="relative min-h-0 min-w-0 flex-1" :inert="!!previewVersion">
      <WorkflowCanvas
        ref="workflowRef"
        class="h-full"
        :default-model-settings="defaultModelSetting"
        :loop-workflow-mode="WorkflowMode.KnowledgeLoop"
        :workflow-mode="WorkflowMode.Knowledge"
      />
    </div>

    <!-- 发布内容 -->
    <EditPublishVersionDialog ref="publishDialogRef" mode="publish" :saving="loading" @submit="handlePublish" />

    <!-- 文档导入抽屉 -->
    <WorkflowImportDocumentDrawer
      v-if="importDocumentDrawerMounted"
      ref="importDocumentDrawerRef"
      :api="requestApi"
      :knowledge-id="knowledgeId"
      @closed="importDocumentDrawerMounted = false"
    />
  </WorkflowViewLayout>
</template>
