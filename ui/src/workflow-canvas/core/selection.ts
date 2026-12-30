import { shallowRef, toRaw } from 'vue'
import type LogicFlow from '@logicflow/core'
import type { GraphModel } from '@logicflow/core'
import type { SelectionSelect } from '@logicflow/extension'
import type { ShallowRef } from 'vue'

const selectionModes = new WeakMap<GraphModel, ShallowRef<boolean>>()

// 按主画布共享框选状态；节点内拿到的 graphModel 是响应式代理，统一转为原始对象作为键。
export function useSelectionMode(graphModel: GraphModel) {
  const rawGraphModel = toRaw(graphModel)
  let selectionMode = selectionModes.get(rawGraphModel)
  if (!selectionMode) {
    selectionMode = shallowRef(false)
    selectionModes.set(rawGraphModel, selectionMode)
  }
  return selectionMode
}

// 切换单个画布的框选插件与光标。
export function applySelectionMode(logicFlow: LogicFlow, enabled: boolean) {
  const { selectionSelect } = logicFlow.extension as { selectionSelect: SelectionSelect }
  if (enabled) {
    selectionSelect.setSelectionSense(true, false)
    selectionSelect.openSelectionSelect()
  } else {
    selectionSelect.closeSelectionSelect()
  }
  const canvas = logicFlow.container.querySelector<HTMLElement>('.lf-drag-able')
  if (canvas) canvas.style.cursor = enabled ? 'default' : 'grab'
}
