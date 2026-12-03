/** 系统用户组与资源授权页的工作空间初始化。 */
import type { WorkspaceItem } from '@/api/types'
import { ROLE_TYPE } from '@/api/enums'
import { ADMIN_STORAGE_KEY } from '@/constants/storage-key'

/** 在具有空间管理员角色的工作空间中优先选择缓存项，其次选择首个有效项，最后回退到 `default`。 */
export function getInitialWorkspaceId(workspaceList?: WorkspaceItem[]): string {
  let preferredWorkspaceId = localStorage.getItem(ADMIN_STORAGE_KEY.WORKSPACE_ID)
  let firstManagedWorkspaceId: string | undefined

  for (const { id, role_info } of workspaceList ?? []) {
    if (!id) continue

    const hasManagerRole = role_info?.some(({ role_type }) => role_type === ROLE_TYPE.WORKSPACE_MANAGE)
    if (id === preferredWorkspaceId) {
      if (hasManagerRole) return id
      preferredWorkspaceId = null
    }

    if (hasManagerRole) firstManagedWorkspaceId ??= id
    if (!preferredWorkspaceId && firstManagedWorkspaceId) return firstManagedWorkspaceId
  }

  return firstManagedWorkspaceId ?? 'default'
}
