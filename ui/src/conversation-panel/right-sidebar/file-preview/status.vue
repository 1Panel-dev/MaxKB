<script setup lang="ts">
import { useI18n } from 'vue-i18n'

defineOptions({ name: 'FilePreviewStatus' })

defineProps<{ loading: boolean; error: string }>()

const { t } = useI18n({ useScope: 'global' })
</script>

<template>
  <!-- 预览加载中与加载失败的遮罩，覆盖整个预览区域 -->
  <div v-if="loading" class="absolute inset-0 flex-center gap-2 bg-white text-N600">
    <LoadingIcon />
    <span>{{ t('chat.filePreview.loading') }}</span>
  </div>
  <el-empty v-else-if="error" class="absolute inset-0 bg-white" :description="error" :image-size="80" />
</template>
