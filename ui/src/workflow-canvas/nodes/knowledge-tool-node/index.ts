import { WorkflowNodeModel, WorkflowNodeView } from '@/workflow-canvas/core/workflow-node'
import { WorkflowNodeType } from '@/workflow-canvas/types'
import KnowledgeToolNodeDetail from './details/index.vue'
import KnowledgeToolNodeVue from './index.vue'

class KnowledgeToolNodeView extends WorkflowNodeView {
  constructor(props: ConstructorParameters<typeof WorkflowNodeView>[0]) {
    super(props, KnowledgeToolNodeVue)
  }
}

export default {
  type: WorkflowNodeType.KnowledgeTool,
  model: WorkflowNodeModel,
  view: KnowledgeToolNodeView,
  details: KnowledgeToolNodeDetail,
}
