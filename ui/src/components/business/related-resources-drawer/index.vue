<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref } from 'vue'
import { cloneDeep } from 'lodash'
import { useI18n } from 'vue-i18n'
import type { RelatedResourceTarget } from './types'
import type RelatedResourcesApi from '@/api/admin/workspace/related-resources'
import type { Dict, ModelProviderItem, OptionItem, RelatedResource, ResourceType } from '@/api/types'
import { RESOURCE_TYPE, TOOL_TYPE } from '@/api/enums'
import ModelProviderApi from '@/api/admin/model-provider'
import WorkspaceApi from '@/api/admin/system/workspace'
import ResourceIcon from './ResourceIcon.vue'
import { useStore } from '@/stores'
import { isSystemSharedResource } from '@/utils/resource-context'

defineOptions({ name: 'RelatedResourcesDrawer' })
const { t } = useI18n({ useScope: 'global' })
const props = defineProps<{
  api: typeof RelatedResourcesApi
}>()
const emit = defineEmits<{ closed: [] }>()

/* 当前资源与展示配置 */
const { auth } = useStore()
const showWorkspace = computed(() => isSystemSharedResource() && (auth.isEE || auth.isPE))
const visible = ref(false)
const resourceType = ref<ResourceType>(RESOURCE_TYPE.APPLICATION)
const targetResource = ref<RelatedResourceTarget>()
const resourceLabels = reactive({
  [RESOURCE_TYPE.APPLICATION]: computed(() => t('application.title')),
  [RESOURCE_TYPE.KNOWLEDGE]: computed(() => t('knowledge.title')),
  [RESOURCE_TYPE.TOOL]: computed(() => t('tool.title')),
  [RESOURCE_TYPE.MODEL]: computed(() => t('model.title')),
})
const resourceTypeOptions = computed(() => Object.entries(resourceLabels).map(([value, label]) => ({ value, label })))
const searchFields = reactive([
  { label: computed(() => t('common.name.label')), value: 'resource_name' },
  { label: computed(() => t('common.labels.creator')), value: 'user_name' },
])
const relationTabs = reactive([
  { value: 'dependency', label: computed(() => t('resource.relations.dependency')) },
  { value: 'dependent', label: computed(() => t('resource.relations.dependent')) },
])
const relationDirection = ref<'dependency' | 'dependent'>('dependency')

/* 分页查询：两个关系方向共用表格，仅转换关系字段。 */
const loading = ref(false)
const relatedResources = ref<RelatedResource[]>([])
const resourceRows = computed(() =>
  relatedResources.value.map((resource) => ({
    ...resource,
    resourceId: relationDirection.value === 'dependency' ? resource.target_id : resource.source_id,
    resourceType: relationDirection.value === 'dependency' ? resource.target_type : resource.source_type,
  })),
)
const pagination = ref({ currentPage: 1, pageSize: 20, total: 0 })
const searchQuery = ref<Dict<unknown>>({})
const selectedResourceType = ref<string | null>(null)

function loadResources() {
  if (!visible.value || !targetResource.value) return
  const isDependency = relationDirection.value === 'dependency'
  const query: Dict<unknown> = { ...searchQuery.value }
  if (selectedResourceType.value) query[isDependency ? 'target_type' : 'source_type'] = [selectedResourceType.value]
  if (showWorkspace.value && selectedWorkspaceIds.value.length) query.workspace_ids = JSON.stringify(selectedWorkspaceIds.value)
  const request = isDependency ? props.api.getUsingResources : props.api.getUsedByResources
  loading.value = true
  return request(resourceType.value, targetResource.value.id, { ...pagination.value }, query)
    .then((page) => {
      relatedResources.value = page.records
      pagination.value.total = page.total
    })
    .finally(() => {
      loading.value = false
    })
}

function searchResources(query?: Dict<unknown>) {
  searchQuery.value = query ?? {}
  pagination.value.currentPage = 1
  loadResources()
}

function changeDirection() {
  searchQuery.value = {}
  selectedResourceType.value = null
  selectedWorkspaceIds.value = []
  relatedResources.value = []
  pagination.value = { currentPage: 1, pageSize: 20, total: 0 }
  loadResources()
}

/* 表头筛选：确定或重置后从第一页查询。 */
const workspaceOptions = ref<OptionItem<string>[]>([])
const selectedWorkspaceIds = ref<string[]>([])
function handleFilterChange() {
  pagination.value.currentPage = 1
  loadResources()
}

/* 抽屉生命周期：资源切换及关闭后使旧请求失效。 */
const providers = ref<ModelProviderItem[]>([])

function open(type: ResourceType, resource: RelatedResourceTarget) {
  resourceType.value = type
  targetResource.value = cloneDeep(resource)
  relationDirection.value =
    type === RESOURCE_TYPE.MODEL || (type === RESOURCE_TYPE.TOOL && resource.tool_type !== TOOL_TYPE.WORKFLOW) ? 'dependent' : 'dependency'
  visible.value = true
  loadResources()
  if (!providers.value.length) {
    ModelProviderApi.getProviderList().then((result) => {
      providers.value = result
    })
  }
  if (showWorkspace.value) {
    WorkspaceApi.getSystemWorkspaceList().then((workspaces) => {
      workspaceOptions.value = workspaces.flatMap(({ id, name }) => (id ? [{ value: id, label: name }] : []))
    })
  }
}
function close() {
  visible.value = false
}
function handleClosed() {
  if (visible.value) return
  resetData()
  emit('closed')
}

function resetData() {
  loading.value = false
  targetResource.value = undefined
  relatedResources.value = []
  pagination.value = { currentPage: 1, pageSize: 20, total: 0 }
  searchQuery.value = {}
  selectedResourceType.value = null
  relationDirection.value = 'dependency'
  workspaceOptions.value = []
  selectedWorkspaceIds.value = []
}
onBeforeUnmount(resetData)
defineExpose({ open, close })
</script>

<template>
  <MkDrawer v-model="visible" :title="t('resource.relations.title')" size="60%" :close-on-click-modal="true" @closed="handleClosed">
    <template v-if="targetResource">
      <div class="flex-align-center mb-4">
        <span class="mr-4 mk-N600!">{{ resourceLabels[resourceType] }}</span>

        <ResourceIcon
          :resource-type="resourceType"
          :type="targetResource.tool_type ?? targetResource.type"
          :icon="targetResource.icon"
          :provider="targetResource.provider"
          :providers="providers"
        />
        <span class="ml-2">{{ targetResource.name }}</span>
      </div>

      <h4 class="mk-title-decoration mb-4">{{ t('resource.relations.label') }}</h4>

      <div class="flex-between gap-3">
        <el-radio-group v-model="relationDirection" @change="changeDirection">
          <el-radio-button v-for="tab in relationTabs" :key="tab.value" :value="tab.value">{{ tab.label }}</el-radio-button>
        </el-radio-group>
        <MkComplexSearch :fields="searchFields" @change="searchResources" />
      </div>
      <MkTable
        v-model:pagination-config="pagination"
        v-loading="loading"
        class="mt-4"
        :data="resourceRows"
        :max-table-height="340"
        row-key="resourceId"
        @current-change="loadResources"
        @size-change="loadResources"
      >
        <el-table-column prop="name" :label="t('common.name.label')" min-width="160" show-overflow-tooltip>
          <template #default="{ row }">
            <!-- // TODO: 资源跳转 -->
            <div class="flex-align-center gap-2">
              <ResourceIcon :resource-type="row.resourceType" :type="row.type" :icon="row.icon" :providers="providers" />
              <span>{{ row.name }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="desc" :label="t('common.description.label')" min-width="160" show-overflow-tooltip />
        <el-table-column :label="t('common.labels.type')" min-width="100">
          <template #header>
            <MkTableFilter
              mode="single"
              v-model="selectedResourceType"
              :label="t('common.labels.type')"
              :options="resourceTypeOptions"
              @change="handleFilterChange"
            />
          </template>
          <template #default="{ row }">{{ resourceLabels[row.resourceType as ResourceType] }}</template>
        </el-table-column>
        <el-table-column v-if="showWorkspace" prop="workspace_name" :label="t('workspace.title')" min-width="140" show-overflow-tooltip>
          <template #header>
            <!-- 筛选关联资源所属工作空间 -->
            <MkTableFilter
              mode="multiple"
              v-model="selectedWorkspaceIds"
              :label="t('workspace.title')"
              :options="workspaceOptions"
              @change="handleFilterChange"
            />
          </template>
        </el-table-column>
        <el-table-column prop="username" :label="t('common.labels.creator')" min-width="100" show-overflow-tooltip />
      </MkTable>
    </template>
  </MkDrawer>
</template>
