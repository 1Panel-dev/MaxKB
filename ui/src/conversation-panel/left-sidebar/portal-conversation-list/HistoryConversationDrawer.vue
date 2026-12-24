<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import type { PortalConversationSummary } from '@/api/types'
import ConversationApi from '@/api/chat/conversation'
import { useMessageListStore } from '../../components/message-list/index'
import RenameConversation from '../../components/rename/index.vue'
import { useShowShare } from '../../view/index'
import { useConversationListStore } from '../conversation-list/index'
import { usePortalConversationListStore } from './index'
import { relativeTimeFormat } from '@/utils/time'

defineOptions({ name: 'HistoryConversationDrawer' })

const { t } = useI18n({ useScope: 'global' })
const props = defineProps<{ applicationId: string }>()
const visible = defineModel<boolean>({ required: true })
const portalList = usePortalConversationListStore()
const conversationList = useConversationListStore()
const msgs = useMessageListStore()
const canShare = computed(() => msgs.messages.value.length > 0 && !msgs.streamLoading.value && !msgs.loading.value)
const showShare = useShowShare()
const historyEnabledGroups = computed(() => portalList.applicationGroups.value.filter((group) => group.show_history !== false))

// 激活所选会话并全选分享，成功后关闭历史抽屉。
const handleShareConversation = async (conversation: PortalConversationSummary) => {
  if (await portalList.shareConversation(selectedApplicationId.value, conversation.id)) visible.value = false
}
const selectedApplicationId = ref(props.applicationId)
const keyword = ref('')
const conversations = ref<PortalConversationSummary[]>([])
const scrollRef = ref<{ reset: () => Promise<void> }>()
const initialLoading = ref(true)
let requestVersion = 0

// 搜索与切换智能体从第一页重新加载，分页由共享滚动组件维护。
const loadConversations = ({ currentPage, pageSize }: { currentPage: number; pageSize: number }) => {
  const currentRequestVersion = ++requestVersion
  initialLoading.value = currentPage === 1
  return ConversationApi.getPortalConversationPage(selectedApplicationId.value, currentPage, pageSize, keyword.value.trim()).finally(() => {
    if (currentRequestVersion === requestVersion) initialLoading.value = false
  })
}
const handleSearch = () => scrollRef.value?.reset()
const handleApplicationChange = () => {
  keyword.value = ''
  return scrollRef.value?.reset()
}

// 选择历史后关闭抽屉；当前智能体复用会话切换，其他智能体通过门户导航。
const handleSelectConversation = (conversation: PortalConversationSummary) => {
  if (selectedApplicationId.value === portalList.currentApplicationId.value) conversationList.selectConversation(conversation.id)
  else portalList.openConversation(selectedApplicationId.value, conversation.id)
  visible.value = false
}
const isActiveConversation = (conversation: PortalConversationSummary) =>
  selectedApplicationId.value === portalList.currentApplicationId.value && conversation.id === conversationList.currentChatId.value

// 删除成功后同步侧栏，并重新加载抽屉，补齐当前筛选下的历史。
const handleDeleteConversation = (conversation: PortalConversationSummary) => {
  const applicationId = selectedApplicationId.value
  const request =
    applicationId === portalList.currentApplicationId.value
      ? conversationList.deleteChat(conversation.id)
      : portalList.deleteGroupConversation(applicationId, conversation.id)
  return request.then(() => Promise.all([portalList.loadApplicationGroups(), scrollRef.value?.reset()]))
}
</script>

<template>
  <MkDrawer
    v-model="visible"
    :title="t('chat.history.label')"
    :size="600"
    content-class="pt-0!"
    :close-on-click-modal="true"
    :close-on-press-escape="true"
  >
    <div class="sticky top-0 z-10 flex-align-center gap-3 bg-white pt-6 pb-4">
      <!-- 切换历史对话所属智能体 -->
      <el-select v-model="selectedApplicationId" class="w-50! shrink-0" filterable @change="handleApplicationChange">
        <template #label="{ label }">
          <span class="flex-align-center gap-2">
            <ApplicationIcon :icon="portalList.applicationGroups.value.find((group) => group.id === selectedApplicationId)?.icon" :size="18" />
            <span class="truncate">{{ label }}</span>
          </span>
        </template>
        <el-option v-for="group in historyEnabledGroups" :key="group.id" :label="group.name" :value="group.id">
          <span class="flex-align-center gap-2">
            <ApplicationIcon :icon="group.icon" :size="18" />
            {{ group.name }}
          </span>
        </el-option>
      </el-select>
      <!-- 按历史对话摘要搜索 -->
      <MkSearchInput v-model="keyword" class="min-w-0 flex-1" :placeholder="t('common.placeholders.search')" @change="handleSearch" />
    </div>
    <el-skeleton v-if="initialLoading" animated />
    <!-- 保持滚动组件挂载，由它发起首屏和重置请求。 -->
    <MkInfiniteScroll v-show="!initialLoading" ref="scrollRef" v-model="conversations" :load="loadConversations">
      <div class="space-y-1">
        <!-- 打开历史对话 -->
        <MkListItem
          v-for="conversation in conversations"
          :key="conversation.id"
          :active="isActiveConversation(conversation)"
          @click="handleSelectConversation(conversation)"
          class="px-4!"
        >
          <template #default="{ active }">
            <span class="min-w-0 flex-1 truncate" :title="conversation.abstract || t('chat.defaultConversationTitle')">
              {{ conversation.abstract || t('chat.defaultConversationTitle') }}
            </span>
            <span class="-mr-6 shrink-0 text-sm text-N500 group-hover:invisible group-focus-within:invisible" :class="{ invisible: active }">
              {{ relativeTimeFormat(conversation.update_time || conversation.create_time) }}
            </span>
          </template>
          <template #action>
            <MkDropdown trigger="click" persistent :teleported="false">
              <!-- 打开历史对话操作菜单 -->
              <el-button text><MkIcon name="icon_more_outlined" /></el-button>
              <template #dropdown>
                <MkDropdownMenu>
                  <!-- 激活所选对话并全选分享 -->
                  <MkDropdownItem
                    v-if="selectedApplicationId === portalList.currentApplicationId.value && showShare"
                    :disabled="msgs.loading.value || (isActiveConversation(conversation) && !canShare)"
                    @click="handleShareConversation(conversation)"
                  >
                    <template #icon><MkIcon name="icon_share_outlined" /></template>
                    <span>{{ t('chat.share.label') }}</span>
                  </MkDropdownItem>
                  <!-- 重命名 -->
                  <RenameConversation
                    :conversation="conversation"
                    :application-id="selectedApplicationId"
                    @renamed="conversation.abstract = $event"
                  />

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
        <MkEmpty :type="keyword ? 'search' : 'default'" :description="keyword ? t('chat.history.noMatches') : t('chat.history.empty')" />
      </template>
    </MkInfiniteScroll>
  </MkDrawer>
</template>
