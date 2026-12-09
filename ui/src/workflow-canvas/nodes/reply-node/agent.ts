import type { JsonObjectSchema, NodeAgentContext, NodeAgentModule } from '@/workflow-canvas/ai-generate/type'
import { getNode, readNodeData, validatePromptVariables, writeNodeProperties } from '@/workflow-canvas/ai-generate/tools/canvas'
import { argReference, finishWithValidate, useNodeAgent } from '@/workflow-canvas/ai-generate/tools/node'
import { ErrorResult } from '@/workflow-canvas/ai-generate/tools/result'

/** reply-node（指定回复）的 AI 生成配置 */

const params: JsonObjectSchema = {
  type: 'object',
  properties: {
    value: {
      type: 'any',
      description:
        'reply_type=referencing 时直接输出的上游字段（单引用 [节点ID, 字段]）：TOOL 引用工具调用列表 [{ id, name, arguments, content }]，' +
        'FILE 引用文件变量（如 image_list / audio_list / document_list），ECHARTS 引用图表配置对象，TEXT/HTML 引用文本。reply_type=content 时不需要绑定。',
    },
  },
}

const config: JsonObjectSchema = {
  type: 'object',
  properties: {
    reply_type: { type: 'string', enum: ['content', 'referencing'], description: 'content 直接生成回复内容，referencing 直接输出入参 value 引用的上游字段' },
    content_type: {
      type: 'string',
      enum: ['TEXT', 'HTML', 'TOOL', 'FILE', 'ECHARTS'],
      description:
        '回复内容格式：TEXT 文本，HTML 富文本，TOOL 工具调用卡片，FILE 文件卡片，ECHARTS 图表。' +
        '每种格式都支持两种来源：reply_type=content 用 content 直接生成，reply_type=referencing 引用上游对应字段并绑定 value。',
    },
    content: {
      type: 'string',
      description:
        'reply_type=content 时直接生成的回复内容，按 content_type 解释：' +
        'TEXT 纯文本；HTML 富文本片段；' +
        'TOOL 工具调用 JSON（对象或数组，元素 { id, name, arguments, content }，arguments 为 JSON 字符串）；' +
        'FILE 文件 file_id / 文件地址 / 含 file_id 的文件对象，多个用逗号分隔或数组，仅可回复有权限访问的文件；' +
        'ECHARTS 图表脚本：运行时已提供 echarts、已初始化的 myChart 和 option，脚本执行后会自动 setOption(option)；' +
        '不要 import echarts、不要 init / 创建 DOM、不要声明 myChart 或 option，只写 option = {...} 等配置逻辑（异步回调中可调用 myChart.setOption，可用 echarts.registerMap 等）；' +
        '远端数据可用 fetch 获取，但需注意跨域（CORS），拉不到时向用户索取数据后内联，不要生成依赖被拦截请求的脚本。' +
        '内容中可内嵌 {{节点名称.字段}} 引用上游变量。',
    },
    is_result: { type: 'boolean', description: '是否输出给用户，默认 true' },
  },
  required: ['reply_type'],
}

const returns: JsonObjectSchema = {
  type: 'object',
  properties: {
    answer: { type: 'any', description: '输出的内容：文本（TEXT/HTML）、图表脚本（ECHARTS）、工具调用列表（TOOL）或文件列表 [{ file_id, name, url, size }]（FILE）' },
  },
  additionalProperties: false,
}

function useAgent(context: NodeAgentContext) {
  return useNodeAgent(context, {
    prompt: '不调用模型，按 content_type 把固定内容（reply_type=content 的 content）或上游变量（reply_type=referencing 的 value）直接输出给用户。',
    tools: [
      {
        name: 'update',
        description:
          '配置当前指定回复节点：直接生成内容（content）或引用上游变量（referencing）、回复内容格式（TEXT/HTML/TOOL/FILE/ECHARTS），以及是否输出给用户。只传要设置的字段，其余保持不变。' +
          '写入后自动校验，通过即配置完成并交付本节点的输出字段；不通过返回 error 继续修。',
        parameters: config,
        apply: async (args) => {
          const node = getNode(context.lf, context.nodeId)
          if (!node) return new ErrorResult(`节点不存在: ${context.nodeId}`)
          const referencing = args.reply_type === 'referencing'
          const value = argReference(context, 'value')
          const nodeData = readNodeData<Record<string, unknown>>(node)
          const content_type = ['HTML', 'TOOL', 'FILE', 'ECHARTS'].includes(String(args.content_type)) ? args.content_type : (nodeData.content_type ?? 'TEXT')
          if (referencing && !value) {
            return new ErrorResult('reply_type=referencing 需要父节点传入入参 value，请改用 content 或说明缺少该入参')
          }
          if (!referencing) {
            const content = String(args.content ?? '')
            const error = validatePromptVariables(context.lf, context.nodeId, args.content, 'content') ?? (content ? null : `${content_type} 的 content 不能为空`)
            if (error) return new ErrorResult(error)
            if (content_type === 'TOOL' && !content.includes('{{')) {
              let parsed: unknown
              try {
                parsed = JSON.parse(content)
              } catch {
                return new ErrorResult('TOOL 的 content 不是合法 JSON，请输出工具调用对象或数组')
              }
              if (!parsed || typeof parsed !== 'object') return new ErrorResult('TOOL 的 content 需为 JSON 对象或数组')
            }
          }
          writeNodeProperties(node, {
            node_data: {
              ...nodeData,
              reply_type: referencing ? 'referencing' : 'content',
              content: referencing ? '' : String(args.content),
              fields: referencing && value ? [...value] : [],
              is_result: typeof args.is_result === 'boolean' ? args.is_result : (nodeData.is_result ?? true),
              content_type,
            },
          })
          return finishWithValidate(context)
        },
      },
    ],
  })
}

export default {
  description: '不调用模型，直接输出固定文本或某个上游变量；用于兜底话术、直接返回知识库可直接回答的内容（directly_return）或拼装最终输出',
  params,
  config,
  returns,
  useAgent,
} satisfies NodeAgentModule
