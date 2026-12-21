import type { ParamsPage, ResponsePage } from '../../core/types'
import type {
  Dict,
  PortalCategory,
  PortalCategoryApplication,
  PortalCategoryBatchDeletePayload,
  PortalCategoryCreatePayload,
  PortalCategoryCreateResult,
  PortalCategoryOption,
  PortalCategoryRenamePayload,
  PortalCategorySortPayload,
  PortalSetting,
  PortalSettingPayload,
} from '@/api/types'
import { del, get, post, put } from '../../core/request'

interface PortalCategoryApplicationsPayload {
  application_ids: string[]
}

/** 获取门户基本信息与访问配置。 */
const getPortalSetting = () => get<PortalSetting>('/portal')

/** 保存门户基本信息或访问配置。 */
const putPortalSetting = (payload: PortalSettingPayload | FormData) => put<PortalSettingPayload | FormData, PortalSetting>('/portal', payload)

/** 获取管理端门户分类选项。 */
// TODO：接口待联调 xinxinwu
const getPortalCategoryOptions = () => get<PortalCategoryOption[]>('/portal/category/options')

/** 获取门户分类列表。 */
const getPortalCategories = (query?: Dict<unknown>) => get<PortalCategory[]>('/portal/category', query)

/** 创建门户分类。 */
const postPortalCategories = (payload: PortalCategoryCreatePayload) =>
  post<PortalCategoryCreatePayload, PortalCategoryCreateResult>('/portal/category', payload)

/** 修改门户分类名称。 */
const putPortalCategory = (categoryId: string, payload: PortalCategoryRenamePayload) =>
  put<PortalCategoryRenamePayload, boolean>(`/portal/category/${categoryId}`, payload)

/** 删除门户分类。 */
const deletePortalCategory = (categoryId: string) => del<undefined, boolean>(`/portal/category/${categoryId}`)

/** 批量删除门户分类。 */
const putBatchDeletePortalCategories = (categoryIds: string[]) =>
  put<PortalCategoryBatchDeletePayload, boolean>('/portal/category/batch_delete', { id_list: categoryIds })

/** 保存门户分类排序。 */
const putPortalCategorySort = (payload: PortalCategorySortPayload) => put<PortalCategorySortPayload, boolean>('/portal/category/sort', payload)

/** 获取分类已关联智能体。 */
const getLinkedPortalCategoryApplicationsPage = (categoryId: string, page: ParamsPage, query?: Dict<unknown>) =>
  get<ResponsePage<PortalCategoryApplication>>(`/portal/category/${categoryId}/applications/link/${page.currentPage}/${page.pageSize}`, query)

/** 获取分类未关联智能体。 */
const getUnlinkedPortalCategoryApplicationsPage = (categoryId: string, page: ParamsPage, query?: Dict<unknown>) =>
  get<ResponsePage<PortalCategoryApplication>>(`/portal/category/${categoryId}/applications/unlink/${page.currentPage}/${page.pageSize}`, query)

/** 关联分类智能体。 */
const postLinkPortalCategoryApplications = (categoryId: string, applicationIds: string[]) =>
  post<PortalCategoryApplicationsPayload, boolean>(`/portal/category/${categoryId}/applications/link`, { application_ids: applicationIds })

/** 取消关联分类智能体。 */
const postUnlinkPortalCategoryApplications = (categoryId: string, applicationIds: string[]) =>
  post<PortalCategoryApplicationsPayload, boolean>(`/portal/category/${categoryId}/applications/unlink`, { application_ids: applicationIds })

export default {
  getPortalSetting,
  putPortalSetting,
  getPortalCategoryOptions,
  getPortalCategories,
  postPortalCategories,
  putPortalCategory,
  deletePortalCategory,
  putBatchDeletePortalCategories,
  putPortalCategorySort,
  getLinkedPortalCategoryApplicationsPage,
  getUnlinkedPortalCategoryApplicationsPage,
  postLinkPortalCategoryApplications,
  postUnlinkPortalCategoryApplications,
}
