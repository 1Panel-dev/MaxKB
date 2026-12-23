import type { KnowledgeItem, KnowledgeSearchSetting } from '@/api/types'
import type { NodeSearchScopeData } from '@/workflow-canvas/component/node-search-scope/types'

export interface SearchKnowledgeNodeForm extends NodeSearchScopeData {
  knowledge_id_list: string[]
  knowledge_list: (Partial<KnowledgeItem> & { id: string })[]
  all_knowledge_id_list?: string[]
  knowledge_setting: KnowledgeSearchSetting
  question_reference_address: string[]
  image_list: string[]
  show_knowledge: boolean
}
