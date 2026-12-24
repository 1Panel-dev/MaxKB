<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Conversation } from '../../../../core/types'
import { CONVERSATION_PAGE_SIZE, useConversationListStore } from '../../../../left-sidebar/conversation-list/index'
import RenameConversation from '../../../rename/index.vue'
import { MsgConfirm } from '@/utils/message'
import { relativeTimeFormat } from '@/utils/time'

defineOptions({ name: 'HistoryPopover' })

const { t } = useI18n({ useScope: 'global' })
const { conversations, currentChatId, selectConversation, deleteChat, clearConversations, loadConversationPage } = useConversationListStore()
const visible = ref(false)
const clearing = ref(false)
// 菜单挂在历史浮层内、滚动区外，避免裁切并保留外层点击判断。
const historyMenuTarget = ref<HTMLDivElement>()

// 首次打开时挂载滚动列表，之后重新查询首页。收起时保留列表中的重命名弹窗。
const historyOpened = ref(false)
const scrollRef = ref<{ reset: () => Promise<void> }>()
const resetHistory = () => scrollRef.value?.reset()
function handleShow() {
  if (historyOpened.value) void resetHistory()
  else historyOpened.value = true
}

// 历史时间优先使用更新时间，缺少时间的记录不显示占位文案。
const conversationTime = (conversation: Conversation) => relativeTimeFormat(conversation.update_time || conversation.create_time)

/* 切换会话后收起浮层。 */
function handleSelectConversation(conversation: Conversation) {
  selectConversation(conversation.id)
  visible.value = false
}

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
      return clearConversations().then(resetHistory)
    })
    .catch(() => {})
    .finally(() => {
      clearing.value = false
    })
}
</script>

<template>
  <el-popover v-model:visible="visible" trigger="click" placement="bottom-end" :width="280" popper-class="p-2!" @show="handleShow">
    <template #reference>
      <span class="inline-flex">
        <MkTooltip :content="t('chat.history.label')">
          <!-- 打开历史对话 -->
          <el-button text>
            <MkIcon name="icon_history_outlined" :size="18" />
          </el-button>
        </MkTooltip>
      </span>
    </template>
    <div class="flex-between pl-2">
      <h6 class="text-N600">{{ t('chat.history.label') }}</h6>
      <MkTooltip :content="t('common.actions.clear')">
        <!-- 批量清空历史对话 -->
        <el-button text :loading="clearing" :disabled="!conversations.length" @click="handleClearConversations">
          <MkIcon name="icon_delete-trash_outlined" />
        </el-button>
      </MkTooltip>
    </div>
    <el-scrollbar v-if="historyOpened" max-height="360px" class="mt-1">
      <MkInfiniteScroll ref="scrollRef" v-model="conversations" :load="loadConversationPage" :page-size="CONVERSATION_PAGE_SIZE">
        <div class="space-y-1">
          <!-- 切换历史对话 -->
          <MkListItem
            v-for="conversation in conversations"
            :key="conversation.id"
            :active="currentChatId === conversation.id"
            @click="handleSelectConversation(conversation)"
          >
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
              <MkDropdown trigger="click" persistent :append-to="historyMenuTarget">
                <!-- 打开历史对话操作菜单 -->
                <el-button text><MkIcon name="icon_more_outlined" /></el-button>
                <template #dropdown>
                  <MkDropdownMenu>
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
        </div>
        <template #empty>
          <div class="py-4 text-center text-N600">{{ t('chat.history.empty') }}</div>
        </template>
      </MkInfiniteScroll>
    </el-scrollbar>
    <div ref="historyMenuTarget" />
  </el-popover>
</template>
