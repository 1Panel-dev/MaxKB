<script setup lang="ts">
import { nextTick, ref, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import type SystemResourceApplicationApi from '@/api/admin/system/resource-management/application/application'
import type ApplicationApi from '@/api/admin/workspace/application/application'
import type { ApplicationDetail, ApplicationPortalCategoryPayload } from '@/api/types'
import PortalCategoryDialog from '../../../components/PortalCategoryDialog.vue'
import { MsgSuccess } from '@/utils/message'

defineOptions({ name: 'EditPortalCategoryAction' })

const { t } = useI18n({ useScope: 'global' })
const props = defineProps<{
  api: typeof ApplicationApi | typeof SystemResourceApplicationApi
  application: ApplicationDetail
  label: string
}>()
const loading = defineModel<boolean>('loading', { default: false })
const emit = defineEmits<{ refresh: [] }>()

const dialogMounted = ref(false)
const portalCategoryDialogRef = useTemplateRef<InstanceType<typeof PortalCategoryDialog>>('portalCategoryDialogRef')

function handleOpenEditPortalCategory() {
  if (loading.value || dialogMounted.value || !props.application.is_portal) return
  dialogMounted.value = true
  return nextTick(() => portalCategoryDialogRef.value?.open(props.application.category_ids))
}

function handleEditPortalCategory(payload: ApplicationPortalCategoryPayload) {
  if (loading.value || !props.application.is_portal) return
  loading.value = true
  return props.api
    .putApplicationPortalCategories(props.application.id, payload)
    .then(() => {
      portalCategoryDialogRef.value?.close()
      MsgSuccess(t('common.messages.saveSuccess'))
      loading.value = false
      emit('refresh')
    })
    .catch(() => {})
    .finally(() => {
      loading.value = false
    })
}
</script>

<template>
  <!-- 编辑智能体上架分类 -->
  <MkDropdownItem :disabled="loading" @click="handleOpenEditPortalCategory">
    <template #icon><MkIcon name="icon_tag" /></template>
    <span>{{ label }}</span>
  </MkDropdownItem>
  <PortalCategoryDialog
    v-if="dialogMounted"
    ref="portalCategoryDialogRef"
    :api="api"
    :title="label"
    :confirm-text="t('common.actions.save')"
    :loading="loading"
    @submit="handleEditPortalCategory"
    @closed="dialogMounted = false"
  />
</template>
