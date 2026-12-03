<script setup lang="ts">
import { computed, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import DisplaySettingDialog from './DisplaySettingDialog.vue'
import XpackDisplaySettingDialog from './XpackDisplaySettingDialog.vue'
import { useStore } from '@/stores/admin'

const { t } = useI18n({ useScope: 'global' })

defineOptions({ name: 'ButtonDisplaySetting' })

const { auth } = useStore()
const displaySettingDialog = computed(() => (auth.isEE || auth.isPE ? XpackDisplaySettingDialog : DisplaySettingDialog))
const dialogRef = useTemplateRef<InstanceType<typeof DisplaySettingDialog>>('dialogRef')

function handleOpenDisplaySetting() {
  dialogRef.value?.open()
}
</script>

<template>
  <!-- 设置对话显示 -->
  <el-button plain @click="handleOpenDisplaySetting">
    <MkIcon name="icon_setting" />
    <span>{{ t('application.overview.display.title') }}</span>
  </el-button>
  <component :is="displaySettingDialog" ref="dialogRef" />
</template>
