<script setup lang="ts">
import { computed, inject, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import type { ChatShareLink } from '@/api/types'
import ConversationApi from '@/api/chat/conversation'
import { PORTAL_CONVERSATION_LIST_KEY } from '../portal-conversation-list/index'
import { useStore } from '@/stores/chat'
import { copyText } from '@/utils/clipboard'
import { relativeTimeFormat } from '@/utils/time'

defineOptions({ name: 'ShareHistoryDrawer' })

const { t } = useI18n({ useScope: 'global' })
const router = useRouter()
const visible = ref(true)

// 门户优先展示当前智能体，全部智能体页等侧栏分组加载后默认选中第一项。
const { auth } = useStore()
const portalList = inject(PORTAL_CONVERSATION_LIST_KEY, null)
const selectedApplicationId = ref(portalList?.currentApplicationId.value)
const applicationId = computed(() => selectedApplicationId.value || portalList?.applicationGroups.value[0]?.id || auth.applicationId || '')
const selectedApplication = computed(() => portalList?.applicationGroups.value.find((group) => group.id === applicationId.value))

// 翻页沿用已提交的搜索词，避免输入中的关键词混入当前结果。
const keyword = ref('')
const searchKeyword = ref('')
const shareLinks = ref<ChatShareLink[]>([])
const scrollRef = ref<{ reset: () => Promise<void> }>()
const initialLoading = ref(true)
const loadShareLinks = ({ currentPage, pageSize }: { currentPage: number; pageSize: number }) => {
  initialLoading.value = currentPage === 1
  return ConversationApi.getShareLinkPage(applicationId.value, currentPage, pageSize, searchKeyword.value).finally(() => {
    initialLoading.value = false
  })
}
const handleSearch = () => {
  searchKeyword.value = keyword.value.trim()
  return scrollRef.value?.reset()
}
const handleApplicationChange = (id: string) => {
  selectedApplicationId.value = id
  keyword.value = ''
  return handleSearch()
}

// 打开或复制已有的公开分享页，不切换当前对话。
const getShareUrl = (shareId: string) => window.location.origin + router.resolve({ name: 'chat-share', params: { shareId } }).href
const handleOpenShare = (link: string) => window.open(getShareUrl(link), '_blank', 'noopener,noreferrer')

// 同一会话可以生成多个链接，只删除选中的链接并刷新当前分页。
const deleting = ref(false)
const handleDeleteShare = (link: string) => {
  if (deleting.value) return
  const shareApplicationId = applicationId.value
  deleting.value = true
  return ConversationApi.deleteShareLink(shareApplicationId, link)
    .then(() => {
      if (applicationId.value === shareApplicationId) return scrollRef.value?.reset()
    })
    .catch(() => {})
    .finally(() => {
      deleting.value = false
    })
}
</script>

<template>
  <MkDrawer v-model="visible" :title="t('chat.share.history')" :size="600" :close-on-click-modal="true" :close-on-press-escape="true">
    <div class="mb-4 flex-align-center gap-3">
      <!-- 切换分享记录所属智能体 -->
      <el-select v-if="portalList" :model-value="applicationId" class="w-50! shrink-0" @change="handleApplicationChange">
        <template #label="{ label }">
          <span class="flex-align-center gap-2">
            <ApplicationIcon :icon="selectedApplication?.icon" :size="18" />
            <span class="truncate" :title="label">{{ label }}</span>
          </span>
        </template>
        <template v-for="group in portalList.applicationGroups.value" :key="group.id">
          <el-option :label="group.name" :value="group.id">
            <span class="flex-align-center gap-2">
              <ApplicationIcon :icon="group.icon" :size="18" />
              {{ group.name }}
            </span>
          </el-option>
        </template>
      </el-select>
      <!-- 按对话摘要搜索分享记录 -->
      <MkSearchInput v-model="keyword" class="min-w-0 flex-1" @change="handleSearch" />
    </div>
    <template v-if="applicationId">
      <el-skeleton v-if="initialLoading" animated />
      <!-- 加载时保留滚动哨兵的位置，避免请求失败后因重新显示而反复触发加载。 -->
      <MkInfiniteScroll ref="scrollRef" v-model="shareLinks" :load="loadShareLinks" :class="{ invisible: initialLoading }">
        <div class="space-y-1">
          <template v-for="share in shareLinks" :key="share.link">
            <!-- 打开分享对话 -->
            <MkListItem class="px-4!" @click="handleOpenShare(share.link)">
              <span class="min-w-0 flex-1 truncate" :title="share.abstract || t('chat.defaultConversationTitle')">
                {{ share.abstract || t('chat.defaultConversationTitle') }}
              </span>
              <span class="-mr-6 shrink-0 text-sm text-N500 group-hover:invisible group-focus-within:invisible">
                {{ relativeTimeFormat(share.create_time) }}
              </span>
              <template #action-dropdown>
                <!-- 复制分享链接 -->
                <MkAction
                  icon="icon_copy_outlined"
                  :label="t('chat.share.copy')"
                  @click="copyText(getShareUrl(share.link), t('chat.share.copiedMessage'))"
                />
                <!-- 删除分享链接 -->
                <MkAction
                  icon="icon_delete-trash_outlined"
                  :label="t('common.actions.delete')"
                  :disabled="deleting"
                  @click="handleDeleteShare(share.link)"
                />
              </template>
            </MkListItem>
          </template>
        </div>
        <template #empty>
          <MkEmpty
            :type="searchKeyword ? 'search' : 'default'"
            :description="searchKeyword ? t('chat.share.noMatches') : t('chat.share.historyEmpty')"
          />
        </template>
      </MkInfiniteScroll>
    </template>
    <el-skeleton v-else-if="portalList?.initialLoading.value" animated />
    <MkEmpty v-else :description="t('portal.noAvailableApplications')" />
  </MkDrawer>
</template>
