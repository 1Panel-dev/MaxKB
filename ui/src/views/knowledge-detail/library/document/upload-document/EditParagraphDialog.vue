<script setup lang="ts">
import { ref } from 'vue'
import { cloneDeep } from 'lodash'
import { useI18n } from 'vue-i18n'
import type { DocumentImportParagraph, ParagraphUpdatePayload } from '@/api/types'
import type { ParagraphQuestionDraft } from '@/views/document-detail/paragraph-dialog/types'
import ParagraphForm from '@/views/document-detail/paragraph-dialog/components/ParagraphForm.vue'
import ParagraphQuestions from '@/views/document-detail/paragraph-dialog/components/ParagraphQuestions.vue'
import { isSystemResource, isSystemSharedResource, isWorkspaceSharedResource } from '@/utils/resource-context'
import { perm } from '@/permission'

defineOptions({ name: 'EditImportParagraphDialog' })
const { t } = useI18n({ useScope: 'global' })
const props = defineProps<{ knowledgeId: string }>()
const emit = defineEmits<{ submit: [paragraph: DocumentImportParagraph]; closed: [] }>()

/**
 * 知识库「问题」只读权限判断
 */
function knowledgeQuestionPermission(): boolean {
  if (isSystemResource()) return Boolean(perm.knowledge.system.problemRead())
  if (isSystemSharedResource()) return Boolean(perm.knowledge.share.problemRead())
  if (isWorkspaceSharedResource()) return false // 共享知识库在工作空间侧只读
  return Boolean(perm.knowledge.workspace.problemRead(props.knowledgeId))
}

/* 编辑弹窗按需挂载，保存前仅维护导入分段和关联问题的本地草稿。 */
const visible = ref(false)
const paragraphDraft = ref<DocumentImportParagraph>({ title: '', content: '' })
const paragraphForm = ref<ParagraphUpdatePayload>({ title: '', content: '' })
const paragraphFormRef = ref<InstanceType<typeof ParagraphForm>>()
const relatedQuestions = ref<ParagraphQuestionDraft[]>([])
const loading = ref(false)

function open(paragraph: DocumentImportParagraph) {
  paragraphDraft.value = cloneDeep(paragraph)
  paragraphForm.value = { title: paragraph.title ?? '', content: paragraph.content }
  relatedQuestions.value = cloneDeep(paragraph.problem_list ?? [])
  visible.value = true
}

function close() {
  if (!loading.value) visible.value = false
}

function handleBeforeClose(done: () => void) {
  if (!loading.value) done()
}

function handleSubmit() {
  if (loading.value) return
  loading.value = true
  void paragraphFormRef.value
    ?.validate()
    .then((valid) => {
      if (!valid) return
      emit('submit', {
        ...paragraphDraft.value,
        title: paragraphForm.value.title.trim(),
        content: paragraphForm.value.content,
        problem_list: relatedQuestions.value.map(({ content }) => ({ content })),
      })
      visible.value = false
    })
    .catch(() => {})
    .finally(() => {
      loading.value = false
    })
}

defineExpose({ open, close })
</script>

<template>
  <MkDialog
    v-model="visible"
    :title="t('common.actions.edit')"
    width="1000"
    content-class="max-h-[calc(100vh-300px)]!"
    :before-close="handleBeforeClose"
    @closed="emit('closed')"
  >
    <div v-loading="loading" class="flex w-full gap-4">
      <ParagraphForm ref="paragraphFormRef" v-model="paragraphForm" :knowledge-id="knowledgeId" />
      <!-- 关联问题仅保存到导入草稿，未创建文档不传入分段 ID -->
      <ParagraphQuestions v-model="relatedQuestions" :show="knowledgeQuestionPermission()" :knowledge-id="knowledgeId" document-id="" />
    </div>
    <template #footer>
      <!-- 取消分段编辑 -->
      <el-button plain :disabled="loading" @click="close">{{ t('common.actions.cancel') }}</el-button>
      <!-- 保存预览分段及关联问题 -->
      <el-button type="primary" :loading="loading" @click="handleSubmit">{{ t('common.actions.save') }}</el-button>
    </template>
  </MkDialog>
</template>
