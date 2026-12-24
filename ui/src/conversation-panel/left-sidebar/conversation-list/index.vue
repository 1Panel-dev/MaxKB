<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Conversation } from '../../core/types'
import type { ViewType } from '../../view/index'
import type { ScrollbarInstance } from 'element-plus'
import { useMessageListStore } from '../../components/message-list/index'
import { useShareLinkStoreOptional } from '../../components/message-list/share/index'
import RenameConversation from '../../components/rename/index.vue'
import { VIEW_TYPE, useShowShare, useViewType } from '../../view/index'
import AccountMenu from '../account-menu/index.vue'
import { CONVERSATION_PAGE_SIZE, useConversationListStore } from './index'
import { useStore } from '@/stores/chat'
import { MsgConfirm } from '@/utils/message'
import { relativeTimeFormat } from '@/utils/time'

defineOptions({ name: 'ConversationList' })

const { t } = useI18n({ useScope: 'global' })
const viewType = useViewType()
const { auth } = useStore()
// 单应用对话（含嵌入）使用当前应用的认证配置
const APPLICATION_CHAT_VIEWS: readonly ViewType[] = [VIEW_TYPE.CHAT, VIEW_TYPE.EMBED]
const authProfile = computed(() => (APPLICATION_CHAT_VIEWS.includes(viewType) ? auth.authProfile : null))

const SHOW_PROFILE: readonly ViewType[] = [VIEW_TYPE.CHAT, VIEW_TYPE.EMBED, VIEW_TYPE.PORTAL]
const msgs = useMessageListStore()
// 会话菜单分享默认全选，内容分享由内容入口指定记录。
const shareLink = useShareLinkStoreOptional()
const showShare = useShowShare()
const canShare = computed(() => msgs.messages.value.length > 0 && !msgs.streamLoading.value && !msgs.loading.value)

const {
  appInfo,
  conversations,
  currentChatId,
  selectConversation,
  newConversation,
  deleteChat,
  toggleLeftSide,
  loadConversationPage,
  clearConversations,
} = useConversationListStore()

// 非当前会话先激活并加载消息，避免分享到其他会话。
async function handleShareConversation(conversation: Conversation) {
  if (msgs.loading.value) return
  if (currentChatId.value !== conversation.id) await selectConversation(conversation.id)
  if (currentChatId.value === conversation.id && canShare.value) shareLink?.enterShare()
}

// 历史时间优先使用更新时间，缺少时间的记录不显示占位文案。
const conversationTime = (conversation: Conversation) => relativeTimeFormat(conversation.update_time || conversation.create_time)
// 智能体显示设置关闭「显示历史记录」时隐藏历史列表。
const historyEnabled = computed(() => appInfo.value?.show_history !== false)
const historyScrollbar = ref<ScrollbarInstance>()
const scrollRef = ref<{ reset: () => Promise<void> }>()
const clearing = ref(false)

// 只在新会话首次发送后回顶，翻页追加和已有会话置顶时保留滚动位置。
watch(
  [() => conversations.value[0]?.id, () => conversations.value.length],
  ([firstId, count], [previousFirstId, previousCount]) => {
    if (firstId === currentChatId.value && firstId !== previousFirstId && count > previousCount) {
      historyScrollbar.value?.setScrollTop(0)
    }
  },
  { flush: 'post' },
)

function handleDeleteConversation(conversation: Conversation) {
  MsgConfirm(t('chat.delete.title', { name: conversation.abstract || t('chat.defaultConversationTitle') }), t('chat.delete.description'))
    .then(() => deleteChat(conversation.id))
    .catch(() => {})
}

function handleClearConversations() {
  if (clearing.value) return
  MsgConfirm(t('chat.history.clearTitle'), t('chat.history.clearDescription'), { confirmButtonText: t('common.actions.clear') })
    .then(() => {
      clearing.value = true
      return clearConversations().then(() => scrollRef.value?.reset())
    })
    .catch(() => {})
    .finally(() => {
      clearing.value = false
    })
}
</script>

<template>
  <div class="flex-column h-full overflow-hidden p-4">
    <!-- 应用信息与收起侧栏 -->
    <div class="mb-4 flex-between shrink-0 gap-2" :style="{ color: authProfile?.custom_theme?.header_font_color || undefined }">
      <div class="min-w-0 flex-align-center gap-2">
        <ApplicationIcon :icon="appInfo?.icon" :size="24" class="shrink-0" />
        <h4 class="truncate" :title="appInfo?.name || t('chat.defaultAssistantName')">{{ appInfo?.name || t('chat.defaultAssistantName') }}</h4>
      </div>
      <!-- 收起左侧 -->
      <MkTooltip :content="t('chat.actions.collapseSidebar')">
        <el-button text @click="toggleLeftSide()" class="-mr-1">
          <MkIcon name="icon_sidebar_outlined" :size="18" :color="authProfile?.custom_theme?.header_font_color || 'var(--mk-N900)'" />
        </el-button>
      </MkTooltip>
    </div>

    <!-- 新建对话 -->
    <MkTooltip :content="t('chat.newChat')">
      <MkListItem @click="newConversation()">
        <MkIcon name="icon_new-chat_outlined" :size="18" class="mr-2" />
        <span>{{ t('chat.newChat') }}</span>
      </MkListItem>
    </MkTooltip>
    <div v-if="historyEnabled" class="flex-between pl-2 mt-4">
      <h6 class="text-N600">{{ t('chat.history.label') }}</h6>

      <MkTooltip :content="t('common.actions.clear')">
        <!-- 批量清空历史对话 -->
        <el-button text :loading="clearing" :disabled="!conversations.length" @click="handleClearConversations" class="mr-1">
          <MkIcon name="icon_delete-trash_outlined" />
        </el-button>
      </MkTooltip>
    </div>

    <!-- 隐藏历史时保留首屏查询，供当前会话标题使用。 -->
    <el-scrollbar v-show="historyEnabled" ref="historyScrollbar" class="min-h-0 flex-1 mt-1 -mr-4" view-class="h-full pr-4">
      <MkInfiniteScroll ref="scrollRef" v-model="conversations" :load="loadConversationPage" :page-size="CONVERSATION_PAGE_SIZE">
        <div v-if="historyEnabled" class="space-y-1">
          <template v-for="conversation in conversations" :key="conversation.id">
            <MkListItem :active="currentChatId === conversation.id" @click="selectConversation(conversation.id)">
              <template #default="{ active }">
                <span class="min-w-0 flex-1 truncate" :title="conversation.abstract || t('chat.defaultConversationTitle')">
                  {{ conversation.abstract || t('chat.defaultConversationTitle') }}
                </span>

                <!-- 选中、悬停或聚焦列表行时隐藏时间，显示内置更多操作。 -->
                <span
                  class="-mr-6 shrink-0 text-sm font-normal text-N500 group-hover:invisible group-focus-within:invisible"
                  :class="{ invisible: active }"
                >
                  {{ conversationTime(conversation) }}
                </span>
              </template>
              <template #action>
                <MkDropdown trigger="click" persistent>
                  <!-- 打开历史对话操作菜单 -->
                  <el-button text class="-mr-1!"><MkIcon name="icon_more_outlined" /></el-button>
                  <template #dropdown>
                    <MkDropdownMenu>
                      <!-- 激活所选对话并全选分享 -->
                      <MkDropdownItem
                        v-if="showShare"
                        :disabled="msgs.loading.value || (currentChatId === conversation.id && !canShare)"
                        @click="handleShareConversation(conversation)"
                      >
                        <template #icon><MkIcon name="icon_share_outlined" /></template>
                        <span>{{ t('chat.share.label') }}</span>
                      </MkDropdownItem>
                      <!-- 重命名 -->
                      <RenameConversation :conversation="conversation" />

                      <!-- 删除历史对话 -->
                      <MkDropdownItem @click="handleDeleteConversation(conversation)">
                        <template #icon><MkIcon name="icon_delete-trash_outlined" /></template>
                        <span>{{ t('common.actions.delete') }}</span>
                      </MkDropdownItem>
                    </MkDropdownMenu>
                  </template>
                </MkDropdown>
              </template>
            </MkListItem>
          </template>
        </div>
        <template #empty>
          <div class="text-N600 text-center mt-4">{{ t('chat.history.empty') }}</div>
        </template>
      </MkInfiniteScroll>
    </el-scrollbar>
    <!-- 关闭历史记录时保留弹性占位，账户入口仍吸底。 -->
    <div v-if="!historyEnabled" class="min-h-0 flex-1" />
    <!-- 账户入口固定在侧栏底部，不随历史列表滚动。 -->
    <div class="mt-3 shrink-0" v-if="SHOW_PROFILE.includes(viewType)">
      <AccountMenu />
    </div>
  </div>
</template>
