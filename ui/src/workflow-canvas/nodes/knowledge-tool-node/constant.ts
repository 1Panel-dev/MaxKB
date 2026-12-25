import type { KnowledgeToolFunction, KnowledgeToolParam } from './types'

/** 参数定义与后端 knowledge_tool_node/impl 各函数的 params 及函数默认值保持一致 */
export interface KnowledgeToolField {
  name: string
  type: 'string' | 'number'
  required?: boolean
  /** 选填参数是否默认引用上游变量 */
  reference?: boolean
  default?: number
  min?: number
  max?: number
}

const LIMIT_FIELD: KnowledgeToolField = { name: 'limit', type: 'number', default: 5, min: 1, max: 10 }
const PARAGRAPH_ID_FIELD: KnowledgeToolField = { name: 'paragraph_id', type: 'string', required: true }

export const KNOWLEDGE_TOOL_FIELDS: Record<KnowledgeToolFunction, KnowledgeToolField[]> = {
  // query 和 image_list 都为空时，节点只返回提示，不报错
  search_knowledge: [{ name: 'query', type: 'string', reference: true }, { name: 'image_list', type: 'string', reference: true }, LIMIT_FIELD],
  search_keywords: [
    { name: 'keywords', type: 'string', required: true },
    LIMIT_FIELD,
    { name: 'offset', type: 'number', default: 0, min: 0, max: 99 },
  ],
  read_paragraph: [
    PARAGRAPH_ID_FIELD,
    { name: 'start_line', type: 'number', default: 1, min: 1 },
    { name: 'line_count', type: 'number', default: 100, min: 1, max: 200 },
  ],
  read_context: [
    PARAGRAPH_ID_FIELD,
    { name: 'before', type: 'number', default: 1, min: 0, max: 5 },
    { name: 'after', type: 'number', default: 1, min: 0, max: 5 },
  ],
}

export function createCustomParam(field: KnowledgeToolField): KnowledgeToolParam {
  return { source: 'custom', value: field.type === 'number' ? (field.default ?? null) : '' }
}

/** 必填参数和标记 reference 的参数默认引用上游变量，其余参数默认使用函数默认值 */
export function createParams(functionName: KnowledgeToolFunction): Record<string, KnowledgeToolParam> {
  return Object.fromEntries(
    KNOWLEDGE_TOOL_FIELDS[functionName].map((field) => [
      field.name,
      field.required || field.reference ? { source: 'referencing', value: [] } : createCustomParam(field),
    ]),
  )
}
