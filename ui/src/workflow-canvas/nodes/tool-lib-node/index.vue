<script setup lang="ts">
import { computed, inject, onMounted, useTemplateRef } from 'vue'
import { cloneDeep } from 'lodash'
import { useI18n } from 'vue-i18n'
import type { ToolInputField } from '@/api/types'
import type { WorkflowNodeModel } from '@/workflow-canvas/core/workflow-node'
import type { FormInstance } from 'element-plus'
import NodeCascader from '@/workflow-canvas/component/node-cascader/index.vue'
import NodeContainer from '@/workflow-canvas/core/node-container/index.vue'
import { isLastNode } from '@/workflow-canvas/core/utils'
import { useWorkflowStore } from '@/workflow-canvas/store'
import { WorkflowMode } from '@/workflow-canvas/types'

defineOptions({ name: 'WorkflowToolLibNode' })

const { t } = useI18n({ useScope: 'global' })

type ToolNodeInputField =
  | (Omit<ToolInputField, 'source'> & { source: 'reference'; value: string[] })
  | (Omit<ToolInputField, 'source'> & { source: 'custom'; value: string })

interface ToolLibNodeForm {
  input_field_list: ToolNodeInputField[]
  is_result?: boolean
  name?: string
  tool_lib_id?: string
}

const getModel = inject('getModel') as () => WorkflowNodeModel
const workflowMode = inject<WorkflowMode>('workflowMode', WorkflowMode.Application)
const model = getModel()
const store = useWorkflowStore(inject<string>('resourceScope', 'workspace'))

const formRef = useTemplateRef<FormInstance>('formRef')

// 新节点默认不返回内容，旧节点缺少开关时继续按末尾节点兼容。
const defaultForm: ToolLibNodeForm = {
  input_field_list: [],
  is_result: false,
}
const savedForm = model.properties.node_data as Partial<ToolLibNodeForm> | undefined
model.properties.node_data = {
  ...defaultForm,
  ...savedForm,
  input_field_list: Array.isArray(savedForm?.input_field_list) ? savedForm.input_field_list : defaultForm.input_field_list,
  is_result: savedForm ? savedForm.is_result : defaultForm.is_result,
}

const formData = computed<ToolLibNodeForm>({
  get: () => model.properties.node_data as ToolLibNodeForm,
  set: (value) => (model.properties.node_data = value),
})

const showReturnContent = computed(() =>
  [WorkflowMode.Application, WorkflowMode.ApplicationLoop, WorkflowMode.Tool, WorkflowMode.ToolLoop].includes(workflowMode),
)

// 工具参数按名称和来源合并，保留已有引用或自定义值。
function createInputField(field: ToolInputField, previousFields: ToolNodeInputField[]): ToolNodeInputField {
  const previousField = previousFields.find((item) => item.name === field.name && item.source === field.source)
  if (field.source === 'reference') {
    return {
      ...field,
      source: 'reference',
      value: previousField?.source === 'reference' ? cloneDeep(previousField.value) : [],
    }
  }
  return {
    ...field,
    source: 'custom',
    value: previousField?.source === 'custom' ? previousField.value : '',
  }
}

function refreshToolFields() {
  const toolId = formData.value.tool_lib_id
  if (!toolId) {
    model.properties.status = 500
    return
  }

  store.force
    .getToolById(toolId)
    .then((tool) => {
      const previousFields = formData.value.input_field_list
      formData.value.name = tool.name
      formData.value.input_field_list = (tool.input_field_list ?? []).map((field) => createInputField(field, previousFields))
      model.properties.status = tool.is_active ? 200 : 500
    })
    .catch(() => {
      model.properties.status = 500
    })
}

function validate() {
  return formRef.value?.validate().catch((error) => Promise.reject({ node: model, errMessage: error })) ?? Promise.resolve()
}
onMounted(() => {
  if (formData.value.is_result === undefined && isLastNode(model)) formData.value.is_result = true
  refreshToolFields()
  model.validate = validate
})
</script>

<template>
  <NodeContainer :node-model="model">
    <h6 class="mk-title-decoration mb-2">{{ t('workflow.node.setting') }}</h6>

    <div class="mk-gray-card">
      <el-form ref="formRef" :model="formData" :validate-on-rule-change="false" label-position="top" hide-required-asterisk @submit.prevent>
        <!-- 输入参数 -->
        <h6 class="mb-2">{{ t('execution.details.inputParams') }}</h6>
        <template v-if="formData.input_field_list.length">
          <div class="mk-white-card">
            <el-form-item
              v-for="(field, index) in formData.input_field_list"
              :key="`${field.name}-${index}`"
              :prop="`input_field_list.${index}.value`"
              :rules="{
                required: field.is_required,
                message:
                  field.source === 'reference'
                    ? t('dynamicForm.fields.parameter.selectRequiredMessage')
                    : t('dynamicForm.fields.parameter.requiredMessage'),
                trigger: field.source === 'reference' ? 'change' : 'blur',
              }"
            >
              <template #label>
                <div class="flex-align-center w-full gap-1">
                  <span class="max-w-40 truncate" :class="{ 'mk-required': field.is_required }" :title="field.name">{{ field.name }}</span>
                  <MkTooltip v-if="field.desc" :content="field.desc" effect="dark" placement="right">
                    <MkIcon name="icon_info_outlined" class="text-N600!" />
                  </MkTooltip>
                  <el-tag size="small" type="info">{{ field.type }}</el-tag>
                </div>
              </template>

              <NodeCascader
                v-if="field.source === 'reference'"
                v-model="field.value"
                :node-model="model"
                :placeholder="t('dynamicForm.fields.parameter.selectPlaceholder')"
              />
              <el-input v-else v-model="field.value" :placeholder="t('dynamicForm.fields.parameter.placeholder')" />
            </el-form-item>
          </div>
        </template>

        <!-- 返回内容 -->
        <div v-if="showReturnContent" class="flex-between w-full mt-4">
          <span class="flex-align-center gap-1">
            {{ t('workflow.returnContent.label') }}
            <MkTooltip :content="t('workflow.returnContent.description')" placement="right">
              <MkIcon name="icon_info_outlined" class="text-N600!" />
            </MkTooltip>
          </span>
          <el-switch v-model="formData.is_result" size="small" />
        </div>
      </el-form>
    </div>
  </NodeContainer>
</template>
