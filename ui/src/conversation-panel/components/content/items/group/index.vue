<script setup lang="ts">
import { computed, ref, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ChatContent } from '@/api/types'
import ContentList from '@/conversation-panel/components/content-list/index.vue'
import ConversationLoading from '@/conversation-panel/components/loading/index.vue'
import { useBottomFollow } from '@/conversation-panel/core/bottom-follow'
import { useMessageStreaming } from '../../../message-list'

/**
 * 通用分组：content.name 为标题，content.status 可选（不传不显示状态），
 * content.children 为任意内容项（可再嵌套 GROUP），交由 ContentList 渲染。
 * 默认收起（执行中也是），手动切换后以手动为准。
 */
defineOptions({ name: 'ConversationGroupContent' })

const props = defineProps<{ content: ChatContent }>()
const streaming = useMessageStreaming()
const { t } = useI18n({ useScope: 'global' })

const childContents = computed(() => props.content.children ?? [])

const statusText = computed(() => {
  const statusLabels: Record<string, string> = {
    RUNNING: t('common.status.running'),
    SUCCESS: t('common.status.success'),
    FAIL: t('common.status.failure'),
    FAILURE: t('common.status.failure'),
  }
  return statusLabels[props.content.status ?? ''] ?? props.content.status
})

const statusType = computed(() => {
  const status = props.content.status
  if (status === 'SUCCESS') return 'success'
  if (status === 'FAIL' || status === 'FAILURE') return 'danger'
  return 'info'
})

const isFailed = computed(() => props.content.status === 'FAIL' || props.content.status === 'FAILURE')

const isExpanded = ref(false)

// 分组内容限高滚动，高度与新建文件的差异区一致；子项流式更新时跟随到底部
useBottomFollow(useTemplateRef<HTMLElement>('groupScrollRef'))

// function tail(text: string) {
//   const trimmed = text.trim()
//   return trimmed.length > 40 ? `…${trimmed.slice(-40)}` : trimmed
// }

// 子项在做什么：工具取名称，正文取末尾，思考固定文案，子分组取标题，失败取错误信息
// function describeChild(child: ChatContent): string {
//   if (child.type === 'TOOL' || child.type === 'GROUP') return child.name ?? ''
//   if (child.type === 'TEXT' || child.type === 'FAILURE') return tail(child.content ?? '')
//   if (child.type === 'REASONING') return t('chat.message.thinking')
//   return ''
// }

// 最新一条子项按 id 排序取最大，与 ContentList 的排序规则一致
// const currentActivity = computed(() => {
//   const latestChild = childContents.value
//     .filter((child) => describeChild(child))
//     .reduce<ChatContent | undefined>((latest, child) => (!latest || (child.id ?? '').localeCompare(latest.id ?? '') >= 0 ? child : latest), undefined)
//   return latestChild ? describeChild(latestChild) : ''
// })
</script>

<template>
  <!-- 展开或收起分组内容 -->
  <MkCollapse
    class="mb-2 w-full"
    v-model:expanded="isExpanded"
    indicator-position="after"
    trigger-class="group text-N500! mb-2 w-fit max-w-full hover:text-N900!"
  >
    <template #indicator="{ expanded }">
      <MkIcon
        name="icon_right_outlined"
        :size="12"
        class="transition-transform text-N500! group-hover:text-N900!"
        :class="{ 'rotate-90': expanded }"
      />
    </template>
    <template #label>
      <ConversationLoading v-if="streaming && content.status === 'RUNNING'" class="shrink-0" :size="16" />
      <span class="min-w-0 max-w-[300px] truncate" :title="content.name">{{ content.name }}</span>
      <!-- <span v-if="!isExpanded && currentActivity" class="min-w-0 truncate" :title="currentActivity">{{ currentActivity }}</span> -->
      <el-tag v-if="isFailed" size="small" :type="statusType">{{ statusText }}</el-tag>
    </template>

    <div
      v-if="isExpanded && childContents.length"
      ref="groupScrollRef"
      class="mt-1 max-h-[min(400px,40dvh)] overflow-y-auto border-l-2 border-N900/15 pl-3"
    >
      <ContentList :content-list="childContents" />
    </div>
  </MkCollapse>
</template>
