<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ChatContent, Dict } from '@/api/types'
import type { Component } from 'vue'
import ConversationLoading from '@/conversation-panel/components/loading/index.vue'
import { useMessageStreaming } from '../../../message-list'
import CreateFile from '../tool/CreateFile.vue'
import DownloadSkills from '../tool/DownloadSkills.vue'
import Glob from '../tool/Glob.vue'
import Grep from '../tool/Grep.vue'
import ListDir from '../tool/ListDir.vue'
import ListSkills from '../tool/ListSkills.vue'
import Patch from '../tool/Patch.vue'
import ReadFile from '../tool/ReadFile.vue'
import RunSkill from '../tool/RunSkill.vue'
import Terminal from '../tool/Terminal.vue'
import ViewImage from '../tool/ViewImage.vue'
import ToolItem from './components/ToolItem.vue'

const { t } = useI18n({ useScope: 'global' })

defineOptions({ name: 'ConversationGroupToolContent' })

const props = defineProps<{ content: ChatContent }>()

// 相邻工具由 content-list 聚合，分组内按工具名选择专用展示。
const toolItems = computed(() => props.content.children ?? [])
const isFailedTool = (toolItem: ChatContent) => toolItem.status === 'FAIL' || toolItem.status === 'FAILURE'
const failedToolCount = computed(() => toolItems.value.filter(isFailedTool).length)

// 工具名（小写）→ 专用渲染器；新增工具时与 tool/index.vue 同步
const toolRenderers: Dict<Component> = {
  run_command: Terminal,
  apply_patch: Patch,
  read_file: ReadFile,
  list_dir: ListDir,
  grep: Grep,
  glob: Glob,
  create_file: CreateFile,
  list_skills: ListSkills,
  download_skills: DownloadSkills,
  run_skill: RunSkill,
  view_image: ViewImage,
}

function resolveToolRenderer(toolName: unknown): Component | undefined {
  return toolRenderers[String(toolName || '').toLowerCase()]
}

// 组内专用渲染器的展开状态：默认收起（执行中也是），手动切换后以手动为准
const manualToolExpanded = ref<Dict<boolean>>({})

function toolKey(toolItem: ChatContent, index: number) {
  return String(toolItem.id ?? index)
}

function isToolExpanded(toolItem: ChatContent, index: number) {
  return manualToolExpanded.value[toolKey(toolItem, index)] ?? false
}

function toggleTool(toolItem: ChatContent, index: number) {
  manualToolExpanded.value[toolKey(toolItem, index)] = !isToolExpanded(toolItem, index)
}

// 汇总执行状态；分组默认收起，手动切换后以手动为准。
const streaming = useMessageStreaming()
const groupStatus = computed(() => {
  const childStatuses = toolItems.value.map((toolItem) => toolItem.status)
  // 所属回答结束后不再显示运行中，避免状态未回写时一直转圈
  if (streaming.value && childStatuses.includes('RUNNING')) return 'running'
  if (childStatuses.some((childStatus) => childStatus === 'FAIL' || childStatus === 'FAILURE')) return 'error'
  return childStatuses.length ? 'success' : ''
})

// 工具较多时只展示首尾各 3 个，中间折叠为一行；隐藏不足 2 个时全部展示
const PREVIEW_TOOL_COUNT = 3
const MIN_HIDDEN_TOOL_COUNT = 2
const showMiddleTools = ref(false)

// 分组收起时同步恢复中间折叠，再次展开时仍是首尾预览
const groupExpanded = ref(false)
const isExpanded = computed({
  get: () => groupExpanded.value,
  set: (expanded: boolean) => {
    groupExpanded.value = expanded
    if (!expanded) showMiddleTools.value = false
  },
})

type ToolRow = { kind: 'tool'; toolItem: ChatContent; index: number } | { kind: 'middleToggle'; count: number; failedCount: number }

// 切换行固定在前 3 个之后，展开的中间工具排在它下方，展开与收起在同一位置
const toolRows = computed<ToolRow[]>(() => {
  const allToolRows: ToolRow[] = toolItems.value.map((toolItem, index) => ({ kind: 'tool', toolItem, index }))
  const middleCount = toolItems.value.length - PREVIEW_TOOL_COUNT * 2
  if (middleCount < MIN_HIDDEN_TOOL_COUNT) return allToolRows
  const middleToolItems = toolItems.value.slice(PREVIEW_TOOL_COUNT, -PREVIEW_TOOL_COUNT)
  return [
    ...allToolRows.slice(0, PREVIEW_TOOL_COUNT),
    { kind: 'middleToggle', count: middleCount, failedCount: middleToolItems.filter(isFailedTool).length },
    ...(showMiddleTools.value ? allToolRows.slice(PREVIEW_TOOL_COUNT, -PREVIEW_TOOL_COUNT) : []),
    ...allToolRows.slice(-PREVIEW_TOOL_COUNT),
  ]
})
</script>

<template>
  <!-- 展开或收起分组工具 -->
  <MkCollapse
    class="mb-2 w-full"
    v-model:expanded="isExpanded"
    indicator-position="after"
    trigger-class="group text-N500! mb-2 w-fit max-w-full hover:text-N900!"
  >
    <template #indicator="{ expanded }">
      <MkIcon
        name="icon_right_outlined"
        :size="12"
        class="transition-transform text-N500! group-hover:text-N900!"
        :class="{ 'rotate-90': expanded }"
      />
    </template>
    <template #label>
      <ConversationLoading v-if="groupStatus === 'running'" class="shrink-0" :size="16" />
      <span>{{ t('chat.message.toolsCalled', { count: toolItems.length }, toolItems.length) }}</span>
      <span v-if="failedToolCount">
        （
        <span class="text-danger">{{ t('chat.message.failedToolCount', { count: failedToolCount }, failedToolCount) }}</span>
        ）
      </span>
    </template>

    <div v-show="toolItems.length" class="bg-white border rounded-xl">
      <template v-for="(toolRow, rowIndex) in toolRows" :key="toolRow.kind === 'tool' ? toolKey(toolRow.toolItem, toolRow.index) : 'middleToggle'">
        <div v-if="toolRow.kind === 'tool'" class="px-4 pt-3 pb-1" :class="rowIndex !== 0 ? 'border-t' : ''">
          <div v-if="resolveToolRenderer(toolRow.toolItem.name)" :class="{ 'pb-2': isToolExpanded(toolRow.toolItem, toolRow.index) }">
            <component
              :is="resolveToolRenderer(toolRow.toolItem.name)"
              :content="toolRow.toolItem"
              :loading="streaming && toolRow.toolItem.status === 'RUNNING'"
              :expanded="isToolExpanded(toolRow.toolItem, toolRow.index)"
              @update:expanded="manualToolExpanded[toolKey(toolRow.toolItem, toolRow.index)] = $event"
              @toggle="toggleTool(toolRow.toolItem, toolRow.index)"
            />
          </div>
          <ToolItem v-else :tool-item="toolRow.toolItem" />
        </div>
        <!-- 展开或收起中间的工具 -->
        <div
          v-else
          class="flex-align-center gap-2 border-t px-4 py-2 cursor-pointer text-N500 hover:text-N900"
          @click="showMiddleTools = !showMiddleTools"
        >
          <MkIcon :name="showMiddleTools ? 'icon_up_outlined' : 'icon_more_outlined'" :size="16" />
          <span>
            {{
              showMiddleTools
                ? t('chat.message.hideMiddleTools', { count: toolRow.count }, toolRow.count)
                : t('chat.message.showMiddleTools', { count: toolRow.count }, toolRow.count)
            }}
          </span>
          <span v-if="!showMiddleTools && toolRow.failedCount">
            （
            <span class="text-danger">
              {{ t('chat.message.failedToolCount', { count: toolRow.failedCount }, toolRow.failedCount) }}
            </span>
            ）
          </span>
        </div>
      </template>
    </div>
  </MkCollapse>
</template>
