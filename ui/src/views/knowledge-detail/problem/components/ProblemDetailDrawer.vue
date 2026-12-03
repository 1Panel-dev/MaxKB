<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ProblemItem, ProblemParagraph } from '@/api/types'
import { DOCUMENT_RESOURCE_TYPE } from '@/api/enums'
import ParagraphDialog from '@/views/document-detail/paragraph-dialog/ParagraphDialog.vue'
import { useKnowledgeDetailContext } from '@/views/knowledge-detail/context'
import { getFileUrl } from '@/utils/common'
import { getFileIconUrl } from '@/utils/icon'
import { MsgSuccess } from '@/utils/message'
import { isSystemResource, isSystemSharedResource, isWorkspaceSharedResource } from '@/utils/resource-context'
import { perm } from '@/permission'

/**
 * 知识库「问题」权限判断
 */
type KnowledgeProblemPermissionMethod = 'problemRelate'

function knowledgeProblemPermission(method: KnowledgeProblemPermissionMethod): boolean {
  if (isSystemResource()) return Boolean(perm.knowledge.system[method]())
  if (isSystemSharedResource()) return Boolean(perm.knowledge.share[method]())
  if (isWorkspaceSharedResource()) return false // 共享知识库在工作空间侧只读
  return Boolean(perm.knowledge.workspace[method](knowledgeId.value))
}

defineOptions({ name: 'ProblemDetailDrawer' })
const { t } = useI18n({ useScope: 'global' })
const problem = defineModel<ProblemItem>({ required: true })
defineProps<{ hasPrevious: boolean; hasNext: boolean }>()
const emit = defineEmits<{ previous: []; next: []; refresh: []; closed: []; associate: [] }>()
const { knowledgeId, resourceApi } = useKnowledgeDetailContext({ resourceScopes: ['workspace', 'system-resource', 'system-shared'] as const })
const visible = ref(true)
const loading = ref(false)
const paragraphs = ref<ProblemParagraph[]>([])
const selectedParagraph = ref<ProblemParagraph>()
const paragraphDialogRef = ref<InstanceType<typeof ParagraphDialog>>()

// 关联分段查询：同步数量，失败时保留当前内容。
function loadParagraphs() {
  return resourceApi.problem
    .getProblemDetail(knowledgeId.value, problem.value.id)
    .then((records) => {
      paragraphs.value = records
      problem.value.paragraph_count = records.length
    })
    .catch(() => {
      // 请求层统一提示错误，失败时保留当前关联。
    })
}

function handleLoadParagraphs() {
  if (loading.value) return
  loading.value = true
  return loadParagraphs().finally(() => {
    loading.value = false
  })
}

// 问题维护：编辑内容与解除关联后通知列表刷新。
function handleSaveProblem(content: string): Promise<string> {
  loading.value = true
  return resourceApi.problem
    .putProblem(knowledgeId.value, problem.value.id, content)
    .then(() => {
      MsgSuccess(t('common.messages.updateSuccess'))
      emit('refresh')
      return content
    })
    .finally(() => {
      loading.value = false
    })
}

function handleUnlinkParagraph(paragraph: ProblemParagraph) {
  if (loading.value) return
  loading.value = true
  return resourceApi.paragraph
    .putUnassociateParagraphProblem(knowledgeId.value, paragraph.document_id, paragraph.id, problem.value.id)
    .then(() => {
      MsgSuccess(t('common.messages.unrelateSuccess'))
      emit('refresh')
      return loadParagraphs()
    })
    .catch(() => {
      // 请求层提示错误，失败时保留当前关联。
    })
    .finally(() => {
      loading.value = false
    })
}

// 分段详情按需挂载，关闭后重新读取当前关联。
async function handleOpenParagraph(paragraph: ProblemParagraph) {
  if (loading.value || selectedParagraph.value) return
  selectedParagraph.value = paragraph
  // 先挂载带有当前文档 ID 的详情弹窗，再调用其已有打开方法。
  await nextTick()
  paragraphDialogRef.value?.open(paragraph)
}

function handleParagraphClosed() {
  selectedParagraph.value = undefined
  // 分段详情也能修改问题关联，关闭后重新读取关联与列表计数。
  emit('refresh')
  void handleLoadParagraphs()
}

watch(
  () => problem.value.id,
  () => {
    paragraphs.value = []
    void handleLoadParagraphs()
  },
  { immediate: true },
)

defineExpose({ refresh: handleLoadParagraphs })
</script>

<template>
  <MkDrawer v-model="visible" :title="t('knowledge.question.detailTitle')" size="840" @closed="emit('closed')">
    <div v-loading="loading">
      <div class="mb-4">
        <div class="mb-2">{{ t('knowledge.question.title') }}</div>
        <MkEditName :key="problem.id" v-model="problem.content" :maxlength="256" :save="handleSaveProblem" :title="problem.content" />
      </div>
      <div class="mb-2">{{ t('knowledge.question.paragraphs.count') }} ({{ problem.paragraph_count }})</div>
      <div v-if="paragraphs.length" class="flex-column gap-3">
        <template v-for="paragraph in paragraphs" :key="paragraph.id">
          <!-- 查看关联分段详情 -->
          <el-card
            class="mk-paragraph-card group relative cursor-pointer overflow-visible!"
            body-class="overflow-visible!"
            shadow="never"
            @click="handleOpenParagraph(paragraph)"
          >
            <!-- 取消当前问题与分段的关联，不删除分段 -->
            <div class="group-hover-visible sticky top-3 z-20 h-0" @click.stop>
              <MkTooltip :content="t('common.actions.unrelate')" placement="top">
                <el-button circle class="absolute top-0 right-0 shadow-md" :disabled="loading" @click.stop="handleUnlinkParagraph(paragraph)" v-if="knowledgeProblemPermission('problemRelate')">
                  <MkIcon name="icon_unlink_outlined" />
                </el-button>
              </MkTooltip>
            </div>

            <!-- 图片文档显示图片 -->
            <el-image
              v-if="paragraph.document_resource_type === DOCUMENT_RESOURCE_TYPE.IMAGE && paragraph.document_image_id"
              :src="getFileUrl(paragraph.document_image_id)"
              :alt="paragraph.title || ''"
              fit="contain"
              class="w-fit [&_img]:size-auto! [&_img]:max-h-50 mb-2"
            />

            <h4 class="mb-2">{{ paragraph.title || '-' }}</h4>
            <MdPreview :model-value="paragraph.content" />
            <div class="flex-align-center gap-2 text-sm text-N600">
              <span class="shrink-0">{{ paragraph.content.length }} {{ t('knowledge.stats.characters', paragraph.content.length) }}</span>
              <el-divider direction="vertical" />
              <img
                :src="
                  getFileIconUrl(paragraph.document_name, paragraph.knowledge_type, paragraph.document_resource_type === DOCUMENT_RESOURCE_TYPE.IMAGE)
                "
                alt=""
                class="size-4 shrink-0"
              />
              <span class="truncate" :title="paragraph.document_name">{{ paragraph.document_name }}</span>
            </div>
          </el-card>
        </template>
      </div>
      <MkEmpty v-else-if="!loading" :description="t('knowledge.question.paragraphs.empty')" />
    </div>
    <template #footer>
      <!-- 关联当前问题的分段 -->
      <el-button plain :disabled="loading" v-if="knowledgeProblemPermission('problemRelate')" @click="emit('associate')">
        {{ t('knowledge.question.paragraphs.title') }}
      </el-button>
      <!-- 查看上一个问题 -->
      <el-button plain :disabled="loading || !hasPrevious" @click="emit('previous')">{{ t('common.actions.previousItem') }}</el-button>
      <!-- 查看下一个问题 -->
      <el-button plain :disabled="loading || !hasNext" @click="emit('next')">{{ t('common.actions.nextItem') }}</el-button>
    </template>
  </MkDrawer>
  <ParagraphDialog
    v-if="selectedParagraph"
    ref="paragraphDialogRef"
    :title="t('knowledge.paragraph.detailTitle')"
    :knowledge-id="knowledgeId"
    :document-id="selectedParagraph.document_id"
    :source-file-id="selectedParagraph.document_image_id ?? undefined"
    :resource-type="selectedParagraph.document_resource_type"
    @closed="handleParagraphClosed"
  />
</template>
