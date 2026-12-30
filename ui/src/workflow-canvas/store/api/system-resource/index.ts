import type { Dict, KnowledgeItem, KnowledgeTagGroup } from '@/api/types'
import type { McpTool } from '@/workflow-canvas/store'
import { KNOWLEDGE_SCOPE } from '@/api/enums'
import { get, post } from '@/api/admin/core/request'
import ProviderApi from '@/api/admin/model-provider'
import ApplicationApi from '@/api/admin/system/resource-management/application/application'
import KnowledgeApi from '@/api/admin/system/resource-management/knowledge/knowledge'
import KnowledgeWorkflowApi from '@/api/admin/system/resource-management/knowledge/workflow'
import ModelApi from '@/api/admin/system/resource-management/model'
import ToolApi from '@/api/admin/system/resource-management/tool/tool'
import router from '@/router/admin'
import { useStore } from '@/stores'

/** 查询当前系统范围的 MCP 服务工具定义。 */
const getMcpTools = (resourceType: string, resourceId: string, mcpServers: string) =>
  post<{ mcp_servers: string }, McpTool[]>(`/system/resource/${resourceType}/${resourceId}/mcp_tools`, { mcp_servers: mcpServers })

/** 与知识库选择器一致，由服务端按工作流所属资源确定共享授权范围。 */
const getAllTags = (knowledgeIds: string[]) => {
  const { applicationId, knowledgeId, toolId } = router.currentRoute.value.params
  if (!applicationId && !knowledgeId && !toolId) return Promise.resolve([])
  return get<KnowledgeTagGroup[]>('/system/resource/knowledge/tags', {
    'knowledge_ids[]': knowledgeIds,
    application_id: applicationId,
    knowledge_id: knowledgeId,
    tool_id: toolId,
  })
}

/** 按工作流所属资源查询知识库，查询参数与知识库选择弹窗一致。 */
const getAllKnowledge = (query?: Dict<unknown>): Promise<KnowledgeItem[]> => {
  const { applicationId, knowledgeId, toolId } = router.currentRoute.value.params
  if (!applicationId && !knowledgeId && !toolId) return Promise.resolve([])
  return KnowledgeApi.getAllKnowledge({ ...query, application_id: applicationId, knowledge_id: knowledgeId, tool_id: toolId })
}

/** 共享给资源所属工作空间的知识库，仅企业版提供共享目录。 */
const getAllSharedKnowledge = () => {
  const { auth } = useStore()
  return auth.isEE ? getAllKnowledge({ scope: KNOWLEDGE_SCOPE.SHARED }) : Promise.resolve([])
}

/** 知识库工作流最近一次执行（调试或导入）的详情，供 AI 生成排查运行报错。 */
const getLatestKnowledgeAction = async (knowledgeId: string) => {
  const page = await KnowledgeWorkflowApi.getKnowledgeExecutionRecordPage(knowledgeId, { currentPage: 1, pageSize: 1 })
  const record = page.records[0]
  return record ? KnowledgeWorkflowApi.getKnowledgeWorkflowAction(knowledgeId, record.id) : null
}

export default {
  getLatestKnowledgeAction,
  getAllApplication: ApplicationApi.getAllApplication,
  getApplicationDetail: ApplicationApi.getApplicationDetail,
  postPromptGenerate: ModelApi.postPromptGenerate,
  postChatCompletion: ModelApi.postChatCompletion,
  getMcpTools,
  getAllTags,
  getModelListWithShared: ModelApi.getModelListWithShared,
  getProviderList: ProviderApi.getProviderList,
  getModelParamsForm: ModelApi.getModelParamsForm,
  getToolListWithShared: ToolApi.getToolListWithShared,
  getAllTool: ToolApi.getAllTool,
  getAllKnowledge: () => getAllKnowledge(),
  getAllSharedKnowledge,
  getToolById: ToolApi.getToolDetail,
}
