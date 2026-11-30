import type { Dict, KnowledgeTagGroup } from '@/api/types'
import type { McpTool } from '@/workflow-canvas/store'
import { get, post } from '@/api/admin/core/request'
import providerAPI from '@/api/admin/model-provider'
import ApplicationApi from '@/api/admin/workspace/application/application'
import KnowledgeWorkflowApi from '@/api/admin/workspace/knowledge/workflow'
import modelAPI from '@/api/admin/workspace/model'
import SharedToolApi from '@/api/admin/workspace/shared/tool'
import toolAPI from '@/api/admin/workspace/tool/tool'
import { useStore } from '@/stores'
import { getWorkspaceId } from '@/utils/resource-context'

/** 获取 MCP 调用节点所需的 MCP 工具。 */
/** resourceType: application | tool | knowledge */
const getMcpTools = (resourceType: string, resourceId: string, mcpServers: string) => {
  const workspaceId = getWorkspaceId()
  return post<{ mcp_servers: string }, McpTool[]>(`/workspace/${workspaceId}/${resourceType}/${resourceId}/mcp_tools`, { mcp_servers: mcpServers })
}

/** 获取 文档检索节点所选知识库的全部文档标签。 */
const getAllTags = (knowledgeIds: string[]) => {
  const workspaceId = getWorkspaceId()
  return get<KnowledgeTagGroup[]>(`/workspace/${workspaceId}/knowledge/tags`, { 'knowledge_ids[]': knowledgeIds })
}

/** 共享给当前工作空间的工具；与工具选择弹窗一致，仅专业版和企业版提供共享目录。 */
const getAllSharedTool = (query?: Dict<unknown>) => {
  const { auth } = useStore()
  return auth.isEE || auth.isPE ? SharedToolApi.getAllTool(query) : Promise.resolve([])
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
  postPromptGenerate: modelAPI.postPromptGenerate,
  postChatCompletion: modelAPI.postChatCompletion,
  getModelListWithShared: modelAPI.getModelListWithShared,
  getProviderList: providerAPI.getProviderList,
  getModelParamsForm: modelAPI.getModelParamsForm,
  getMcpTools,
  getToolListWithShared: toolAPI.getToolListWithShared,
  getAllTool: toolAPI.getAllTool,
  getAllSharedTool,
  getToolById: toolAPI.getToolDetail,
  getAllTags,
}
