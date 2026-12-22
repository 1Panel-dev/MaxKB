import { ref } from 'vue'
import type { ChatApplicationProfile, PortalApplicationCategory } from '@/api/types'
import type { Ref } from 'vue'
import { usePortalConversationListStore } from '../../left-sidebar/portal-conversation-list/index'

// 全部智能体页和选择抽屉分别维护自己的分类、搜索词和查询结果。
export function usePortalApplications(visible?: Ref<boolean>) {
  const { fetchApplications, openApplication } = usePortalConversationListStore()
  const applications = ref<ChatApplicationProfile[]>([])
  const applicationCategories = ref<PortalApplicationCategory[]>([])
  const selectedCategoryId = ref<string | null>(null)
  const applicationKeyword = ref('')
  const isApplicationsLoading = ref(false)
  let displayedCategoryId: string | null = null
  let reloadPending = false

  const loadApplications = (): Promise<void> | void => {
    if (visible?.value === false) return
    // 快速切换分类时串行查询，当前请求结束后只补查最后的筛选条件。
    if (isApplicationsLoading.value) {
      reloadPending = true
      return
    }
    isApplicationsLoading.value = true
    const categoryId = selectedCategoryId.value
    return fetchApplications(applicationKeyword.value, categoryId)
      .then(({ records, categories }) => {
        if (reloadPending || visible?.value === false) return
        applicationCategories.value = categories ?? []
        // 分类失效后清空旧卡片，避免重新查询“全部”失败时恢复已删除的分类。
        if (categoryId && !applicationCategories.value.some((category) => category.id === categoryId)) {
          selectedCategoryId.value = null
          displayedCategoryId = null
          applications.value = []
          reloadPending = true
          return
        }
        applications.value = records ?? []
        displayedCategoryId = categoryId
      })
      .catch(() => {
        // 切换失败时，分类选中态与保留的智能体卡片保持一致。
        if (!reloadPending) selectedCategoryId.value = displayedCategoryId
      })
      .finally(() => {
        isApplicationsLoading.value = false
        if (reloadPending) {
          reloadPending = false
          return loadApplications()
        }
      })
  }

  // 切换分类时保留名称搜索条件，重新加载智能体卡片。
  const selectCategory = (categoryId: string | null) => {
    if (selectedCategoryId.value === categoryId) return
    selectedCategoryId.value = categoryId
    return loadApplications()
  }

  // 抽屉关闭后清空筛选和结果，下次打开重新查询全部智能体。
  const resetApplications = () => {
    applicationKeyword.value = ''
    selectedCategoryId.value = null
    displayedCategoryId = null
    applicationCategories.value = []
    applications.value = []
    reloadPending = false
  }

  return {
    applications,
    applicationCategories,
    applicationKeyword,
    selectedCategoryId,
    isApplicationsLoading,
    loadApplications,
    selectCategory,
    resetApplications,
    openApplication,
  }
}
