<script setup lang="ts">
import { computed, inject } from 'vue'
import { useI18n } from 'vue-i18n'
import { CONVERSATION_LIST_KEY } from '../../../left-sidebar/conversation-list/index'
import { MESSAGE_LIST_KEY } from '../../message-list/index'

defineOptions({ name: 'ConversationReplacedContent' })

const { t } = useI18n({ useScope: 'global' })
// 不在消息列表中展示时（日志、工具调试等）没有可重新加载的会话，仅显示状态
const messageList = inject(MESSAGE_LIST_KEY, null)
const canContinue = computed(() => Boolean(messageList && !messageList.streamLoading.value))
// 分享选择时只展示回答内容
const conversationList = inject(CONVERSATION_LIST_KEY, null)
</script>

<template>
  <!-- 续传被其他页面接管：回答仍在生成，由用户决定是否在本页继续查看 -->
  <div v-if="!conversationList?.isShared.value" class="mk-gray-card-sm mk-conversation-export-exclude flex-align-center flex-wrap gap-2">
    <MkIcon name="icon_pause-round_outlined" class="text-N600!" />
    <span class="text-N600">{{ t('chat.message.replacedByOtherPage') }}</span>
    <!-- 重新加载会话并继续查看 -->
    <el-button v-if="canContinue" link type="primary" class="ml-auto!" @click="messageList?.load()">
      {{ t('chat.message.continueViewing') }}
    </el-button>
  </div>
</template>
