<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, provide, ref, watch } from 'vue'
import ConversationLayout from '../../core/layout/index.vue'
import { SHARE_PANEL_KEY, createSharePanelStore } from '../../main/share-panel/index'
import SharePanel from '../../main/share-panel/index.vue'
import FilePreview from '../../right-sidebar/file-preview/index.vue'
import { RIGHT_SIDEBAR_KEY, createRightSidebarStore } from '../../right-sidebar/index'
import { DEVICE_KEY, VIEW_KEY, VIEW_TYPE, createDeviceType } from '../index.ts'

defineOptions({ name: 'ShareConversation' })

const props = defineProps<{
  /** 公开分享链接 ID */
  shareId: string
}>()

// 只读分享:主面板 + 右侧文件预览,无会话列表、输入框、执行详情和知识来源。
// 不注入 MESSAGE_LIST_KEY,表单等内容项拿不到发送能力即自动只读。
const sharePanel = createSharePanelStore({ shareId: () => props.shareId })
// 右侧栏只用于预览提问和回答中的文件,执行详情与知识来源入口在分享页不渲染
const rightSidebar = createRightSidebarStore()

provide(SHARE_PANEL_KEY, sharePanel)
provide(RIGHT_SIDEBAR_KEY, rightSidebar)
provide(VIEW_KEY, VIEW_TYPE.SHARE)

// 分享页无左侧栏,按窄屏推导设备类型:窄屏右侧抽屉,宽屏挤压
const BREAKPOINT = 768
const isMobile = ref(window.innerWidth < BREAKPOINT)
const onResize = () => (isMobile.value = window.innerWidth < BREAKPOINT)
const rightMode = computed(() => (isMobile.value ? 'drawer' : 'push'))
provide(DEVICE_KEY, createDeviceType(rightMode))

const closeDrawers = () => {
  if (rightMode.value === 'drawer') rightSidebar.closeRightSide()
}

onMounted(() => {
  window.addEventListener('resize', onResize)
  sharePanel.load()
})
onBeforeUnmount(() => window.removeEventListener('resize', onResize))
// 切换分享链接时关闭上一个分享的文件预览
watch(
  () => props.shareId,
  () => {
    rightSidebar.closeRightSide()
    sharePanel.load()
  },
)
</script>

<template>
  <!-- share 视图自组装:provide 分享面板与右侧栏 store + 布局壳 + 只读主面板与文件预览 -->
  <ConversationLayout
    :left-open="false"
    :right-open="rightSidebar.rightSideOpen.value"
    :right-width="rightSidebar.rightWidth.value"
    :right-resizable="rightSidebar.rightResizable.value"
    :right-mode="rightMode"
    @mask-click="closeDrawers"
    @right-resize="rightSidebar.resizeRight"
    @right-resize-reset="rightSidebar.resetRightWidth"
  >
    <template #main><SharePanel /></template>
    <template #right><FilePreview /></template>
  </ConversationLayout>
</template>

<style lang="scss">
@use '../../index.scss';
</style>
