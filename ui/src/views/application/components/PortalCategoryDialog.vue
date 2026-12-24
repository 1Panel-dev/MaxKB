<script setup lang="ts">
import { nextTick, reactive, ref } from 'vue'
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

function loadCategoryOptions(categoryIds: string[]) {
  categoryOptionsLoading.value = true
  return PortalSettingApi.getPortalCategoryOptions()
    .then(async (categories) => {
      categoryOptions.value = categories
      // 选项渲染完成后再回填，避免短暂显示分类 ID。
      await nextTick()
      form.category_ids = categoryIds
    })
    .catch(() => {})
    .finally(() => {
      categoryOptionsLoading.value = false
    })
}

function open(categoryIds: string[] = []) {
  form.category_ids = []
  visible.value = true
  return loadCategoryOptions([...categoryIds])
}

function close() {
  visible.value = false
}

function handleSubmit() {
  if (props.loading) return
  emit('submit', { category_ids: [...form.category_ids] })
}

defineExpose({ open, close })
</script>

<template>
  <MkDialog v-model="visible" :title="title" @closed="emit('closed')">
    <el-form :model="form" label-position="top" require-asterisk-position="right" @submit.prevent>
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
