<script setup lang="ts">
import { computed } from 'vue'
import type { ReverseInfiniteScrollProps } from './index'
import { DEVICE_TYPE, useDeviceType } from '../../view/index'
import { useReverseInfiniteScroll } from './index'

defineOptions({ name: 'ReverseInfiniteScroll' })
const props = defineProps<ReverseInfiniteScrollProps>()
defineSlots<{
  prepend?: () => unknown
  default?: () => unknown
  empty?: () => unknown
}>()

const { scrollbarRef, initialLoading, loadingMore, onScroll, scrollToBottom, followBottom } = useReverseInfiniteScroll(props)
// el-scrollbar 的模拟滚动条只响应鼠标，手机端改用原生滚动条显示滚动位置
const deviceType = useDeviceType()
const nativeScrollbar = computed(() => deviceType.value === DEVICE_TYPE.MOBILE)

defineExpose({ scrollToBottom, followBottom })
</script>

<template>
  <div class="min-h-0 flex-1 overflow-hidden">
    <!-- 滚到顶部或底部时不把滑动传给整个页面，避免手机端整屏被拖动 -->
    <el-scrollbar
      ref="scrollbarRef"
      :native="nativeScrollbar"
      wrap-class="[overflow-anchor:none] overscroll-contain"
      view-class="min-h-full flex-column"
      @scroll="onScroll"
    >
      <div class="min-h-full flex-1 flex-column" :class="contentClass">
        <el-skeleton v-if="initialLoading" animated />
        <!-- 固定预留状态行，加载提示切换时不改变消息位置。 -->
        <div v-if="loadingMore" class="flex-center py-4 shrink-0">
          <span class="mk-conversation-loading" />
        </div>
        <slot v-if="!initialLoading" name="prepend" />
        <template v-if="count > 0">
          <slot />
        </template>
        <slot v-else-if="!loading" name="empty" />
      </div>
    </el-scrollbar>
  </div>
</template>
