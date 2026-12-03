<script setup lang="ts">
import { computed, inject, nextTick, onBeforeUnmount, onMounted, provide, useTemplateRef } from 'vue'
import { cloneDeep } from 'lodash'
import { useI18n } from 'vue-i18n'
import type { FormField, VisibilityFieldOption } from '@/components/mk-dynamics-form'
import type { WorkflowNodeModel } from '@/workflow-canvas/core/workflow-node'
import type { FormInstance, FormItemInstance } from 'element-plus'
import NodeCascader from '@/workflow-canvas/component/node-cascader/index.vue'
import NodeContainer from '@/workflow-canvas/core/node-container/index.vue'
import { createAnchorGuard, handleNodeWheel } from '@/workflow-canvas/core/utils'
import { useWorkflowStore } from '@/workflow-canvas/store'
import FormSettingTable from './component/form-setting/FormSettingTable.vue'
defineOptions({ name: 'WorkflowFormNode' })
const { t } = useI18n({ useScope: 'global' })
const resourceScope = (inject('resourceScope') as string) || 'workspace'
const store = useWorkflowStore(resourceScope)
const getModel = inject<() => WorkflowNodeModel>('getModel')!
const model = getModel()
// 为画布节点中的 ModelSelect 提供参数表单接口。
provide('getModelParamsForm', store.force.getModelParamsForm)
provide('getSelectModelList', store.force.getModelListWithShared)
interface FormNodeForm {
  is_result: boolean
  // custom 由用户配置字段；referencing 引用上游变量作为字段配置列表。
  form_field_type: 'custom' | 'referencing'
  form_field_reference: string[]
  form_field_list: FormField[]
  form_content_format: string
}

const formNodeFormRef = useTemplateRef<FormInstance>('formNodeFormRef')
const formSettingTableRef = useTemplateRef<InstanceType<typeof FormSettingTable>>('formSettingTableRef')
const fieldReferenceRef = useTemplateRef<InstanceType<typeof NodeCascader>>('fieldReferenceRef')
const referenceFormItemRef = useTemplateRef<FormItemInstance>('referenceFormItemRef')
const fieldReferenceExample = `[
  {
    "field": "name",
    "label": "Name",
    "input_type": "TextInput",
    "required": true,
    "default_value": ""
  }
]`

// 初始化时一次性补齐旧节点缺失的表单配置。
const defaultForm: FormNodeForm = {
  is_result: true,
  form_field_type: 'custom',
  form_field_reference: [],
  form_content_format: '',
  form_field_list: [],
}
const savedForm = model.properties.node_data as Partial<FormNodeForm> | undefined
// 当前表单引用统一使用真实节点 ID，兼容旧占位标识与 v2 未保存 self 的条件。
const savedFields = cloneDeep(Array.isArray(savedForm?.form_field_list) ? savedForm.form_field_list : defaultForm.form_field_list)
for (const field of savedFields) {
  for (const condition of field.visibility_rules?.conditions ?? []) {
    if (condition.field?.length === 2 && (condition.self || condition.field[0] === 'self-form' || condition.field[0] === model.id)) {
      condition.field[0] = model.id
      condition.self = true
    }
  }
}
model.properties.node_data = {
  ...defaultForm,
  ...savedForm,
  is_result: savedForm?.is_result ?? defaultForm.is_result,
  form_field_type: savedForm?.form_field_type === 'referencing' ? 'referencing' : 'custom',
  form_field_reference: Array.isArray(savedForm?.form_field_reference) ? savedForm.form_field_reference : [],
  form_content_format: savedForm?.form_content_format ?? defaultForm.form_content_format,
  form_field_list: savedFields,
}

const formData = computed<FormNodeForm>({
  get: () => model.properties.node_data as FormNodeForm,
  set: (value) => (model.properties.node_data = value),
})

// 引用字段在设计期未知，只向下游提供表单全部内容；自定义时额外提供各字段。
function syncOutputFields() {
  const customFields =
    formData.value.form_field_type === 'custom'
      ? formData.value.form_field_list.map((field) => ({
          label: typeof field.label === 'string' ? field.label : (field.label?.label ?? ''),
          value: field.field,
        }))
      : []
  model.properties.config ??= {}
  model.properties.config.fields = [{ label: t('workflow.form.formData'), value: 'form_data' }, ...customFields]
  model.clearNextNodeField(true)
}

// 字段表格只编辑列表，节点统一写回并同步下游引用。
const formFields = computed({
  get: () => formData.value.form_field_list,
  set: (fields: FormField[]) => {
    formData.value.form_field_list = cloneDeep(fields)
    syncOutputFields()
  },
})

// 切换字段来源保留两侧已有配置，便于切回时恢复。
function changeFieldType(form_field_type: FormNodeForm['form_field_type']) {
  formData.value.form_field_type = form_field_type
  syncOutputFields()
  anchorGuard.setOverlayVisible('field-help', false)
  nextTick(() => referenceFormItemRef.value?.clearValidate())
}

// 引用模式加入节点表单校验，自定义模式不注册隐藏引用的规则。
async function validateFieldReference() {
  if (formData.value.form_field_type !== 'referencing') return
  if (!formData.value.form_field_reference.length) throw new Error(t('workflow.referenceVariable.requiredMessage'))
  await nextTick()
  if (!fieldReferenceRef.value) throw new Error(t('workflow.referenceVariable.requiredMessage'))
  await fieldReferenceRef.value.validate().catch((error: unknown) => {
    throw error instanceof Error ? error : new Error(String(error))
  })
}

// 上游字段遍历会写入节点缓存，只在打开字段弹窗时读取，不放进渲染期 computed。
function getUpstreamFieldOptions(): VisibilityFieldOption[] {
  return model.getUpNodeFieldList(false, true).filter((field) => Boolean(field.children?.length))
}

// 节点校验保留表单内容与显隐条件中的失效引用检查。
function validate() {
  const validationResults: Array<Promise<unknown>> = []
  const formResult = formNodeFormRef.value?.validate()
  if (formResult) validationResults.push(formResult)

  const upstreamNodeFields = model.getUpNodeFieldList(true, true)
  const customFields = formData.value.form_field_type === 'custom' ? formData.value.form_field_list : []
  for (const field of customFields) {
    for (const condition of field.visibility_rules?.conditions || []) {
      if (!condition.field || condition.field.length < 2 || !condition.field[0] || !condition.field[1]) continue
      if (condition.self) {
        if (!formData.value.form_field_list.some((formField) => formField.field === condition.field[1])) {
          validationResults.push(Promise.reject(t('workflow.referenceVariable.missingMessage')))
        }
      } else {
        const nodeEntry = upstreamNodeFields.find((node) => node.value === condition.field[0])
        if (!nodeEntry || !nodeEntry.children?.some((nodeField) => nodeField.value === condition.field[1])) {
          validationResults.push(Promise.reject(t('workflow.referenceVariable.missingMessage')))
        }
      }
    }
  }
  return Promise.all(validationResults).catch((error) => Promise.reject({ node: model, errMessage: error }))
}

const anchorGuard = createAnchorGuard(model)
onBeforeUnmount(() => anchorGuard.reset())

onMounted(() => {
  model.validate = validate
})
</script>

<template>
  <NodeContainer :node-model="model">
    <h6 class="mk-title-decoration mb-2">{{ t('workflow.node.setting') }}</h6>
    <div class="mk-gray-card">
      <el-form
        ref="formNodeFormRef"
        :model="formData"
        :validate-on-rule-change="false"
        label-position="top"
        require-asterisk-position="right"
        @submit.prevent
      >
        <el-form-item
          prop="form_content_format"
          class="mk-hide-asterisk"
          :rules="{ whitespace: true, required: true, message: t('workflow.form.content.requiredMessage'), trigger: 'blur' }"
        >
          <template #label>
            <div class="flex-align-center gap-1">
              <span class="mk-required">{{ t('workflow.form.content.label') }}</span>
              <MkTooltip placement="right" :content="t('workflow.form.content.description', { form: '{ form }' })">
                <MkIcon name="icon_info_outlined" class="text-N600!" />
              </MkTooltip>
            </div>
          </template>
          <MdEditorMagnify v-model="formData.form_content_format" :title="t('workflow.form.content.label')" @wheel="handleNodeWheel" />
        </el-form-item>
        <!-- 表单配置 -->
        <el-form-item>
          <template #label>
            <div class="flex-between">
              <span class="flex-align-center gap-1">
                <span>{{ t('workflow.form.configuration') }}</span>
                <span v-if="formData.form_field_type === 'referencing'" class="relative inline-flex">
                  <MkTooltip
                    :teleported="false"
                    placement="right"
                    @show="anchorGuard.setOverlayVisible('field-help', true)"
                    @hide="anchorGuard.setOverlayVisible('field-help', false)"
                  >
                    <template #content>
                      <span class="whitespace-pre font-mono">{{ `${t('common.labels.example')}：\n${fieldReferenceExample}` }}</span>
                    </template>
                    <span class="inline-flex">
                      <MkIcon name="icon_info_outlined" class="text-N600!" />
                    </span>
                  </MkTooltip>
                </span>
              </span>
              <div class="flex-align-center gap-2">
                <!-- 添加表单参数 -->
                <el-button v-if="formData.form_field_type === 'custom'" link type="primary" @click="formSettingTableRef?.add()">
                  <MkIcon name="icon_add_outlined" />
                </el-button>
                <!-- 选择表单配置来源 -->
                <el-select
                  :model-value="formData.form_field_type"
                  :validate-event="false"
                  :teleported="false"
                  size="small"
                  class="w-22!"
                  @wheel="handleNodeWheel"
                  @update:model-value="changeFieldType"
                  @visible-change="anchorGuard.setOverlayVisible('field-type', $event)"
                >
                  <el-option :label="t('common.options.referenceVariable')" value="referencing" />
                  <el-option :label="t('common.options.custom')" value="custom" />
                </el-select>
              </div>
            </div>
          </template>
          <FormSettingTable
            v-if="formData.form_field_type === 'custom'"
            ref="formSettingTableRef"
            v-model="formFields"
            :get-upstream-field-options="getUpstreamFieldOptions"
            :node-id="model.id"
            :node-name="String(model.properties.stepName || t('workflow.form.label'))"
          />
          <el-form-item
            v-else
            ref="referenceFormItemRef"
            class="mk-hide-asterisk w-full"
            prop="form_field_reference"
            :rules="{ validator: validateFieldReference, trigger: 'change' }"
          >
            <NodeCascader
              ref="fieldReferenceRef"
              v-model="formData.form_field_reference"
              :node-model="model"
              :placeholder="t('workflow.referenceVariable.placeholder')"
            />
          </el-form-item>
        </el-form-item>
      </el-form>
    </div>
  </NodeContainer>
</template>
