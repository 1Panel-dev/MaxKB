<script setup lang="ts">
import { nextTick, ref, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import type KnowledgeApi from '@/api/admin/workspace/knowledge/knowledge'
import type { KnowledgeItem } from '@/api/types'
import { RESOURCE_TYPE } from '@/api/enums'
import MoveToDialog from '@/components/business/folder-tree/MoveToDialog.vue'
import { FOLDER_ENTRY_ID } from '@/constants/folder'
import { MsgSuccess } from '@/utils/message'

defineOptions({ name: 'MoveKnowledgeAction' })
const { t } = useI18n({ useScope: 'global' })

const props = defineProps<{ api: typeof KnowledgeApi; knowledge: KnowledgeItem; currentFolderId: string; label: string }>()

const loading = defineModel<boolean>('loading', { default: false })

const emit = defineEmits<{ delete: [knowledgeId: string]; move: [knowledgeId: string, folderId: string] }>()

const dialogMounted = ref(false)
const moveToDialogRef = useTemplateRef<{ close: () => void; open: (currentFolderId?: string) => void }>('moveToDialogRef')

function handleOpenMoveKnowledge() {
  dialogMounted.value = true
  return nextTick(() => moveToDialogRef.value?.open(props.knowledge.folder_id ?? props.currentFolderId))
}

function handleMoveKnowledge(targetFolderId: string) {
  if (loading.value) return
  loading.value = true
  return props.api
    .putMoveKnowledge(props.knowledge.id, targetFolderId)
    .finally(() => {
      // 转出当前文件夹会卸载卡片，先释放页面操作状态。
      loading.value = false
    })
    .then(() => {
      MsgSuccess(t('common.messages.moveSuccess'))
      moveToDialogRef.value?.close()
      emit('move', props.knowledge.id, targetFolderId)
      if (props.currentFolderId !== FOLDER_ENTRY_ID.ALL && props.currentFolderId !== targetFolderId) emit('delete', props.knowledge.id)
    })
}

function handleDialogClosed() {
  dialogMounted.value = false
}
</script>

<template>
  <!-- 移动知识库 -->
  <MkDropdownItem @click="handleOpenMoveKnowledge">
    <template #icon><MkIcon name="icon_move2_outlined" /></template>
    <span>{{ label }}</span>
  </MkDropdownItem>

  <MoveToDialog
    v-if="dialogMounted"
    ref="moveToDialogRef"
    :loading="loading"
    :source="RESOURCE_TYPE.KNOWLEDGE"
    @closed="handleDialogClosed"
    @submit="handleMoveKnowledge"
  />
</template>
