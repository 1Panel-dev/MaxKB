<script setup lang="ts">
import { provide, toRef } from 'vue'
import { MESSAGE_RECORD_ID_KEY, MESSAGE_STREAMING_KEY } from '../index'
import { useShareLinkStoreOptional } from './index'

defineOptions({ name: 'ShareMessageRow' })

const props = defineProps<{
  active: boolean
  recordId?: string
  streaming?: boolean
}>()
const shareLink = useShareLinkStoreOptional()
// 消息内容据此定位所属轮次：编辑提问时截断该轮及之后的对话，分享入口预先勾选该轮
provide(MESSAGE_RECORD_ID_KEY, toRef(props, 'recordId'))
// 内容项据此判断所属回答是否仍在输出
provide(MESSAGE_STREAMING_KEY, toRef(props, 'streaming'))
</script>

<template>
  <!-- 单一结构：slot 层级固定，进出分享模式只切换样式与勾选框，消息内容组件不重建，展开状态得以保留 -->
  <div :class="{ 'flex items-center gap-3': active && shareLink }">
    <!-- 选择当前问答轮次 -->
    <el-checkbox
      v-if="active && shareLink"
      :model-value="shareLink.isSelected(recordId)"
      :disabled="shareLink.isDisabled(recordId)"
      class="mt-3 shrink-0"
      @change="shareLink.toggle(recordId)"
    />
    <!-- 分享模式下点击消息区域切换整轮选择 -->
    <div
      class="min-w-0 flex-1"
      :class="
        active && shareLink
          ? [
              'rounded-xl p-3',
              shareLink.isDisabled(recordId) ? 'cursor-default' : 'cursor-pointer hover:bg-N900/8',
              { 'bg-N900/8': shareLink.isSelected(recordId) },
            ]
          : ''
      "
      @click="active && shareLink?.toggle(recordId)"
    >
      <div :class="{ 'pointer-events-none select-none': active && shareLink }">
        <slot />
      </div>
    </div>
  </div>
</template>
