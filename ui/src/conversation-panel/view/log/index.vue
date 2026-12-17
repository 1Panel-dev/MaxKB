<script setup lang="ts">
import { computed, provide, watch } from 'vue'
import type { ApplicationDetail, ChatLogRecord } from '@/api/types'
import ChatLogApi from '@/api/admin/workspace/application/chat-log'
import { LOG_MESSAGE_LIST_KEY, createLogMessageListStore } from '../../components/log-message-list/index'
import LogMessageList from '../../components/log-message-list/index.vue'
import ConversationLayout from '../../core/layout/index.vue'
import { RIGHT_SIDEBAR_KEY, createRightSidebarStore } from '../../right-sidebar/index'
import RightSidebar from '../../right-sidebar/index.vue'
import { DEVICE_KEY, VIEW_KEY, VIEW_TYPE, createDeviceType } from '../index.ts'
import { toLogAppInfo } from './app-info'

defineOptions({ name: 'LogConversation' })

/** 对话日志分页与单条详情接口，与各资源范围 chat-log API 的 getChatRecordLog、getChatRecordLogDetail 保持结构一致。 */
type ChatRecordApi = Pick<typeof ChatLogApi, 'putChatRecordLog' | 'getMarkChatRecord' | 'deleteMarkChatRecord'> & {
  getChatRecordLog: (
    applicationId: string,
    chatId: string,
    page: { currentPage: number; pageSize: number },
    orderAsc?: boolean,
  ) => Promise<{ records: ChatLogRecord[] }>
  getChatRecordLogDetail: (applicationId: string, chatId: string, chatRecordId: string) => Promise<ChatLogRecord>
}

const props = withDefaults(
  defineProps<{
    chatId: string
    applicationId?: string
    /** 智能体详情，由详情页上下文提供，组装只读日志的智能体信息。 */
    application?: ApplicationDetail | null
    chatLogApi?: ChatRecordApi
    rightDrawerTarget?: HTMLElement
  }>(),
  {
    chatLogApi: () => ChatLogApi,
  },
)
// 智能体信息由详情组装为 profile 结构，注入消息列表 store；日志不受显示设置影响，不加载显示设置
const appInfo = computed(() => (props.application ? toLogAppInfo(props.application) : null))
// 只读日志:只读消息列表 + 执行详情,无会话列表、无输入框。
// 不注入 MESSAGE_LIST_KEY,表单等内容项拿不到发送能力即自动只读。
const msgs = createLogMessageListStore({
  // 降序取(最新在前),store 页内 reverse 成正序、上滑加载更旧。
  // 后端分页接口的 order_asc 语义与名称相反：true 或不传为降序，false 为升序
  pageRecords: (cid, p, s) => props.chatLogApi.getChatRecordLog(props.applicationId || '', cid, { currentPage: p, pageSize: s }, true),
  recordDetail: (cid, rid) => props.chatLogApi.getChatRecordLogDetail(props.applicationId || '', cid, rid),
  getChatId: () => props.chatId,
  appInfo,
})
const rightSidebar = createRightSidebarStore()

provide(LOG_MESSAGE_LIST_KEY, msgs)
provide(RIGHT_SIDEBAR_KEY, rightSidebar)
provide(VIEW_KEY, VIEW_TYPE.LOG)
// 日志无左栏，按 PC 端渲染
provide(DEVICE_KEY, createDeviceType('push'))
// 切换日志(抽屉内上一个/下一个)时收起执行详情并重新加载
watch(
  () => props.chatId,
  () => {
    rightSidebar.closeRightSide()
    msgs.load()
  },
  { immediate: true },
)
</script>

<template>
  <ConversationLayout
    :left-open="false"
    :right-open="rightSidebar.rightSideOpen.value"
    right-mode="drawer"
    :right-drawer-target="props.rightDrawerTarget"
    @mask-click="rightSidebar.closeRightSide()"
  >
    <template #main>
      <main class="mk-conversation-main">
        <LogMessageList :key="props.chatId" :api="props.chatLogApi" :application-id="props.applicationId || ''" :chat-id="props.chatId" />
      </main>
    </template>
    <template #right><RightSidebar /></template>
  </ConversationLayout>
</template>

<style lang="scss">
@use '../../index.scss';
</style>
