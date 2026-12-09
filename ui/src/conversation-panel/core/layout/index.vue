<script setup lang="ts">
import { computed, ref, useSlots, useTemplateRef } from 'vue'
import type { SidePanelMode } from './types'

const props = withDefaults(
  defineProps<{
    leftOpen: boolean
    rightOpen: boolean
    leftMode?: SidePanelMode
    rightMode?: SidePanelMode
    leftWidth?: number
    /** 数字按 px；字符串为 CSS 宽度，可用 cqw 按主区（对话区 + 右侧栏）宽度取比例 */
    rightWidth?: number | string
    /** 挤压态右侧栏可拖动左边缘调整宽度，宽度由外层按 right-resize 更新 */
    rightResizable?: boolean
    rightDrawerTarget?: HTMLElement
  }>(),
  {
    leftMode: 'push',
    rightMode: 'push',
    leftWidth: 280,
    rightWidth: 420,
  },
)

const emit = defineEmits<{
  'mask-click': []
  /** 拖动中的右侧栏宽度与主区宽度（px），由外层限定范围 */
  'right-resize': [width: number, mainWidth: number]
  'right-resize-reset': []
}>()

const slots = useSlots()
const hasRight = computed(() => !!slots.right)
const teleportRightDrawer = computed(() => props.rightMode === 'drawer' && !!props.rightDrawerTarget)

const rightWidthStyle = computed(() => (typeof props.rightWidth === 'number' ? `${props.rightWidth}px` : props.rightWidth))

const showMask = computed(() => (props.leftMode === 'drawer' && props.leftOpen) || (props.rightMode === 'drawer' && props.rightOpen))

// 主区（对话区 + 右侧栏）作为尺寸容器，右侧栏的 cqw 与拖动范围不含挤压态左侧栏
const mainAreaRef = useTemplateRef<HTMLElement>('mainAreaRef')
const showRightResizeHandle = computed(() => props.rightResizable && props.rightMode === 'push' && props.rightOpen)
const rightResizing = ref(false)

// 按住拖拽条开始调整宽度；捕获指针，划过 iframe 时也能持续收到移动事件
const startRightResize = (event: PointerEvent) => {
  if (event.button !== 0) return
  event.preventDefault()
  ;(event.currentTarget as HTMLElement).setPointerCapture(event.pointerId)
  rightResizing.value = true
}

// 宽度取主区右边缘到指针的距离，不累计位移，拖出范围再拖回也不会错位
const moveRightResize = (event: PointerEvent) => {
  if (!rightResizing.value || !mainAreaRef.value) return
  const rect = mainAreaRef.value.getBoundingClientRect()
  emit('right-resize', Math.round(rect.right - event.clientX), rect.width)
}

const endRightResize = () => (rightResizing.value = false)
</script>

<template>
  <!-- 布局壳(纯展示):左/主/右三区 + 挤压/抽屉 + 遮罩。状态由外层传入,自身不含业务。 -->
  <div class="relative flex h-full w-full overflow-hidden" :class="{ 'select-none': rightResizing }">
    <aside
      class="mk-conversation-side-panel left shrink-0 overflow-hidden"
      :class="[leftMode, { open: leftOpen }]"
      :style="{ '--mk-chat-sidebar-width': leftWidth + 'px' }"
    >
      <div class="mk-conversation-side-panel__inner"><slot name="left" /></div>
    </aside>

    <div ref="mainAreaRef" class="@container flex min-w-0 flex-1">
      <slot name="main" />

      <Teleport :to="props.rightDrawerTarget || 'body'" :disabled="!teleportRightDrawer">
        <aside
          v-if="hasRight"
          class="mk-conversation-side-panel right shrink-0 overflow-hidden"
          :class="[rightMode, { open: rightOpen, resizing: rightResizing }]"
          :style="{ '--mk-chat-right-width': rightWidthStyle }"
        >
          <div class="mk-conversation-side-panel__inner relative">
            <!-- 拖动调整右侧栏宽度，双击恢复默认宽度 -->
            <div
              v-if="showRightResizeHandle"
              class="mk-conversation-resize-handle"
              @pointerdown="startRightResize"
              @pointermove="moveRightResize"
              @pointerup="endRightResize"
              @pointercancel="endRightResize"
              @lostpointercapture="endRightResize"
              @dblclick="emit('right-resize-reset')"
            />
            <div class="h-full" :class="{ 'pointer-events-none': rightResizing }"><slot name="right" /></div>
          </div>
        </aside>

        <!-- 点击遮罩收起抽屉侧栏 -->
        <div v-if="showMask" class="mk-conversation-mask" @click="$emit('mask-click')" />
      </Teleport>
    </div>
  </div>
</template>

<style scoped lang="scss">
/* 拖动时宽度直接跟随指针，不走展开收起的宽度动画 */
.mk-conversation-side-panel.resizing {
  transition: none;
}

/* 右侧栏左边缘的拖拽条：悬停或拖动时显示主题色细线 */
.mk-conversation-resize-handle {
  bottom: 0;
  cursor: col-resize;
  left: 0;
  position: absolute;
  top: 0;
  width: 6px;
  z-index: 10;

  &::after {
    background: transparent;
    bottom: 0;
    content: '';
    left: 0;
    position: absolute;
    top: 0;
    transition: background-color 0.15s;
    width: 2px;
  }

  &:hover::after,
  .resizing &::after {
    background: var(--mk-primary);
  }
}
</style>
