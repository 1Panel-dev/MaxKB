<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, provide, ref, watch } from 'vue'
import type { AxiosProgressEvent } from 'axios'
import { FILE_SOURCE_TYPE } from '@/api/enums'
import FileApi from '@/api/chat/file'
import { MESSAGE_INPUT_KEY } from '../../components/message-input/index'
import { MESSAGE_LIST_KEY } from '../../components/message-list/index'
import { SHARE_LINK_KEY } from '../../components/message-list/share/index'
import ConversationLayout from '../../core/layout/index.vue'
import { CONVERSATION_LIST_KEY } from '../../left-sidebar/conversation-list/index'
import SelectApplicationDrawer from '../../left-sidebar/portal-conversation-list/SelectApplicationDrawer.vue'
import { PORTAL_CONVERSATION_LIST_KEY } from '../../left-sidebar/portal-conversation-list/index'
import PortalConversationList from '../../left-sidebar/portal-conversation-list/index.vue'
import PortalApplicationPanel from '../../main/portal-application-panel/index.vue'
import PortalChatPanel from '../../main/portal-chat-panel/index.vue'
import { RIGHT_SIDEBAR_KEY, bindFilePreviewLeftSide } from '../../right-sidebar/index'
import RightSidebar from '../../right-sidebar/index.vue'
import { createChatFileRequestHeaders, createChatUserProfileGetter } from '../chat/index'
import { CHAT_USER_PROFILE_KEY, DEVICE_KEY, FILE_REQUEST_HEADERS_KEY, SHOW_SHARE_KEY, VIEW_KEY, VIEW_TYPE, createDeviceType } from '../index.ts'
import { createPortalConversation } from './index'

const applicationSelectorRef = ref<InstanceType<typeof SelectApplicationDrawer>>()
const bundle = createPortalConversation({ openApplicationSelector: () => applicationSelectorRef.value?.open() })

// 动态表单上传使用当前会话，兼容文件字段的地址包装与取消操作。
provide('upload', (file: File, onProgress?: (percent: number, event: AxiosProgressEvent) => void) => {
  const upload = FileApi.postUploadFile(
    file,
    bundle.list.currentChatId.value,
    FILE_SOURCE_TYPE.CHAT,
    typeof onProgress === 'function' ? onProgress : undefined,
  )
  return Object.assign(
    upload.request.then((url) => ({ data: url })),
    { abort: upload.abort },
  )
})

// 各组件 store 由本视图 provide(视图是左/主/右的共同祖先)
provide(CONVERSATION_LIST_KEY, bundle.list)
provide(MESSAGE_LIST_KEY, bundle.msgs)
provide(MESSAGE_INPUT_KEY, bundle.input)
provide(RIGHT_SIDEBAR_KEY, bundle.rightSidebar)
provide(SHARE_LINK_KEY, bundle.share)
provide(PORTAL_CONVERSATION_LIST_KEY, bundle.portalList)
provide(VIEW_KEY, VIEW_TYPE.PORTAL)
// 当前智能体开启「允许分享对话记录」时显示标题栏、提问与回答上的分享入口
provide(
  SHOW_SHARE_KEY,
  computed(() => Boolean(bundle.portalList.currentApplicationId.value && bundle.list.appInfo.value?.show_share)),
)
// HTML 内容 iframe 内 chatUserProfile() 取当前对话用户
provide(CHAT_USER_PROFILE_KEY, createChatUserProfileGetter())
// 预览、下载回答中的文件时用请求头携带 token，iframe 嵌入第三方页面时不依赖跨站 cookie
provide(FILE_REQUEST_HEADERS_KEY, createChatFileRequestHeaders())
// 响应式:窄屏 drawer,宽屏 push
const BREAKPOINT = 768
const isMobile = ref(window.innerWidth < BREAKPOINT)
const onResize = () => (isMobile.value = window.innerWidth < BREAKPOINT)
const leftMode = computed(() => (isMobile.value ? 'drawer' : 'push'))
bundle.list.bindLeftSideMode(leftMode)
const rightMode = computed(() => (isMobile.value ? 'drawer' : 'push'))
// 左栏为抽屉即手机端
provide(DEVICE_KEY, createDeviceType(leftMode))
// 挤压态下文件预览与左侧栏互相让位
bindFilePreviewLeftSide(bundle.rightSidebar, bundle.list.leftSideOpen, () => leftMode.value === 'push')

const closeDrawers = () => {
  if (leftMode.value === 'drawer') bundle.list.leftSideOpen.value = false
  if (rightMode.value === 'drawer') bundle.rightSidebar.rightSideOpen.value = false
}

onMounted(() => {
  window.addEventListener('resize', onResize)
  if (isMobile.value) bundle.list.leftSideOpen.value = false
  bundle.list.loadConversations()
  bundle.portalList.loadApplicationGroups()
})
onBeforeUnmount(() => {
  window.removeEventListener('resize', onResize)
  bundle.msgs.cancel()
})

watch(isMobile, (m) => (bundle.list.leftSideOpen.value = !m))
// 新建或重新选择会话时，即使会话 ID 不变也收起左侧抽屉。
watch([() => bundle.list.currentChatId.value, () => bundle.list.composerResetSignal.value], () => {
  if (leftMode.value === 'drawer') bundle.list.leftSideOpen.value = false
})
</script>

<template>
  <!-- portal 视图:在 chat 视图基础上把左侧换成按智能体分组的门户历史对话 -->
  <ConversationLayout
    :left-open="bundle.list.leftSideOpen.value"
    :right-open="bundle.rightSidebar.rightSideOpen.value"
    :right-width="bundle.rightSidebar.rightWidth.value"
    :right-resizable="bundle.rightSidebar.rightResizable.value"
    :left-mode="leftMode"
    :right-mode="rightMode"
    @mask-click="closeDrawers"
    @right-resize="bundle.rightSidebar.resizeRight"
    @right-resize-reset="bundle.rightSidebar.resetRightWidth"
    class="portal"
  >
    <template #left><PortalConversationList /></template>
    <template #main>
      <!-- 全部智能体页显示智能体卡片，其余显示对话面板 -->
      <PortalApplicationPanel v-if="bundle.portalList.isApplicationListActive.value" />
      <PortalChatPanel v-else />
    </template>
    <template #right><RightSidebar /></template>
  </ConversationLayout>
  <!-- 没有当前智能体时新建对话，选择智能体 -->
  <SelectApplicationDrawer ref="applicationSelectorRef" />
</template>

<style lang="scss">
@use '../../index.scss';
</style>
