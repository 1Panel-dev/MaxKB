<script setup lang="ts">
import { computed, provide, ref } from 'vue'
import { cloneDeep, groupBy } from 'lodash'
import { useI18n } from 'vue-i18n'
import type {
  DynamicFormField,
  ModelItem,
  ModelProviderItem,
  ToolGenerateCodePayload,
  ToolGenerateMessage,
  ToolInputField,
  ToolItem,
} from '@/api/types'
import { MODEL_STATUS, TOOL_TYPE } from '@/api/enums'
import ModelProviderApi from '@/api/admin/model-provider'
import SystemResourceModelApi from '@/api/admin/system/resource-management/model'
import SystemResourceToolApi from '@/api/admin/system/resource-management/tool/tool'
import SystemSharedModelApi from '@/api/admin/system/shared-resources/model'
import SystemSharedToolApi from '@/api/admin/system/shared-resources/tool/tool'
import ModelApi from '@/api/admin/workspace/model'
import ToolApi from '@/api/admin/workspace/tool/tool'
import GenerateContent from '@/components/business/generate-content/index.vue'
import PythonCodeEditor from '@/components/codemirror-editor/python.vue'
import { buildDataSourceGenerationContext } from './data-source-generation'
import { MsgSuccess } from '@/utils/message'
import { isSystemResource, isSystemSharedResource } from '@/utils/resource-context'

defineOptions({ name: 'ToolCodeGenerate' })

const { t } = useI18n({ useScope: 'global' })

const props = withDefaults(
  defineProps<{
    showGenerate?: boolean
    toolForm?: Partial<ToolItem>
  }>(),
  { showGenerate: false },
)
const code = defineModel<string>({ required: true })

// v2 工具代码模板：服务端替换需求、启动参数和输入参数占位符。
const PROMPT_TEMPLATE = `你是资深的 Python 工程师，专注于为 MaxKB 平台的工具 / 数据源场景生成可直接运行的 Python 代码。严格遵守以下规则：

- 仅输出纯 Python 代码块，无任何多余的文字解释、注释以外的说明；
- 代码兼容 Python 3.8 及以上版本，符合 PEP8 编码规范，关键逻辑添加简洁中文注释；
- 仅使用 MaxKB 内置依赖（如 requests、pymysql、pandas、json 等），不引入未声明的第三方库。

{userInput}

请为 MaxKB 工具 生成 Python 代码，需求如下：

- 核心功能：用户输入的主题 / 功能需求
- 启动参数：平台配置的启动参数，如 API 密钥、数据库地址、账号密码等, 已声明参数：{initFieldList}
- 输入参数：平台配置的输入参数，已声明参数：{inputFieldList}
- 函数定义：依次列举所有启动参数和输入参数并声明返回类型
- 输出要求：代码需接收输入参数，启动参数完成业务逻辑，仅输出函数定义
`

// 生成接口：弹窗按当前资源范围选择工具和模型 API。
const requestToolApi = computed(() => {
  if (isSystemResource()) return SystemResourceToolApi
  if (isSystemSharedResource()) return SystemSharedToolApi
  return ToolApi
})
const requestModelApi = computed(() => {
  if (isSystemResource()) return SystemResourceModelApi
  if (isSystemSharedResource()) return SystemSharedModelApi
  return ModelApi
})

// 模型选择：加载当前范围的 LLM，并提供模型参数表单。
const modelOptions = ref<ModelItem[]>([])
const providerOptions = ref<ModelProviderItem[]>([])
const modelLoading = ref(false)
const modelParamsLoading = ref(false)
const activeModelId = ref('')
const modelParams = ref<Record<string, unknown>>({})

provide('getModelParamsForm', (modelId: string) => {
  modelParamsLoading.value = true
  return requestModelApi.value.getModelParamsForm(modelId).finally(() => {
    modelParamsLoading.value = false
  })
})

function loadModels() {
  modelLoading.value = true
  const workspaceId = props.toolForm?.workspace_id
  const modelRequest = requestModelApi.value.getModelListWithShared({
    model_type: 'LLM',
    ...(isSystemResource() ? { for_generation: true } : {}),
    ...(!isSystemSharedResource() && workspaceId ? { workspace_id: workspaceId } : {}),
  })
  return Promise.all([modelRequest, ModelProviderApi.getProviderList({ model_type: 'LLM' })])
    .then(([models, providers]) => {
      modelOptions.value = models
      providerOptions.value = providers
      if (activeModelId.value) return
      // 与下拉分组顺序一致，默认选中第一个可用模型并初始化参数。
      const firstModel = Object.values(groupBy(models, 'provider'))
        .flat()
        .find(({ status }) => status === MODEL_STATUS.SUCCESS)
      if (!firstModel) return
      return requestModelApi.value.getModelParamsForm(firstModel.id).then((fields) => {
        activeModelId.value = firstModel.id
        modelParams.value = fields.reduce<Record<string, unknown>>((settings, field) => {
          if (field.show_default_value !== false) settings[field.field] = cloneDeep(field.default_value)
          return settings
        }, {})
      })
    })
    .finally(() => {
      modelLoading.value = false
    })
}

// 生成上下文：同一轮会话沿用打开弹窗时的提示词和参数定义。
const prompt = ref(PROMPT_TEMPLATE)
const initFieldList = ref<DynamicFormField[]>([])
const inputFieldList = ref<ToolInputField[]>([])
// 模型和参数就绪后允许提交，入口始终可打开。
const generateDisabled = computed(() => !activeModelId.value || modelLoading.value || modelParamsLoading.value)

function initGenerate() {
  const form = props.toolForm
  const context = form?.tool_type === TOOL_TYPE.DATA_SOURCE ? buildDataSourceGenerationContext(form, code.value) : undefined
  prompt.value = context?.prompt ?? PROMPT_TEMPLATE
  initFieldList.value = context?.init_field_list ?? cloneDeep(form?.init_field_list ?? [])
  inputFieldList.value = context?.input_field_list ?? cloneDeep(form?.input_field_list ?? [])
  return loadModels()
}

function resetData() {
  prompt.value = PROMPT_TEMPLATE
  initFieldList.value = []
  inputFieldList.value = []
  activeModelId.value = ''
  modelParams.value = {}
}

function requestGenerateCode(messages: ToolGenerateMessage[]) {
  const payload: ToolGenerateCodePayload = {
    messages,
    prompt: prompt.value,
    init_field_list: cloneDeep(initFieldList.value),
    input_field_list: cloneDeep(inputFieldList.value),
    model_id: activeModelId.value,
    model_params_setting: cloneDeep(modelParams.value),
  }
  return requestToolApi.value.postToolGenerateCode(payload)
}

// 结果回写：去除代码围栏，放大时通过插槽回调替换编辑器草稿。
function handleReplaceCode(value: string, replaceCode?: (value: string) => void) {
  const content = value.trim()
  const codeBlock = content.match(/^```(?:python|py)?[^\S\r\n]*\r?\n([\s\S]*?)\r?\n```$/i)
  const nextCode = codeBlock?.[1] ?? content
  if (replaceCode) {
    replaceCode(nextCode)
  } else {
    code.value = nextCode
  }
  MsgSuccess(t('common.messages.replaceSuccess'))
}
</script>

<template>
  <section>
    <div class="mb-4 flex-between">
      <div class="flex-align-center gap-2">
        <h4 class="mk-title-decoration mk-required">{{ t('tool.pythonCode.title') }}</h4>
        <span class="text-N600">{{ t('tool.help.hiddenWhenUsed') }}</span>
      </div>
      <!-- 生成工具代码 -->
      <GenerateContent
        v-if="showGenerate && props.toolForm"
        :title="t('tool.pythonCode.generate.title')"
        :placeholder="t('tool.pythonCode.generate.placeholder')"
        :empty-text="t('tool.pythonCode.generate.empty')"
        :generate-disabled="generateDisabled"
        v-model:model-id="activeModelId"
        v-model:model-params="modelParams"
        :model-options="modelOptions"
        :provider-options="providerOptions"
        :model-loading="modelLoading"
        :model-params-loading="modelParamsLoading"
        can-add-model
        @refresh-models="loadModels"
        :request="requestGenerateCode"
        @open="initGenerate"
        @closed="resetData"
        @replace="handleReplaceCode"
      />
    </div>

    <el-form-item prop="code">
      <PythonCodeEditor v-model="code" :title="t('tool.pythonCode.title')">
        <template v-if="showGenerate && props.toolForm" #header-extra="{ replaceCode }">
          <!-- 在放大的编辑器中生成工具代码 -->
          <GenerateContent
            :title="t('tool.pythonCode.generate.title')"
            :placeholder="t('tool.pythonCode.generate.placeholder')"
            :empty-text="t('tool.pythonCode.generate.empty')"
            :generate-disabled="generateDisabled"
            v-model:model-id="activeModelId"
            v-model:model-params="modelParams"
            :model-options="modelOptions"
            :provider-options="providerOptions"
            :model-loading="modelLoading"
            :model-params-loading="modelParamsLoading"
            can-add-model
            @refresh-models="loadModels"
            :request="requestGenerateCode"
            @open="initGenerate"
            @closed="resetData"
            @replace="handleReplaceCode($event, replaceCode)"
          />
        </template>
      </PythonCodeEditor>
    </el-form-item>
  </section>
</template>
