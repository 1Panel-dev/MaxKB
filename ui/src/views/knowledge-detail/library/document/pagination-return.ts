/** 分段页返回原文档列表时一次性恢复分页。 */
import type { RouteLocationNormalized, RouteLocationRaw, Router } from 'vue-router'

interface DocumentPagination {
  currentPage: number
  pageSize: number
}

const documentPagination = new WeakMap<RouteLocationNormalized, { listLocation: string; pagination: DocumentPagination }>()

/** 进入分段成功后记录分页，只在本次分段导航返回原列表时交给列表。 */
export function saveDocumentPagination(router: Router, listLocation: string, detailLocation: RouteLocationRaw, pagination: DocumentPagination) {
  const detail = router.currentRoute.value
  if (detail.fullPath !== router.resolve(detailLocation).fullPath) return

  const snapshot = { listLocation, pagination }
  documentPagination.set(detail, snapshot)
  const stopTracking = router.afterEach((to, from, failure) => {
    if (failure || from !== detail) return
    stopTracking()
    documentPagination.delete(detail)
    if (to.fullPath === listLocation) documentPagination.set(to, snapshot)
  })
}

/** 读取当前分段页对应的原列表地址。 */
export function getDocumentListReturnLocation(router: Router) {
  return documentPagination.get(router.currentRoute.value)?.listLocation
}

/** 读取本次返回的分页并立即清空。 */
export function takeDocumentPagination(router: Router) {
  const list = router.currentRoute.value
  const snapshot = documentPagination.get(list)
  documentPagination.delete(list)
  return snapshot?.pagination
}
