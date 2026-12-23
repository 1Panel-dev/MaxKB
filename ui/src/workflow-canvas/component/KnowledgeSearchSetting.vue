<script setup lang="ts">
import { ref, useTemplateRef } from 'vue'
import { cloneDeep } from 'lodash'
import { useI18n } from 'vue-i18n'
import type { KnowledgeSearchSetting } from '@/api/types'
import type { FormInstance } from 'element-plus'
import { KNOWLEDGE_SEARCH_MODE } from '@/api/enums'
import { defaultSearchSetting } from '@/workflow-canvas/config/constants'
import { KNOWLEDGE_SEARCH_MODE_OPTIONS } from '@/constants/knowledge'

defineOptions({ name: 'KnowledgeSearchSetting' })
const { t } = useI18n({ useScope: 'global' })

const setting = defineModel<KnowledgeSearchSetting>({ required: true })
const visible = ref(false)
const formData = ref<KnowledgeSearchSetting>(cloneDeep(defaultSearchSetting))
const formRef = useTemplateRef<FormInstance>('formRef')

function open() {
  formData.value = cloneDeep(setting.value)
  visible.value = true
}

// 全文检索从 0 开始，向量与混合检索使用默认相似度。
function changeSearchMode() {
  formData.value.similarity = formData.value.search_mode === KNOWLEDGE_SEARCH_MODE.KEYWORDS ? 0 : defaultSearchSetting.similarity
}

function submit() {
  formRef.value?.validate((valid) => {
    if (!valid) return
    setting.value = cloneDeep(formData.value)
    visible.value = false
  })
}
function resetData() {
  formData.value = cloneDeep(defaultSearchSetting)
  formRef.value?.clearValidate()
}
</script>

<template>
  <!-- 配置知识库检索参数 -->
  <el-button text type="primary" @click.stop="open"><MkIcon name="icon_setting" /></el-button>
  <MkDialog v-model="visible" :title="t('common.parameters.settingsTitle')" @closed="resetData">
    <el-form ref="formRef" :model="formData" :validate-on-rule-change="false" label-position="top" require-asterisk-position="right" @submit.prevent>
      <el-form-item :label="t('knowledge.retrieval.mode')">
        <!-- 选择检索模式 -->
        <el-radio-group v-model="formData.search_mode" class="space-y-2" @change="changeSearchMode">
          <template v-for="option in KNOWLEDGE_SEARCH_MODE_OPTIONS" :key="option.value">
            <el-card shadow="hover" class="w-full" :class="{ 'border-primary!': formData.search_mode === option.value }">
              <el-radio :value="option.value" class="mk-card-radio">
                <h6>{{ option.label }}</h6>
                <span class="block text-sm text-N600">{{ option.description }}</span>
              </el-radio>
            </el-card>
          </template>
        </el-radio-group>
      </el-form-item>
      <div class="grid grid-cols-2 gap-3">
        <el-form-item>
          <template #label>
            <span class="flex-align-center gap-1">
              {{ t('knowledge.retrieval.similarity.label') }}
              <MkTooltip :content="t('knowledge.retrieval.similarity.description')" placement="right">
                <MkIcon name="icon_info_outlined" class="text-N600!" />
              </MkTooltip>
            </span>
          </template>
          <el-input-number
            v-model="formData.similarity"
            :min="0"
            :max="formData.search_mode === KNOWLEDGE_SEARCH_MODE.BLEND ? 2 : 1"
            :precision="3"
            :step="0.1"
            :value-on-clear="0"
            controls-position="right"
            align="left"
          />
        </el-form-item>
        <el-form-item :label="t('knowledge.retrieval.topNumber')">
          <el-input-number v-model="formData.top_n" :min="1" :max="10000" :precision="0" :value-on-clear="1" controls-position="right" align="left" />
        </el-form-item>
      </div>
      <el-form-item :label="t('knowledge.retrieval.maxReferenceCharacters')">
        <MkSlider v-model="formData.max_paragraph_char_number" show-input :min="500" :max="100000" />
      </el-form-item>
    </el-form>
    <template #footer>
      <!-- 取消编辑检索参数 -->
      <el-button plain @click="visible = false">{{ t('common.actions.cancel') }}</el-button>
      <!-- 保存检索参数 -->
      <el-button type="primary" @click="submit">{{ t('common.actions.save') }}</el-button>
    </template>
  </MkDialog>
</template>
