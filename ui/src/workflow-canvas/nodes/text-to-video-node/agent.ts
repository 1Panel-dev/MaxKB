import type { JsonObjectSchema, NodeAgentContext, NodeAgentModule } from '@/workflow-canvas/ai-generate/type'
import { getNode, readNodeData, validatePromptVariables, writeNodeProperties } from '@/workflow-canvas/ai-generate/tools/canvas'
import {
  MODEL_FIELD_SCHEMA,
  finishWithValidate,
  getModelsTool,
  modelSlot,
  resolveModelFields,
  useNodeAgent,
} from '@/workflow-canvas/ai-generate/tools/node'
import { ErrorResult } from '@/workflow-canvas/ai-generate/tools/result'

/** text-to-video-node（文生视频）的 AI 生成配置；node_data 协议以节点视图 index.vue 的 defaultForm 为准 */

const MODEL = modelSlot('TTV', '文生视频模型')

const params: JsonObjectSchema = {
  type: 'object',
  properties: {
    materials: { type: 'array', items: {}, description: '提示词素材：用户需求、上游输出等，写进提示词' },
  },
}

const config: JsonObjectSchema = {
  type: 'object',
  properties: {
    model: MODEL_FIELD_SCHEMA,
    prompt: { type: 'string', description: '正向提示词：要生成什么样的视频，以 {{节点名称.字段}} 写入入参 materials' },
    negative_prompt: { type: 'string', description: '反向提示词：不希望出现的内容，可省略' },
    dialogue_number: { type: 'number', description: '携带的历史对话轮数，默认 0' },
    dialogue_type: { type: 'string', enum: ['NODE', 'WORKFLOW'], description: '历史来源：NODE 本节点问答（默认），WORKFLOW 工作流问答' },
    is_result: { type: 'boolean', description: '是否把回答输出给用户：最终回答为 true，中间加工为 false' },
  },
  required: ['model', 'prompt'],
}

const returns: JsonObjectSchema = {
  type: 'object',
  properties: {
    video: { type: 'array', description: '生成的视频列表' },
  },
  additionalProperties: false,
}

function useAgent(context: NodeAgentContext) {
  return useNodeAgent(context, {
    prompt: [
      'text-to-video-node（文生视频）配置要点：',
      '- model：工作流已配置默认文生视频模型时传 "default"，否则先 get_models 选真实模型 id。',
      '- prompt 写清要生成的视频的主体、风格与细节，按已绑定入参 materials 的写法引用素材；negative_prompt 可省略。',
      '- is_result：是否把结果输出给用户；作为流程最终回答时为 true，作为中间加工步骤时为 false。',
    ].join('\n'),
    tools: [
      {
        name: 'update',
        description:
          '配置当前文生视频节点：模型、正向/反向提示词、是否输出给用户等。只传要设置的字段，其余保持不变。' +
          '写入后自动校验，通过即配置完成并交付本节点的输出字段；不通过返回 error 继续修。',
        parameters: config,
        apply: async (args) => {
          const node = getNode(context.lf, context.nodeId)
          if (!node) return new ErrorResult(`节点不存在: ${context.nodeId}`)
          const modelFields = resolveModelFields(context, args.model, MODEL)
          if (typeof modelFields === 'string') return new ErrorResult(modelFields)
          const error =
            validatePromptVariables(context.lf, context.nodeId, args.prompt, 'prompt') ??
            validatePromptVariables(context.lf, context.nodeId, args.negative_prompt, 'negative_prompt')
          if (error) return new ErrorResult(error)
          const nodeData = readNodeData<Record<string, unknown>>(node)
          writeNodeProperties(node, {
            node_data: {
              ...nodeData,
              ...modelFields,
              prompt: String(args.prompt ?? nodeData.prompt ?? ''),
              negative_prompt: typeof args.negative_prompt === 'string' ? args.negative_prompt : (nodeData.negative_prompt ?? ''),
              dialogue_number: Number(args.dialogue_number ?? nodeData.dialogue_number ?? 0),
              dialogue_type: args.dialogue_type === 'NODE' || args.dialogue_type === 'WORKFLOW' ? args.dialogue_type : (nodeData.dialogue_type ?? 'NODE'),
              is_result: typeof args.is_result === 'boolean' ? args.is_result : (nodeData.is_result ?? true),
            },
          })
          return finishWithValidate(context)
        },
      },
      getModelsTool(context, MODEL),
    ],
  })
}

export default {
  description: '用文生视频模型按提示词生成视频',
  params,
  config,
  returns,
  useAgent,
} satisfies NodeAgentModule
