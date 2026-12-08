<script setup lang="ts">
import { computed, nextTick, ref, useTemplateRef } from 'vue'
import { useRoute } from 'vue-router'
import { cloneDeep } from 'lodash'
import { useI18n } from 'vue-i18n'
import type { FolderItem, KnowledgeItem } from '@/api/types'
import { KNOWLEDGE_SCOPE, RESOURCE_TYPE } from '@/api/enums'
import SystemApplicationWorkflowApi from '@/api/admin/system/resource-management/application/workflow'
import SystemKnowledgeApi from '@/api/admin/system/resource-management/knowledge/knowledge'
import SystemSharedKnowledgeApi from '@/api/admin/system/shared-resources/knowledge/knowledge'
import KnowledgeApi from '@/api/admin/workspace/knowledge/knowledge'
import SharedKnowledgeApi from '@/api/admin/workspace/shared/knowledge/knowledge'
import FolderTree from '@/components/business/folder-tree/index.vue'
import { TOOLTIP_SHOW_DELAY } from '@/components/global/mk-tooltip/constants'
import KnowledgeCard from '@/views/knowledge/knowledge-card/KnowledgeCard.vue'
import { FOLDER_ENTRY_ID } from '@/constants/folder'
import { useStore } from '@/stores'
import { isSystemResource, isSystemSharedResource, isWorkspaceResource } from '@/utils/resource-context'

const { t } = useI18n({ useScope: 'global' })
const { auth } = useStore()
const route = useRoute()

defineOptions({ name: 'SelectKnowledgeDialog' })

const emit = defineEmits<{ submit: [knowledge: (Partial<KnowledgeItem> & { id: string })[]] }>()
const visible = ref(false)
const loading = ref(false)
const searchKeyword = ref('')
const appliedSearchKeyword = ref('')
const selectedFolder = ref<FolderItem>()
const currentFolder = computed<FolderItem>(() => selectedFolder.value ?? { id: FOLDER_ENTRY_ID.ALL, name: t('knowledge.categories.all') })
const knowledgeOptions = ref<KnowledgeItem[]>([])
const selectedKnowledge = ref<(Partial<KnowledgeItem> & { id: string })[]>([])
const knowledgeLayoutRef = useTemplateRef<{ setScrollTop: (scrollTop: number) => void }>('knowledgeLayoutRef')
const folderTreeRef = useTemplateRef<InstanceType<typeof FolderTree>>('folderTreeRef')

const isWorkspaceScope = computed(() => isWorkspaceResource())
const isSystemResourceScope = computed(() => isSystemResource())
const isSystemApplicationWorkflow = computed(() => route.name === 'system-resource-workflow-application')
const folderKnowledge = computed(() => {
  const folderId = currentFolder.value.id
  if (!isSystemApplicationWorkflow.value || folderId === FOLDER_ENTRY_ID.ALL) return knowledgeOptions.value
  if (folderId === FOLDER_ENTRY_ID.SHARED) return knowledgeOptions.value.filter(({ scope }) => scope === KNOWLEDGE_SCOPE.SHARED)
  return knowledgeOptions.value.filter(({ scope, folder_id }) => scope === KNOWLEDGE_SCOPE.WORKSPACE && folder_id === folderId)
})

// 与 v2 一致，以首个已选知识库的 Embedding 模型筛选可选资源。
const selectedKnowledgeIds = computed(() => selectedKnowledge.value.map(({ id }) => id))
const embeddingModelId = computed(() => selectedKnowledge.value.find((knowledge) => knowledge.embedding_model_id)?.embedding_model_id)
const filteredKnowledge = computed(() =>
  folderKnowledge.value.filter(
    (knowledge) => knowledge.embedding_model_id && (!embeddingModelId.value || knowledge.embedding_model_id === embeddingModelId.value),
  ),
)

function toggleKnowledge(knowledge: KnowledgeItem) {
  selectedKnowledge.value = selectedKnowledgeIds.value.includes(knowledge.id)
    ? selectedKnowledge.value.filter(({ id }) => id !== knowledge.id)
    : [...selectedKnowledge.value, cloneDeep(knowledge)]
}

// 每次查询一次加载全部结果。
function refreshKnowledge() {
  knowledgeOptions.value = []
  appliedSearchKeyword.value = searchKeyword.value.trim()
  const folderId = currentFolder.value.id
  const isSharedFolder = folderId === FOLDER_ENTRY_ID.SHARED
  const query = appliedSearchKeyword.value ? { name: appliedSearchKeyword.value } : {}

  let request: Promise<KnowledgeItem[]>
  // TODO 不应该在这里判断 不止是智能体工作流
  if (isSystemApplicationWorkflow.value) {
    const applicationId = route.params.applicationId
    if (typeof applicationId !== 'string' || !applicationId) return Promise.resolve()
    request = SystemApplicationWorkflowApi.getWorkflowKnowledge(applicationId, query)
  } else if (isWorkspaceScope.value) {
    // 工作空间：共享目录和普通目录分别使用对应的列表接口。
    request = isSharedFolder ? SharedKnowledgeApi.getAllKnowledge(query) : KnowledgeApi.getAllKnowledge({ ...query, folder_id: folderId })
  } else if (isSystemResourceScope.value) {
    // TODO 系统管理的接口 应该在这里判断 替换getAllKnowledge
    // 系统管理
    const { applicationId, knowledgeId, toolId } = route.params
    if (!applicationId && !knowledgeId && !toolId) return Promise.resolve()
    request = SystemKnowledgeApi.getAllKnowledge({
      ...query,
      application_id: applicationId,
      knowledge_id: knowledgeId,
      tool_id: toolId,
      ...(isSharedFolder ? { scope: KNOWLEDGE_SCOPE.SHARED } : {}),
      ...(!isSharedFolder && folderId !== FOLDER_ENTRY_ID.ALL ? { folder_id: folderId } : {}),
    })
  } else if (isSystemSharedResource()) {
    // 系统共享资源：直接查询共享知识库列表。
    request = SystemSharedKnowledgeApi.getAllKnowledge(query)
  } else {
    request = KnowledgeApi.getAllKnowledge(query)
  }
  loading.value = true
  return request
    .then((knowledge) => {
      knowledgeOptions.value = knowledge
      // 仅补全已选快照，不因查询结果缺少某个 ID 而删除关联。
      const knowledgeById = new Map(knowledge.map((knowledge) => [knowledge.id, knowledge]))
      selectedKnowledge.value = selectedKnowledge.value.map((knowledge) => knowledgeById.get(knowledge.id) ?? knowledge)
      return nextTick(() => {
        knowledgeLayoutRef.value?.setScrollTop(0)
      })
    })
    .finally(() => {
      loading.value = false
    })
}

function refreshResources() {
  folderTreeRef.value?.refresh()
  void refreshKnowledge()
}

function selectFolder(folder?: FolderItem) {
  if (!folder || folder.id === currentFolder.value.id) return
  selectedFolder.value = folder
  if (isSystemApplicationWorkflow.value) {
    knowledgeLayoutRef.value?.setScrollTop(0)
    return
  }
  void refreshKnowledge()
}

function open(knowledge: (Partial<KnowledgeItem> & { id: string })[]) {
  selectedKnowledge.value = cloneDeep(knowledge)
  visible.value = true
  void refreshKnowledge()
}

function submit() {
  emit('submit', cloneDeep(selectedKnowledge.value))
  visible.value = false
}

function resetData() {
  loading.value = false
  searchKeyword.value = ''
  appliedSearchKeyword.value = ''
  selectedFolder.value = undefined
  knowledgeOptions.value = []
  selectedKnowledge.value = []
}

defineExpose({ open })
</script>

<template>
  <MkDialog v-model="visible" class="mk-aside-content-dialog" :title="t('knowledge.title')" width="1200" @closed="resetData">
    <template #header="{ titleId }">
      <div class="flex-between pr-8">
        <div class="flex-align-center gap-2">
          <h4 :id="titleId">{{ t('knowledge.title') }}</h4>
          <span class="text-N600!">{{ t('knowledge.help.embeddingModelHint') }}</span>
        </div>

        <!-- 刷新知识库 -->
        <el-button text class="h-7! w-7! min-w-0! p-1!" :disabled="loading" @click="refreshResources">
          <MkIcon name="icon_refresh_outlined" :size="20" />
        </el-button>
      </div>
    </template>

    <MkViewLayout ref="knowledgeLayoutRef" :loading="loading" title="">
      <template v-if="isWorkspaceScope || isSystemResourceScope" #aside>
        <FolderTree
          ref="folderTreeRef"
          class="pt-4"
          :can-edit="false"
          :source="RESOURCE_TYPE.KNOWLEDGE"
          :show-shared="auth.isEE"
          @loaded="selectFolder"
          @select="selectFolder"
        />
      </template>
      <template #default="{ Header }">
        <component :is="Header">
          <h4 class="min-w-0 truncate" :title="currentFolder.name">{{ currentFolder.name }}</h4>
          <MkSearchInput v-model="searchKeyword" class="w-60! shrink-0" @change="refreshKnowledge" />
        </component>

        <template v-if="!loading">
          <div v-if="filteredKnowledge.length" class="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
            <template v-for="knowledge in filteredKnowledge" :key="knowledge.id">
              <el-popover
                placement="bottom-start"
                :width="360"
                :show-after="TOOLTIP_SHOW_DELAY"
                :persistent="false"
                popper-class="border-none! rounded-xl!"
              >
                <template #reference>
                  <MkCardCheckbox
                    :model-value="selectedKnowledgeIds.includes(knowledge.id)"
                    :label="knowledge.name"
                    @update:model-value="toggleKnowledge(knowledge)"
                  >
                    <div class="flex-align-center min-w-0 flex-1 gap-2">
                      <KnowledgeIcon :type="knowledge.type" class="shrink-0" />
                      <span class="min-w-0 flex-1 truncate" :title="knowledge.name">{{ knowledge.name }}</span>
                    </div>
                  </MkCardCheckbox>
                </template>
                <template #default>
                  <KnowledgeCard :knowledge="knowledge" disabled></KnowledgeCard>
                </template>
              </el-popover>
            </template>
          </div>
          <MkEmpty v-else class="mt-24" :type="appliedSearchKeyword ? 'search' : 'default'" />
        </template>
      </template>
    </MkViewLayout>
    <template #footer>
      <div class="flex-between">
        <div class="flex-align-center gap-2">
          <span class="text-N600">{{ t('common.labels.selected') }} {{ selectedKnowledge.length }}</span>
          <!-- 清空已选知识库 -->
          <el-button v-if="selectedKnowledge.length" link type="primary" @click="selectedKnowledge = []">{{ t('common.actions.clear') }}</el-button>
        </div>
        <div>
          <!-- 取消知识库选择 -->
          <el-button plain @click="visible = false">{{ t('common.actions.cancel') }}</el-button>
          <!-- 确定知识库选择 -->
          <el-button type="primary" @click="submit">{{ t('common.actions.comfirm') }}</el-button>
        </div>
      </div>
    </template>
  </MkDialog>
</template>
