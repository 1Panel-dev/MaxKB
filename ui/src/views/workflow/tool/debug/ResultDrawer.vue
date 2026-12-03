<script setup lang="ts">
import { computed, onBeforeUnmount, provide, ref } from 'vue'
import { cloneDeep } from 'lodash'
import { v7 as uuidv7 } from 'uuid'
import { useI18n } from 'vue-i18n'
import type { ToolExecutionRecordDetail } from '@/api/types'
import type { SendMessageOptions } from '@/conversation-panel/core/types'
import WorkflowApi from '@/api/admin/workspace/tool/workflow'
import ContentList from '@/conversation-panel/components/content-list/index.vue'
import { MESSAGE_STREAMING_KEY, SEND_MESSAGE_KEY } from '@/conversation-panel/components/message-list/index'
import { aggregators } from '@/conversation-panel/core/aggregators'
import { ConversationStream } from '@/conversation-panel/core/stream'
import { VIEW_KEY, VIEW_TYPE } from '@/conversation-panel/view'
import ExecutionDetailContent from '@/workflow-canvas/execution-details/index.vue'
import { WorkflowMode } from '@/workflow-canvas/types'
import { MsgError } from '@/utils/message'

defineOptions({ name: 'ToolWorkflowDebugResultDrawer' })
const { t } = useI18n({ useScope: 'global' })
interface DebugBlock {
  id: string
  type: string
  content?: string
  [key: string]: unknown
}
interface DebugChunk {
  chat_record_id?: string
  content?: DebugBlock[]
}
const props = defineProps<{ toolId: string; api?: typeof WorkflowApi }>()
const running = defineModel<boolean>('running', { default: false })
const visible = ref(false)
const activeTab = ref('output')
const blocks = ref<DebugBlock[]>([])
const record = ref<ToolExecutionRecordDetail>()
const errorMessage = ref('')
let inputParameters: Record<string, unknown> = {}
let recordId = ''
let stream: ConversationStream | undefined
const executionDetails = computed(() => Object.values(record.value?.meta?.details ?? {}))
const output = computed(() => JSON.stringify(record.value?.meta?.output ?? {}, null, 2))

function receiveChunk(chunk: DebugChunk) {
  if (chunk.chat_record_id) recordId = chunk.chat_record_id
  for (const block of chunk.content ?? []) {
    const index = blocks.value.findIndex((entry) => entry.id === block.id)
    const previous = index < 0 ? {} : blocks.value[index]
    const merged = aggregators[block.type]?.(previous, block) ?? { ...previous, ...block }
    if (index < 0) blocks.value.push(merged)
    else blocks.value[index] = merged
  }
}

/* 流结束后查询记录；关闭只中断前端读取，不声明已取消服务端任务。 */
async function execute(extra: Record<string, unknown> = {}) {
  if (running.value) return
  running.value = true
  errorMessage.value = ''
  record.value = undefined
  try {
    const response = await (props.api ?? WorkflowApi).postToolWorkflowDebug(props.toolId, { ...inputParameters, ...extra, chat_record_id: recordId })
    if (!visible.value) {
      await response.body?.cancel()
      return
    }
    if (!response.ok || !response.headers.get('content-type')?.includes('text/event-stream')) {
      const result = await response.json().catch(() => null)
      throw new Error(result?.message || t('tool.debug.requestFailedMessage', { status: response.status }))
    }
    if (!response.body) throw new Error(t('tool.debug.noResponseMessage'))
    let streamError: unknown
    stream = new ConversationStream(response, receiveChunk, (error?: unknown) => {
      console.log(error)
      if (error) streamError = error
      running.value = false
    })
    await stream.start()
    if (!visible.value) return
    if (streamError) throw streamError
    const result = await (props.api ?? WorkflowApi).getToolExecutionRecordDetail(props.toolId, recordId)
    if (visible.value) record.value = result
  } catch (error) {
    if (visible.value) {
      errorMessage.value = error instanceof Error ? error.message : t('tool.debug.failedMessage')
      MsgError(errorMessage.value)
    }
  } finally {
    stream = undefined
  }
}

// 表单节点沿用同一条执行记录续跑，复用对话面板的 sendMessage 协议；工具调试不支持发起新问题。
function resume(options: SendMessageOptions) {
  if (options.newQuestion) return
  return execute({ form_data: options.formData, chat_record_id: options.chatRecordId, chunk_id: options.chunkId, position: options.position })
}
// 执行中或抽屉已关闭时不可续跑，表单随之禁用。
provide(
  SEND_MESSAGE_KEY,
  computed(() => (running.value || !visible.value ? null : resume)),
)

function open(parameters: Record<string, unknown>) {
  if (running.value) return
  blocks.value = []
  record.value = undefined
  inputParameters = cloneDeep(parameters)
  recordId = uuidv7()
  activeTab.value = 'output'
  visible.value = true
  return execute()
}

function close() {
  visible.value = false
  stream?.cancel()
}
provide(VIEW_KEY, VIEW_TYPE.CHAT)
// 执行期间显示工具、分组的运行中状态
provide(MESSAGE_STREAMING_KEY, running)
onBeforeUnmount(close)
defineExpose({ open, close })
</script>

<template>
  <MkDrawer v-model="visible" :title="t('tool.debug.debugResultTitle')" class="mk-drawer-with-tabs" contentClass="pt-0" :modal="false" @close="close">
    <template #header>
      <div class="-ml-2 flex-align-center">
        <!-- 返回输入参数 -->
        <el-button class="mr-1" text @click="visible = false">
          <MkIcon name="icon_arrow-left_outlined" :size="20" />
        </el-button>
        <h4>{{ t('tool.debug.debugResultTitle') }}</h4>
      </div>
    </template>
    <el-tabs v-model="activeTab">
      <el-tab-pane :label="t('execution.details.output')" name="output">
        <h4 class="mk-title-decoration mb-4 mt-6">{{ t('workflow.reply.content.label') }}</h4>

        <el-card class="small" shadow="never">
          <ContentList :content-list="blocks" />
          <div v-if="running" class="mk-dotting">{{ t('tool.debug.answering') }}</div>
        </el-card>

        <template v-if="record">
          <h4 class="mk-title-decoration my-4">{{ t('execution.details.outputParams') }}</h4>
          <el-alert
            :title="record.state === 'SUCCESS' ? t('tool.debug.runSuccess') : t('tool.debug.runFailed')"
            :type="record.state === 'SUCCESS' ? 'success' : 'error'"
            :closable="false"
            show-icon
            class="mb-4"
          />
          <p class="my-4">{{ t('execution.details.output') }}</p>
          <el-card class="small whitespace-pre-wrap" shadow="never" :class="{ 'border-danger': record.state !== 'SUCCESS' }">
            {{ output }}
          </el-card>
        </template>
      </el-tab-pane>
      <el-tab-pane :label="t('execution.details.title')" name="details">
        <ExecutionDetailContent class="mt-6" :detail="executionDetails" :workflow-mode="WorkflowMode.Tool"></ExecutionDetailContent>
      </el-tab-pane>
    </el-tabs>
  </MkDrawer>
</template>
