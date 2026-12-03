/** 工作空间选择。 */
import type { WorkspaceItem } from '@/api/types'
import { ROLE_TYPE } from '@/api/enums'

function hasWorkspaceManagerRole(workspace: WorkspaceItem) {
  return workspace.role_info?.some(({ role_type }) => role_type === ROLE_TYPE.WORKSPACE_MANAGE) ?? false
}

/** 优先使用当前用户具有空间管理员角色的缓存工作空间，否则选择第一个可管理的工作空间。 */
export function getInitialWorkspaceId(cachedWorkspaceId: string | null, workspaceList?: WorkspaceItem[]): string {
  if (cachedWorkspaceId) {
    const cachedWorkspace = workspaceList?.find(({ id }) => id === cachedWorkspaceId)
    if (cachedWorkspace && hasWorkspaceManagerRole(cachedWorkspace)) {
      return cachedWorkspaceId
    }
  }

  return workspaceList?.find((workspace) => workspace.id && hasWorkspaceManagerRole(workspace))?.id ?? 'default'
}
