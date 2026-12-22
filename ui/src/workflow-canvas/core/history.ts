import type { ShallowRef } from 'vue'
import type LogicFlow from '@logicflow/core'

// 节点挂载后还会回填异步配置和实测高度，首次交互或程序化编辑前才记录当前图。
export function useCanvasHistory(lf: ShallowRef<LogicFlow | null | undefined>) {
  function startHistory() {
    const canvas = lf.value
    if (!canvas || canvas.history.stopWatch || canvas.graphModel.editConfigModel.isSilentMode) return
    canvas.history.watch(canvas.graphModel)
  }

  // 在节点和工具栏拦截冒泡之前记录起点，不阻止事件继续传递。
  const historyEvents = {
    onPointerdownCapture: startHistory,
    onKeydownCapture: startHistory,
    onClickCapture: startHistory,
    onBeforeinputCapture: startHistory,
    onPasteCapture: startHistory,
    onDropCapture: startHistory,
  }

  return { historyEvents, startHistory }
}
