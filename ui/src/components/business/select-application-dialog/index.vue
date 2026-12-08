<script setup lang="ts">
import { computed, nextTick, ref, useTemplateRef, watch } from 'vue'
import { useRoute } from 'vue-router'
import { cloneDeep } from 'lodash'
import { useI18n } from 'vue-i18n'
import type { ApplicationDetail, FolderItem } from '@/api/types'
import { RESOURCE_TYPE } from '@/api/enums'
import SystemApplicationApi from '@/api/admin/system/resource-management/application/application'
import ApplicationApi from '@/api/admin/workspace/application/application'
import FolderTree from '@/components/business/folder-tree/index.vue'
import { TOOLTIP_SHOW_DELAY } from '@/components/global/mk-tooltip/constants'
import { FOLDER_ENTRY_ID } from '@/constants/folder'
import { isSystemResource, isWorkspaceResource } from '@/utils/resource-context'

const { t } = useI18n({ useScope: 'global' })
const route = useRoute()

defineOptions({ name: 'SelectApplicationDialog' })

const props = withDefaults(defineProps<{ excludedIds?: string[] }>(), { excludedIds: () => [] })

const emit = defineEmits<{ submit: [application: (Partial<ApplicationDetail> & { id: string })[]] }>()
const visible = ref(false)
const loading = ref(false)
const searchKeyword = ref('')
const appliedSearchKeyword = ref('')
const selectedFolder = ref<FolderItem>()
const currentFolder = computed<FolderItem>(() => selectedFolder.value ?? { id: FOLDER_ENTRY_ID.ALL, name: t('application.categories.all') })
const applicationOptions = ref<ApplicationDetail[]>([])
const selectedApplication = ref<(Partial<ApplicationDetail> & { id: string })[]>([])
const applicationLayoutRef = useTemplateRef<{ setScrollTop: (scrollTop: number) => void }>('applicationLayoutRef')
const folderTreeRef = useTemplateRef<InstanceType<typeof FolderTree>>('folderTreeRef')

const isSystemResourceScope = computed(() => isSystemResource())
const isWorkspaceScope = computed(() => isWorkspaceResource())
const workspaceId = computed(() => (isSystemResourceScope.value ? route.params.workspaceId : undefined))

const selectedApplicationIds = computed(() => selectedApplication.value.map(({ id }) => id))

function toggleApplication(application: ApplicationDetail) {
  selectedApplication.value = selectedApplicationIds.value.includes(application.id)
    ? selectedApplication.value.filter(({ id }) => id !== application.id)
    : [...selectedApplication.value, cloneDeep(application)]
}

// 每次查询一次加载全部结果。
function refreshApplication() {
  applicationOptions.value = []
  if (isSystemResourceScope.value && !workspaceId.value) return Promise.resolve()
  loading.value = true
  appliedSearchKeyword.value = searchKeyword.value.trim()
  const requestApi = isSystemResourceScope.value ? SystemApplicationApi : ApplicationApi
  return requestApi
    .getAllApplication({
      ...(isWorkspaceScope.value || (isSystemResourceScope.value && currentFolder.value.id !== FOLDER_ENTRY_ID.ALL)
        ? { folder_id: currentFolder.value.id }
        : {}),
      ...(isSystemResourceScope.value ? { workspace_id: workspaceId.value } : {}),
      publish_status: 'published',
      ...(appliedSearchKeyword.value ? { name: appliedSearchKeyword.value } : {}),
    })
    .then((application) => {
      applicationOptions.value = application.filter((resource) => resource.is_publish && !props.excludedIds.includes(resource.id))
      // 仅补全已选快照，不因查询结果缺少某个 ID 而删除关联。
      const applicationById = new Map(application.map((application) => [application.id, application]))
      selectedApplication.value = selectedApplication.value.map((application) => applicationById.get(application.id) ?? application)
      return nextTick(() => {
        applicationLayoutRef.value?.setScrollTop(0)
      })
    })
    .finally(() => {
      loading.value = false
    })
}

function refreshResources() {
  folderTreeRef.value?.refresh()
  void refreshApplication()
}

function selectFolder(folder?: FolderItem) {
  if (!folder || folder.id === currentFolder.value.id) return
  selectedFolder.value = folder
  void refreshApplication()
}

function open(application: (Partial<ApplicationDetail> & { id: string })[]) {
  selectedApplication.value = cloneDeep(application)
  visible.value = true
  void refreshApplication()
}

watch(workspaceId, () => {
  if (visible.value && isSystemResourceScope.value) void refreshApplication()
})

function submit() {
  emit('submit', cloneDeep(selectedApplication.value))
  visible.value = false
}
function resetData() {
  loading.value = false
  searchKeyword.value = ''
  appliedSearchKeyword.value = ''
  selectedFolder.value = undefined
  applicationOptions.value = []
  selectedApplication.value = []
}

defineExpose({ open })
</script>

<template>
  <MkDialog v-model="visible" class="mk-aside-content-dialog" :title="t('application.title')" width="1200" @closed="resetData">
    <template #header="{ titleId }">
      <div class="flex-between pr-8">
        <div class="flex-align-center gap-2">
          <h4 :id="titleId">{{ t('application.title') }}</h4>
        </div>

        <!-- 刷新智能体 -->
        <el-button text class="h-7! w-7! min-w-0! p-1!" :disabled="loading" @click="refreshResources">
          <MkIcon name="icon_refresh_outlined" :size="20" />
        </el-button>
      </div>
    </template>

    <MkViewLayout ref="applicationLayoutRef" :loading="loading" title="">
      <template v-if="isWorkspaceScope || isSystemResourceScope" #aside>
        <FolderTree
          ref="folderTreeRef"
          class="pt-4"
          :can-edit="false"
          :show-shared="false"
          :source="RESOURCE_TYPE.APPLICATION"
          @loaded="selectFolder"
          @select="selectFolder"
        />
      </template>
      <template #default="{ Header }">
        <component :is="Header">
          <h4 class="min-w-0 truncate" :title="currentFolder.name">{{ currentFolder.name }}</h4>
          <MkSearchInput v-model="searchKeyword" class="w-60! shrink-0" @change="refreshApplication" />
        </component>

        <template v-if="!loading">
          <div v-if="applicationOptions.length" class="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
            <template v-for="application in applicationOptions" :key="application.id">
              <el-popover
                placement="bottom-start"
                :width="360"
                :show-after="TOOLTIP_SHOW_DELAY"
                :persistent="false"
                popper-class="border-none! rounded-xl!"
              >
                <template #reference>
                  <MkCardCheckbox
                    :model-value="selectedApplicationIds.includes(application.id)"
                    :label="application.name"
                    @update:model-value="toggleApplication(application)"
                  >
                    <div class="flex-align-center min-w-0 flex-1 gap-2">
                      <ApplicationIcon :icon="application.icon" class="shrink-0" />
                      <span class="min-w-0 flex-1 truncate" :title="application.name">{{ application.name }}</span>
                    </div>
                  </MkCardCheckbox>
                </template>
                <template #default>
                  <MkResourceCard :title="application.name" :nick_name="application.nick_name || '-'" :create_time="application.create_time">
                    <template #icon><ApplicationIcon :icon="application.icon" /></template>
                    <p class="line-clamp-2" :title="application.desc || '-'">{{ application.desc || '-' }}</p>
                  </MkResourceCard>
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
          <span class="text-N600">{{ t('common.labels.selected') }} {{ selectedApplication.length }}</span>
          <!-- 清空已选智能体 -->
          <el-button v-if="selectedApplication.length" link type="primary" @click="selectedApplication = []">
            {{ t('common.actions.clear') }}
          </el-button>
        </div>
        <div>
          <!-- 取消智能体选择 -->
          <el-button plain @click="visible = false">{{ t('common.actions.cancel') }}</el-button>
          <!-- 确定智能体选择 -->
          <el-button type="primary" @click="submit">{{ t('common.actions.comfirm') }}</el-button>
        </div>
      </div>
    </template>
  </MkDialog>
</template>
