import { computed, reactive } from 'vue'
import type { KnowledgeSearchSetting } from '@/api/types'
import { KNOWLEDGE_SEARCH_MODE } from '@/api/enums'
import { WorkflowKind, WorkflowNodeType } from '@/workflow-canvas/types'
import { t } from '@/locales'

export const defaultSearchSetting: KnowledgeSearchSetting = {
  top_n: 3,
  similarity: 0.6,
  max_paragraph_char_number: 5000,
  search_mode: KNOWLEDGE_SEARCH_MODE.EMBEDDING,
}

// 比较符协议值保持固定，展示名称按当前语言读取。
export const compareList = reactive([
  { value: 'is_null', label: computed(() => t('dynamicForm.operators.is_null')) },
  { value: 'is_not_null', label: computed(() => t('dynamicForm.operators.is_not_null')) },
  { value: 'contain', label: computed(() => t('dynamicForm.operators.contain')) },
  { value: 'not_contain', label: computed(() => t('dynamicForm.operators.not_contain')) },
  { value: 'eq', label: computed(() => t('dynamicForm.operators.eq')) },
  { value: 'not_eq', label: computed(() => t('dynamicForm.operators.not_eq')) },
  { value: 'ge', label: computed(() => t('dynamicForm.operators.ge')) },
  { value: 'gt', label: computed(() => t('dynamicForm.operators.gt')) },
  { value: 'le', label: computed(() => t('dynamicForm.operators.le')) },
  { value: 'lt', label: computed(() => t('dynamicForm.operators.lt')) },
  { value: 'len_eq', label: computed(() => t('dynamicForm.operators.len_eq')) },
  { value: 'len_ge', label: computed(() => t('dynamicForm.operators.len_ge')) },
  { value: 'len_gt', label: computed(() => t('dynamicForm.operators.len_gt')) },
  { value: 'len_le', label: computed(() => t('dynamicForm.operators.len_le')) },
  { value: 'len_lt', label: computed(() => t('dynamicForm.operators.len_lt')) },
  { value: 'is_true', label: computed(() => t('dynamicForm.operators.is_true')) },
  { value: 'is_not_true', label: computed(() => t('dynamicForm.operators.is_not_true')) },
  { value: 'start_with', label: computed(() => t('dynamicForm.operators.start_with')) },
  { value: 'end_with', label: computed(() => t('dynamicForm.operators.end_with')) },
  { value: 'regex', label: computed(() => t('dynamicForm.operators.regex')) },
  { value: 'wildcard', label: computed(() => t('dynamicForm.operators.wildcard')) },
])

// 不展示执行条件的节点：固定节点与数据源入口；AI 侧判断复用同一份名单。
export const NODE_EXECUTION_CONDITION_EXCLUDED_TYPES: string[] = [
  WorkflowNodeType.Base,
  WorkflowNodeType.DataSourceLocalNode,
  WorkflowNodeType.DataSourceWebNode,
  WorkflowNodeType.KnowledgeBase,
  WorkflowNodeType.LoopStartNode,
  WorkflowNodeType.Start,
  WorkflowNodeType.ToolBaseNode,
  WorkflowNodeType.ToolStartNode,
]

export interface ExecutionConditionNode {
  properties: Record<string, unknown>
  type: string
}

/** 节点是否展示 / 支持执行条件（与画布下拉组件同一判定） */
export function supportsExecutionCondition(node: ExecutionConditionNode): boolean {
  return !NODE_EXECUTION_CONDITION_EXCLUDED_TYPES.includes(String(node.type)) && node.properties.kind !== WorkflowKind.DataSource
}

export const START_NODE_REFERENCES = reactive({
  question: computed(() => `{{${t('workflow.start.label')}.question}}`),
  memory: computed(() => `{{${t('workflow.start.label')}.memory}}`),
})

export const FILE_REFERENCE_EXAMPLE = JSON.stringify(
  [{ name: 'File Name', url: './oss/file/019d8ac3-e2c6-7ff2-8956-c9c98f0e11f4', file_id: '019d8ac3-e2c6-7ff2-8956-c9c98f0e11f4' }],
  null,
  2,
)
