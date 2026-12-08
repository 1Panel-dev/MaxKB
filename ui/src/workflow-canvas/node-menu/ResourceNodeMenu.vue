<script setup lang="ts">
import { computed, inject, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { cloneDeep } from 'lodash'
import { useI18n } from 'vue-i18n'
import type { NodeMenuItem, NodeMenuResourceSource } from './types'
import type { ApplicationDetail, ApplicationType, FolderItem, ToolItem, ToolType } from '@/api/types'
import type { Ref } from 'vue'
import { RESOURCE_TYPE, TOOL_SCOPE, TOOL_TYPE } from '@/api/enums'
import SharedToolApi from '@/api/admin/workspace/shared/tool'
import FolderTree from '@/components/business/folder-tree/index.vue'
import { TOOLTIP_SHOW_DELAY } from '@/components/global/mk-tooltip/constants'
import { applicationNode, toolLibNode, toolWorkflowLibNode } from '@/workflow-canvas/config/node-data'
import { useWorkflowStore } from '@/workflow-canvas/store'
import { WorkflowKind } from '@/workflow-canvas/types'
import { FOLDER_ENTRY_ID } from '@/constants'
import { useStore } from '@/stores'
import { isWorkFlow } from '@/utils/common'

const { t } = useI18n({ useScope: 'global' })
const { auth } = useStore()

defineOptions({ name: 'ResourceNodeMenu' })

const route = useRoute()
const resourceScope = inject<string>('resourceScope', 'workspace')
const resourceWorkspaceId = inject<Ref<string | null | undefined>>('resourceWorkspaceId', ref())
const store = useWorkflowStore(resourceScope, () => resourceWorkspaceId.value)
const isSystemResourceScope = resourceScope === 'system-resource'
const isSystemSharedScope = resourceScope === 'system-shared'
const props = defineProps<{
  source: NodeMenuResourceSource
  dataSource?: boolean
}>()
const emit = defineEmits<{
  dragstart: [node: NodeMenuItem, event: PointerEvent]
  select: [node: NodeMenuItem]
}>()

interface ResourceMenuItem {
  applicationType?: ApplicationType
  desc?: string | null
  icon?: string
  id: string
  name: string
  node: NodeMenuItem
  toolType?: ToolType
}

const SUPPORTED_TOOL_TYPES: ToolType[] = [TOOL_TYPE.CUSTOM, TOOL_TYPE.WORKFLOW]
const currentFolderId = ref(FOLDER_ENTRY_ID.ALL)
const loading = ref(false)
const resourceItems = ref<ResourceMenuItem[]>([])
const searchKeyword = ref('')
const isToolMenu = computed(() => props.source === RESOURCE_TYPE.TOOL)

const filteredResourceItems = computed(() => {
  const keyword = searchKeyword.value.trim().toLocaleLowerCase()
  if (!keyword) return resourceItems.value
  return resourceItems.value.filter((resource) => resource.name.toLocaleLowerCase().includes(keyword))
})

function createToolNode(tool: ToolItem): NodeMenuItem {
  const node = cloneDeep(tool.tool_type === TOOL_TYPE.WORKFLOW ? toolWorkflowLibNode : toolLibNode) as NodeMenuItem
  const inputFields = (tool.input_field_list ?? []).map((field) => ({ ...field, value: field.source === 'reference' ? [] : '' }))

  node.properties = {
    ...node.properties,
    stepName: tool.name,
    ...(tool.tool_type === TOOL_TYPE.DATA_SOURCE ? { kind: WorkflowKind.DataSource, condition: 'OR' } : {}),
    node_data: { ...cloneDeep(tool), input_field_list: inputFields, tool_lib_id: tool.id },
  }
  return node
}

function createApplicationNode(application: ApplicationDetail): NodeMenuItem {
  const node = cloneDeep(applicationNode) as NodeMenuItem
  node.properties = {
    ...node.properties,
    stepName: application.name,
    node_data: { application_id: application.id, icon: application.icon, name: application.name },
  }
  return node
}

function loadTools(folderId?: string) {
  const isSharedFolder = folderId === FOLDER_ENTRY_ID.SHARED
  const toolTypeQuery = props.dataSource ? { tool_type: TOOL_TYPE.DATA_SOURCE } : { tool_type_list: SUPPORTED_TOOL_TYPES }
  let request: Promise<ToolItem[]>
  if (isSystemResourceScope) {
    // 系统资源管理按工作流所属空间查询。具体文件夹附带目录 ID，全部和共享使用可用工具列表。
    request =
      folderId && !isSharedFolder
        ? store.force.getAllTool({ ...toolTypeQuery, folder_id: folderId })
        : store.force.getToolListWithShared(toolTypeQuery)
  } else if (isSystemSharedScope) {
    // 系统共享资源直接查询共享工具列表。
    request = store.force.getToolListWithShared(toolTypeQuery)
  } else if (isSharedFolder) {
    // 工作空间的共享目录直接查询共享工具。
    request = SharedToolApi.getAllTool(toolTypeQuery)
  } else {
    // 普通工作空间通过 Store 刷新当前目录的自有工具。
    request = store.force.getAllTool({ ...toolTypeQuery, folder_id: folderId ?? FOLDER_ENTRY_ID.ALL })
  }

  return request.then((tools) => {
    resourceItems.value = tools
      .filter(
        (tool) =>
          tool.is_active &&
          tool.id !== route.params?.toolId &&
          (!isSystemResourceScope || !isSharedFolder || tool.scope === TOOL_SCOPE.SHARED) &&
          (props.dataSource ? tool.tool_type === TOOL_TYPE.DATA_SOURCE : SUPPORTED_TOOL_TYPES.includes(tool.tool_type)),
      )
      .map((tool) => ({
        desc: tool.desc,
        icon: tool.icon,
        id: tool.id,
        name: tool.name,
        node: createToolNode(tool),
        toolType: tool.tool_type,
      }))
  })
}

function loadApplications(folderId?: string) {
  return store.force.getAllApplication(folderId).then((res) => {
    resourceItems.value = res
      .filter((application) => application.id !== route.params?.applicationId)
      .map((application) => ({
        applicationType: application.type,
        desc: application.desc,
        icon: application.icon,
        id: application.id,
        name: application.name,
        node: createApplicationNode(application),
      }))
  })
}

function loadResources(folder?: FolderItem) {
  if (isSystemResourceScope && !resourceWorkspaceId.value) return

  const selectedFolderId = folder?.id ?? (isSystemResourceScope ? currentFolderId.value : undefined)
  const folderId = isSystemResourceScope && selectedFolderId === FOLDER_ENTRY_ID.ALL ? undefined : selectedFolderId
  loading.value = true
  const request = isToolMenu.value ? loadTools(folderId) : loadApplications(folderId)
  return request.finally(() => {
    loading.value = false
  })
}

function handleFoldersLoaded(folder?: FolderItem) {
  if (isSystemResourceScope && folder && folder.id !== FOLDER_ENTRY_ID.ALL) return loadResources(folder)
}

function handleNodeDragStart(event: PointerEvent, node: NodeMenuItem) {
  if (event.button === 0) emit('dragstart', node, event)
}

if (isSystemResourceScope) {
  // 资源详情返回所属空间后，再按当前目录加载资源。
  watch(
    resourceWorkspaceId,
    (workspaceId, previousWorkspaceId) => {
      resourceItems.value = []
      if (!workspaceId) return
      if (previousWorkspaceId && previousWorkspaceId !== workspaceId) currentFolderId.value = FOLDER_ENTRY_ID.ALL
      return loadResources()
    },
    { immediate: true },
  )
} else {
  onMounted(loadResources)
}
</script>

<template>
  <div class="flex h-140 min-h-0">
    <aside v-if="!isSystemSharedScope" class="flex w-sidebar-expanded shrink-0 border-r pt-3">
      <FolderTree
        v-model="currentFolderId"
        :can-edit="false"
        :show-shared="auth.isEE && isToolMenu"
        :source="source"
        @loaded="handleFoldersLoaded"
        @select="loadResources"
      />
    </aside>

    <section v-loading="loading" class="flex-column min-w-0 flex-1">
      <div class="shrink-0 p-3">
        <MkSearchInput v-model="searchKeyword" :placeholder="t('common.placeholders.searchByName')" />
      </div>

      <el-scrollbar class="min-h-0 flex-1">
        <div v-if="filteredResourceItems.length" class="grid grid-cols-2 gap-3 px-3 pb-3">
          <template v-for="resource in filteredResourceItems" :key="resource.id">
            <el-popover placement="right" :width="280" :show-after="TOOLTIP_SHOW_DELAY" :persistent="false">
              <template #reference>
                <!-- 点击或拖拽添加资源节点 -->
                <el-card
                  class="small cursor-pointer hover:border-primary!"
                  shadow="never"
                  @click="emit('select', resource.node)"
                  @pointerdown="handleNodeDragStart($event, resource.node)"
                >
                  <div class="flex-align-center gap-2">
                    <ToolIcon v-if="isToolMenu" :icon="resource.icon" :size="20" :type="resource.toolType" />
                    <ApplicationIcon v-else :icon="resource.icon" :size="20" />
                    <span class="min-w-0 flex-1 truncate" :title="resource.name">{{ resource.name }}</span>
                  </div>
                </el-card>
              </template>
              <div class="p-3">
                <div class="flex-align-center min-w-0 gap-2">
                  <ToolIcon v-if="isToolMenu" :icon="resource.icon" :size="24" :type="resource.toolType" />
                  <ApplicationIcon v-else :icon="resource.icon" :size="24" />
                  <p class="min-w-0 flex-1 break-all truncate" :title="resource.name">{{ resource.name }}</p>
                  <el-tag v-if="resource.applicationType" size="small" :type="isWorkFlow(resource.applicationType) ? 'warning' : 'primary'">
                    {{ isWorkFlow(resource.applicationType) ? t('application.advanced.shortLabel') : t('application.simple.shortLabel') }}
                  </el-tag>
                </div>
                <p v-if="resource.desc" class="mt-2 text-sm text-N600">{{ resource.desc }}</p>
              </div>
            </el-popover>
          </template>
        </div>
        <MkEmpty v-else :type="searchKeyword ? 'search' : 'default'" />
      </el-scrollbar>
    </section>
  </div>
</template>
