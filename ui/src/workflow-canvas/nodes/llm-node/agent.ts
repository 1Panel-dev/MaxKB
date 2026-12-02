import type { LlmTool } from './types'
import type { JsonObjectSchema, NodeAgentContext, NodeAgentModule } from '@/workflow-canvas/ai-generate/type'
import {
  getDefaultModelConfig,
  getNode,
  readNodeData,
  validatePromptVariables,
  writeNodeProperties,
} from '@/workflow-canvas/ai-generate/tools/canvas'
import {
  LLM_MODEL,
  MODEL_FIELD_SCHEMA,
  argReference,
  argReferences,
  finishWithValidate,
  getModelsTool,
  promptVariableOf,
  useNodeAgent,
} from '@/workflow-canvas/ai-generate/tools/node'
import { ErrorResult } from '@/workflow-canvas/ai-generate/tools/result'
import { START_NODE_REFERENCES } from '@/workflow-canvas/config/constants'
import { normalizeTool } from './types'

/** llm-node（大语言模型）的 AI 生成配置；node_data 协议以节点视图 index.vue 的 defaultForm 为准 */

const params: JsonObjectSchema = {
  type: 'object',
  properties: {
    materials: {
      type: 'array',
      'x-single': true,
      items: {},
      description:
        '上下文消息：一个上游引用 [节点ID, 字段]，该字段的值是消息项数组（写入 context_variable），不是引用列表、不是普通字符串或检索结果。' +
        '应由上游「自定义工具」(tool-custom-node) 用 Python 构造消息项数组并作为 result 输出，本节点 materials 引用该 result',
      'x-bind': 'context_variable',
    },
    model_reference: {
      type: 'array',
      description: '引用上游变量作为模型（model_type=reference 时绑定）',
      'x-bind': 'model_id_reference',
    },
    tools_reference: {
      type: 'array',
      description: '引用上游输出的工具定义作为「工具声明」（tools_location=reference 时绑定）；一般不传，由配置 agent 在 requirement 里声明工具',
    },
  },
}

const config: JsonObjectSchema = {
  type: 'object',
  properties: {
    model_type: {
      type: 'string',
      enum: ['default', 'custom', 'reference'],
      description: '模型来源：default 用工作流默认模型，custom 用下方 model 选具体模型，reference 引用上游变量',
    },
    model: MODEL_FIELD_SCHEMA,
    model_params_setting: { type: 'object', description: '模型参数（temperature 等），按所选模型的可用参数设置，不传则保持默认' },
    system: {
      type: 'string',
      description: '系统提示词（角色设定），写清身份、目标、回答规范与限制；开启上下文时不用填写（会清空）',
    },
    prompt: {
      type: 'string',
      description: '用户提示词，以 {{节点名称.字段}} 引用入参；开启上下文时不用填写（会清空），上下文由 materials 提供完整消息列表',
    },
    enable_context: {
      type: 'boolean',
      description:
        '是否携带入参 materials 作为上下文（写到 context_variable）；绑定 materials 时默认开启，未绑定则不能开启。开启后 system / prompt 都不需要填写（会清空），模型直接基于 materials 的消息项数组回复',
    },
    tools_location: { type: 'string', enum: ['customize', 'reference'], description: '工具声明来源：customize 用下方 tools 声明函数，reference 引用入参 tools_reference 的上游工具定义' },
    tools: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          name: { type: 'string' },
          description: { type: 'string', description: '工具作用说明，模型据此决定是否调用' },
          parameters: { type: 'object', description: '函数参数 JSON Schema（properties + required），说明参数与类型' },
        },
        required: ['name'],
      },
      description: '模型可调用的工具声明（Function Calling），调用请求经 tool_calls 返回、不在本节点执行。传空数组表示清空',
    },
    is_result: { type: 'boolean', description: '是否把回答输出给用户：最终回答为 true，中间加工为 false' },
    enable_exception: {
      type: 'boolean',
      description: '是否打开「异常捕获」：开启后节点多一个「异常输出」口，输出 exception_message，可接错误处理节点。默认关闭',
    },
  },
  required: ['model_type'],
}

const returns: JsonObjectSchema = {
  type: 'object',
  properties: {
    content: { type: 'string', description: '回答内容' },
    reasoning_content: { type: 'string', description: '思考内容' },
    refusal: { type: 'string', description: '拒答内容（拒答时返回）' },
    is_refusal: { type: 'boolean', description: '是否拒答' },
    tool_calls: {
      type: 'array',
      description: '模型决定调用的工具列表（工具调用不在本节点执行）',
      items: {
        type: 'object',
        properties: {
          index: { type: 'number', description: '调用序号' },
          id: { type: 'string', description: '调用 id' },
          original_id: { type: 'string', description: '原始 id' },
          type: { type: 'string', description: '固定为 function' },
          name: { type: 'string', description: '工具名' },
          arguments: { type: 'string', description: '工具参数（JSON 字符串）' },
        },
      },
    },
    finish_reason: { type: 'string', description: '结束原因' },
  },
  additionalProperties: false,
}

/** 把模型给的函数声明归一化为节点工具列表；非法项返回错误文本 */
function normalizeTools(value: unknown): LlmTool[] | string {
  if (!Array.isArray(value)) return 'tools 应为数组'
  const tools: LlmTool[] = []
  for (const [index, item] of value.entries()) {
    const tool = normalizeTool(item)
    if (tool === null) return `tools[${index}] 缺少函数名 name`
    tools.push(tool)
  }
  return tools
}

function useAgent(context: NodeAgentContext) {
  const { source, id, reference } = LLM_MODEL.fields
  const materialRefs = argReferences(context, 'materials')
  const defaultPrompt = materialRefs.length
    ? materialRefs.map((ref) => promptVariableOf(context, ref)).join('\n')
    : START_NODE_REFERENCES.question
  return useNodeAgent(context, {
    prompt: [
      'llm-node（大语言模型）：单次调用大模型生成回答。',
    ].join('\n'),
    tools: [
      {
        name: 'update',
        description:
          '配置当前大语言模型节点：模型、系统/用户提示词、是否携带上下文、工具声明、是否输出给用户、是否开启异常捕获。只传要设置的字段，其余保持不变。' +
          '写入后自动校验，通过即配置完成并交付本节点的输出字段；不通过返回 error 继续修。',
        parameters: config,
        apply: async (args) => {
          const node = getNode(context.lf, context.nodeId)
          if (!node) return new ErrorResult(`节点不存在: ${context.nodeId}`)

          const modelType = args.model_type === 'custom' ? 'custom' : args.model_type === 'reference' ? 'reference' : 'default'
          let modelFields: Record<string, unknown>
          let defaultMissing = false
          if (modelType === 'reference') {
            const modelRef = argReference(context, 'model_reference')
            if (!modelRef) return new ErrorResult('model_type=reference 需要父节点传入入参 model_reference，请先把模型引用绑定到上游变量')
            modelFields = { [source]: 'reference', [id]: '', [reference]: [...modelRef] }
          } else if (modelType === 'custom') {
            if (!args.model) return new ErrorResult('model_type=custom 需要传 model，请先 get_models 选择模型 id')
            modelFields = { [source]: 'custom', [id]: String(args.model), [reference]: [] }
          } else {
            modelFields = { [source]: 'default', [id]: '', [reference]: [] }
            defaultMissing = !getDefaultModelConfig(context.lf, LLM_MODEL.type)?.model_id
          }

          const nodeData = readNodeData<Record<string, unknown>>(node)
          const toolsFields: Record<string, unknown> = {}
          const toolsRefs = argReferences(context, 'tools_reference')
          const toolsLocation =
            args.tools_location === 'reference' ? 'reference' : args.tools_location === 'customize' ? 'customize' : toolsRefs.length ? 'reference' : undefined
          if (toolsLocation === 'reference') {
            if (!toolsRefs.length) {
              return new ErrorResult('tools_location=reference 需要父节点传入入参 tools_reference，请改用 customize 直接声明工具，或先绑定上游工具变量')
            }
            toolsFields.tools = { location: 'reference', reference: toolsRefs.map((ref) => [...ref]), tools: [] }
          } else if (args.tools !== undefined) {
            const tools = normalizeTools(args.tools)
            if (typeof tools === 'string') return new ErrorResult(tools)
            toolsFields.tools = { location: 'customize', reference: [], tools }
          }

          // 上下文：context_variable 是单个 [节点ID, 字段] 引用，来自入参 materials；与 enable_context 一起原子写入
          const enableContext = typeof args.enable_context === 'boolean' ? args.enable_context : materialRefs.length ? true : Boolean(nodeData.enable_context)
          const contextVariable = materialRefs.length ? [...materialRefs[0]!] : Array.isArray(nodeData.context_variable) ? [...nodeData.context_variable] : []
          // materials 由父节点连线绑定，本节点配置 agent 无法修改；父节点没绑就不要再反复尝试开启上下文
          if (enableContext && !contextVariable.length) {
            return new ErrorResult(
              'materials 未绑定，无法开启「上下文」（materials 由父节点连线决定，本节点无法自行绑定）。不要再尝试开启上下文：改传 enable_context=false 用提示词模式，或结束本轮并说明需要父节点先把 materials 绑定到上游自定义工具的 result',
            )
          }

          // 开启上下文时不需要系统 / 用户提示词，统一清空，避免被后端追加进消息污染上下文
          if (!enableContext) {
            const promptError = validatePromptVariables(context.lf, context.nodeId, args.prompt, 'prompt')
            if (promptError) return new ErrorResult(promptError)
          }

          writeNodeProperties(node, {
            node_data: {
              ...nodeData,
              ...modelFields,
              ...toolsFields,
              system: enableContext
                ? ''
                : typeof args.system === 'string' && args.system
                  ? args.system
                  : (nodeData.system ?? ''),
              prompt: enableContext ? '' : typeof args.prompt === 'string' && args.prompt ? args.prompt : defaultPrompt,
              enable_context: enableContext,
              context_variable: contextVariable,
              is_result: typeof args.is_result === 'boolean' ? args.is_result : (nodeData.is_result ?? true),
              ...(args.model_params_setting !== undefined ? { model_params_setting: args.model_params_setting } : {}),
            },
            enableException: typeof args.enable_exception === 'boolean' ? args.enable_exception : Boolean(node.properties.enableException),
          })
          if (defaultMissing) {
            return new ErrorResult(
              `当前工作流未配置默认${LLM_MODEL.label}（需要在默认模型设置中配置 LLM），所以节点无法使用默认模型。请改用 model_type=custom 选取具体模型，或提醒用户先配置默认 LLM 模型后重试`,
            )
          }
          return finishWithValidate(context)
        },
      },
      getModelsTool(context, LLM_MODEL),
    ],
  })
}

export default {
  description:
    '单次调用大模型生成回答，可声明工具（Function Calling）由模型决定调用，工具调用经 tool_calls 返回、不在本节点执行；' +
    '面向用户的最终回答 is_result=true，中间加工步骤为 false；基于知识库时提示词引用检索结果与用户问题；' +
    '如需求要让模型真正调用工具并给用户看到结果，需在此基础上另接「自定义工具」(tool-custom-node)：把本节点的 tool_calls 作为入参，' +
    '解析 id/name/arguments、执行工具逻辑、返回 [{ id, name, arguments, content }]（content 为工具结果）；' +
    '再用「指定回复」(reply) 节点：回复来源=引用、内容类型=工具(TOOL)，直接引用该自定义工具的 result 输出工具卡片，不要用文本描述计算结果',
  params,
  config,
  returns,
  useAgent,
} satisfies NodeAgentModule
