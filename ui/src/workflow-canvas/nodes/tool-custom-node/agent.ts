import type { AgentTool, JsonObjectSchema, NodeAgentContext, NodeAgentModule } from '@/workflow-canvas/ai-generate/type'
import { getNode, readNodeData, writeNodeProperties } from '@/workflow-canvas/ai-generate/tools/canvas'
import { argReference, finishWithValidate, loadKnowledge, useNodeAgent } from '@/workflow-canvas/ai-generate/tools/node'
import { ErrorResult } from '@/workflow-canvas/ai-generate/tools/result'
import { useWorkflowStore } from '@/workflow-canvas/store'
import { MODEL_TYPE_LABELS } from '@/constants/model'

/** tool-custom-node（自定义工具）的 AI 生成配置：生成 Python 代码与输入参数 */

const FIELD_TYPES = ['string', 'int', 'float', 'dict', 'array', 'any']

const params: JsonObjectSchema = {
  type: 'object',
  properties: {},
  additionalProperties: { type: 'any', description: 'source=reference 的输入参数，键为参数名（config.inputs[].name）' },
}

const config: JsonObjectSchema = {
  type: 'object',
  properties: {
    code: {
      type: 'string',
      description: 'Python 代码：定义一个函数，形参与 inputs 的 name 一一对应，返回值即节点结果；最后定义的函数被调用',
    },
    inputs: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          name: { type: 'string', description: '参数名，与函数形参一致' },
          type: {
            type: 'string',
            enum: FIELD_TYPES,
            description:
              '参数类型，决定 source=reference 时的运行时强校验：引用值必须是该类型，否则节点直接报 `Type error`（代码里再转换也来不及）；any 不校验、原值传入。' +
              '必须按上游值的实际类型声明：对象→dict、列表→array、字符串→string、整数→int、小数→float；上游是工具返回等类型不确定的值时用 any，不要一律写 string',
          },
          source: { type: 'string', enum: ['reference', 'custom'], description: 'reference 由同名入参引用上游（按 type 强校验，any 除外），custom 为常量' },
          is_required: {
            type: 'boolean',
            description:
              '默认 true。仅对 source=reference 有效：运行时引用取到的值为空（null / 空字符串 / 空数组）会直接中断节点并报错「字段为必填」。' +
              '引用的上游字段在正常情况下可能为空（如可选的提取结果、模型可能不输出、循环变量起始为空、分支未覆盖的字段等）时必须设为 false，让空值在代码里按业务逻辑处理，而不是让节点中断；只有确定上游一定有值时才设 true',
          },
          desc: { type: 'string', description: '参数说明' },
          value: { description: 'source=custom 时的常量值' },
        },
        required: ['name', 'type', 'source'],
      },
      description: '输入参数：name 参数名，type 类型（reference 输入按此类型强校验上游值，务必与实际类型一致），source 来源（reference 引用上游 / custom 常量）',
    },
    is_result: { type: 'boolean', description: '是否把结果输出给用户，默认 false' },
  },
  required: ['code', 'inputs'],
}

const returns: JsonObjectSchema = {
  type: 'object',
  properties: {
    result: { type: 'any', description: '代码函数的返回值' },
  },
  additionalProperties: false,
}

/** 按模型类型列出真实模型 */
function getModelsTool(context: NodeAgentContext): AgentTool {
  const modelTypes = Object.keys(MODEL_TYPE_LABELS)
  return {
    name: 'get_models',
    description: '按模型类型列出可用模型 [{id,name,provider,model_name}]；为表单生成「模型」字段前先查，使用的 id 必须是真实模型 id。',
    parameters: {
      type: 'object',
      properties: { model_type: { type: 'string', enum: modelTypes, description: '模型类型，如 LLM / EMBEDDING' } },
      required: ['model_type'],
    },
    apply: async (args) => {
      const modelType = String(args.model_type ?? '')
      if (!modelTypes.includes(modelType)) return new ErrorResult(`model_type 不支持：${modelType}`)
      const models = await useWorkflowStore(context.bindings.resourceScope).getModelListWithShared({ model_type: modelType })
      return models.map((model) => ({ id: model.id, name: model.name, provider: model.provider, model_name: model.model_name }))
    },
  }
}

/** 列出当前工作空间知识库 */
function getKnowledgeTool(): AgentTool {
  return {
    name: 'get_knowledge_list',
    description: '列出当前工作空间知识库 [{id,name,type,embedding_model_id}]；为表单生成「知识库」字段前先查，使用的 id 必须是真实知识库 id。',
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
    prompt: 'tool-custom-node（自定义工具）：用 Python 按需求处理上游数据并返回结果；需要模型或知识库时用 get_models / get_knowledge_list 查询真实资源。',
    tools: [
      {
        name: 'update',
        description:
          '配置当前自定义工具节点：Python 代码与输入参数、是否输出给用户。只传要设置的字段，其余保持不变。' +
          '若本工具用于为表单收集节点生成字段配置：每项必须是完整字段对象（field / label / input_type / required / attrs / props_info / default_value / visibility_rules / show_default_value）；选项类还要 option_list:[{value,label}]、text_field:"label"、value_field:"value"、assignment_method:"custom"；Model / Knowledge 的真实 id 分别用 get_models / get_knowledge_list 查，TreeSelect 的 data 按需求生成；显隐条件用 field:[节点ID,字段名]，上游 depends_on 要映射成 field，不能丢条件。' +
          '写入后自动校验，通过即配置完成并交付本节点的输出字段；不通过返回 error 继续修。',
        parameters: config,
        apply: async (args) => {
          const node = getNode(context.lf, context.nodeId)
          if (!node) return new ErrorResult(`节点不存在: ${context.nodeId}`)
          const code = typeof args.code === 'string' ? args.code : ''
          if (!/^\s*def\s+\w+\s*\(/m.test(code)) return new ErrorResult('code 需要定义一个 Python 函数')
          const inputs = (Array.isArray(args.inputs) ? args.inputs : []) as Array<Record<string, unknown>>
          const names = new Set<string>()
          const inputFieldList = []
          for (const input of inputs) {
            const name = String(input.name ?? '')
            if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(name)) return new ErrorResult(`参数名不合法：${name}`)
            if (names.has(name)) return new ErrorResult(`参数名重复：${name}`)
            names.add(name)
            const type = FIELD_TYPES.includes(String(input.type)) ? String(input.type) : 'string'
            const isRequired = input.is_required !== false
            const field = { name, type, is_required: isRequired, desc: String(input.desc ?? '') }
            if (input.source === 'reference') {
              const reference = argReference(context, name)
              if (!reference && isRequired) return new ErrorResult(`参数 ${name} 为引用来源，需要父节点传入同名入参`)
              inputFieldList.push({ ...field, source: 'reference', value: reference ? [...reference] : [] })
            } else {
              const value = input.value
              inputFieldList.push({ ...field, source: 'custom', value: value === undefined ? '' : typeof value === 'string' ? value : JSON.stringify(value) })
            }
          }
          const nodeData = readNodeData<Record<string, unknown>>(node)
          writeNodeProperties(node, {
            node_data: {
              ...nodeData,
              code,
              input_field_list: inputFieldList,
              is_result: typeof args.is_result === 'boolean' ? args.is_result : (nodeData.is_result ?? false),
            },
          })
          return finishWithValidate(context)
        },
      },
      getModelsTool(context),
      getKnowledgeTool(),
    ],
  })
}

export default {
  description: '执行一段 Python 代码处理数据（格式转换、计算、拼接、规则判断等模型不擅长的确定性逻辑），返回值为结果；入参为代码中引用上游的参数',
  params,
  config,
  returns,
  useAgent,
} satisfies NodeAgentModule
