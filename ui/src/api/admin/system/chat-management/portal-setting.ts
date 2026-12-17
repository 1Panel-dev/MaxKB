import type { PortalCategoryOption, PortalSetting, PortalSettingPayload } from '@/api/types'
import { get, put } from '../../core/request'

/** 获取门户基本信息与访问配置。 */
const getPortalSetting = () => get<PortalSetting>('/portal')

/** 保存门户基本信息或访问配置。 */
const putPortalSetting = (payload: PortalSettingPayload | FormData) => put<PortalSettingPayload | FormData, PortalSetting>('/portal', payload)

/** 获取管理端门户分类选项。 */
// TODO：接口待联调 xinxinwu 
const getPortalCategoryOptions = () => get<PortalCategoryOption[]>('/portal/category/options')
export default { getPortalSetting, putPortalSetting, getPortalCategoryOptions }
