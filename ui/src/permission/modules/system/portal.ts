/** 系统「门户访问设置」按钮权限。$perm.portal.* */

import { PermissionConstants as P } from '../../core'
import { canSys } from '../../policy'

export default {
  /**
   * 系统「门户访问设置」只读权限
   */
  read: () => canSys(P.PORTAL_READ),
  /**
   * 系统「门户访问设置」编辑权限
   */
  edit: () => canSys(P.PORTAL_EDIT),
  /**
   * 系统「门户访问设置-智能体分类」只读权限
   */
  application_category_read: () => canSys(P.APPLICATION_CATEGORY_READ),
  /**
   * 系统「门户访问设置-智能体分类」编辑权限
   */
  application_category_edit: () => canSys(P.APPLICATION_CATEGORY_EDIT),
  /**
   * 系统「门户访问设置-智能体分类」删除权限
   */
  application_category_delete: () => canSys(P.APPLICATION_CATEGORY_DELETE),
  /**
   * 系统「门户访问设置-智能体分类」创建权限
   */
  application_category_create: () => canSys(P.APPLICATION_CATEGORY_CREATE),
}
