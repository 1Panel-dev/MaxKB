import { computed, inject, ref, toValue, watch } from 'vue'
import type { ChatRecordMeta } from '../core/types'
import type { PreviewFile } from './file-preview/index'
import type { ChatParagraphSource } from '@/api/types'
import type { InjectionKey, MaybeRefOrGetter, Ref } from 'vue'
import { createExecutionDetailStore } from './execution-detail/index'
import { createFilePreviewStore } from './file-preview/index'
import { createKnowledgeSourceStore } from './knowledge-source/index'

/** 右侧栏面板：执行详情、知识来源与文件预览共用同一位置，后打开的替换当前面板。 */
export const RIGHT_SIDEBAR_PANEL = {
  EXECUTION_DETAIL: 'EXECUTION_DETAIL',
  KNOWLEDGE_SOURCE: 'KNOWLEDGE_SOURCE',
  FILE_PREVIEW: 'FILE_PREVIEW',
} as const

export type RightSidebarPanel = (typeof RIGHT_SIDEBAR_PANEL)[keyof typeof RIGHT_SIDEBAR_PANEL]

/**
 * 右侧栏宽度：执行详情、知识来源固定 420px；文件预览默认取对话区一半（420px–960px），可拖动调整并记住。
 * 拖动后的宽度至少 420px，并为对话区保留至少 360px；窗口变窄时按当前上限显示，不改写记住的宽度。cqw 以对话布局宽度为基准。
 */
const RIGHT_SIDEBAR_WIDTH = 420
const FILE_PREVIEW_DEFAULT_WIDTH = 'clamp(420px, 50cqw, 960px)'
const FILE_PREVIEW_MIN_WIDTH = 420
const CONVERSATION_MIN_WIDTH = 360
const FILE_PREVIEW_WIDTH_STORAGE_KEY = 'conversation-file-preview-width'

// 读取记住的文件预览宽度；嵌入页禁用存储等读取失败时按未调整处理
function readFilePreviewWidth(): number | null {
  try {
    const width = Number(localStorage.getItem(FILE_PREVIEW_WIDTH_STORAGE_KEY))
    return width >= FILE_PREVIEW_MIN_WIDTH ? width : null
  } catch {
    return null
  }
}

function writeFilePreviewWidth(width: number | null) {
  try {
    if (width == null) localStorage.removeItem(FILE_PREVIEW_WIDTH_STORAGE_KEY)
    else localStorage.setItem(FILE_PREVIEW_WIDTH_STORAGE_KEY, String(width))
  } catch {
    // 存储不可用时只在本次页面内生效
  }
}

/**
 * 右侧栏 store：当前面板与右侧开合，组合各面板自己的 store。
 * 由 view 创建并 provide；消息底部点击「执行详情」「知识来源」、回答中点击可预览文件时写入对应面板数据并打开右侧。
 */
export function createRightSidebarStore() {
  const panel = ref<RightSidebarPanel>(RIGHT_SIDEBAR_PANEL.EXECUTION_DETAIL)
  const rightSideOpen = ref(false)
  const executionDetail = createExecutionDetailStore()
  const knowledgeSource = createKnowledgeSourceStore()
  const filePreview = createFilePreviewStore()
  const filePreviewWidth = ref(readFilePreviewWidth())
  /** 只有文件预览可拖动调整宽度 */
  const rightResizable = computed(() => panel.value === RIGHT_SIDEBAR_PANEL.FILE_PREVIEW)
  const rightWidth = computed(() => {
    if (!rightResizable.value) return RIGHT_SIDEBAR_WIDTH
    if (filePreviewWidth.value == null) return FILE_PREVIEW_DEFAULT_WIDTH
    return `clamp(${FILE_PREVIEW_MIN_WIDTH}px, ${filePreviewWidth.value}px, calc(100cqw - ${CONVERSATION_MIN_WIDTH}px))`
  })

  // 拖动调整文件预览宽度，按当前布局宽度限定范围后记住
  const resizeRight = (width: number, layoutWidth: number) => {
    if (!rightResizable.value) return
    const maxWidth = Math.max(FILE_PREVIEW_MIN_WIDTH, layoutWidth - CONVERSATION_MIN_WIDTH)
    filePreviewWidth.value = Math.round(Math.min(Math.max(width, FILE_PREVIEW_MIN_WIDTH), maxWidth))
    writeFilePreviewWidth(filePreviewWidth.value)
  }

  // 恢复文件预览默认宽度
  const resetRightWidth = () => {
    filePreviewWidth.value = null
    writeFilePreviewWidth(null)
  }

  const openPanel = (target: RightSidebarPanel) => {
    panel.value = target
    rightSideOpen.value = true
  }

  // 展示执行详情
  const showExecutionDetail = (details: ChatRecordMeta['executionDetails']) => {
    executionDetail.setExecutionDetails(details)
    openPanel(RIGHT_SIDEBAR_PANEL.EXECUTION_DETAIL)
  }

  // 展示回答引用的知识来源分段
  const showKnowledgeSource = (paragraphs: ChatParagraphSource[]) => {
    knowledgeSource.setParagraphs(paragraphs)
    openPanel(RIGHT_SIDEBAR_PANEL.KNOWLEDGE_SOURCE)
  }

  // 预览回答中的文件，支持的格式见 file-preview/index.ts
  const showFilePreview = (file: PreviewFile) => {
    filePreview.setPreviewFile(file)
    openPanel(RIGHT_SIDEBAR_PANEL.FILE_PREVIEW)
  }

  return {
    panel,
    rightSideOpen,
    rightWidth,
    rightResizable,
    resizeRight,
    resetRightWidth,
    executionDetail,
    knowledgeSource,
    filePreview,
    showExecutionDetail,
    showKnowledgeSource,
    showFilePreview,
    closeRightSide: () => (rightSideOpen.value = false),
  }
}

export type RightSidebarStore = ReturnType<typeof createRightSidebarStore>

/**
 * 挤压态下文件预览与左侧栏互相让位，避免对话区被两侧挤窄：
 * 打开文件预览时收起左侧栏，预览关闭或切到其他面板后恢复由预览收起的左侧栏；预览中展开左侧栏则关闭预览。
 * 抽屉态两侧都覆盖在对话区上，不处理。
 */
export function bindFilePreviewLeftSide(rightSidebar: RightSidebarStore, leftSideOpen: Ref<boolean>, pushMode: MaybeRefOrGetter<boolean>) {
  const previewOpen = computed(() => rightSidebar.rightSideOpen.value && rightSidebar.panel.value === RIGHT_SIDEBAR_PANEL.FILE_PREVIEW)
  let collapsedByPreview = false

  watch(previewOpen, (open) => {
    if (!toValue(pushMode)) {
      collapsedByPreview = false
      return
    }
    if (open && leftSideOpen.value) {
      collapsedByPreview = true
      leftSideOpen.value = false
    } else if (!open && collapsedByPreview) {
      collapsedByPreview = false
      leftSideOpen.value = true
    }
  })
  watch(leftSideOpen, (open) => {
    if (!open || !previewOpen.value || !toValue(pushMode)) return
    collapsedByPreview = false
    rightSidebar.closeRightSide()
  })
}

export const RIGHT_SIDEBAR_KEY: InjectionKey<RightSidebarStore> = Symbol('right-sidebar')

export function useRightSidebarStore(): RightSidebarStore {
  const store = inject(RIGHT_SIDEBAR_KEY)
  if (!store) throw new Error('useRightSidebarStore 必须在 ConversationView 内使用')
  return store
}

/** 不在对话视图内（如工作流执行详情）时返回 null，由调用方降级处理。 */
export function useRightSidebarStoreOptional(): RightSidebarStore | null {
  return inject(RIGHT_SIDEBAR_KEY, null)
}
