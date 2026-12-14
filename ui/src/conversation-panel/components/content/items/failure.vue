<script setup lang="ts">
import { useI18n } from 'vue-i18n'

defineOptions({ name: 'ConversationFailureContent' })

const { t } = useI18n({ useScope: 'global' })
defineProps<{
  content: { content?: string | null }
}>()
</script>

<template>
  <div class="flex-align-center gap-2">
    <MkIcon name="icon_warning_filled" class="text-danger!" />
    <!-- 错误信息常含长 URL、JSON 等不可断开的字符串，允许任意位置换行，避免撑出横向滚动条 -->
    <span class="min-w-0 wrap-anywhere text-[16px]">{{ content.content || t('chat.message.errorOccurred') }}</span>
  </div>
</template>

<style scoped lang="scss"></style>
