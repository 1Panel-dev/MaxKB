<script setup lang="ts">
import { computed, inject, onMounted, ref, useTemplateRef } from 'vue'
import { cloneDeep } from 'lodash'
import { useI18n } from 'vue-i18n'
import type { RerankerSetting } from './types'
import type { ModelItem, ModelProviderItem } from '@/api/types'
import type { NodeModelData } from '@/workflow-canvas/component/node-model-select/types'
import type { WorkflowNodeModel } from '@/workflow-canvas/core/workflow-node'
import type { FormInstance } from 'element-plus'
import NodeCascader from '@/workflow-canvas/component/node-cascader/index.vue'
import NodeModelSelect from '@/workflow-canvas/component/node-model-select/index.vue'
import NodeContainer from '@/workflow-canvas/core/node-container/index.vue'
import { useWorkflowStore } from '@/workflow-canvas/store'
import SearchSetting from './component/SearchSetting.vue'

defineOptions({ name: 'WorkflowRerankerNode' })
const { t } = useI18n({ useScope: 'global' })

const getModel = inject('getModel') as () => WorkflowNodeModel
const resourceScope = inject<string>('resourceScope', 'workspace')
const model = getModel()
const store = useWorkflowStore(resourceScope)
const formRef = useTemplateRef<FormInstance>('formRef')

interface RerankerForm {
  reranker_reference_list: string[][]
  reranker_model_id: string
  reranker_model_id_type: 'default' | 'custom' | 'reference'
  reranker_model_id_reference: string[]
  question_reference_address: string[]
  reranker_setting: RerankerSetting
  show_knowledge: boolean
}

// 一次性补齐旧数据，缺少模型来源的旧节点保留自定义语义。
const defaultForm: RerankerForm = {
  reranker_reference_list: [[]],
  reranker_model_id: '',
  reranker_model_id_type: 'default',
  reranker_model_id_reference: [],
  question_reference_address: [],
  reranker_setting: { top_n: 3, similarity: 0, max_paragraph_char_number: 5000 },
  show_knowledge: false,
}
const savedForm = model.properties.node_data as Partial<RerankerForm> | undefined
model.properties.node_data = {
  ...defaultForm,
  ...savedForm,
  reranker_reference_list: Array.isArray(savedForm?.reranker_reference_list)
    ? savedForm.reranker_reference_list
    : defaultForm.reranker_reference_list,
  reranker_model_id_type: savedForm ? (savedForm.reranker_model_id_type ?? 'custom') : defaultForm.reranker_model_id_type,
  reranker_model_id_reference: Array.isArray(savedForm?.reranker_model_id_reference) ? savedForm.reranker_model_id_reference : [],
  question_reference_address: Array.isArray(savedForm?.question_reference_address) ? savedForm.question_reference_address : [],
  reranker_setting: { ...defaultForm.reranker_setting, ...savedForm?.reranker_setting },
  show_knowledge: savedForm?.show_knowledge ?? false,
}
const formData = computed(() => model.properties.node_data as RerankerForm)

// 标题栏添加重排内容，深拷贝回写以保持节点历史记录的数据独立。
function addReference() {
  formData.value.reranker_reference_list = [...cloneDeep(formData.value.reranker_reference_list), []]
}

// 模型来源与重排参数
const modelOptions = ref<ModelItem[]>([])
const providerOptions = ref<ModelProviderItem[]>([])
const getRerankerModels = inject<() => Promise<ModelItem[]>>('getRerankerModels', () => store.getModelListWithShared({ model_type: 'RERANKER' }))
function refreshModels() {
  return getRerankerModels().then((models) => {
    modelOptions.value = models
  })
}
function updateModel(patch: Partial<NodeModelData>) {
  model.properties.node_data = { ...formData.value, ...patch }
}
const settingRows = computed(() => [
  { label: t('workflow.reranker.score.label'), value: formData.value.reranker_setting.similarity.toFixed(3) },
  { label: t('knowledge.retrieval.topNumber'), value: formData.value.reranker_setting.top_n },
  { label: t('workflow.reranker.maxReferenceCharacters'), value: formData.value.reranker_setting.max_paragraph_char_number },
])
async function validate() {
  return formRef.value?.validate().catch((error) => Promise.reject({ node: model, errMessage: error }))
}
onMounted(() => {
  model.validate = validate
  refreshModels()
  store.getProviderList().then((providers) => {
    providerOptions.value = providers
  })
})
</script>

<template>
  <NodeContainer :node-model="model">
    <h6 class="mk-title-decoration mb-2">{{ t('workflow.node.setting') }}</h6>
    <div class="mk-gray-card">
      <el-form
        ref="formRef"
        :model="formData"
        :validate-on-rule-change="false"
        label-position="top"
        require-asterisk-position="right"
        @submit.prevent
      >
        <!-- 重排内容 -->
        <el-form-item
          class="mk-hide-asterisk mb-0!"
          prop="reranker_reference_list"
          :rules="{ type: 'array', required: true, message: t('workflow.reranker.content.requiredMessage'), trigger: 'change' }"
        >
          <template #label>
            <div class="flex-between">
              <span class="mk-required">{{ t('workflow.reranker.content.label') }}</span>
              <!-- 添加重排内容 -->
              <el-button text type="primary" @click="addReference">
                <MkIcon name="icon_add_outlined" />
              </el-button>
            </div>
          </template>

          <MkFormList v-model="formData.reranker_reference_list" :default-item="[]" :first-row-has-label="false" :show-add-button="false">
            <template #default="{ index }">
              <el-form-item
                class="mb-2! min-w-0 flex-1 small"
                :prop="`reranker_reference_list.${index}`"
                :rules="{ type: 'array', required: true, message: t('workflow.reranker.content.requiredMessage'), trigger: 'change' }"
              >
                <NodeCascader
                  v-model="formData.reranker_reference_list[index]!"
                  :node-model="model"
                  :placeholder="t('workflow.reranker.content.placeholder')"
                />
              </el-form-item>
            </template>
          </MkFormList>
        </el-form-item>
        <!-- 检索参数 -->
        <el-form-item>
          <template #label>
            <div class="flex-between">
              <span>{{ t('knowledge.retrieval.parameters') }}</span>
              <SearchSetting v-model="formData.reranker_setting" />
            </div>
          </template>
          <div class="mk-white-card w-full">
            <ul class="space-y-2">
              <li v-for="row in settingRows" :key="row.label" class="flex gap-4">
                <span class="w-28 shrink-0 text-N600">{{ row.label }}</span>
                <span class="min-w-0 flex-1 truncate" :title="String(row.value)">{{ row.value }}</span>
              </li>
            </ul>
          </div>
        </el-form-item>
        <!-- 检索问题 -->
        <el-form-item
          :label="t('workflow.searchQuestion.label')"
          prop="question_reference_address"
          :rules="{ required: true, message: t('workflow.searchQuestion.requiredMessage'), trigger: 'change' }"
        >
          <NodeCascader
            ref="questionCascaderRef"
            v-model="formData.question_reference_address"
            :node-model="model"
            :placeholder="t('workflow.searchQuestion.placeholder')"
          />
        </el-form-item>
        <!-- 重排模型 -->
        <NodeModelSelect
          :node-model="model"
          :form-data="formData"
          :fields="{ source: 'reranker_model_id_type', id: 'reranker_model_id', reference: 'reranker_model_id_reference' }"
          model-type="RERANKER"
          :label="t('model.types.reranker.label')"
          :options="modelOptions"
          :provider-options="providerOptions"
          :can-edit-params="false"
          can-add
          @update="updateModel"
          @refresh="refreshModels"
        />
        <div class="flex-between">
          <span>{{ t('workflow.showInSources') }}</span>
          <el-switch v-model="formData.show_knowledge" size="small" />
        </div>
      </el-form>
    </div>
  </NodeContainer>
</template>
