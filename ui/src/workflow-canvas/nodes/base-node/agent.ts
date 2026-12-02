import type { FileUploadSettingData } from './types'
import type { JsonObjectSchema, NodeAgentContext, NodeAgentModule } from '@/workflow-canvas/ai-generate/type'
import { getDefaultModelConfig, getNode, readNodeData, writeNodeProperties } from '@/workflow-canvas/ai-generate/tools/canvas'
import { finishWithValidate, getModelsTool, modelSlot, resolveModelFields, useNodeAgent } from '@/workflow-canvas/ai-generate/tools/node'
import { ErrorResult } from '@/workflow-canvas/ai-generate/tools/result'
import { defaultFileUploadSetting } from './constant'

/** base-node（基本信息）的 AI 生成配置；node_data 协议以节点视图 index.vue 的 defaultForm 为准 */

const LONG_TERM_MODEL = modelSlot('LLM', '大语言模型', 'long_term_model')
const STT_MODEL = modelSlot('STT', '语音识别模型', 'stt_model')
const TTS_MODEL = modelSlot('TTS', '语音合成模型', 'tts_model')

const USER_INPUT_TYPES = ['TextInput', 'TextareaInput', 'PasswordInput', 'SingleSelect', 'MultiSelect', 'RadioCard', 'RadioRow', 'MultiRow', 'SwitchInput', 'Slider', 'DatePicker']
const OPTION_INPUT_TYPES = ['SingleSelect', 'MultiSelect', 'RadioCard', 'RadioRow', 'MultiRow']
const MULTI_INPUT_TYPES = ['MultiSelect', 'MultiRow']
const FIELD_PATTERN = /^[A-Za-z][A-Za-z0-9_]*$/

interface UserInputFieldArgs {
  field: string
  label?: string
  input_type?: string
  required?: boolean
  tooltip?: string
  default_value?: unknown
  options?: string[]
}

interface ApiInputFieldArgs {
  variable: string
  desc?: string
  is_required?: boolean
  default_value?: string
}

interface ConversationVariableArgs {
  field: string
  label: string
}

function asRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === 'object' && !Array.isArray(value) ? (value as Record<string, unknown>) : {}
}

const trimmed = (value: unknown) => String(value ?? '').trim()

/** 用户输入字段：转换为节点选择的动态表单字段结构 */
function toUserInputField(field: UserInputFieldArgs) {
  const inputType = field.input_type && USER_INPUT_TYPES.includes(field.input_type) ? field.input_type : 'TextInput'
  const isOption = OPTION_INPUT_TYPES.includes(inputType)
  const isMulti = MULTI_INPUT_TYPES.includes(inputType)
  const defaultValue = field.default_value ?? (inputType === 'SwitchInput' ? false : isMulti ? [] : '')
  const optionFields = isOption
    ? {
        text_field: 'label',
        value_field: 'value',
        assignment_method: 'custom',
        option_list: (field.options ?? []).map((option) => ({ label: String(option), value: String(option) })),
      }
    : {}
  return {
    field: trimmed(field.field),
    label: { label: trimmed(field.label) || trimmed(field.field), input_type: 'TooltipLabel', attrs: { tooltip: trimmed(field.tooltip) }, props_info: {} },
    input_type: inputType,
    required: field.required === true,
    default_value: defaultValue,
    show_default_value: true,
    visibility_rules: null,
    attrs: {},
    ...optionFields,
  }
}

function validateUserInputFields(fields: UserInputFieldArgs[]): string | null {
  const names = new Set<string>()
  for (const [index, field] of fields.entries()) {
    const name = trimmed(field.field)
    if (!FIELD_PATTERN.test(name)) return `user_input.fields[${index}].field 不合法：${name || '（空）'}，需字母开头，只含字母、数字、下划线`
    if (names.has(name)) return `user_input.fields 字段名重复：${name}`
    const inputType = field.input_type ?? 'TextInput'
    if (!USER_INPUT_TYPES.includes(inputType)) return `user_input.fields[${index}].input_type 不支持：${inputType}`
    if (OPTION_INPUT_TYPES.includes(inputType) && !field.options?.length) return `选项字段 ${name} 需要 options`
    names.add(name)
  }
  return null
}

function toApiInputField(field: ApiInputFieldArgs) {
  return {
    assignment_method: 'api_input',
    default_value: field.default_value ?? '',
    desc: trimmed(field.desc),
    is_required: field.is_required !== false,
    type: 'input',
    variable: trimmed(field.variable),
  }
}

function toConversationVariable(field: ConversationVariableArgs) {
  return { field: trimmed(field.field), label: trimmed(field.label) || trimmed(field.field) }
}

/** 语音/大语言模型列表工具：改名避免多个 get_models 重名，复用 getModelsTool 的查询逻辑 */
function namedModelsTool(context: NodeAgentContext, slot: ReturnType<typeof modelSlot>, name: string, label: string) {
  return { ...getModelsTool(context, slot), name, description: `列出可用的${label}（${slot.type}），返回 { defaultConfigured, models:[{id,name,provider}] }。defaultConfigured=true 时可用 "default"。` }
}

const config: JsonObjectSchema = {
  type: 'object',
  properties: {
    name: { type: 'string', description: '应用名称，最长 64 字；写入时自动去除首尾空格' },
    desc: { type: 'string', description: '应用描述，最长 256 字' },
    prologue: { type: 'string', description: '开场白：用户进入对话时展示的欢迎语，可用 {{节点名称.字段}} 引用变量' },
    long_term: {
      type: 'object',
      description: '长期记忆（可选）：让应用跨对话记住用户信息；不传则保持不变',
      properties: {
        enable: { type: 'boolean', description: '是否开启长期记忆，默认关闭' },
        trigger_type: { type: 'string', enum: ['ROUND', 'SCHEDULED'], description: '触发方式：ROUND 按对话轮次（默认），SCHEDULED 按周期' },
        rounds: { type: 'number', description: 'ROUND 模式下的对话轮数，默认 10' },
        trigger_setting: { type: 'object', description: 'SCHEDULED 模式的周期配置，按实际字段传入' },
        model: { type: 'string', description: '长期记忆所用大语言模型：默认传 "default"，否则用 get_llm_models 选取的模型 id' },
        model_params_setting: { type: 'object', description: '模型参数（temperature 等），可选' },
      },
    },
    file_upload: {
      type: 'object',
      description: '文件上传（可选）：允许用户上传文件；不传则保持不变',
      properties: {
        enable: { type: 'boolean', description: '是否允许上传文件，默认关闭' },
        local_upload: { type: 'boolean', description: '是否允许本地文件上传' },
        url_upload: { type: 'boolean', description: '是否允许通过 URL 上传' },
        document: { type: 'boolean', description: '是否允许文档' },
        image: { type: 'boolean', description: '是否允许图片' },
        audio: { type: 'boolean', description: '是否允许音频' },
        video: { type: 'boolean', description: '是否允许视频' },
        other: { type: 'boolean', description: '是否允许其他类型' },
        otherExtensions: { type: 'array', items: { type: 'string' }, description: '其他类型允许的扩展名列表，如 ["PPT","DOC"]' },
        maxFiles: { type: 'number', description: '单次最多上传文件数，默认 3' },
        fileLimit: { type: 'number', description: '单个文件大小上限（MB），默认 50' },
      },
    },
    user_input: {
      type: 'object',
      description: '用户输入（表单入参，可选）：对话前收集的字段；不传则保持不变',
      properties: {
        fields: {
          type: 'array',
          description: '用户输入字段；整体替换，传空数组表示清空',
          items: {
            type: 'object',
            properties: {
              field: { type: 'string', description: '字段英文名：字母开头，只含字母、数字、下划线，最长 64' },
              label: { type: 'string', description: '显示名称（简短）' },
              input_type: {
                type: 'string',
                enum: USER_INPUT_TYPES,
                description: '控件类型：文本 TextInput / 多行文本 TextareaInput / 密码 PasswordInput / 单选 SingleSelect / 多选 MultiSelect / 选项卡 RadioCard / 单行选项卡 RadioRow / 单行多选 MultiRow / 开关 SwitchInput / 滑块 Slider / 日期 DatePicker',
              },
              required: { type: 'boolean', description: '是否必填，默认 false' },
              tooltip: { type: 'string', description: '字段提示说明，可选' },
              default_value: { description: '默认值，可选；开关为布尔，多选为数组，其余按类型' },
              options: { type: 'array', items: { type: 'string' }, description: '选项类控件的选项' },
            },
            required: ['field'],
          },
        },
        exposed_fields: { type: 'array', items: { type: 'string' }, description: '在对话中展示收集的字段名列表，可选' },
        menu_title: { type: 'string', description: '用户输入菜单标题，可选' },
      },
    },
    api_input: {
      type: 'array',
      description: '接口传参（API 入参，可选）：外部调用应用时传入的参数；整体替换，传空数组表示清空',
      items: {
        type: 'object',
        properties: {
          variable: { type: 'string', description: '参数名：字母开头，只含字母、数字、下划线' },
          desc: { type: 'string', description: '参数说明，最长 64 字' },
          is_required: { type: 'boolean', description: '是否必填，默认 true' },
          default_value: { type: 'string', description: '默认值，可选' },
        },
        required: ['variable'],
      },
    },
    conversation_variables: {
      type: 'array',
      description: '会话变量（可选）：跨轮次保存的字段；整体替换，传空数组表示清空',
      items: {
        type: 'object',
        properties: {
          field: { type: 'string', description: '变量英文名' },
          label: { type: 'string', description: '显示名称（简短）' },
        },
        required: ['field', 'label'],
      },
    },
    speech_input: {
      type: 'object',
      description: '语音输入（可选）：把用户语音转成文本；不传则保持不变',
      properties: {
        enable: { type: 'boolean', description: '是否开启语音输入，默认关闭' },
        autosend: { type: 'boolean', description: '识别后是否自动发送，默认关闭' },
        model: { type: 'string', description: '语音识别模型：默认传 "default"，否则用 get_stt_models 选取的模型 id' },
        model_params_setting: { type: 'object', description: '模型参数，可选' },
      },
    },
    speech_playback: {
      type: 'object',
      description: '语音播放（可选）：朗读回答；不传则保持不变',
      properties: {
        enable: { type: 'boolean', description: '是否开启语音播放，默认关闭' },
        autoplay: { type: 'boolean', description: '是否自动播放，默认关闭' },
        type: { type: 'string', enum: ['BROWSER', 'DEFAULT', 'CUSTOM'], description: '播放方式：BROWSER 浏览器（默认）/ DEFAULT 默认模型 / CUSTOM 自定义模型' },
        model: { type: 'string', description: 'type=CUSTOM 时的语音合成模型 id，用 get_tts_models 选取' },
        model_params_setting: { type: 'object', description: '模型参数，可选' },
      },
    },
  },
}

const returns: JsonObjectSchema = { type: 'object', properties: {}, additionalProperties: false }

function useAgent(context: NodeAgentContext) {
  return useNodeAgent(context, {
    prompt: 'base-node（基本信息）配置应用的名称、描述、开场白，以及长期记忆、文件上传、用户输入、接口传参、会话变量与语音输入 / 播放等基础设置。',
    tools: [
      {
        name: 'update',
        description:
          '配置当前基本信息节点：名称、描述、开场白、长期记忆、文件上传、用户输入、接口传参、会话变量、语音输入与播放。只传要设置的字段，其余保持不变。' +
          '写入后自动校验，通过即配置完成；不通过返回 error 继续修。',
        parameters: config,
        apply: async (args) => {
          const node = getNode(context.lf, context.nodeId)
          if (!node) return new ErrorResult(`节点不存在: ${context.nodeId}`)
          const nodeData = readNodeData<Record<string, unknown>>(node)
          const nextData: Record<string, unknown> = { ...nodeData }
          const properties: Record<string, unknown> = {}

          // 基本信息
          if (typeof args.name === 'string') {
            if (!args.name.trim()) return new ErrorResult('name 不能为空')
            nextData.name = args.name.trim()
          }
          if (typeof args.desc === 'string') nextData.desc = args.desc
          if (typeof args.prologue === 'string') nextData.prologue = args.prologue

          // 长期记忆
          if (args.long_term !== undefined) {
            const longTerm = asRecord(args.long_term)
            const enable = typeof longTerm.enable === 'boolean' ? longTerm.enable : Boolean(nodeData.long_term_enable)
            nextData.long_term_enable = enable
            if (longTerm.trigger_type === 'ROUND' || longTerm.trigger_type === 'SCHEDULED') nextData.long_term_trigger_type = longTerm.trigger_type
            const triggerSetting = { ...asRecord(nodeData.long_term_trigger_setting) }
            if (typeof longTerm.rounds === 'number') triggerSetting.rounds = longTerm.rounds
            if (Object.keys(asRecord(longTerm.trigger_setting)).length) Object.assign(triggerSetting, asRecord(longTerm.trigger_setting))
            nextData.long_term_trigger_setting = triggerSetting
            if (enable) {
              const modelFields = resolveModelFields(context, longTerm.model ?? 'default', LONG_TERM_MODEL)
              if (typeof modelFields === 'string') return new ErrorResult(modelFields)
              Object.assign(nextData, modelFields)
              if (longTerm.model_params_setting !== undefined) nextData.long_term_model_params_setting = longTerm.model_params_setting
            }
          }

          // 文件上传
          if (args.file_upload !== undefined) {
            const fileUpload = asRecord(args.file_upload)
            nextData.file_upload_enable = typeof fileUpload.enable === 'boolean' ? fileUpload.enable : Boolean(nodeData.file_upload_enable)
            const setting: FileUploadSettingData = { ...defaultFileUploadSetting, ...(asRecord(nodeData.file_upload_setting) as Partial<FileUploadSettingData>) }
            for (const key of ['local_upload', 'url_upload', 'document', 'image', 'audio', 'video', 'other'] as const) {
              if (typeof fileUpload[key] === 'boolean') setting[key] = fileUpload[key] as boolean
            }
            if (typeof fileUpload.maxFiles === 'number') setting.maxFiles = fileUpload.maxFiles
            if (typeof fileUpload.fileLimit === 'number') setting.fileLimit = fileUpload.fileLimit
            if (Array.isArray(fileUpload.otherExtensions)) setting.otherExtensions = fileUpload.otherExtensions.map(String)
            nextData.file_upload_setting = setting
          }

          // 用户输入
          if (args.user_input !== undefined) {
            const userInput = asRecord(args.user_input)
            let fieldNames: string[] | undefined
            if (userInput.fields !== undefined) {
              if (!Array.isArray(userInput.fields)) return new ErrorResult('user_input.fields 应为数组')
              const fields = userInput.fields as UserInputFieldArgs[]
              const error = validateUserInputFields(fields)
              if (error) return new ErrorResult(error)
              fieldNames = fields.map((field) => trimmed(field.field))
              properties.user_input_field_list = fields.map(toUserInputField)
            }
            const exposingSetting = userInput.exposed_fields !== undefined || typeof userInput.menu_title === 'string'
            if (exposingSetting) {
              const existing = asRecord(node.properties.user_input_field_list_setting)
              const exposedFields = Array.isArray(userInput.exposed_fields) ? userInput.exposed_fields.map(String) : (existing.exposed_fields as string[] | undefined) ?? []
              if (fieldNames && exposedFields.some((field) => !fieldNames.includes(field))) {
                return new ErrorResult('user_input.exposed_fields 只能引用本次定义的字段')
              }
              properties.user_input_field_list_setting = {
                ...existing,
                exposed_fields: exposedFields,
                menu_title: typeof userInput.menu_title === 'string' ? userInput.menu_title : (existing.menu_title ?? '用户输入'),
              }
            }
          }

          // 接口传参
          if (args.api_input !== undefined) {
            if (!Array.isArray(args.api_input)) return new ErrorResult('api_input 应为数组')
            const fields = args.api_input as ApiInputFieldArgs[]
            const names = new Set<string>()
            for (const [index, field] of fields.entries()) {
              const name = trimmed(field.variable)
              if (!FIELD_PATTERN.test(name)) return new ErrorResult(`api_input[${index}].variable 不合法：${name || '（空）'}`)
              if (names.has(name)) return new ErrorResult(`api_input 参数名重复：${name}`)
              names.add(name)
            }
            properties.api_input_field_list = fields.map(toApiInputField)
          }

          // 会话变量
          if (args.conversation_variables !== undefined) {
            if (!Array.isArray(args.conversation_variables)) return new ErrorResult('conversation_variables 应为数组')
            const fields = args.conversation_variables as ConversationVariableArgs[]
            const names = new Set<string>()
            for (const [index, field] of fields.entries()) {
              const name = trimmed(field.field)
              if (!FIELD_PATTERN.test(name)) return new ErrorResult(`conversation_variables[${index}].field 不合法：${name || '（空）'}`)
              if (names.has(name)) return new ErrorResult(`会话变量名重复：${name}`)
              names.add(name)
            }
            properties.chat_input_field_list = fields.map(toConversationVariable)
          }

          // 语音输入
          if (args.speech_input !== undefined) {
            const speechInput = asRecord(args.speech_input)
            const enable = typeof speechInput.enable === 'boolean' ? speechInput.enable : Boolean(nodeData.stt_model_enable)
            nextData.stt_model_enable = enable
            if (typeof speechInput.autosend === 'boolean') nextData.stt_autosend = speechInput.autosend
            if (enable) {
              const modelFields = resolveModelFields(context, speechInput.model ?? 'default', STT_MODEL)
              if (typeof modelFields === 'string') return new ErrorResult(modelFields)
              Object.assign(nextData, modelFields)
              if (speechInput.model_params_setting !== undefined) nextData.stt_model_params_setting = speechInput.model_params_setting
            }
          }

          // 语音播放
          if (args.speech_playback !== undefined) {
            const speechPlayback = asRecord(args.speech_playback)
            const enable = typeof speechPlayback.enable === 'boolean' ? speechPlayback.enable : Boolean(nodeData.tts_model_enable)
            const type = speechPlayback.type === 'CUSTOM' ? 'CUSTOM' : speechPlayback.type === 'DEFAULT' ? 'DEFAULT' : 'BROWSER'
            nextData.tts_model_enable = enable
            if (typeof speechPlayback.autoplay === 'boolean') nextData.tts_autoplay = speechPlayback.autoplay
            if (!enable) {
              nextData.tts_type = 'BROWSER'
              nextData.tts_model_id = ''
            } else if (type === 'CUSTOM') {
              if (!speechPlayback.model) return new ErrorResult('speech_playback.type=CUSTOM 需要传 model，请先 get_tts_models 选取模型 id')
              nextData.tts_type = 'CUSTOM'
              nextData.tts_model_id = String(speechPlayback.model)
              if (speechPlayback.model_params_setting !== undefined) nextData.tts_model_params_setting = speechPlayback.model_params_setting
            } else if (type === 'DEFAULT') {
              if (!getDefaultModelConfig(context.lf, TTS_MODEL.type)?.model_id) {
                return new ErrorResult('未配置默认语音合成模型（TTS），请改用 type=CUSTOM 选取模型，或先配置默认 TTS 模型')
              }
              nextData.tts_type = 'DEFAULT'
              nextData.tts_model_id = ''
            } else {
              nextData.tts_type = 'BROWSER'
              nextData.tts_model_id = ''
            }
          }

          writeNodeProperties(node, { node_data: nextData, ...properties })

          // 同步画布依赖：字段、会话变量、长期记忆与文件上传配置
          const eventCenter = context.lf.graphModel.eventCenter
          if (properties.user_input_field_list !== undefined || properties.api_input_field_list !== undefined) {
            eventCenter.emit('refreshFieldList', undefined)
          }
          if (properties.chat_input_field_list !== undefined) eventCenter.emit('chatFieldList', undefined)
          if (args.long_term !== undefined) eventCenter.emit('refreshLongTermConfig', undefined)
          if (args.file_upload !== undefined) eventCenter.emit('refreshFileUploadConfig', undefined)

          return finishWithValidate(context)
        },
      },
      namedModelsTool(context, LONG_TERM_MODEL, 'get_llm_models', '大语言模型'),
      namedModelsTool(context, STT_MODEL, 'get_stt_models', '语音识别模型'),
      namedModelsTool(context, TTS_MODEL, 'get_tts_models', '语音合成模型'),
    ],
  })
}

export default {
  description:
    '应用的基本信息：配置名称、描述、开场白，以及长期记忆、文件上传、用户输入、接口传参、会话变量与语音输入 / 播放等基础设置',
  params: { type: 'object', properties: {} },
  config,
  returns,
  useAgent,
} satisfies NodeAgentModule
