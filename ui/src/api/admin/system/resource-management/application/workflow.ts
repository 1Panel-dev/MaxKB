import type { KnowledgeItem, WorkflowVersion, WorkflowVersionPayload } from '@/api/types'
import { get, put } from '@/api/admin/core/request'

const getPrefix = (applicationId: string) => `/system/resource/application/${applicationId}/application_version`

/** 查询应用所属工作空间的知识库及授权给该空间的共享知识库。 */
const getWorkflowKnowledge = (applicationId: string, query?: { name?: string }) =>
  get<KnowledgeItem[]>(`/system/resource/application/${applicationId}/workflow/knowledge`, query)

/** 获取智能体发布历史，按发布时间倒序返回完整版本快照。 */
const getWorkflowVersions = (applicationId: string) => get<WorkflowVersion[]>(getPrefix(applicationId))

/** 修改智能体历史版本标题和更新说明，更新说明需要服务端支持 description 字段。 */
const putWorkflowVersion = (applicationId: string, versionId: string, data: WorkflowVersionPayload) =>
  put<WorkflowVersionPayload, WorkflowVersion>(`${getPrefix(applicationId)}/${versionId}`, data)

export default { getWorkflowKnowledge, getWorkflowVersions, putWorkflowVersion }
