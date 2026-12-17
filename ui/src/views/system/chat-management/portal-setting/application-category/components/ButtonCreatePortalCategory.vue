<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import PortalSettingApi from '@/api/admin/system/chat-management/portal-setting'
import { MsgSuccess, MsgWarning } from '@/utils/message'

defineOptions({ name: 'ButtonCreatePortalCategory' })

const { t } = useI18n({ useScope: 'global' })
const props = defineProps<{ disabled: boolean }>()
const emit = defineEmits<{ refresh: [] }>()
const visible = ref(false)
const loading = ref(false)
const content = ref('')
const categoryNames = computed(() =>
  content.value
    .split('\n')
    .map((name) => name.trim())
    .filter(Boolean),
)

function handleOpenCreatePortalCategory() {
  if (props.disabled || loading.value) return
  visible.value = true
}

function handleCreatePortalCategories() {
  if (props.disabled || loading.value || !categoryNames.value.length) return
  if (categoryNames.value.some((name) => name.length > 64)) {
    MsgWarning(t('common.validation.lengthRange', { min: 1, max: 64 }))
    return
  }
  loading.value = true
  return PortalSettingApi.postPortalCategories({ names: categoryNames.value })
    .then(({ created_count }) => {
      MsgSuccess(t('portal.applicationCategory.createSuccess', { count: created_count }, created_count))
      visible.value = false
      emit('refresh')
    })
    .catch(() => {
      // 请求层已提示后端返回的错误；超限时后端仍会写入可创建的分类，刷新列表展示已入库数据。
      visible.value = false
      emit('refresh')
    })
    .finally(() => {
      loading.value = false
    })
}

function handleBeforeClose(done: () => void) {
  if (!loading.value) done()
}
</script>

<template>
  <!-- 创建分类 -->
  <el-button type="primary" :disabled="disabled" @click="handleOpenCreatePortalCategory">
    {{ t('common.actions.create') }}
  </el-button>
  <MkDialog v-model="visible" :title="t('portal.applicationCategory.createCategory')" :before-close="handleBeforeClose" @closed="content = ''">
    <el-input v-model="content" type="textarea" :rows="7" :placeholder="t('portal.applicationCategory.batchPlaceholder')" />
    <template #footer>
      <!-- 取消创建分类 -->
      <el-button plain :disabled="loading" @click="visible = false">{{ t('common.actions.cancel') }}</el-button>
      <!-- 提交创建分类 -->
      <el-button type="primary" :loading="loading" :disabled="disabled || !categoryNames.length" @click="handleCreatePortalCategories">
        {{ t('common.actions.create') }}
      </el-button>
    </template>
  </MkDialog>
</template>
