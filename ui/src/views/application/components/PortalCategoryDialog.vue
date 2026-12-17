<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ApplicationPortalCategoryPayload, PortalCategoryOption } from '@/api/types'
import PortalSettingApi from '@/api/admin/system/chat-management/portal-setting'

defineOptions({ name: 'PortalCategoryDialog' })

const { t } = useI18n({ useScope: 'global' })
const props = withDefaults(defineProps<{ title: string; confirmText: string; loading?: boolean }>(), { loading: false })
const emit = defineEmits<{ submit: [payload: ApplicationPortalCategoryPayload]; closed: [] }>()

const visible = ref(false)
const categoryOptions = ref<PortalCategoryOption[]>([])
const categoryOptionsLoading = ref(false)
const form = reactive<ApplicationPortalCategoryPayload>({ category_ids: [] })

function loadCategoryOptions() {
  categoryOptionsLoading.value = true
  return PortalSettingApi.getPortalCategoryOptions()
    .then((categories) => {
      categoryOptions.value = categories
    })
    .catch(() => {})
    .finally(() => {
      categoryOptionsLoading.value = false
    })
}

function open(categoryIds: string[] = []) {
  form.category_ids = [...categoryIds]
  visible.value = true
  return loadCategoryOptions()
}

function close() {
  visible.value = false
}

function handleBeforeClose(done: () => void) {
  if (!props.loading) done()
}

function handleSubmit() {
  if (props.loading) return
  emit('submit', { category_ids: [...form.category_ids] })
}

defineExpose({ open, close })
</script>

<template>
  <MkDialog v-model="visible" :title="title" :before-close="handleBeforeClose" @closed="emit('closed')">
    <el-form :model="form" label-position="top" @submit.prevent>
      <el-form-item :label="t('application.portal.category')">
        <el-select
          v-model="form.category_ids"
          :loading="categoryOptionsLoading"
          multiple
          filterable
          clearable
          fit-input-width
          :reserve-keyword="false"
          :placeholder="t('common.placeholders.select')"
        >
          <template v-for="category in categoryOptions" :key="category.id">
            <el-option :label="category.name" :value="category.id" />
          </template>
        </el-select>
      </el-form-item>
    </el-form>
    <template #footer>
      <!-- 取消分类选择 -->
      <el-button plain :disabled="loading" @click="close">{{ t('common.actions.cancel') }}</el-button>
      <!-- 提交分类选择 -->
      <el-button type="primary" :loading="loading" @click="handleSubmit">{{ confirmText }}</el-button>
    </template>
  </MkDialog>
</template>
