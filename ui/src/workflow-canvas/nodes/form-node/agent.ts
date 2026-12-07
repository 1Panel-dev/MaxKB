import type { DynamicFormField, KnowledgeItem, ModelItem } from '@/api/types'
import type { VisibilityCompareOperator, VisibilityCondition, VisibilityRules } from '@/components/mk-dynamics-form'
import type { AgentTool, JsonObjectSchema, JsonSchema, NodeAgentContext, NodeAgentModule } from '@/workflow-canvas/ai-generate/type'
import { getNode, readNodeData, validateReference, writeNodeProperties } from '@/workflow-canvas/ai-generate/tools/canvas'
import { argReference, finishWithValidate, loadKnowledge, useNodeAgent } from '@/workflow-canvas/ai-generate/tools/node'
import { ErrorResult } from '@/workflow-canvas/ai-generate/tools/result'
import { useWorkflowStore } from '@/workflow-canvas/store'
import { MODEL_TYPE_LABELS } from '@/constants/model'
import { randomId } from '@/utils/common'

/** 可由 AI 生成的字段类型，数据结构与 mk-dynamics-form 各字段配置器的 getData 一致 */
const INPUT_TYPES = [
  'TextInput',
  'TextareaInput',
  'JsonInput',
  'PasswordInput',
  'SingleSelect',
  'MultiSelect',
  'RadioCard',
  'RadioRow',
  'MultiRow',
  'Slider',
  'SwitchInput',
  'DatePicker',
  'UploadInput',
  'Model',
  'Knowledge',
  'TreeSelect',
] as const
type FormInputType = (typeof INPUT_TYPES)[number]

const MODEL_TYPES = Object.keys(MODEL_TYPE_LABELS)

const TEXT_TYPES: FormInputType[] = ['TextInput', 'TextareaInput', 'PasswordInput']
const OPTION_TYPES: FormInputType[] = ['SingleSelect', 'MultiSelect', 'RadioCard', 'RadioRow', 'MultiRow']
/** 这些类型的配置器不写入 show_default_value，生成数据时不带该键以对齐真实结构 */
const NO_SHOW_DEFAULT_VALUE_TYPES: FormInputType[] = ['Slider', 'SwitchInput', 'Model', 'Knowledge']
const DATE_FORMATS: Record<string, string> = { year: 'YYYY', month: 'YYYY-MM', date: 'YYYY-MM-DD', datetime: 'YYYY-MM-DD HH:mm:ss' }

/** 显隐条件的比较运算符，与 VisibilityCompareOperator 一致 */
const COMPARE_OPS: Array<{ label: string; value: VisibilityCompareOperator }> = [
  { label: '等于', value: 'eq' },
  { label: '不等于', value: 'not_eq' },
  { label: '包含', value: 'contain' },
  { label: '不包含', value: 'not_contain' },
  { label: '为真', value: 'is_true' },
  { label: '为假', value: 'is_not_true' },
  { label: '大于', value: 'gt' },
  { label: '大于等于', value: 'ge' },
  { label: '小于', value: 'lt' },
  { label: '小于等于', value: 'le' },
]
const COMPARE_VALUES = COMPARE_OPS.map((op) => op.value)

/** 一条显隐条件的 AI 入参：self=true 时基于本表单另一字段，否则基于上游节点字段 */
interface VisibilityConditionArgs {
  id?: string
  self?: boolean
  field: string | [string, string]
  node_id?: string
  compare: VisibilityCompareOperator
  value?: unknown
}

interface VisibilityRulesArgs {
  action: 'show' | 'hide'
  condition: 'and' | 'or'
  conditions: VisibilityConditionArgs[]
}

/** 把 AI 给出的显隐条件构建为节点持久化结构；self 引用指向本表单另一字段，self_ref = [本节点ID, 字段名] */
function toVisibilityRules(rules: VisibilityRulesArgs | undefined, nodeId: string): VisibilityRules | null {
  if (!rules) return null
  const conditions: VisibilityCondition[] = []
  for (const condition of rules.conditions) {
    if (!condition || !condition.field || !condition.compare) continue
    let fieldRef: [string, string]
    let self = condition.self === true
    if (Array.isArray(condition.field)) {
      fieldRef = [String(condition.field[0] ?? ''), String(condition.field[1] ?? '')]
      if (fieldRef[0] === nodeId) self = true
    } else {
      fieldRef = self ? [nodeId, condition.field] : [String(condition.node_id ?? ''), condition.field]
    }
    if (!fieldRef[0] || !fieldRef[1]) continue
    conditions.push({
      id: condition.id ? String(condition.id) : randomId(),
      field: fieldRef,
      self,
      compare: condition.compare,
      value: condition.compare === 'is_true' || condition.compare === 'is_not_true' ? true : (condition.value ?? ''),
    })
  }
  return conditions.length
    ? { action: rules.action === 'hide' ? 'hide' : 'show', condition: rules.condition === 'or' ? 'or' : 'and', conditions }
    : null
}

/** TreeSelect 的一个树节点；id 可省略，写入时会自动生成 */
interface TreeOptionArgs {
  id?: string
  label: string
  value: string
  children?: TreeOptionArgs[]
}

interface FormFieldArgs {
  field: string
  label: string
  input_type: FormInputType
  required?: boolean
  tooltip?: string
  default_value?: unknown
  options?: Array<string | { value: string; label: string }>
  /** 选项类字段引用上游变量作为选项 [节点ID, 字段]（优先于 options） */
  option_from?: string[]
  min_length?: number
  max_length?: number
  min?: number
  max?: number
  step?: number
  date_type?: keyof typeof DATE_FORMATS
  visibility?: VisibilityRulesArgs
  /** JsonInput 的默认值；json_default_from 存在时忽略 */
  json_value?: unknown
  /** JsonInput 默认值引用上游变量 [节点ID, 字段] */
  json_default_from?: string[]
  /** UploadInput 允许的扩展名，默认 jpg */
  accept?: string[]
  /** UploadInput 最大文件数，默认 3 */
  file_limit?: number
  /** UploadInput 单文件大小上限（MB），默认 10 */
  max_file_size?: number
  /** TreeSelect 是否多选 */
  multiple?: boolean
  tree_data?: TreeOptionArgs[]
  /** Model 模型类型，取值见 MODEL_TYPES */
  model_type?: string
  model_ids?: string[]
  default_model_id?: string
  knowledge_ids?: string[]
  default_knowledge_ids?: string[]
}

/** Model / Knowledge 需要提前查询的真实资源 */
interface FieldResources {
  models: Record<string, ModelItem[]>
  knowledge: KnowledgeItem[]
  /** 模型参数表单快照，按模型 id 缓存 */
  modelForms: Record<string, DynamicFormField[]>
}

/** 模型参数表单默认值：与 ModelConstructor 的 fetchDefaultParams 一致 */
function modelParamsSettingOf(formFields: DynamicFormField[]): Record<string, unknown> {
  return formFields.reduce<Record<string, unknown>>((settings, field) => {
    settings[field.field] = field.show_default_value === false ? undefined : field.default_value
    return settings
  }, {})
}

/** 文本类字段的长度校验规则，与文本配置器一致 */
function textRules(field: FormFieldArgs, required: boolean, minLength: number, maxLength: number) {
  const lengthRule = { min: minLength, max: maxLength, message: `${field.label}长度在 ${minLength} 到 ${maxLength} 个字符`, trigger: 'blur' }
  if (!required) return [lengthRule]
  const requiredRule = field.input_type === 'PasswordInput' ? { required: true, message: `请输入 ${field.label}` } : { whitespace: true, required: true, message: `请输入 ${field.label}` }
  return [requiredRule, lengthRule]
}

/** JsonInput 的校验规则用字符串标记，运行时统一交由字段组件校验 */
const JSON_INPUT_VALIDATOR = `validator = (rule, value, callback) => {
            return componentFormRef.value?.validateRules(rule, value, callback);

}`

/** TreeSelect 节点规整：过滤无效项，缺 id 时自动生成 */
function normalizeTreeOptions(nodes: TreeOptionArgs[] | undefined): Array<Record<string, unknown>> {
  return (nodes ?? [])
    .filter((node) => node && node.label && node.value)
    .map((node) => ({
      id: node.id ? String(node.id) : randomId(),
      label: String(node.label),
      value: String(node.value),
      ...(node.children?.length ? { children: normalizeTreeOptions(node.children) } : {}),
    }))
}

/** 选项规整：字符串按 value=label 处理，对象保留 value/label（与表单持久化结构一致） */
function toOptionList(field: FormFieldArgs): Array<{ value: string; label: string }> {
  return (field.options ?? [])
    .filter((option) => option !== null && option !== undefined && option !== '')
    .map((option) => (typeof option === 'string' ? { value: option, label: option } : { value: String(option.value), label: String(option.label) }))
}

function toFormField(field: FormFieldArgs, nodeId: string, resources: FieldResources) {
  const required = field.required !== false
  const label = field.tooltip
    ? { label: field.label, input_type: 'TooltipLabel', attrs: { tooltip: field.tooltip }, props_info: {} }
    : field.label
  const base = {
    field: field.field,
    label,
    input_type: field.input_type,
    required,
    ...(NO_SHOW_DEFAULT_VALUE_TYPES.includes(field.input_type) ? {} : { show_default_value: true }),
    visibility_rules: toVisibilityRules(field.visibility, nodeId),
  }
  if (TEXT_TYPES.includes(field.input_type)) {
    const minLength = Math.max(0, Number(field.min_length ?? 0))
    const maxLength = Math.max(minLength || 1, Number(field.max_length ?? 200))
    const typeAttrs =
      field.input_type === 'TextareaInput' ? { rows: 3 } : field.input_type === 'PasswordInput' ? { type: 'password', 'show-password': true } : {}
    return {
      ...base,
      default_value: field.default_value ?? '',
      attrs: { maxlength: maxLength, minlength: minLength, 'show-word-limit': true, ...typeAttrs },
      props_info: { rules: textRules(field, required, minLength, maxLength) },
    }
  }
  if (OPTION_TYPES.includes(field.input_type)) {
    const isOptionReference = Array.isArray(field.option_from) && field.option_from.length >= 2
    return {
      ...base,
      attrs: {},
      default_value: field.default_value ?? '',
      text_field: 'label',
      value_field: 'value',
      assignment_method: isOptionReference ? 'ref_variables' : 'custom',
      option_list: isOptionReference ? field.option_from : toOptionList(field),
    }
  }
  if (field.input_type === 'Slider') {
    const min = Number(field.min ?? 0)
    const max = Number(field.max ?? 20)
    return {
      ...base,
      attrs: { min, max, step: Number(field.step ?? 0.1), 'show-input-controls': true, 'show-input': true },
      props_info: { rules: [{ message: `请输入 ${field.label}`, trigger: 'blur', required }] },
      default_value: field.default_value ?? 1,
    }
  }
  if (field.input_type === 'DatePicker') {
    const dateType = field.date_type && DATE_FORMATS[field.date_type] ? field.date_type : 'datetime'
    const format = DATE_FORMATS[dateType]
    return { ...base, attrs: { type: dateType, format, 'value-format': format }, default_value: field.default_value ?? '' }
  }
  if (field.input_type === 'JsonInput') {
    const isReference = Array.isArray(field.json_default_from) && field.json_default_from.length >= 2
    return {
      ...base,
      attrs: {},
      props_info: { rules: [{ required, validator: JSON_INPUT_VALIDATOR, trigger: 'blur' }] },
      default_value: isReference ? field.json_default_from : (field.json_value ?? {}),
      default_value_assignment_method: isReference ? 'ref_variables' : 'custom',
    }
  }
  if (field.input_type === 'UploadInput') {
    const extensions = (field.accept?.length ? field.accept : ['jpg']).map((item) => `.${String(item).replace(/^\./, '')}`)
    return {
      ...base,
      attrs: { accept: extensions.join(','), limit: Math.max(0, Number(field.file_limit ?? 3)) },
      max_file_size: Math.max(0, Number(field.max_file_size ?? 10)),
      default_value: [],
    }
  }
  if (field.input_type === 'TreeSelect') {
    const multiple = field.multiple === true
    return {
      ...base,
      attrs: { multiple, data: normalizeTreeOptions(field.tree_data), filterable: true },
      default_value: field.default_value ?? '',
    }
  }
  if (field.input_type === 'Model') {
    const modelType = String(field.model_type ?? '')
    const models = resources.models[modelType] ?? []
    const selectedIds = (field.model_ids ?? []).map(String)
    const selected = selectedIds.length ? models.filter((model) => selectedIds.includes(model.id)) : models
    const defaultModelId = String(field.default_model_id ?? '')
    const defaultModel = selectedIds.includes(defaultModelId) ? selected.find((model) => model.id === defaultModelId) : undefined
    return {
      field: base.field,
      label: base.label,
      input_type: base.input_type,
      required: base.required,
      visibility_rules: base.visibility_rules,
      model_type: modelType,
      attrs: {
        provider_list: selected.map((model) => {
          const modelFormField = resources.modelForms[model.id] ?? []
          return {
            model_id: model.id,
            model_name: model.name,
            provider: model.provider,
            model_params_setting: modelParamsSettingOf(modelFormField),
            model_form_field: modelFormField,
          }
        }),
      },
      default_value: defaultModel
        ? { model_id: defaultModel.id, model_params_setting: modelParamsSettingOf(resources.modelForms[defaultModel.id] ?? []) }
        : {},
    }
  }
  if (field.input_type === 'Knowledge') {
    const selectedIds = (field.knowledge_ids ?? []).map(String)
    const selected = resources.knowledge.filter((knowledge) => selectedIds.includes(knowledge.id))
    const defaultIds = (field.default_knowledge_ids ?? []).map(String).filter((id) => selected.some((knowledge) => knowledge.id === id))
    return {
      field: base.field,
      label: base.label,
      input_type: base.input_type,
      required: base.required,
      visibility_rules: base.visibility_rules,
      attrs: {
        knowledge_list: selected.map(({ id, name, type, embedding_model_id }) => ({ id, name, type, embedding_model_id })),
      },
      default_value: defaultIds,
    }
  }
  return { ...base, attrs: {}, default_value: field.default_value ?? false }
}

/** form-node（表单收集）的 AI 生成配置 */

/**
 * 引用模式下上游变量必须提供的字段配置结构，与 mk-dynamics-form 渲染器一致；
 * 缺任一键（尤其 input_type / attrs / props_info.rules / visibility_rules / show_default_value）都会导致表单渲染为空。
 */
const FORM_FIELD_ITEMS_SCHEMA: JsonSchema = {
  type: 'object',
  properties: {
    field: { type: 'string', description: '英文变量名' },
    label: { description: "显示名；可为字符串，或 { label, input_type: 'TooltipLabel', attrs: { tooltip }, props_info: {} }" },
    input_type: {
      type: 'string',
      enum: ['TextInput', 'TextareaInput', 'JsonInput', 'PasswordInput', 'SingleSelect', 'MultiSelect', 'RadioCard', 'RadioRow', 'MultiRow', 'Slider', 'SwitchInput', 'DatePicker', 'UploadInput', 'Model', 'Knowledge', 'TreeSelect'],
      description: '控件类型，必填，不是 field_type',
    },
    required: { type: 'boolean', description: '是否必填' },
    attrs: {
      type: 'object',
      description:
        '控件属性：文本类 { maxlength, minlength, show-word-limit }；Model 用 { provider_list:[{model_id,model_name,provider,model_params_setting,model_form_field}] }；' +
        'Knowledge 用 { knowledge_list:[{id,name,type,embedding_model_id}] }（真实知识库 id）；TreeSelect 用 { multiple, filterable:true, data:[{id,label,value,children?}] }（按需求直接生成，id 可省略，无需本地资源）',
    },
    model_type: { type: 'string', enum: MODEL_TYPES, description: 'Model 必填，模型类型' },
    props_info: { type: 'object', description: '校验信息，如 { rules: [{ min, max, message, trigger }] }' },
    default_value: {
      description:
        '默认值：文本为字符串；选项类为字符串；开关为布尔；滑块为数字；文件为数组；Model 为 { model_id, model_params_setting } 或 {}；Knowledge 为知识库 id 数组；TreeSelect 为字符串（多选可为数组）',
    },
    visibility_rules: {
      type: 'object',
      description: '显隐规则；无条件时 conditions 为空数组',
      properties: {
        action: { type: 'string', enum: ['show', 'hide'] },
        condition: { type: 'string', enum: ['and', 'or'] },
        conditions: {
          type: 'array',
          items: {
            type: 'object',
            properties: {
              id: { type: 'string', description: '条件 id，可省略自动生成' },
              field: { type: 'array', items: { type: 'string' }, minItems: 2, maxItems: 2, description: '[节点ID, 字段名]' },
              self: { type: 'boolean', description: 'true=本表单字段；false=上游节点字段' },
              compare: { type: 'string', enum: [...COMPARE_VALUES] },
              value: { description: '比较值：is_true / is_not_true 用 true；选项多选用 contain / not_contain；数字 / 日期用 gt / ge / lt / le' },
            },
            required: ['field', 'compare'],
          },
        },
      },
      required: ['action', 'condition', 'conditions'],
    },
    show_default_value: { type: 'boolean', description: '是否显示默认值，通常 true' },
    option_list: {
      description: '选项类必填（SingleSelect / MultiSelect / RadioCard / RadioRow / MultiRow）：自定义时为 [{ value, label }]（提交值 / 显示文本，不能为空数组）；引用变量时为 [节点ID, 字段]',
    },
    text_field: { type: 'string', description: '选项显示字段，固定 "label"' },
    value_field: { type: 'string', description: '选项值字段，固定 "value"' },
    assignment_method: { type: 'string', enum: ['custom', 'ref_variables'], description: 'custom 用 option_list 选项数组；ref_variables 时 option_list 为引用' },
  },
  required: ['field', 'label', 'input_type', 'required', 'attrs', 'props_info', 'default_value', 'visibility_rules', 'show_default_value'],
}

const params: JsonObjectSchema = {
  type: 'object',
  properties: {
    form_fields: {
      type: 'array',
      'x-single': true,
      items: FORM_FIELD_ITEMS_SCHEMA,
      description:
        '引用变量作为表单字段配置：引用上游一个值为字段配置数组的变量，格式 [节点ID, 字段]。每项必须是完整表单字段协议（input_type / attrs / props_info.rules / default_value / visibility_rules / show_default_value 都不能少），不是 field_type。选项类还必须给非空 option_list:[{value,label}]、text_field:"label"、value_field:"value"、assignment_method:"custom"（或 ref_variables + option_list 引用）。Model 必带 model_type 与 attrs.provider_list（真实模型 id），Knowledge 必带 attrs.knowledge_list（真实知识库 id），TreeSelect 必带 attrs.data（按需求直接生成，id 可省略、无需本地资源），否则控件无数据。仅引用模式需要，由父 agent 绑定，本节点不再自建工具',
      'x-bind': 'form_field_reference',
    },
  },
}

const FIELD_ITEM_SCHEMA: JsonSchema = {
  type: 'object',
  properties: {
    field: { type: 'string' },
    label: { type: 'string' },
    input_type: { type: 'string', enum: [...INPUT_TYPES] },
    required: { type: 'boolean', description: '是否必填，默认 true' },
    tooltip: { type: 'string', description: '字段提示说明（可选）' },
    default_value: { description: '默认值（可选）；选项类为字符串，开关为布尔，滑块为数字，文件为数组，模型为对象' },
    options: {
      type: 'array',
      items: {
        anyOf: [
          { type: 'string' },
          { type: 'object', properties: { value: { type: 'string' }, label: { type: 'string' } }, required: ['value', 'label'] },
        ],
      },
      description: '选项类字段的选项：字符串按 value=label 处理，也可传 { value, label }（提交值 / 显示文本）',
    },
    option_from: { type: 'array', items: { type: 'string' }, description: '选项类字段引用上游变量作为选项 [节点ID, 字段]（可选，优先于 options）' },
    min_length: { type: 'number', description: '文本类最小长度，默认 0' },
    max_length: { type: 'number', description: '文本类最大长度，默认 200' },
    min: { type: 'number', description: '滑块最小值，默认 0' },
    max: { type: 'number', description: '滑块最大值，默认 20' },
    step: { type: 'number', description: '滑块步长，默认 0.1' },
    date_type: { type: 'string', enum: Object.keys(DATE_FORMATS), description: '日期粒度，默认 datetime' },
    json_value: { description: 'JsonInput 默认值（对象 / 数组等任意 JSON 值）' },
    json_default_from: { type: 'array', items: { type: 'string' }, description: 'JsonInput 默认值引用上游变量 [节点ID, 字段]（可选，优先于 json_value）' },
    accept: { type: 'array', items: { type: 'string' }, description: 'UploadInput 允许的扩展名（不带点），如 jpg、png；默认 jpg' },
    file_limit: { type: 'number', description: 'UploadInput 最大文件数，默认 3' },
    max_file_size: { type: 'number', description: 'UploadInput 单文件大小上限（MB），默认 10' },
    multiple: { type: 'boolean', description: 'TreeSelect 是否多选，默认 false' },
    tree_data: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          id: { type: 'string', description: '节点 id，可省略自动生成' },
          label: { type: 'string', description: '显示名' },
          value: { type: 'string', description: '节点值' },
          children: { type: 'array', items: { type: 'object', description: '子节点，结构同父节点' }, description: '子节点（可选）' },
        },
        required: ['label', 'value'],
      },
      description: 'TreeSelect 树节点，按需求直接生成；id 可省略、自动生成，无需本地资源',
    },
    model_type: { type: 'string', enum: MODEL_TYPES, description: 'Model 模型类型（必填），用 get_models 查询候选模型' },
    model_ids: { type: 'array', items: { type: 'string' }, description: 'Model 可选模型 id，必须是 get_models 返回的真实 id' },
    default_model_id: { type: 'string', description: 'Model 默认模型 id，须在 model_ids 中' },
    knowledge_ids: { type: 'array', items: { type: 'string' }, description: 'Knowledge 可选知识库 id，必须是 get_knowledge_list 返回的真实 id' },
    default_knowledge_ids: { type: 'array', items: { type: 'string' }, description: 'Knowledge 默认知识库 id，须属于 knowledge_ids' },
    visibility: {
      type: 'object',
      description: '显隐规则（可选）：根据其他字段的值控制本字段是否显示',
      properties: {
        action: { type: 'string', enum: ['show', 'hide'], description: 'show=满足条件时显示本字段（否则隐藏）；hide=满足条件时隐藏本字段（否则显示）' },
        condition: { type: 'string', enum: ['and', 'or'], description: '多条条件组合方式：and 全部满足 / or 任一满足' },
        conditions: {
          type: 'array',
          items: {
            type: 'object',
            properties: {
              id: { type: 'string', description: '条件 id，可省略自动生成' },
              self: { type: 'boolean', description: 'true=基于本表单另一字段；false=基于上游节点字段' },
              field: {
                type: 'array',
                items: { type: 'string' },
                minItems: 2,
                maxItems: 2,
                description: '[节点ID, 字段名]；self=true 时节点ID 填本节点',
              },
              compare: { type: 'string', enum: [...COMPARE_VALUES], description: '比较方式' },
              value: {
                description: '比较值：is_true / is_not_true 用 true；选项多选用 contain / not_contain；数字 / 日期用 gt / ge / lt / le 并给对应类型值',
              },
            },
            required: ['field', 'compare'],
          },
        },
      },
      required: ['action', 'condition', 'conditions'],
    },
  },
  required: ['field', 'label', 'input_type'],
}

const config: JsonObjectSchema = {
  type: 'object',
  properties: {
    fields: {
      type: 'array',
      items: FIELD_ITEM_SCHEMA,
      description: '要收集的表单字段：field 英文变量名，label 显示名，input_type 控件类型',
    },
    form_content_format: { type: 'string', description: '引导文字，含 {{form}}' },
  },
  required: ['fields'],
}

const returns: JsonObjectSchema = {
  type: 'object',
  properties: {
    form_data: { type: 'object', description: '表单全部内容（字段名 → 填写值）' },
  },
  additionalProperties: {
    description:
      '每个表单字段一个返回字段：字段名为 config.fields[].field；类型按控件：开关 boolean、滑块 number、选项多选 / 知识库 / 文件上传 array、模型 / JSON 对象 object、树形选择 string 或 array，其余 string',
    'x-from': 'fields',
  },
}

/** 校验 AI 给出的字段列表（字段名、类型、选项、滑块范围、显隐条件），返回字段数组或错误文本 */
function checkFields(raw: unknown, nodeId: string): FormFieldArgs[] | string {
  const fields = (Array.isArray(raw) ? raw : []) as FormFieldArgs[]
  if (!fields.length) return 'fields 至少一个字段'
  const names = new Set<string>()
  for (const field of fields) {
    if (!/^[A-Za-z][A-Za-z0-9_]*$/.test(String(field.field))) return `字段名不合法：${field.field}`
    if (names.has(field.field)) return `字段名重复：${field.field}`
    if (!INPUT_TYPES.includes(field.input_type)) return `input_type 不支持：${field.input_type}`
    if (OPTION_TYPES.includes(field.input_type)) {
      const hasOptionReference = Array.isArray(field.option_from) && field.option_from.length >= 2
      if (!hasOptionReference && !field.options?.length) return `选项字段 ${field.field} 需要 options 或 option_from`
      if (!hasOptionReference) {
        for (const option of field.options ?? []) {
          if (typeof option !== 'string' && (!option?.label || !option?.value)) return `字段 ${field.field} 的选项需要 label 和 value`
        }
      }
    }
    if (field.input_type === 'Slider' && Number(field.max ?? 20) <= Number(field.min ?? 0)) {
      return `滑块字段 ${field.field} 的 max 需大于 min`
    }
    if (field.input_type === 'TreeSelect' && !field.tree_data?.length) return `树形选择字段 ${field.field} 需要 tree_data`
    if (field.input_type === 'Model') {
      if (!field.model_type || !MODEL_TYPES.includes(String(field.model_type))) return `模型字段 ${field.field} 需要合法 model_type`
      if (!field.model_ids?.length) return `模型字段 ${field.field} 需要 model_ids`
    }
    if (field.input_type === 'Knowledge' && !field.knowledge_ids?.length) return `知识库字段 ${field.field} 需要 knowledge_ids`
    names.add(field.field)
  }
  for (const field of fields) {
    for (const condition of field.visibility?.conditions ?? []) {
      if (!COMPARE_VALUES.includes(condition.compare)) return `字段 ${field.field} 显隐比较符不支持：${condition.compare}`
      const isReferenceField = Array.isArray(condition.field)
      const conditionField = isReferenceField ? String(condition.field[1] ?? '') : String(condition.field ?? '')
      const conditionNode = isReferenceField ? String(condition.field[0] ?? '') : String(condition.node_id ?? '')
      const isSelf = condition.self === true || conditionNode === nodeId
      if (isSelf) {
        if (!names.has(conditionField)) return `字段 ${field.field} 的显隐 self 字段不存在：${conditionField}（只能引用本表单已定义字段）`
      } else if (!conditionNode) {
        return `字段 ${field.field} 的显隐条件需要上游 [节点ID, 字段名]`
      }
    }
  }
  return fields
}

/** 引导文字：缺省或被清空时补默认模板，保证包含 {{form}} 占位符 */
function normalizeFormat(raw: unknown): string {
  return typeof raw === 'string' && raw.includes('{{form}}') ? raw : '你好，请先填写下面表单内容：\n{{form}}\n填写后请点击【提交】按钮进行提交。'
}

/** 查询 Model / Knowledge 字段需要的真实资源 */
async function resolveFieldResources(fields: FormFieldArgs[], context: NodeAgentContext): Promise<FieldResources> {
  const store = useWorkflowStore(context.bindings.resourceScope)
  const modelFields = fields.filter((field) => field.input_type === 'Model')
  const modelTypes = [...new Set(modelFields.map((field) => String(field.model_type ?? '')).filter(Boolean))]
  const models: Record<string, ModelItem[]> = {}
  for (const modelType of modelTypes) {
    models[modelType] = await store.getModelListWithShared({ model_type: modelType })
  }
  // 选中模型的参数表单快照，按模型 id 去重查询（已带缓存）
  const selectedModelIds = new Set(modelFields.flatMap((field) => (field.model_ids ?? []).map(String)))
  const modelForms: Record<string, DynamicFormField[]> = {}
  for (const modelId of selectedModelIds) {
    modelForms[modelId] = await store.getModelParamsForm(modelId).catch(() => [])
  }
  const knowledge = fields.some((field) => field.input_type === 'Knowledge') ? await loadKnowledge() : []
  return { models, knowledge, modelForms }
}

/** 校验 Model / Knowledge 引用的资源 id 真实存在且默认值属于可选范围 */
function validateFieldResources(fields: FormFieldArgs[], resources: FieldResources): string | null {
  for (const field of fields) {
    if (field.input_type === 'Model') {
      const models = resources.models[String(field.model_type ?? '')] ?? []
      const modelIds = (field.model_ids ?? []).map(String)
      const missing = modelIds.filter((id) => !models.some((model) => model.id === id))
      if (missing.length) return `模型字段 ${field.field} 的 model_ids 含无效模型：${missing.join('、')}`
      const defaultId = String(field.default_model_id ?? '')
      if (defaultId && !modelIds.includes(defaultId)) return `模型字段 ${field.field} 的 default_model_id 不在 model_ids 中`
    }
    if (field.input_type === 'Knowledge') {
      const knowledgeIds = (field.knowledge_ids ?? []).map(String)
      const missing = knowledgeIds.filter((id) => !resources.knowledge.some((knowledge) => knowledge.id === id))
      if (missing.length) return `知识库字段 ${field.field} 的 knowledge_ids 含无效知识库：${missing.join('、')}`
      const invalidDefaults = (field.default_knowledge_ids ?? []).map(String).filter((id) => !knowledgeIds.includes(id))
      if (invalidDefaults.length) return `知识库字段 ${field.field} 的 default_knowledge_ids 必须属于 knowledge_ids`
    }
  }
  return null
}

/** 校验字段内嵌的上游引用（JsonInput 默认值、选项类选项来源、显隐上游条件）是否合法 */
function validateFieldReferences(fields: FormFieldArgs[], context: NodeAgentContext): string | null {
  for (const field of fields) {
    if (field.input_type === 'JsonInput' && Array.isArray(field.json_default_from) && field.json_default_from.length) {
      const error = validateReference(context.lf, context.nodeId, field.json_default_from, `字段 ${field.field} 的 json_default_from`)
      if (error) return error
    }
    if (OPTION_TYPES.includes(field.input_type) && Array.isArray(field.option_from) && field.option_from.length) {
      const error = validateReference(context.lf, context.nodeId, field.option_from, `字段 ${field.field} 的 option_from`)
      if (error) return error
    }
    for (const condition of field.visibility?.conditions ?? []) {
      const isSelf = condition.self === true || (Array.isArray(condition.field) && condition.field[0] === context.nodeId)
      if (isSelf || !Array.isArray(condition.field)) continue
      const error = validateReference(context.lf, context.nodeId, condition.field, `字段 ${field.field} 的显隐条件 field`)
      if (error) return error
    }
  }
  return null
}

/** Model 字段的模型查询工具：按模型类型列出真实模型 */
function getModelsTool(context: NodeAgentContext): AgentTool {
  return {
    name: 'get_models',
    description: '按模型类型列出可用模型 [{id,name,provider,model_name}]；配置「模型」表单字段前先查，model_ids / default_model_id 必须是真实 id。',
    parameters: {
      type: 'object',
      properties: { model_type: { type: 'string', enum: MODEL_TYPES, description: '模型类型' } },
      required: ['model_type'],
    },
    apply: async (args) => {
      const modelType = String(args.model_type ?? '')
      if (!MODEL_TYPES.includes(modelType)) return new ErrorResult(`model_type 不支持：${modelType}`)
      const models = await useWorkflowStore(context.bindings.resourceScope).getModelListWithShared({ model_type: modelType })
      return models.map((model) => ({ id: model.id, name: model.name, provider: model.provider, model_name: model.model_name }))
    },
  }
}

/** Knowledge 字段的知识库查询工具 */
function getKnowledgeTool(): AgentTool {
  return {
    name: 'get_knowledge_list',
    description: '列出当前工作空间知识库 [{id,name,type,embedding_model_id}]；配置「知识库」表单字段前先查，knowledge_ids / default_knowledge_ids 必须是真实 id。',
    parameters: { type: 'object', properties: {} },
    apply: async () =>
      (await loadKnowledge()).map((knowledge) => ({
        id: knowledge.id,
        name: knowledge.name,
        type: knowledge.type,
        embedding_model_id: knowledge.embedding_model_id,
      })),
  }
}

function useAgent(context: NodeAgentContext) {
  return useNodeAgent(context, {
    prompt: 'form-node（表单收集）：向用户展示表单并等待提交，收集字段值供下游引用；字段配置方式见 update（自定义）与 reference_fields（引用变量）。',
    tools: [
      {
        name: 'update',
        description:
          '以自定义模式配置当前表单收集节点：字段列表 fields（含 input_type、显隐 visibility、各类型专属参数）、引导文字 form_content_format。只传要设置的字段，其余保持不变。' +
          '显隐条件 conditions 每项用 field:[节点ID, 字段名]；id 可省略自动生成；开关用 compare is_true/is_not_true、value 用 true，选项多选用 contain/not_contain，数字/日期用 gt/ge/lt/le 并给对应类型值。' +
          'input_type 支持 TextInput / TextareaInput / JsonInput / PasswordInput / SingleSelect / MultiSelect / RadioCard / RadioRow / MultiRow / Slider / SwitchInput / DatePicker / UploadInput / Model / Knowledge / TreeSelect；' +
          '选项类可用 options（字符串或 { value, label }）或 option_from 引用上游选项，最终写入 option_list:[{value,label}]；' +
          'Model 字段：先确定 model_type（如 LLM / EMBEDDING），调用 get_models 拿真实模型列表，从返回里选 id 填入 model_ids / default_model_id；Knowledge 字段：调用 get_knowledge_list 拿真实知识库列表，再填 knowledge_ids / default_knowledge_ids；禁止编造 id，也不要在没查列表时跳过这两类；' +
          'TreeSelect 直接给 tree_data（节点 id 可省略、自动生成），不需要本地资源。' +
          '写入后自动校验，通过即配置完成并交付本节点输出字段；不通过返回 error 继续修。',
        parameters: config,
        apply: async (args) => {
          const node = getNode(context.lf, context.nodeId)
          if (!node) return new ErrorResult(`节点不存在: ${context.nodeId}`)
          const checked = checkFields(args.fields, node.id)
          if (typeof checked === 'string') return new ErrorResult(checked)
          const referenceError = validateFieldReferences(checked, context)
          if (referenceError) return new ErrorResult(referenceError)
          const resources = await resolveFieldResources(checked, context)
          const resourceError = validateFieldResources(checked, resources)
          if (resourceError) return new ErrorResult(resourceError)
          const format = normalizeFormat(args.form_content_format)
          writeNodeProperties(node, {
            node_data: {
              ...readNodeData<Record<string, unknown>>(node),
              is_result: true,
              // AI 生成自定义字段时同步切回自定义模式，并清掉引用，避免残留引用变量。
              form_field_type: 'custom',
              form_field_reference: [],
              form_field_list: checked.map((field) => toFormField(field, node.id, resources)),
              form_content_format: format,
            },
            config: {
              ...(node.properties.config as Record<string, unknown>),
              fields: [{ label: '表单全部内容', value: 'form_data' }, ...checked.map((field) => ({ label: field.label, value: field.field }))],
            },
          })
          node.clearNextNodeField(true)
          return finishWithValidate(context)
        },
      },
      {
        name: 'reference_fields',
        description:
          '以“引用变量”模式配置当前表单收集节点：字段配置来自上游变量时使用，只传引导文字 form_content_format。' +
          '字段配置通过已绑定入参 form_fields 引用上游变量，本节点只切换为引用模式，不会新建任何工具节点。' +
          '未绑定 form_fields 时返回错误，需父 agent 先把上游字段配置变量绑定进来；写入后自动校验，通过即配置完成并交付本节点输出字段。',
        parameters: {
          type: 'object',
          properties: {
            form_content_format: { type: 'string', description: '引导文字，含 {{form}}' },
          },
        },
        apply: async (args) => {
          const node = getNode(context.lf, context.nodeId)
          if (!node) return new ErrorResult(`节点不存在: ${context.nodeId}`)
          const reference = argReference(context, 'form_fields')
          if (!reference) {
            return new ErrorResult(
              '引用变量模式缺少可引用的入参 form_fields：请父 agent 先用 configure_node 把 form_fields 绑定到一个上游产出的字段配置数组，本节点不会自建工具节点',
            )
          }
          const format = normalizeFormat(args.form_content_format)
          writeNodeProperties(node, {
            node_data: {
              ...readNodeData<Record<string, unknown>>(node),
              is_result: true,
              form_field_type: 'referencing',
              form_field_reference: [...reference],
              form_content_format: format,
            },
            config: {
              ...(node.properties.config as Record<string, unknown>),
              fields: [{ label: '表单全部内容', value: 'form_data' }],
            },
          })
          node.clearNextNodeField(true)
          return finishWithValidate(context)
        },
      },
      getModelsTool(context),
      getKnowledgeTool(),
    ],
  })
}

export default {
  description:
    '向用户展示表单并等待提交，提交后流程继续；用于先收集信息（报名、工单、预约）再处理，下游以 {{表单节点名称.字段名}} 引用填写值。' +
    '字段默认自定义；字段配置来自上游变量时用 form_fields 绑定该上游变量并走引用模式，不要为本节点新建写死字段的工具',
  params,
  config,
  returns,
  useAgent,
} satisfies NodeAgentModule
