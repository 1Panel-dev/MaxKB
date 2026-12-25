<script setup lang="ts">
import { nextTick, ref, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import type ApplicationApi from '@/api/admin/workspace/application/application'
import type { ApplicationPortalCategoryPayload } from '@/api/types'
import PortalCategoryDialog from '../../../components/PortalCategoryDialog.vue'
import { MsgSuccess } from '@/utils/message'

defineOptions({ name: 'BatchEditPortalCategoryAction' })

const { t } = useI18n({ useScope: 'global' })
const props = defineProps<{ api: typeof ApplicationApi; applicationIds: string[] }>()
const emit = defineEmits<{ refresh: [] }>()

const loading = ref(false)
const dialogMounted = ref(false)
const selectedApplicationIds = ref<string[]>([])
const portalCategoryDialogRef = useTemplateRef<InstanceType<typeof PortalCategoryDialog>>('portalCategoryDialogRef')

function handleOpenBatchEditPortalCategory() {
  if (loading.value || dialogMounted.value || !props.applicationIds.length) return
  selectedApplicationIds.value = [...props.applicationIds]
  dialogMounted.value = true
  return nextTick(() => portalCategoryDialogRef.value?.open())
}

function handleBatchEditPortalCategory(payload: ApplicationPortalCategoryPayload) {
  if (loading.value || !selectedApplicationIds.value.length) return
  loading.value = true
  return props.api
    .putBatchApplicationPortalCategories({ id_list: [...selectedApplicationIds.value], category_ids: payload.category_ids })
    .then(({ success_count, failed_count }) => {
      // TODO
      if (failed_count > 0) {
        MsgSuccess(t('application.portal.batchEditResult', { successCount: success_count, failedCount: failed_count }, success_count))
      } else {
        MsgSuccess(t('application.portal.batchEditSuccess', { count: success_count }, success_count))
      }
      portalCategoryDialogRef.value?.close()
      emit('refresh')
    })
    .catch(() => {})
    .finally(() => {
      loading.value = false
    })
}
</script>

<template>
  <!-- 批量编辑上架分类 -->
  <el-button type="primary" plain :disabled="!applicationIds.length" :loading="loading" @click="handleOpenBatchEditPortalCategory">
    {{ t('application.portal.editCategory') }}
  </el-button>
  <PortalCategoryDialog
    v-if="dialogMounted"
    ref="portalCategoryDialogRef"
    :api="api"
    :title="t('application.portal.editCategory')"
    :confirm-text="t('common.actions.save')"
    :loading="loading"
    @submit="handleBatchEditPortalCategory"
    @closed="dialogMounted = false"
  />
</template>
