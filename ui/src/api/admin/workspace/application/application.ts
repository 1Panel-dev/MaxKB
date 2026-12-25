import type { ParamsPage, ResponsePage } from '../../core/types'
import type {
  ApplicationAccessToken,
  ApplicationAccessTokenPayload,
  ApplicationApiKeyEnable,
  ApplicationApiKeyEnablePayload,
  ApplicationBatchPortalCategoryPayload,
  ApplicationBatchPortalPayload,
  ApplicationBatchPortalResult,
  ApplicationCleanTimePayload,
  ApplicationDetail,
  ApplicationDisplaySetting,
  ApplicationFormPayload,
  ApplicationPortalCategoryPayload,
  Dict,
  PortalCategoryOption,
} from '@/api/types'
import { del, get, getExportFile, post, put } from '../../core/request'
import { getWorkspaceId } from '@/utils/resource-context'

const getPrefix = () => {
  const workspaceId = getWorkspaceId()
  return `/workspace/${workspaceId}/application`
}

/**
 * 获取不分页的全部应用
 */
const getAllApplication = (query?: Dict<unknown>) => {
  return get<ApplicationDetail[]>(`${getPrefix()}`, query)
}

/** 获取工作空间智能体列表。 */
const getApplicationPage = (page: ParamsPage, query?: Dict<unknown>) => {
  return get<ResponsePage<ApplicationDetail>>(`${getPrefix()}/${page.currentPage}/${page.pageSize}`, query)
}

/** 获取工作空间智能体详情。 */
const getApplicationDetail = (applicationId: string) => {
  return get<ApplicationDetail>(`${getPrefix()}/${applicationId}`)
}

/** 获取智能体公开访问凭证与访问限制。 */
const getAccessToken = (applicationId: string) => get<ApplicationAccessToken>(`${getPrefix()}/${applicationId}/access_token`)

/** 修改智能体访问配置或重置凭证，返回更新后的配置。 */
const putAccessToken = (applicationId: string, payload: ApplicationAccessTokenPayload) =>
  put<ApplicationAccessTokenPayload, ApplicationAccessToken>(`${getPrefix()}/${applicationId}/access_token`, payload)

/** 启用或禁用智能体后端 API 访问，返回保存后的状态。 */
const putEnableApiKey = (applicationId: string, payload: ApplicationApiKeyEnablePayload) =>
  put<ApplicationApiKeyEnablePayload, ApplicationApiKeyEnable>(`${getPrefix()}/${applicationId}/enable_api_key`, payload)

/** 获取智能体展示设置，仅许可证有效的专业版、企业版提供；未保存过的字段可能缺失。 */
const getDisplaySetting = (applicationId: string) => get<Partial<ApplicationDisplaySetting>>(`${getPrefix()}/${applicationId}/setting`)

/** 保存智能体展示设置，沿用 V2 图片与配置的 multipart 协议。 */
const putDisplaySetting = (applicationId: string, payload: FormData) => put<FormData>(`${getPrefix()}/${applicationId}/setting`, payload)

/** 删除工作空间智能体。 */
const deleteApplication = (applicationId: string) => {
  return del<undefined, boolean>(`${getPrefix()}/${applicationId}`)
}

/** 导出工作空间智能体文件。 */
const exportApplication = (applicationId: string, applicationName: string) => {
  return getExportFile(`${applicationName}.mk`, `${getPrefix()}/${applicationId}/export`)
}

/** 导出工作空间智能体为 Skills 压缩包；baseUrl 为写入技能的 MaxKB 访问地址，缺省由后端按请求地址生成。 */
const exportApplicationSkills = (applicationId: string, applicationName: string, baseUrl?: string) => {
  return getExportFile(`${applicationName}.zip`, `${getPrefix()}/${applicationId}/export_skills`, baseUrl ? { base_url: baseUrl } : undefined)
}

/** 工作空间智能体上架到门户（仅已发布可上架）。 */
const putApplicationPortalUp = (applicationId: string, payload: ApplicationPortalCategoryPayload) =>
  put<ApplicationPortalCategoryPayload, ApplicationDetail>(`${getPrefix()}/${applicationId}/portal_up`, payload)

/** 工作空间智能体从门户下架。 */
const putApplicationPortalDown = (applicationId: string) =>
  put<Record<string, never>, ApplicationDetail>(`${getPrefix()}/${applicationId}/portal_down`)

/** 获取当前工作空间可选的门户分类。 */
const getPortalCategoryOptions = () => get<PortalCategoryOption[]>(`${getPrefix()}/portal_category/options`)

/** 单个编辑工作空间智能体上架分类。 */
const putApplicationPortalCategories = (applicationId: string, payload: ApplicationPortalCategoryPayload) =>
  put<ApplicationPortalCategoryPayload, PortalCategoryOption[]>(`${getPrefix()}/${applicationId}/portal_category`, payload)

/** 批量编辑工作空间智能体上架分类。 */
const putBatchApplicationPortalCategories = (payload: ApplicationBatchPortalCategoryPayload) =>
  put<ApplicationBatchPortalCategoryPayload, ApplicationBatchPortalResult>(`${getPrefix()}/batch_portal_category`, payload)

/** 批量上架工作空间智能体。 */
const putBatchApplicationPortalUp = (payload: ApplicationBatchPortalCategoryPayload) =>
  put<ApplicationBatchPortalCategoryPayload, ApplicationBatchPortalResult>(`${getPrefix()}/batch_portal_up`, payload)

/** 批量下架工作空间智能体。 */
const putBatchApplicationPortalDown = (payload: ApplicationBatchPortalPayload) =>
  put<ApplicationBatchPortalPayload, ApplicationBatchPortalResult>(`${getPrefix()}/batch_portal_down`, payload)

/** 导入智能体文件并创建工作空间智能体。 */
const postApplicationImport = (file: File, folderId: string) => {
  const payload = new FormData()
  payload.append('file', file)
  return post<FormData, ApplicationDetail>(`${getPrefix()}/folder/${folderId}/import`, payload)
}

/** 创建工作空间智能体。 */
const postApplication = (data: ApplicationFormPayload) => {
  return post<ApplicationFormPayload, ApplicationDetail>(getPrefix(), data)
}

/** 保存工作空间智能体配置。 */
const putApplication = (applicationId: string, data: ApplicationFormPayload) => {
  return put<ApplicationFormPayload, ApplicationDetail>(`${getPrefix()}/${applicationId}`, data)
}

/** 移动工作空间智能体。 */
const putMoveApplication = (applicationId: string, folderId: string) => {
  return put<Record<string, never>, boolean>(`${getPrefix()}/${applicationId}/move/${folderId}`, {})
}

/** 批量删除工作空间智能体。 */
const putBatchDeleteApplications = (applicationIds: string[]) => {
  return put<{ id_list: string[] }, boolean>(`${getPrefix()}/batch_delete`, { id_list: applicationIds })
}

/** 批量移动工作空间智能体。 */
const putBatchMoveApplications = (applicationIds: string[], folderId: string) => {
  return put<{ folder_id: string; id_list: string[] }, boolean>(`${getPrefix()}/batch_move`, { folder_id: folderId, id_list: applicationIds })
}

/** 批量设置工作空间智能体对话日志清除策略。 */
const putBatchApplicationCleanTime = (applicationIds: string[], cleanTime: number, fileCleanTime: number) => {
  return put<ApplicationCleanTimePayload, boolean>(`${getPrefix()}/batch_clean_time`, {
    id_list: applicationIds,
    clean_time: cleanTime,
    file_clean_time: fileCleanTime,
  })
}

/** 发布工作空间智能体。 */
const putApplicationPublish = (applicationId: string, publishName: string, publishDesc?: string) => {
  return put<Record<string, unknown>, ApplicationDetail>(`${getPrefix()}/${applicationId}/publish`, {
    publish_name: publishName,
    publish_desc: publishDesc,
  })
}

export default {
  getApplicationPage,
  getApplicationDetail,
  getAccessToken,
  putAccessToken,
  putEnableApiKey,
  getDisplaySetting,
  putDisplaySetting,
  deleteApplication,
  exportApplication,
  exportApplicationSkills,
  putApplicationPortalUp,
  putApplicationPortalDown,
  getPortalCategoryOptions,
  putApplicationPortalCategories,
  putBatchApplicationPortalUp,
  putBatchApplicationPortalDown,
  putBatchApplicationPortalCategories,
  postApplication,
  postApplicationImport,
  putApplication,
  putMoveApplication,
  putBatchDeleteApplications,
  putBatchMoveApplications,
  putBatchApplicationCleanTime,
  putApplicationPublish,
  getAllApplication,
}
