<script setup lang="ts">
import { nextTick, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type Dagre from '@/workflow-canvas/plugins/dagre'
import type LogicFlow from '@logicflow/core'
import type { BaseNodeModel } from '@logicflow/core'
import type { SelectionSelect } from '@logicflow/extension'
import { WorkflowNodeType } from '@/workflow-canvas/types'
import { MsgError } from '@/utils/message'

defineOptions({ name: 'WorkflowNodeControl' })

const { t } = useI18n({ useScope: 'global' })

const props = defineProps<{ logicFlow: LogicFlow }>()
type ControlExtensions = { selectionSelect: SelectionSelect; dagre: Dagre }
type LoopLayoutNode = BaseNodeModel & { loopLayout?: () => void | Promise<unknown> }

// 框选与平移只作用于当前画布，保留节点自身的编辑和拖拽。
const selectionMode = ref(false)

function changeCursor(select: boolean) {
  const { selectionSelect } = props.logicFlow.extension as ControlExtensions
  if (select) {
    selectionSelect.setSelectionSense(true, false)
    selectionSelect.openSelectionSelect()
  } else {
    selectionSelect.closeSelectionSelect()
  }
  selectionMode.value = select
  const canvas = props.logicFlow.container.querySelector<HTMLElement>('.lf-drag-able')
  if (canvas) canvas.style.cursor = select ? 'default' : 'grab'
}

// 工具栏与快捷键共用当前画布的撤销和重做记录。
const canUndo = ref(false)
const canRedo = ref(false)

function handleHistory(action: 'undo' | 'redo') {
  const { logicFlow } = props
  logicFlow[action]()
  // 工具栏在画布容器外，操作后恢复焦点以便继续使用快捷键。
  logicFlow.container.focus({ preventScroll: true })
}

// 随画布实例切换，同步缩放、节点和历史状态。
const scale = ref(1)
const minScale = ref(0.2)
const maxScale = ref(16)
const hasNodes = ref(false)
const layoutLoading = ref(false)

watch(
  () => props.logicFlow,
  (logicFlow, _, onCleanup) => {
    const syncCanvasState = () => {
      const transform = logicFlow.graphModel.transformModel
      scale.value = transform.SCALE_X
      minScale.value = transform.MINI_SCALE_SIZE
      maxScale.value = transform.MAX_SCALE_SIZE
      hasNodes.value = logicFlow.graphModel.nodes.length > 0
      canUndo.value = logicFlow.history.undoAble()
      canRedo.value = logicFlow.history.redoAble()
    }
    const events = 'graph:transform,graph:rendered,node:add,node:delete,history:change'
    syncCanvasState()
    changeCursor(false)
    logicFlow.on(events, syncCanvasState)
    onCleanup(() => {
      logicFlow.off(events, syncCanvasState)
      const { selectionSelect } = logicFlow.extension as ControlExtensions
      selectionSelect.closeSelectionSelect()
    })
  },
  { immediate: true, flush: 'post' },
)

function zoomTo(nextScale: number) {
  const { graphModel, container } = props.logicFlow
  const center = graphModel.transformModel.HtmlPointToCanvasPoint([container.clientWidth / 2, container.clientHeight / 2])
  props.logicFlow.zoom(Math.min(maxScale.value, Math.max(minScale.value, nextScale)), center)
}

function zoom(direction: 1 | -1) {
  zoomTo(scale.value + direction * props.logicFlow.graphModel.transformModel.ZOOM_SIZE)
}

function fitView() {
  props.logicFlow.fitView(40, 40)
}

// 与节点视图共用 Vue 响应式代理，批量切换时同步内容显示并保留表单数据。
function setNodesExpanded(expanded: boolean) {
  props.logicFlow.graphModel.nodes.forEach((node) => {
    reactive(node).properties.showNode = expanded
  })
}

async function layout() {
  if (layoutLoading.value || !hasNodes.value) return
  layoutLoading.value = true
  const logicFlow = props.logicFlow
  try {
    await Promise.all(
      logicFlow.graphModel.nodes
        .filter((node) => String(node.type) === WorkflowNodeType.LoopBodyNode)
        .map((node) => (node as LoopLayoutNode).loopLayout?.()),
    )
    await nextTick()
    await (logicFlow.extension as ControlExtensions).dagre.layout()
  } catch {
    MsgError(t('workflow.layout.layoutFailedMessage'))
  } finally {
    layoutLoading.value = false
  }
}
</script>

<template>
  <el-card class="absolute bottom-4 right-4 z-10" shadow="always" style="--el-card-padding: 8px" @pointerdown.stop @wheel.stop>
    <div class="flex-align-center gap-2">
      <!-- 切换为框选节点 -->
      <el-button text :class="{ 'bg-primary/10! text-primary!': selectionMode }" :aria-pressed="selectionMode" @click="changeCursor(true)">
        <MkIcon name="icon_cursor_outlined" :size="18" />
      </el-button>

      <!-- 切换为拖动画布 -->
      <el-button text :class="{ 'bg-primary/10! text-primary!': !selectionMode }" :aria-pressed="!selectionMode" @click="changeCursor(false)">
        <MkIcon name="icon_raisehand_outlined" :size="18" />
      </el-button>

      <el-divider direction="vertical" class="mx-1!" />

      <template v-if="!logicFlow.graphModel.editConfigModel.isSilentMode">
        <MkTooltip :content="t('workflow.layout.undo')" placement="top">
          <!-- 撤销画布操作 -->
          <el-button text :disabled="!canUndo" @click="handleHistory('undo')">
            <MkIcon name="icon_undo_outlined" :size="18" />
          </el-button>
        </MkTooltip>
        <MkTooltip :content="t('workflow.layout.redo')" placement="top">
          <!-- 重做画布操作 -->
          <el-button text :disabled="!canRedo" @click="handleHistory('redo')">
            <MkIcon name="icon_redo_outlined" :size="18" />
          </el-button>
        </MkTooltip>

        <el-divider direction="vertical" class="mx-1!" />
      </template>

      <MkTooltip :content="t('workflow.layout.zoomOut')" placement="top">
        <!-- 缩小画布 -->
        <el-button text @click="zoom(-1)">
          <MkIcon name="icon_zoom-out_outlined" :size="18" />
        </el-button>
      </MkTooltip>

      <MkTooltip :content="t('workflow.layout.zoomIn')" placement="top">
        <!-- 放大画布 -->
        <el-button text @click="zoom(1)">
          <MkIcon name="icon_zoom-in_outlined" :size="18" />
        </el-button>
      </MkTooltip>
      <MkTooltip :content="t('workflow.layout.fitView')" placement="top">
        <!-- 显示全部节点 -->
        <el-button text @click="fitView">
          <MkIcon name="icon_repositioning_outlined" :size="18" />
        </el-button>
      </MkTooltip>

      <el-divider direction="vertical" class="mx-1!" />

      <MkTooltip :content="t('workflow.layout.collapseAll')" placement="top">
        <!-- 收起全部节点 -->
        <el-button text @click="setNodesExpanded(false)">
          <MkIcon name="icon_collapse_outlined" :size="18" />
        </el-button>
      </MkTooltip>
      <MkTooltip :content="t('workflow.layout.expandAll')" placement="top">
        <!-- 展开全部节点 -->
        <el-button text @click="setNodesExpanded(true)">
          <MkIcon name="icon_expand_outlined" :size="18" />
        </el-button>
      </MkTooltip>
      <MkTooltip :content="t('workflow.layout.autoLayout')" placement="top">
        <!-- 自动整理节点位置 -->
        <el-button text @click="layout">
          <MkIcon name="icon_effects_outlined" :size="18" />
        </el-button>
      </MkTooltip>
    </div>
  </el-card>
</template>
