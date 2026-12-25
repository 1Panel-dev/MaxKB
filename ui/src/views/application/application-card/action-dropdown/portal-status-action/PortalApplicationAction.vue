<script setup lang="ts">
import { computed, nextTick, ref, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import type SystemResourceApplicationApi from '@/api/admin/system/resource-management/application/application'
import type ApplicationApi from '@/api/admin/workspace/application/application'
import type { ApplicationDetail, ApplicationPortalCategoryPayload } from '@/api/types'
import PortalCategoryDialog from '../../../components/PortalCategoryDialog.vue'
import { MsgConfirm, MsgSuccess } from '@/utils/message'
import perm from '@/permission'

defineOptions({ name: 'PortalApplicationAction' })

const { t } = useI18n({ useScope: 'global' })

const props = defineProps<{ api: typeof ApplicationApi | typeof SystemResourceApplicationApi; application: ApplicationDetail }>()
const loading = defineModel<boolean>('loading', { default: false })
const emit = defineEmits<{ refresh: [] }>()

const dialogMounted = ref(false)
const portalCategoryDialogRef = useTemplateRef<InstanceType<typeof PortalCategoryDialog>>('portalCategoryDialogRef')

/** 依据 api 是否含工作空间独有方法区分工作空间/系统资源管理场景，用于选择对应权限。 */
const isSystem = computed(() => !('putMoveApplication' in props.api))

/** 上下架权限：未授权时隐藏对应入口。 */
const canPortalUp = computed(() => (isSystem.value ? perm.application.system.portalUp() : perm.application.workspace.portalUp(props.application.id)))
const canPortalDown = computed(() =>
  isSystem.value ? perm.application.system.portalDown() : perm.application.workspace.portalDown(props.application.id),
)

/** 上架到门户：仅已发布可上架。 */
const canUp = computed(() => canPortalUp.value && Boolean(props.application.is_publish))

function handleOpenPortalUp() {
  if (loading.value || dialogMounted.value || props.application.is_portal || !canUp.value) return
  dialogMounted.value = true
  return nextTick(() => portalCategoryDialogRef.value?.open())
}

function handlePortalUp(payload: ApplicationPortalCategoryPayload) {
  if (loading.value || props.application.is_portal || !canUp.value) return
  loading.value = true
  return props.api
    .putApplicationPortalUp(props.application.id, payload)
    .then(() => {
      portalCategoryDialogRef.value?.close()
      loading.value = false
      emit('refresh')
      MsgSuccess(t('application.portal.upSuccess'))
    })
    .catch(() => {})
    .finally(() => {
      loading.value = false
    })
}

function handlePortalDown() {
  if (loading.value || !props.application.is_portal || !canPortalDown.value) return
  return MsgConfirm(t('application.portal.downConfirmTitle', { name: props.application.name }), t('application.portal.downConfirmContent'), {
    confirmButtonText: t('application.portal.downButton'),
  })
    .then(() => {
      if (loading.value || !props.application.is_portal || !canPortalDown.value) return
      loading.value = true
      return props.api.putApplicationPortalDown(props.application.id).then(() => {
        loading.value = false
        emit('refresh')
        MsgSuccess(t('application.portal.downSuccess'))
      })
    })
    .catch(() => {})
    .finally(() => {
      loading.value = false
    })
}
</script>

<template>
  <!-- 上架到门户：仅已发布、未上架且有权限时展示 -->
  <MkDropdownItem v-if="!application.is_portal && canUp" :disabled="loading" @click="handleOpenPortalUp">
    <template #icon>
      <MkIcon name="icon_launch_outlined1" />
    </template>
    <span>{{ t('application.portal.up') }}</span>
  </MkDropdownItem>
  <!-- 从门户下架 -->
  <MkDropdownItem v-if="application.is_portal && canPortalDown" :disabled="loading" @click="handlePortalDown">
    <template #icon>
      <MkIcon name="icon_remove_outlined" />
    </template>
    <span>{{ t('application.portal.down') }}</span>
  </MkDropdownItem>
  <PortalCategoryDialog
    v-if="dialogMounted"
    ref="portalCategoryDialogRef"
    :api="api"
    :title="t('application.portal.up')"
    :confirm-text="t('application.portal.upButton')"
    :loading="loading"
    @submit="handlePortalUp"
    @closed="dialogMounted = false"
  />
</template>
