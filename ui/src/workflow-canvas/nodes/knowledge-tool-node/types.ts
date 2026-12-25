import type { KnowledgeItem } from '@/api/types'
import type { NodeSearchScopeData } from '@/workflow-canvas/component/node-search-scope/types'

export type KnowledgeToolFunction = 'search_knowledge' | 'search_keywords' | 'read_paragraph' | 'read_context'

export type KnowledgeToolParam = { source: 'referencing'; value: string[] } | { source: 'custom'; value: string | number | null }

export interface KnowledgeToolNodeForm extends NodeSearchScopeData {
  knowledge_id_list: string[]
  knowledge_list: (Partial<KnowledgeItem> & { id: string })[]
  function_name: KnowledgeToolFunction
  params: Record<string, KnowledgeToolParam>
}
