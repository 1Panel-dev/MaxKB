/** 知识库工作流返回导航。 */
import router from '@/router/admin'
import type { KnowledgeDetail } from '@/api/types'
import { KNOWLEDGE_TYPE } from '@/api/enums'
import { KNOWLEDGE_TYPE_MAP } from '@/constants/knowledge'
import { getResourceScope } from '@/utils/resource-context'

/** 返回当前资源范围的知识库详情。 */
export function goBack(knowledgeId: string, type: KnowledgeDetail['type'] = KNOWLEDGE_TYPE.WORKFLOW) {
  const scope = getResourceScope()
  if (!scope) throw new Error('Knowledge resource scope is unavailable')
  const name = `${scope}-knowledge-detail`
  const { params: currentParams, query } = router.currentRoute.value
  const params = {
    knowledgeId,
    type: KNOWLEDGE_TYPE_MAP[type],
    ...(currentParams.workspaceId ? { workspaceId: currentParams.workspaceId } : {}),
  }
  return router.push({ name, params, query })
}
