<script setup lang="ts">
import { inject, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, useTemplateRef } from 'vue'
import LogicFlow from '@logicflow/core'
import { SelectionSelect } from '@logicflow/extension'
import { cloneDeep } from 'lodash'
import type { DefaultModelSettingPayload } from '@/api/types'
import type { ResourceScope } from '@/router/admin/types'
import type { WorkflowNodeModel } from '@/workflow-canvas/core/workflow-node'
import type { ShapeItem } from '@/workflow-canvas/types'
import type { GraphModel } from '@logicflow/core'
import AppEdge from '@/workflow-canvas/core/edge/index'
import LoopEdge from '@/workflow-canvas/core/edge/loop-edge'
import { useCanvasHistory } from '@/workflow-canvas/core/history'
import { initDefaultShortcut } from '@/workflow-canvas/core/shortcut'
import { disconnectAll, disconnectByFlow, getTeleport } from '@/workflow-canvas/core/teleport'
import { validateWorkflow } from '@/workflow-canvas/core/validate'
import Dagre from '@/workflow-canvas/plugins/dagre'
import { clearWorkflowStoreCache } from '@/workflow-canvas/store'
import { WorkflowMode, WorkflowNodeType } from '@/workflow-canvas/types'
import NodeAdd from './component/NodeAdd.vue'
import NodeControl from './component/NodeControl.vue'
import NodeSearch from './component/NodeSearch.vue'
defineOptions({ name: 'WorkflowCanvas' })

type CanvasWorkflowNodeModel = WorkflowNodeModel & { set_loop_body?: () => void }
const resourceScope = inject<ResourceScope>('resourceScope', 'workspace')
const isReadOnly = resourceScope === 'workspace-shared'
const props = withDefaults(
  defineProps<{
    data?: LogicFlow.GraphConfigData | null
    defaultModelSettings?: DefaultModelSettingPayload
    loopWorkflowMode?: WorkflowMode
    workflowMode?: WorkflowMode
  }>(),
  {
    data: null,
    loopWorkflowMode: WorkflowMode.ApplicationLoop,
    workflowMode: WorkflowMode.Application,
  },
)

const nodeModules = import.meta.glob<{ default: LogicFlow.RegisterConfig }>('./nodes/**/index.ts', { eager: true })

const TeleportContainer = getTeleport()
const lf = shallowRef<LogicFlow>()
const { historyEvents, startHistory } = useCanvasHistory(lf)
const containerRef = useTemplateRef<HTMLDivElement>('containerRef')
const flowId = ref('')

let fitViewTimer: ReturnType<typeof setTimeout> | undefined

// 销毁当前实例并清理其节点 Teleport，避免同 id 节点复用旧视图和旧 model。
function destroyLogicFlow() {
  if (fitViewTimer) clearTimeout(fitViewTimer)
  fitViewTimer = undefined
  const currentLogicFlow = lf.value
  if (!currentLogicFlow) return
  const currentFlowId = currentLogicFlow.graphModel.flowId ?? ''
  currentLogicFlow.destroy()
  if (currentFlowId) disconnectByFlow(currentFlowId)
}

function renderGraphData(data: LogicFlow.GraphConfigData = props.data ?? {}) {
  const container = containerRef.value
  if (!container) return

  destroyLogicFlow()
  lf.value = new LogicFlow({
    plugins: [Dagre, SelectionSelect],
    textEdit: false,
    adjustEdge: false,
    adjustEdgeStartAndEnd: false,
    adjustNodePosition: true,
    background: { background: '#f5f6f7' },
    grid: { size: 20, type: 'dot', config: { color: '#DEE0E3', thickness: 1 } },
    history: false,
    keyboard: { enabled: true },
    isSilentMode: isReadOnly,
    container,
  })

  lf.value.setTheme({
    bezier: { stroke: '#afafaf', strokeWidth: 1 },
    edgeOutline: {
      stroke: 'var(--mk-N300)',
      strokeWidth: 1.5,
      strokeDasharray: '4,4', // 虚线长度和间隔
      hover: { stroke: 'var(--mk-primary)' },
    },
  })
  lf.value.on('graph:rendered', () => {
    flowId.value = lf.value?.graphModel.flowId ?? ''
  })
  lf.value.on('node:delete', () => {
    // 节点搜索组件迁入后在这里触发重新搜索。
  })

  initDefaultShortcut(lf.value, lf.value.graphModel)
  // 节点按需读取页面传入的已保存配置，保持与保存响应一致。
  lf.value.graphModel.getDefaultModelSettings = () => props.defaultModelSettings
  lf.value.batchRegister([...Object.values(nodeModules).map(({ default: node }) => node), AppEdge, LoopEdge])
  lf.value.setDefaultEdgeType('app-edge')
  lf.value.render(data ? data : {})

  lf.value.graphModel.get_provide = (model: LogicFlow.NodeData | null, graph: GraphModel | null) => ({
    getModel: () => model,
    getGraph: () => graph,
    resourceScope: resourceScope,
    workflowMode: props.workflowMode,
    loopWorkflowMode: props.loopWorkflowMode,
  })
  lf.value.graphModel.eventCenter.on('delete_edge', (edgeIds: string[]) => {
    edgeIds.forEach((edgeId) => lf.value?.deleteEdge(edgeId))
  })
  lf.value.graphModel.eventCenter.on('anchor:drop', (event) => {
    const nodeModel = event.nodeModel as unknown as WorkflowNodeModel
    nodeModel.clearNextNodeField(false)
  })

  fitViewTimer = setTimeout(fitInitialView, 500)
}

function fitInitialView() {
  const logicFlow = lf.value
  if (!logicFlow) return

  if (logicFlow.graphModel.nodes.length <= 1) {
    logicFlow.translateCenter()
    return
  }

  logicFlow.fitView()
  // 为紧凑的工作流留出画布空间，调整比例后重新居中。
  const initialMaxScale = 0.9
  if (logicFlow.getTransform().SCALE_X > initialMaxScale) {
    logicFlow.zoom(initialMaxScale)
    logicFlow.translateCenter()
  }
}

function getGraphData(): LogicFlow.GraphData | undefined {
  if (!lf.value) return

  const graphData = lf.value.getGraphData() as LogicFlow.GraphData
  graphData.nodes.forEach((node) => {
    if (node.type === WorkflowNodeType.LoopBodyNode) {
      const node_model = lf.value?.getNodeModelById(node.id)
      const workflowNodeModel = node_model as CanvasWorkflowNodeModel | undefined
      workflowNodeModel?.setLoopBody?.()
    }
  })

  const normalizedGraphData = lf.value.getGraphData() as LogicFlow.GraphData
  return {
    nodes: normalizedGraphData.nodes.filter((node) => node.type !== WorkflowNodeType.LoopBodyNode),
    edges: graphData.edges.filter((edge) => edge.type !== 'loop-edge'),
  }
}

// 整图替换（加载、版本预览/恢复）需重建实例：LogicFlow 按节点 id 复用视图，节点 Vue 组件不会感知新 model。
function render(data: LogicFlow.GraphConfigData) {
  renderGraphData(data)
}

function validate() {
  if (!lf.value) return Promise.resolve()
  return validateWorkflow(lf.value)
}

function onmousedown(shapeItem: ShapeItem, event?: PointerEvent) {
  if (!lf.value) return
  startHistory()

  if (shapeItem.type) {
    lf.value.dnd.startDrag({ type: shapeItem.type, properties: cloneDeep(shapeItem.properties ?? {}) })

    if (event) {
      const containerRect = lf.value.container.getBoundingClientRect()
      const isInsideCanvas =
        event.clientX >= containerRect.left &&
        event.clientX <= containerRect.right &&
        event.clientY >= containerRect.top &&
        event.clientY <= containerRect.bottom

      if (isInsideCanvas) lf.value.dnd.dragEnter(event)
    }
  }
  shapeItem.callback?.(lf.value)
}

function addNode(shapeItem: ShapeItem) {
  if (!lf.value) return
  startHistory()
  lf.value.clearSelectElements()
  const containerRect = lf.value.container.getBoundingClientRect()
  const { canvasOverlayPosition } = lf.value.getPointByClient(
    containerRect.left + containerRect.width / 2,
    containerRect.top + containerRect.height / 2,
  )
  const newNode = lf.value.graphModel.addNode({
    type: shapeItem.type as string,
    properties: cloneDeep(shapeItem.properties ?? {}),
    x: canvasOverlayPosition.x,
    y: canvasOverlayPosition.y,
  })
  newNode.isSelected = true
  newNode.isHovered = true
  lf.value.toFront(newNode.id)
}

function clearGraphData() {
  startHistory()
  lf.value?.clearData()
}

function fitView() {
  nextTick(fitInitialView)
}

onMounted(() => renderGraphData())
onBeforeUnmount(() => {
  destroyLogicFlow()
  disconnectAll()
  // 退出画布时释放资源查询缓存
  clearWorkflowStoreCache()
})

function getLogicFlow() {
  startHistory()
  return lf.value
}

defineExpose({ onmousedown, validate, getGraphData, addNode, clearGraphData, renderGraphData, render, fitView, getLogicFlow })
</script>

<template>
  <div class="relative h-full w-full" v-bind="historyEvents">
    <div id="graph" ref="containerRef" class="h-full w-full" />
    <!-- 辅助工具栏 -->
    <TeleportContainer :flow-id="flowId" />
    <NodeControl v-if="lf" :logic-flow="lf" />
    <div class="absolute left-4 top-4 z-10">
      <el-card shadow="always" style="--el-card-padding: 8px">
        <NodeAdd v-if="lf && !isReadOnly" :workflow-mode="workflowMode" @dragstart="onmousedown" @select="addNode" class="mb-2" />
        <NodeSearch v-if="lf" :logic-flow="lf" />
      </el-card>
    </div>
  </div>
</template>

<style lang="scss">
@use './style.scss';
</style>
