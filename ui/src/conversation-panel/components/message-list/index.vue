<script setup lang="ts">
import { computed, onBeforeUnmount, provide, ref } from 'vue'
import type { ChatContent } from '@/api/types'
import ConversationLoading from '@/conversation-panel/components/loading/index.vue'
import ReverseInfiniteScroll from '../../core/reverse-infinite-scroll/index.vue'
import { useConversationListStore } from '../../left-sidebar/conversation-list/index'
import ContentList from '../content-list/index.vue'
import MessageFooter from '../message-footer/index.vue'
import { formatPrologue } from '../prologue-content/index'
import PrologueContent from '../prologue-content/index.vue'
import NodeProgress from './NodeProgress.vue'
import { SEND_MESSAGE_KEY, useMessageListStore } from './index'
import ShareFooter from './share/ShareFooter.vue'
import ShareMessageRow from './share/ShareMessageRow.vue'
defineProps<{ appName?: string }>()

const {
  appInfo,
  messages,
  messageRecordIds,
  loading,
  streamLoading,
  streamingMessage,
  progressContent,
  replacedMessage,
  hasMore,
  loadMore,
  onStreamProgress,
  sendMessage,
} = useMessageListStore()
const { isShared } = useConversationListStore()
// 消息内容项（如表单）经此发起续跑；分享、回答生成中或由其他页面继续生成时收回发送能力，内容项不可提交
provide(
  SEND_MESSAGE_KEY,
  computed(() => (isShared.value || streamLoading.value || replacedMessage.value ? null : sendMessage)),
)
const scrollRef = ref<InstanceType<typeof ReverseInfiniteScroll>>()

// 开场白随智能体信息变化（debug 保存后为最新草稿）
const prologue = computed(() => formatPrologue(appInfo.value?.prologue ?? ''))

// 流式分片只在用户仍位于底部时跟随，新增气泡由滚动容器监听 count。
const offProgress = onStreamProgress(() => void scrollRef.value?.followBottom())
onBeforeUnmount(offProgress)
const avatar = computed(() => appInfo.value?.avatar)
const userAvatar = computed(() => appInfo.value?.user_avatar)
const showAvatar = computed(() => appInfo.value?.show_avatar)
const showUserAvatar = computed(() => appInfo.value?.show_user_avatar)

// 运行中的内容项自带 loading，此时底部不再重复显示
function hasRunningContent(contents: ChatContent[] = []): boolean {
  return contents.some((content) => content.status === 'RUNNING' || hasRunningContent(content.children))
}
const showStreamLoading = computed(() => streamLoading.value && !hasRunningContent(streamingMessage.value?.content))
</script>

<template>
  <ReverseInfiniteScroll
    ref="scrollRef"
    :content-class="`mk-conversation-content p-4 ${isShared ? 'space-y-2' : ''}`"
    :loading="loading"
    :has-more="hasMore"
    :count="messages.length"
    :load-more="loadMore"
  >
    <template #prepend>
      <!-- 开场白在空会话或历史全部加载后显示，固定在会话最前 -->
      <div v-if="!isShared && prologue && (!messages.length || !hasMore)">
        <ApplicationIcon v-if="showAvatar" :icon="avatar" :size="24" class="shrink-0 mb-3" />
        <PrologueContent :prologue="prologue" :app-info="appInfo" class="mb-3" />
      </div>
    </template>
    <template v-for="(msg, i) in messages" :key="msg.id || i">
      <ShareMessageRow :active="isShared" :record-id="messageRecordIds[i]" :streaming="msg === streamingMessage">
        <!-- 用户提问靠右：头像独占一行在上，提问容器在下方靠右收缩 -->
        <div v-if="msg.role === 'USER'">
          <div v-if="showUserAvatar" class="text-right mb-2">
            <el-avatar v-if="userAvatar" class="bg-transparent!" shape="square" :size="24">
              <img :src="userAvatar" alt="" />
            </el-avatar>
            <el-avatar v-else :size="24" :style="{ background: appInfo?.custom_theme?.theme_color || 'var(--mk-primary-gradient)' }">
              <img src="@/assets/mk_icon_user_gradient.svg" alt="" style="width: 50%" />
            </el-avatar>
          </div>
          <ContentList :content-list="msg.content" />
        </div>
        <template v-else>
          <!-- 智能体头像 -->
          <ApplicationIcon v-if="showAvatar" :icon="avatar" :size="24" class="shrink-0 mb-3" />
          <!-- 过程 -->
          <NodeProgress v-if="appInfo?.show_exec && msg === streamingMessage" :progress-content="progressContent" class="mb-3" />
          <ContentList :content-list="msg.content" />
          <!-- 助手消息结束后显示底部信息栏(知识来源/执行详情/tokens/耗时) -->
          <MessageFooter
            class="mt-3 mk-conversation-export-exclude"
            v-if="!isShared && msg.role === 'ASSISTANT' && (msg.write_ed || msg.record) && !streamLoading && msg !== replacedMessage"
            :message="msg"
            @resize="scrollRef?.followBottom()"
          />
        </template>
      </ShareMessageRow>
    </template>

    <div v-if="showStreamLoading">
      <ConversationLoading :size="20" />
    </div>
  </ReverseInfiniteScroll>
  <ShareFooter v-if="isShared" />
</template>
