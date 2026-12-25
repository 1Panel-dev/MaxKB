<script setup lang="ts">
import { computed, inject, nextTick, reactive, ref, useTemplateRef } from 'vue'
import { useRoute } from 'vue-router'
import { cloneDeep } from 'lodash'
import { useI18n } from 'vue-i18n'
import type { ApplicationResourceOption, ResourceSetting, ToolResourceOption } from '../../types'
import type { ApplicationDetail, SkillKnowledge, ToolItem } from '@/api/types'
import type { ResourceScope } from '@/router/admin/types'
import { TOOL_TYPE } from '@/api/enums'
import SelectApplicationDialog from '@/components/business/select-application-dialog/index.vue'
import SelectKnowledgeDialog from '@/components/business/select-knowledge-dialog/index.vue'
import SelectToolDialog from '@/components/business/select-tool-dialog/index.vue'
import McpSettingDialog from './McpSettingDialog.vue'
import { isSystemSharedResource } from '@/utils/resource-context'

defineOptions({ name: 'AiChatNodeResourceSetting' })
const { t } = useI18n({ useScope: 'global' })

const props = withDefaults(
  defineProps<{
    applicationOptions?: ApplicationResourceOption[]
    mcpOptions?: ToolResourceOption[]
    setting: ResourceSetting
    showApplications?: boolean
    skillOptions?: ToolResourceOption[]
    toolOptions?: ToolResourceOption[]
  }>(),
  {
    applicationOptions: () => [],
    mcpOptions: () => [],
    showApplications: true,
    skillOptions: () => [],
    toolOptions: () => [],
  },
)
const emit = defineEmits<{ update: [setting: Partial<ResourceSetting>] }>()

const mcpDialogRef = useTemplateRef<InstanceType<typeof McpSettingDialog>>('mcpDialogRef')

const resourceScope = inject<ResourceScope>('resourceScope', 'workspace')
const canAddResources = resourceScope !== 'workspace-shared'
const canSelectApplications = computed(() => props.showApplications && !isSystemSharedResource())

const route = useRoute()
const toolDialogRef = useTemplateRef<InstanceType<typeof SelectToolDialog>>('toolDialogRef')
const selectingSkills = ref(false)
const applicationDialogRef = useTemplateRef<InstanceType<typeof SelectApplicationDialog>>('applicationDialogRef')
const knowledgeDialogRef = useTemplateRef<InstanceType<typeof SelectKnowledgeDialog>>('knowledgeDialogRef')
const excludedToolIds = computed(() => (typeof route.params.toolId === 'string' ? [route.params.toolId] : []))
const excludedApplicationIds = computed(() => (typeof route.params.applicationId === 'string' ? [route.params.applicationId] : []))

// 等待标题和类型 Props 更新后再打开，确保查询使用本次选择的资源类型。
function openToolDialog(skills: boolean) {
  selectingSkills.value = skills
  nextTick(() => toolDialogRef.value?.open(skills ? selectedSkills.value : selectedTools.value))
}

function submitToolDialog(tools: (Partial<ToolItem> & { id: string })[]) {
  if (selectingSkills.value) submitSkills(tools)
  else submitTools(tools)
}

// 工具和智能体只保存关联 ID，弹窗返回的资源用于补足选项列表尚未包含的新选资源。
const pickedTools = ref<(Partial<ToolItem> & { id: string })[]>([])
const pickedApplications = ref<(Partial<ApplicationDetail> & { id: string })[]>([])

function rememberPicked<T extends { id: string }>(picked: T[], resources: T[]) {
  const resourceIds = new Set(resources.map(({ id }) => id))
  return [...picked.filter(({ id }) => !resourceIds.has(id)), ...cloneDeep(resources)]
}

function submitTools(tools: (Partial<ToolItem> & { id: string })[]) {
  pickedTools.value = rememberPicked(pickedTools.value, tools)
  updateSetting({ tool_ids: tools.map(({ id }) => id) })
}
function submitSkills(tools: (Partial<ToolItem> & { id: string })[]) {
  pickedTools.value = rememberPicked(pickedTools.value, tools)
  updateSetting({ skill_tool_ids: tools.map(({ id }) => id) })
}
function submitApplications(applications: (Partial<ApplicationDetail> & { id: string })[]) {
  pickedApplications.value = rememberPicked(pickedApplications.value, applications)
  updateSetting({ application_ids: applications.map(({ id }) => id) })
}

const loadedMcpOptions = ref<ToolItem[]>([])
const selectedMcpTools = computed(() =>
  props.setting.mcp_tool_ids.map(
    (id) =>
      loadedMcpOptions.value.find((option) => option.id === id) ??
      props.mcpOptions.find((option) => option.id === id) ?? { id, name: '', tool_type: 'MCP' as const },
  ),
)
const mcpCount = computed(() => props.setting.mcp_tool_ids.length + Number(Boolean(props.setting.mcp_servers)))

// 按 ID 从资源选项中回显，找不到时退回本次弹窗返回的资源；均缺失时只保留 ID。
function resolveTool(options: ToolResourceOption[], id: string): Partial<ToolItem> & { id: string } {
  const tool = options.find((option) => option.id === id) ?? pickedTools.value.find((option) => option.id === id)
  return { ...tool, id, icon: tool?.icon, tool_type: tool?.tool_type, name: tool?.name }
}

const selectedTools = computed(() => props.setting.tool_ids.map((id) => resolveTool(props.toolOptions, id)))
const selectedSkills = computed(() => props.setting.skill_tool_ids.map((id) => resolveTool(props.skillOptions, id)))
const selectedApplications = computed(() =>
  props.setting.application_ids.map((id) => {
    const application = props.applicationOptions.find((option) => option.id === id) ?? pickedApplications.value.find((option) => option.id === id)
    return { ...application, id, icon: application?.icon, name: application?.name }
  }),
)

// 知识库直接使用随配置保存的关联信息，缺少详情时显示 ID。
const selectedKnowledge = computed<SkillKnowledge[]>(() => {
  const knowledgeById = new Map(props.setting.skill_knowledge_list.map((knowledge) => [knowledge.id, knowledge]))
  return props.setting.skill_knowledge_ids.map((id) => knowledgeById.get(id) ?? { id })
})
function submitKnowledge(knowledge: SkillKnowledge[]) {
  updateSetting({
    skill_knowledge_ids: knowledge.map(({ id }) => id),
    skill_knowledge_list: knowledge.map(({ id, name, type, embedding_model_id }) => ({ id, name, type, embedding_model_id })),
  })
}
function removeKnowledge(knowledgeId: string) {
  submitKnowledge(selectedKnowledge.value.filter(({ id }) => id !== knowledgeId))
}

// 各分组独立折叠，按新增 ID 判断，替换相同数量的资源时也要展开。
const expandedGroups = reactive({ mcp: false, tools: false, skills: false, applications: false, knowledge: false })

function hasAddedResource(previousIds: string[], nextIds?: string[]) {
  if (!nextIds?.length) return false
  const previous = new Set(previousIds)
  return nextIds.some((id) => !previous.has(id))
}

function updateSetting(changes: Partial<ResourceSetting>) {
  const current = props.setting
  if (hasAddedResource(current.mcp_tool_ids, changes.mcp_tool_ids) || (changes.mcp_servers && changes.mcp_servers !== current.mcp_servers)) {
    expandedGroups.mcp = true
  }
  if (hasAddedResource(current.tool_ids, changes.tool_ids)) expandedGroups.tools = true
  if (hasAddedResource(current.skill_tool_ids, changes.skill_tool_ids)) expandedGroups.skills = true
  if (hasAddedResource(current.application_ids, changes.application_ids)) expandedGroups.applications = true
  if (hasAddedResource(current.skill_knowledge_ids, changes.skill_knowledge_ids)) expandedGroups.knowledge = true
  emit('update', changes)
}

function removeId(field: 'application_ids' | 'mcp_tool_ids' | 'skill_tool_ids' | 'tool_ids', id: string) {
  updateSetting({ [field]: props.setting[field].filter((resourceId) => resourceId !== id) })
}
</script>

<template>
  <div class="space-y-2">
    <!-- MCP -->
    <MkCollapse v-model:expanded="expandedGroups.mcp">
      <template #label>
        <div class="flex-between min-w-0 flex-1">
          <span>
            {{ t('tool.mcp.label') }}
            <span v-if="mcpCount">（{{ mcpCount }}）</span>
          </span>
          <!-- 添加 MCP -->
          <el-button v-if="canAddResources" text type="primary" @click.stop="mcpDialogRef?.open(setting)">
            <MkIcon name="icon_add_outlined" />
          </el-button>
        </div>
      </template>

      <div v-if="mcpCount" class="mt-2 mb-2 space-y-2">
        <template v-for="resource in selectedMcpTools" :key="resource.id">
          <el-card class="small" shadow="never">
            <div class="flex-between">
              <span class="flex-align-center min-w-0 gap-2">
                <ToolIcon :icon="resource.icon" :size="20" class="shrink-0 small" :type="resource.tool_type" />
                <span class="truncate" :title="resource.name || `${t('common.labels.selected')} ${t('tool.mcp.label')}（${resource.id}）`">
                  {{ resource.name || `${t('common.labels.selected')} ${t('tool.mcp.label')}（${resource.id}）` }}
                </span>
              </span>
              <el-button text @click="removeId('mcp_tool_ids', resource.id)"><MkIcon name="icon_close_outlined" /></el-button>
            </div>
          </el-card>
        </template>

        <el-card v-if="setting.mcp_servers" class="small" shadow="never">
          <div class="flex-between">
            <span class="flex-align-center min-w-0 gap-2">
              <ToolIcon :size="20" class="shrink-0 small" type="MCP" />
              <span>{{ t('tool.mcp.customService') }}</span>
            </span>
            <el-button text @click="updateSetting({ mcp_servers: '' })"><MkIcon name="icon_close_outlined" /></el-button>
          </div>
        </el-card>
      </div>
    </MkCollapse>
    <!-- 工具 -->
    <MkCollapse v-model:expanded="expandedGroups.tools">
      <template #label>
        <div class="flex-between min-w-0 flex-1">
          <span>
            {{ t('tool.title') }}
            <span v-if="selectedTools.length">（{{ selectedTools.length }}）</span>
          </span>
          <!-- 添加工具 -->
          <el-button v-if="canAddResources" text type="primary" @click.stop="openToolDialog(false)">
            <MkIcon name="icon_add_outlined" />
          </el-button>
        </div>
      </template>

      <div v-if="selectedTools.length" class="mt-2 mb-2 space-y-2">
        <template v-for="resource in selectedTools" :key="resource.id">
          <el-card class="small" shadow="never">
            <div class="flex-between">
              <span class="flex-align-center min-w-0 gap-2">
                <ToolIcon :icon="resource.icon" :size="20" class="shrink-0 small" :type="resource.tool_type" />
                <span class="truncate" :title="resource.name || `${t('resource.selected')}（${resource.id}）`">
                  {{ resource.name || `${t('resource.selected')}（${resource.id}）` }}
                </span>
              </span>
              <el-button text @click="removeId('tool_ids', resource.id)"><MkIcon name="icon_close_outlined" /></el-button>
            </div>
          </el-card>
        </template>
      </div>
    </MkCollapse>
    <!-- Skills -->
    <MkCollapse v-model:expanded="expandedGroups.skills">
      <template #label>
        <div class="flex-between min-w-0 flex-1">
          <span>
            {{ t('tool.skill.label') }}
            <span v-if="selectedSkills.length">（{{ selectedSkills.length }}）</span>
          </span>
          <!-- 添加 Skills -->
          <el-button v-if="canAddResources" text type="primary" @click.stop="openToolDialog(true)">
            <MkIcon name="icon_add_outlined" />
          </el-button>
        </div>
      </template>

      <div v-if="selectedSkills.length" class="mt-2 mb-2 space-y-2">
        <template v-for="resource in selectedSkills" :key="resource.id">
          <el-card class="small" shadow="never">
            <div class="flex-between">
              <span class="flex-align-center min-w-0 gap-2">
                <ToolIcon :icon="resource.icon" :size="20" class="shrink-0 small" :type="resource.tool_type" />
                <span class="truncate" :title="resource.name || `${t('resource.selected')}（${resource.id}）`">
                  {{ resource.name || `${t('resource.selected')}（${resource.id}）` }}
                </span>
              </span>
              <el-button text @click="removeId('skill_tool_ids', resource.id)"><MkIcon name="icon_close_outlined" /></el-button>
            </div>
          </el-card>
        </template>
      </div>
    </MkCollapse>
    <!-- 智能体 -->
    <MkCollapse v-if="canSelectApplications" v-model:expanded="expandedGroups.applications">
      <template #label>
        <div class="flex-between min-w-0 flex-1">
          <span>
            {{ t('application.title') }}
            <span v-if="selectedApplications.length">（{{ selectedApplications.length }}）</span>
          </span>
          <!-- 添加智能体 -->
          <el-button v-if="canAddResources" text type="primary" @click.stop="applicationDialogRef?.open(selectedApplications)">
            <MkIcon name="icon_add_outlined" />
          </el-button>
        </div>
      </template>

      <div v-if="selectedApplications.length" class="mt-2 mb-2 space-y-2">
        <template v-for="resource in selectedApplications" :key="resource.id">
          <el-card class="small" shadow="never">
            <div class="flex-between">
              <span class="flex-align-center min-w-0 gap-2">
                <ApplicationIcon :icon="resource.icon" :size="20" class="shrink-0 small" />
                <span class="truncate" :title="resource.name || `${t('resource.selected')}（${resource.id}）`">
                  {{ resource.name || `${t('resource.selected')}（${resource.id}）` }}
                </span>
              </span>
              <el-button text @click="removeId('application_ids', resource.id)"><MkIcon name="icon_close_outlined" /></el-button>
            </div>
          </el-card>
        </template>
      </div>
    </MkCollapse>
    <!-- 知识库 -->
    <MkCollapse v-model:expanded="expandedGroups.knowledge">
      <template #label>
        <div class="flex-between min-w-0 flex-1">
          <span>
            {{ t('knowledge.title') }}
            <span v-if="selectedKnowledge.length">（{{ selectedKnowledge.length }}）</span>
          </span>
          <!-- 添加关联知识库 -->
          <el-button v-if="canAddResources" text type="primary" @click.stop="knowledgeDialogRef?.open(selectedKnowledge)">
            <MkIcon name="icon_add_outlined" />
          </el-button>
        </div>
      </template>

      <div v-if="selectedKnowledge.length" class="mt-2 mb-2 space-y-2">
        <template v-for="knowledge in selectedKnowledge" :key="knowledge.id">
          <el-card class="small" shadow="never">
            <div class="flex-between">
              <span class="flex-align-center min-w-0 gap-2">
                <KnowledgeIcon :type="knowledge.type" :size="20" class="shrink-0 small" />
                <span class="truncate" :title="knowledge.name || knowledge.id">{{ knowledge.name || knowledge.id }}</span>
              </span>
              <!-- 移除关联知识库 -->
              <el-button text @click="removeKnowledge(knowledge.id)"><MkIcon name="icon_close_outlined" /></el-button>
            </div>
          </el-card>
        </template>
      </div>
    </MkCollapse>
  </div>

  <SelectToolDialog
    v-if="canAddResources"
    ref="toolDialogRef"
    :title="selectingSkills ? t('tool.skill.label') : undefined"
    :tool-types="selectingSkills ? [TOOL_TYPE.SKILL] : undefined"
    :excluded-ids="excludedToolIds"
    @submit="submitToolDialog"
  />
  <SelectApplicationDialog
    v-if="canAddResources && canSelectApplications"
    ref="applicationDialogRef"
    :excluded-ids="excludedApplicationIds"
    @submit="submitApplications"
  />
  <SelectKnowledgeDialog v-if="canAddResources" ref="knowledgeDialogRef" @submit="submitKnowledge" />
  <McpSettingDialog v-if="canAddResources" ref="mcpDialogRef" @loaded="loadedMcpOptions = $event" @submit="updateSetting" />
</template>
