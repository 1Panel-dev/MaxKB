<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ParagraphQuestionDraft } from './types'
import type { ParagraphUpdatePayload } from '@/api/types'
import { useDocumentDetailContext } from '@/views/document-detail/context'
import ParagraphForm from './components/ParagraphForm.vue'
import ParagraphQuestions from './components/ParagraphQuestions.vue'
import { MsgSuccess } from '@/utils/message'
import { isSystemResource, isSystemSharedResource, isWorkspaceSharedResource } from '@/utils/resource-context'
import { perm } from '@/permission'

defineOptions({ name: 'CreateParagraphDialog' })
const { t } = useI18n({ useScope: 'global' })
const props = defineProps<{
  knowledgeId: string
  documentId: string
}>()
const { resourceApi } = useDocumentDetailContext()
const emit = defineEmits<{ success: [mode: 'create']; closed: [] }>()

/**
 * 知识库「问题」只读权限判断
 */
function knowledgeQuestionPermission(): boolean {
  if (isSystemResource()) return Boolean(perm.knowledge.system.problemRead())
  if (isSystemSharedResource()) return Boolean(perm.knowledge.share.problemRead())
  if (isWorkspaceSharedResource()) return false // 共享知识库在工作空间侧只读
  return Boolean(perm.knowledge.workspace.problemRead(props.knowledgeId))
}

/* 添加弹窗按需挂载，草稿在关闭后随实例释放。 */
const visible = ref(false)
const targetKnowledgeId = ref('')
const targetDocumentId = ref('')
const targetPosition = ref<number>()
const paragraphFormRef = ref<InstanceType<typeof ParagraphForm>>()
const paragraphForm = ref<ParagraphUpdatePayload>({ title: '', content: '' })
const relatedQuestions = ref<ParagraphQuestionDraft[]>([])
const loading = ref(false)

function open(position?: number) {
  targetKnowledgeId.value = props.knowledgeId
  targetDocumentId.value = props.documentId
  targetPosition.value = position
  visible.value = true
}

function close() {
  if (!loading.value) visible.value = false
}

function handleSubmit() {
  if (loading.value) return
  void paragraphFormRef.value
    ?.validate()
    .then((valid) => {
      if (!valid || loading.value) return
      loading.value = true
      return (
        resourceApi.paragraph
          .postParagraph?.(targetKnowledgeId.value, targetDocumentId.value, {
            title: paragraphForm.value.title.trim(),
            content: paragraphForm.value.content,
            is_active: true,
            ...(targetPosition.value === undefined ? {} : { position: targetPosition.value }),
            problem_list: relatedQuestions.value.map(({ content }) => ({ content })),
          })
          .then(() => {
            visible.value = false
            MsgSuccess(t('common.messages.addSuccess'))
            emit('success', 'create')
          }) ?? Promise.resolve()
      ).finally(() => {
        loading.value = false
      })
    })
    .catch(() => {})
}

defineExpose({ open, close })
</script>

<template>
  <MkDialog v-model="visible" :title="t('knowledge.paragraph.actions.add')" width="1000" @closed="emit('closed')">
    <div v-loading="loading" class="flex w-full gap-4">
      <ParagraphForm ref="paragraphFormRef" v-model="paragraphForm" :knowledge-id="targetKnowledgeId" />
      <!-- 关联问题 -->
      <ParagraphQuestions
        v-model="relatedQuestions"
        :show="knowledgeQuestionPermission()"
        :knowledge-id="targetKnowledgeId"
        :document-id="targetDocumentId"
      />
    </div>
    <template #footer>
      <!-- 取消添加分段 -->
      <el-button plain :disabled="loading" @click="close">{{ t('common.actions.cancel') }}</el-button>
      <!-- 提交新增分段和关联问题 -->
      <el-button type="primary" :loading="loading" @click="handleSubmit">{{ t('common.actions.add') }}</el-button>
    </template>
  </MkDialog>
</template>
