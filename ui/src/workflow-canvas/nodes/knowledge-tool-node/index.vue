<script setup lang="ts">
import { computed, inject, nextTick, onBeforeUnmount, onMounted, useTemplateRef } from 'vue'
import { camelCase, pickBy } from 'lodash'
import { useI18n } from 'vue-i18n'
import type { KnowledgeToolField } from './constant'
import type { KnowledgeToolFunction, KnowledgeToolNodeForm, KnowledgeToolParam } from './types'
import type { NodeSearchScopeData } from '@/workflow-canvas/component/node-search-scope/types'
import type { WorkflowNodeModel } from '@/workflow-canvas/core/workflow-node'
import type { FormInstance } from 'element-plus'
import NodeCascader from '@/workflow-canvas/component/node-cascader/index.vue'
import { getNodeReferenceError } from '@/workflow-canvas/component/node-cascader/node-reference'
import NodeSearchScope from '@/workflow-canvas/component/node-search-scope/index.vue'
import NodeContainer from '@/workflow-canvas/core/node-container/index.vue'
import { createAnchorGuard, handleNodeWheel } from '@/workflow-canvas/core/utils'
import { createCustomParam, createParams, KNOWLEDGE_TOOL_FIELDS } from './constant'

defineOptions({ name: 'WorkflowKnowledgeToolNode' })
const { t } = useI18n({ useScope: 'global' })

const getModel = inject('getModel') as () => WorkflowNodeModel
const model = getModel()
const formRef = useTemplateRef<FormInstance>('formRef')

const savedForm = model.properties.node_data as Partial<KnowledgeToolNodeForm> | undefined
const initialFunction = savedForm?.function_name ?? 'search_knowledge'
const defaultParams = createParams(initialFunction)
model.properties.node_data = {
  knowledge_id_list: savedForm?.knowledge_id_list ?? [],
  knowledge_list: savedForm?.knowledge_list ?? [],
  search_scope_type: savedForm?.search_scope_type ?? 'custom',
  search_scope_source: savedForm?.search_scope_source ?? 'knowledge',
  search_scope_reference: savedForm?.search_scope_reference ?? [],
  function_name: initialFunction,
  params: { ...defaultParams, ...pickBy(savedForm?.params, (_param, name) => name in defaultParams) },
} satisfies KnowledgeToolNodeForm

const formData = computed(() => model.properties.node_data as KnowledgeToolNodeForm)
const functionNames = Object.keys(KNOWLEDGE_TOOL_FIELDS) as KnowledgeToolFunction[]
const fields = computed(() =>
  KNOWLEDGE_TOOL_FIELDS[formData.value.function_name].map((field) => ({ field, param: formData.value.params[field.name]! })),
)
const selectedKnowledge = computed(() => {
  const knowledgeById = new Map(formData.value.knowledge_list.map((knowledge) => [knowledge.id, knowledge]))
  return formData.value.knowledge_id_list.map((id) => knowledgeById.get(id) ?? { id })
})

function updateKnowledge(knowledge: KnowledgeToolNodeForm['knowledge_list']) {
  formData.value.knowledge_id_list = knowledge.map(({ id }) => id)
  formData.value.knowledge_list = knowledge.map(({ id, name, type, embedding_model_id }) => ({ id, name, type, embedding_model_id }))
  nextTick(() => formRef.value?.validateField('knowledge_id_list').catch(() => undefined))
}

function updateSearchScope(patch: Partial<NodeSearchScopeData>) {
  model.properties.node_data = { ...formData.value, ...patch }
  if (patch.search_scope_type) nextTick(() => formRef.value?.clearValidate('knowledge_id_list'))
}

// 各函数参数不同，切换后重新生成。
function changeFunction(functionName: KnowledgeToolFunction) {
  model.properties.node_data = { ...formData.value, function_name: functionName, params: createParams(functionName) }
  nextTick(() => formRef.value?.clearValidate())
}

function changeSource(field: KnowledgeToolField, source: KnowledgeToolParam['source']) {
  formData.value.params[field.name] = source === 'referencing' ? { source, value: [] } : createCustomParam(field)
  nextTick(() => formRef.value?.clearValidate(`params.${field.name}.value`))
}

function validateParam(field: KnowledgeToolField) {
  const param = formData.value.params[field.name]!
  const isEmpty =
    param.value === null || (typeof param.value === 'string' && !param.value.trim()) || (Array.isArray(param.value) && !param.value.length)
  if (isEmpty) return field.required ? Promise.reject(t('common.validation.inputFieldRequired', { label: field.name })) : Promise.resolve()
  if (param.source === 'custom') return Promise.resolve()
  const error = getNodeReferenceError(model, param.value, false)
  return error ? Promise.reject(t(`workflow.referenceVariable.${error}`)) : Promise.resolve()
}

async function validate() {
  return formRef.value?.validate().catch((error) => Promise.reject({ node: model, errMessage: error }))
}

const anchorGuard = createAnchorGuard(model)
onMounted(() => {
  model.validate = validate
})
onBeforeUnmount(() => anchorGuard.reset())
</script>

<template>
  <NodeContainer :node-model="model">
    <h6 class="mk-title-decoration mb-2">{{ t('workflow.node.setting') }}</h6>
    <el-form ref="formRef" :model="formData" :validate-on-rule-change="false" label-position="top" hide-required-asterisk @submit.prevent>
      <div class="mk-gray-card">
        <!-- 检索范围 -->
        <el-form-item
          prop="knowledge_id_list"
          :rules="{
            type: 'array',
            required: formData.search_scope_type === 'custom',
            message: t('workflow.searchScope.placeholder'),
            trigger: 'change',
          }"
        >
          <div class="w-full">
            <NodeSearchScope
              :node-model="model"
              :form-data="formData"
              :selected-knowledge="selectedKnowledge"
              @update="updateSearchScope"
              @update:knowledge="updateKnowledge"
            />
          </div>
        </el-form-item>
        <!-- 选择函数 -->
        <el-form-item>
          <template #label>
            <span class="mk-required">{{ t('workflow.knowledgeTool.function.label') }}</span>
          </template>
          <el-select
            :model-value="formData.function_name"
            :teleported="false"
            @wheel="handleNodeWheel"
            @update:model-value="changeFunction"
            @visible-change="anchorGuard.setOverlayVisible('function', $event)"
          >
            <el-option v-for="name in functionNames" :key="name" :label="t(`workflow.knowledgeTool.function.${camelCase(name)}`)" :value="name" />
          </el-select>
        </el-form-item>
        <!-- 函数参数 -->
        <el-form-item
          v-for="{ field, param } in fields"
          :key="`${formData.function_name}.${field.name}`"
          :prop="`params.${field.name}.value`"
          :rules="{ validator: () => validateParam(field), trigger: param.source === 'referencing' ? 'change' : 'blur' }"
        >
          <template #label>
            <div class="flex-between">
              <span class="flex-align-center gap-1">
                <span :class="{ 'mk-required': field.required }">{{ field.name }}</span>
                <MkTooltip :content="t(`workflow.knowledgeTool.params.${camelCase(field.name)}`)" placement="right">
                  <MkIcon name="icon_info_outlined" class="text-N600!" />
                </MkTooltip>
              </span>
              <!-- 选择参数来源 -->
              <el-select
                :model-value="param.source"
                :validate-event="false"
                :teleported="false"
                size="small"
                class="w-22!"
                @update:model-value="changeSource(field, $event)"
                @visible-change="anchorGuard.setOverlayVisible(`${field.name}-source`, $event)"
              >
                <el-option :label="t('common.options.referenceVariable')" value="referencing" />
                <el-option :label="t('common.options.custom')" value="custom" />
              </el-select>
            </div>
          </template>
          <NodeCascader
            v-if="param.source === 'referencing'"
            v-model="param.value"
            :node-model="model"
            :placeholder="t('workflow.referenceVariable.placeholder')"
          />
          <el-input-number
            v-else-if="field.type === 'number'"
            :model-value="param.value as number"
            :min="field.min"
            :max="field.max"
            :precision="0"
            class="w-full!"
            controls-position="right"
            @update:model-value="param.value = $event ?? null"
          />
          <el-input v-else v-model="param.value as string" :placeholder="t('common.placeholders.input')" />
        </el-form-item>
      </div>
    </el-form>
  </NodeContainer>
</template>
