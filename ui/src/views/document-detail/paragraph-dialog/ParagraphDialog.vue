<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ParagraphQuestionDraft } from './types.ts'
import type { DocumentResourceType, ParagraphDetail, ParagraphItem, ParagraphUpdatePayload } from '@/api/types'
import { DOCUMENT_RESOURCE_TYPE } from '@/api/enums'
import { useDocumentDetailContext } from '@/views/document-detail/context'
import ParagraphForm from './components/ParagraphForm.vue'
import ParagraphPreview from './components/ParagraphPreview.vue'
import ParagraphQuestions from './components/ParagraphQuestions.vue'
import { MsgSuccess } from '@/utils/message'
import { isSystemResource, isSystemSharedResource, isWorkspaceSharedResource } from '@/utils/resource-context'
import { perm } from '@/permission'

/**
 * 知识库「文档」权限判断
 */
type KnowledgeDocPermissionMethod = 'docCreate' | 'docEdit' | 'docDelete' | 'docGenerate' | 'docMigrate'

function knowledgeDocPermission(method: KnowledgeDocPermissionMethod): boolean {
  if (isSystemResource()) return Boolean(perm.knowledge.system[method]())
  if (isSystemSharedResource()) return Boolean(perm.knowledge.share[method]())
  if (isWorkspaceSharedResource()) return false // 共享知识库在工作空间侧只读
  return Boolean(perm.knowledge.workspace[method](props.knowledgeId))
}

type KnowledgeImagePermissionMethod = 'edit'

function knowledgeImagePermission(method: KnowledgeImagePermissionMethod): boolean {
  if (isSystemResource()) return Boolean(perm.knowledge.system.image[method]())
  if (isSystemSharedResource()) return Boolean(perm.knowledge.share.image[method]())
  if (isWorkspaceSharedResource()) return false // 共享知识库在工作空间侧只读
  return Boolean(perm.knowledge.workspace.image[method](props.knowledgeId))
}

/**
 * 知识库「问题」只读权限判断
 */
function hasProblemReadPermission(): boolean {
  if (isSystemResource()) return Boolean(perm.knowledge.system.problemRead())
  if (isSystemSharedResource()) return Boolean(perm.knowledge.share.problemRead())
  if (isWorkspaceSharedResource()) return false // 共享知识库在工作空间侧只读
  return Boolean(perm.knowledge.workspace.problemRead(props.knowledgeId))
}

defineOptions({ name: 'EditParagraphDialog' })
const { t } = useI18n({ useScope: 'global' })
const props = defineProps<{
  knowledgeId: string
  documentId: string
  sourceFileId?: string
  title?: string
  resourceType?: DocumentResourceType
}>()
const { resourceApi } = useDocumentDetailContext()
const emit = defineEmits<{ success: [paragraph: ParagraphItem]; closed: [] }>()

/* 详情加载：打开时固定目标，关闭动画后由页面卸载。 */
const visible = ref(false)
const mode = ref<'edit' | 'detail'>('detail')
const paragraphDetail = ref<ParagraphDetail>()
const targetKnowledgeId = ref('')
const targetDocumentId = ref('')
const targetParagraphId = ref('')
const loading = ref(false)
const detailFailed = ref(false)
const relatedQuestions = ref<ParagraphQuestionDraft[]>([])
const isImageDocument = computed(() => props.resourceType === DOCUMENT_RESOURCE_TYPE.IMAGE)
const showQuestions = computed(() => hasProblemReadPermission())

function loadParagraphDetail() {
  if (loading.value) return
  loading.value = true
  detailFailed.value = false
  return resourceApi.paragraph
    .getParagraphDetail(targetKnowledgeId.value, targetDocumentId.value, targetParagraphId.value)
    .then((paragraph) => {
      paragraphDetail.value = { ...paragraph, source_file_id: props.sourceFileId }
      relatedQuestions.value = paragraph.problem_list
      paragraphForm.value = { title: paragraph.title ?? '', content: paragraph.content }
    })
    .catch(() => {
      detailFailed.value = true
    })
    .finally(() => {
      loading.value = false
    })
}

function open(paragraph: ParagraphItem, initialMode: 'edit' | 'detail' = 'detail') {
  targetKnowledgeId.value = props.knowledgeId
  targetDocumentId.value = props.documentId
  targetParagraphId.value = paragraph.id
  mode.value = isWorkspaceSharedResource() ? 'detail' : initialMode
  visible.value = true
  void loadParagraphDetail()
}

/* 编辑与详情切换：取消丢弃正文草稿，关联问题保留即时保存结果。 */
const paragraphFormRef = ref<InstanceType<typeof ParagraphForm>>()
const paragraphForm = ref<ParagraphUpdatePayload>({ title: '', content: '' })

function handleEdit() {
  if (loading.value || !paragraphDetail.value) return
  paragraphForm.value = { title: paragraphDetail.value.title ?? '', content: paragraphDetail.value.content }
  mode.value = 'edit'
}

function handleCancelEdit() {
  if (!loading.value) mode.value = 'detail'
}

function handleSubmit() {
  if (loading.value) return
  void paragraphFormRef.value
    ?.validate()
    .then((valid) => {
      if (!valid || loading.value) return
      loading.value = true
      // 正文与问题使用独立接口，保存正文不会覆盖问题关联。
      return (
        resourceApi.paragraph
          .putParagraph?.(targetKnowledgeId.value, targetDocumentId.value, targetParagraphId.value, {
            title: paragraphForm.value.title.trim(),
            content: paragraphForm.value.content,
          })
          .then((paragraph) => {
            // 问题由独立接口更新，正文保存响应不回填问题列表，避免覆盖并行操作结果。
            paragraphDetail.value = { ...paragraph, source_file_id: props.sourceFileId }
            mode.value = 'detail'
            MsgSuccess(t('common.messages.saveSuccess'))
            emit('success', paragraph)
          }) ?? Promise.resolve()
      ).finally(() => {
        loading.value = false
      })
    })
    .catch(() => {})
}

function close() {
  if (!loading.value) visible.value = false
}

defineExpose({ open, close })
</script>

<template>
  <MkDialog v-model="visible" :title="title" width="1000" @closed="emit('closed')">
    <div v-loading="loading">
      <div class="flex h-[480px] max-h-[calc(100vh-272px)] w-full gap-4">
        <el-card v-if="mode === 'detail'" shadow="never" class="mk-paragraph-card group relative min-w-0 flex-1" body-class="flex-column h-full">
          <!-- 编辑分段标题和内容 -->
          <el-button
            v-if="!isWorkspaceSharedResource() && (isImageDocument ? knowledgeImagePermission('edit') : knowledgeDocPermission('docEdit'))"
            circle
            class="group-hover-visible absolute! top-2 right-2 z-10 shadow-md"
            @click="handleEdit"
          >
            <MkIcon name="icon_edit_outlined" />
          </el-button>
          <ParagraphPreview :paragraph="paragraphDetail" />
        </el-card>
        <div v-else class="flex-column min-h-0 min-w-0 flex-1">
          <el-scrollbar height="100%" class="min-h-0 flex-1">
            <ParagraphForm ref="paragraphFormRef" v-model="paragraphForm" :knowledge-id="targetKnowledgeId" />
          </el-scrollbar>
          <div class="mt-4 shrink-0 text-right">
            <!-- 取消编辑并返回分段详情 -->
            <el-button plain :disabled="loading" @click="handleCancelEdit">{{ t('common.actions.cancel') }}</el-button>
            <!-- 保存分段标题和内容 -->
            <el-button type="primary" :loading="loading" @click="handleSubmit">{{ t('common.actions.save') }}</el-button>
          </div>
        </div>
        <!-- 关联问题 -->
        <ParagraphQuestions
          v-model="relatedQuestions"
          :show="showQuestions"
          :knowledge-id="targetKnowledgeId"
          :document-id="targetDocumentId"
          :paragraph-id="targetParagraphId"
        />
      </div>
    </div>
  </MkDialog>
</template>
