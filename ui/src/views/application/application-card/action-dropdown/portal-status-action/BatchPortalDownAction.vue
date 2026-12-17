<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import type ApplicationApi from '@/api/admin/workspace/application/application'
import { MsgConfirm, MsgSuccess } from '@/utils/message'

defineOptions({ name: 'BatchPortalDownAction' })

const { t } = useI18n({ useScope: 'global' })
const props = defineProps<{ api: typeof ApplicationApi; applicationIds: string[] }>()
const emit = defineEmits<{ refresh: [] }>()
const loading = ref(false)

function handleBatchPortalDown() {
  if (loading.value || !props.applicationIds.length) return
  const applicationIds = [...props.applicationIds]
  return MsgConfirm(t('application.portal.batchDownConfirmTitle', { count: applicationIds.length }, applicationIds.length), undefined, {
    confirmButtonText: t('application.portal.downButton'),
  })
    .then(() => {
      if (loading.value) return
      loading.value = true
      return props.api.putBatchApplicationPortalDown({ id_list: applicationIds }).then(({ success_count, failed_count }) => {
        // TODO
        if (failed_count > 0) {
          MsgSuccess(t('application.portal.batchDownResult', { successCount: success_count, failedCount: failed_count }, success_count))
        } else {
          MsgSuccess(t('application.portal.batchDownSuccess', { count: success_count }, success_count))
        }
        emit('refresh')
      })
    })
    .catch(() => {})
    .finally(() => {
      loading.value = false
    })
}
</script>

<template>
  <!-- 批量从门户下架 -->
  <el-button type="primary" plain :disabled="!applicationIds.length" :loading="loading" @click="handleBatchPortalDown">
    {{ t('application.portal.down') }}
  </el-button>
</template>
