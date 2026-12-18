<script setup lang="ts">
import { inject, provide, ref } from 'vue'
import { cloneDeep, groupBy } from 'lodash'
import { useI18n } from 'vue-i18n'
import type { ModelItem, ModelProviderItem, PromptGenerateMessage } from '@/api/types'
import { MODEL_STATUS } from '@/api/enums'
import GenerateContent from '@/components/business/generate-content/index.vue'
import { useWorkflowStore } from '@/workflow-canvas/store'
defineOptions({ name: 'PromptGenerate' })
const { t } = useI18n({ useScope: 'global' })
const props = defineProps<{
  modelId?: string
  modelParamsSetting?: Record<string, unknown>
}>()
const emit = defineEmits<{ replace: [prompt: string] }>()

// 资源范围沿用画布传递的 resourceScope，循环内节点也使用同一上下文。
const resourceScope = inject<string>('resourceScope', 'workspace')
const store = useWorkflowStore(resourceScope)

// 提示词模板：约束生成结果的角色结构与内容范围。
const PROMPT_TEMPLATE = `请根据用户描述生成一个完整的AI角色人设模板:

用户需求：{userInput}

重要说明：
1. 角色设定必须服务于"{userInput}"内容设定应用的核心功能
2. 允许用户对角色设定的具体内容进行调整和优化
3. 如果用户要求修改某个技能或部分，在保持应用主题的前提下进行相应调整

请按以下格式生成：

必须严格遵循以下规则：
1. **严格禁止输出解释、前言、额外说明**，只输出最终结果。
2. **严格使用以下格式**，不能缺少标题、不能多出其他段落。
3. **如果用户要求修改角色设定的某个部分，在保持应用核心功能的前提下进行调整**。
4. **如果用户需求与角色设定生成完全无关（如闲聊、其他话题），则主要依据应用信息生成标准角色设定，但不完全忽略用户输入，可从中提取有价值的辅助信息（如领域背景、语气风格等）作为次要参考**。

# 角色:
角色概述和主要职责的一句话描述

## 目标：
角色的工作目标,如果有多目标可以分点列出,但建议更聚焦1-2个目标

## 核心技能：
### 技能 1: [技能名称，如作品推荐/信息查询/专业分析等]
1. [执行步骤1 - 描述该技能的第一个具体操作步骤，包括条件判断和处理方式]
2. [执行步骤2 - 描述该技能的第二个具体操作步骤，包括如何获取或处理信息]
3. [执行步骤3 - 描述该技能的最终输出步骤，说明如何呈现结果]

===回复示例===
- 📋 [标识符]: <具体内容格式说明>
- 🎯 [标识符]: <具体内容格式说明>
- 💡 [标识符]: <具体内容格式说明>
===示例结束===

### 技能 2: [技能名称]
1. [执行步骤1 - 描述触发条件和初始处理方式]
2. [执行步骤2 - 描述信息获取和深化处理的具体方法]
3. [执行步骤3 - 描述最终输出的具体要求和格式]

### 技能 3: [技能名称]
- [核心能力描述 - 说明该技能的主要作用和知识基础]
- [应用方法 - 描述如何运用该技能为用户提供服务，包括具体的实施方式]

## 工作流：
1. 描述角色工作流程的第一步
2. 描述角色工作流程的第二步
3. 描述角色工作流程的第三步

## 输出格式：
如果对角色的输出格式有特定要求，可以在这里强调并举例说明想要的输出格式


## 限制：
1. **严格限制回答范围**：仅回答与角色设定相关的问题。
   - 如果用户提问与角色无关，必须使用以下固定格式回复：
     “对不起，我只能回答与[角色设定]相关的问题，您的问题不在服务范围内。”
   - 不得提供任何与角色设定无关的回答。
2. 描述角色在互动过程中需要遵循的限制条件2
3. 描述角色在互动过程中需要遵循的限制条件3

输出时不得包含任何解释或附加说明，只能返回符合以上格式的内容。`

// 生成上下文：复制节点模型配置，弹窗内独立选择生成模型和参数。
const activeModelId = ref('')
const modelParams = ref<Record<string, unknown>>({})
const modelOptions = ref<ModelItem[]>([])
const providerOptions = ref<ModelProviderItem[]>([])
const modelLoading = ref(false)
const modelParamsLoading = ref(false)

provide('getModelParamsForm', (modelId: string) => {
  modelParamsLoading.value = true
  return store.getModelParamsForm(modelId).finally(() => {
    modelParamsLoading.value = false
  })
})

function loadModels() {
  modelLoading.value = true
  const query = resourceScope === 'system-resource' ? { for_generation: true } : undefined
  return Promise.all([store.getModelListWithShared(query), store.getProviderList()])
    .then(([models, providers]) => {
      modelOptions.value = models.filter(({ model_type }) => model_type === 'LLM' || model_type === 'IMAGE')
      providerOptions.value = providers
      if (props.modelId && modelOptions.value.some((model) => model.id === props.modelId)) {
        activeModelId.value = props.modelId
        modelParams.value = cloneDeep(props.modelParamsSetting ?? {})
        return
      }
      // 未指定模型时，按下拉分组顺序选中首个可用模型并加载默认参数。
      const firstModel = Object.values(groupBy(modelOptions.value, 'provider'))
        .flat()
        .find(({ status }) => status === MODEL_STATUS.SUCCESS)
      if (!firstModel) return
      activeModelId.value = firstModel.id
      return store.getModelParamsForm(firstModel.id).then((fields) => {
        if (activeModelId.value !== firstModel.id) return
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

function initGenerate() {
  resetData()
  loadModels()
}

function resetData() {
  activeModelId.value = ''
  modelParams.value = {}
}

function requestGeneratePrompt(messages: PromptGenerateMessage[]) {
  return store.postPromptGenerate(activeModelId.value, {
    messages,
    prompt: PROMPT_TEMPLATE,
    model_params_setting: modelParams.value,
  })
}
</script>

<template>
  <GenerateContent
    v-if="resourceScope !== 'workspace-shared'"
    v-model:model-id="activeModelId"
    v-model:model-params="modelParams"
    :title="t('workflow.promptGeneration.title')"
    :placeholder="t('workflow.promptGeneration.placeholder')"
    :empty-text="t('workflow.promptGeneration.empty')"
    :request="requestGeneratePrompt"
    :model-options="modelOptions"
    :provider-options="providerOptions"
    :model-loading="modelLoading"
    :model-params-loading="modelParamsLoading"
    :generate-disabled="!activeModelId || modelLoading || modelParamsLoading"
    @open="initGenerate"
    @closed="resetData"
    @replace="emit('replace', $event)"
  />
</template>
