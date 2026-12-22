import { ref } from 'vue'
import type { ParamsPage } from '@/api/chat/core/types'
import type { ChatApplicationProfile, PortalApplicationCategory } from '@/api/types'
import type { Ref } from 'vue'
import { usePortalConversationListStore } from '../../left-sidebar/portal-conversation-list/index'

// 全部智能体页和选择抽屉分别维护自己的分类、搜索词和查询结果。
export function usePortalApplications(visible?: Ref<boolean>) {
  const { pageApplications, openApplication } = usePortalConversationListStore()
  const scrollRef = ref<{ reset: () => Promise<void> }>()
  const applications = ref<ChatApplicationProfile[]>([])
  const applicationCategories = ref<PortalApplicationCategory[]>([])
  const selectedCategoryId = ref<string | null>(null)
  const applicationKeyword = ref('')
  const searchKeyword = ref('')
  const initialLoading = ref(true)
  let displayedCategoryId: string | null = null

  // 翻页沿用已提交的搜索词，避免把正在输入的条件混入已有结果。
  const refreshApplications = () => {
    searchKeyword.value = applicationKeyword.value.trim()
    return scrollRef.value?.reset()
  }

  const selectCategory = (categoryId: string | null) => {
    if (selectedCategoryId.value === categoryId) return
    selectedCategoryId.value = categoryId
    return refreshApplications()
  }

  const loadApplications = ({ currentPage, pageSize }: ParamsPage) => {
    const categoryId = selectedCategoryId.value
    const keyword = searchKeyword.value
    const isCurrentFilter = () => visible?.value !== false && categoryId === selectedCategoryId.value && keyword === searchKeyword.value
    if (currentPage === 1) initialLoading.value = true
    return pageApplications(currentPage, pageSize, keyword, categoryId)
      .then((page) => {
        if (!isCurrentFilter()) return page
        applicationCategories.value = page.categories ?? []
        // 分类失效时，即使正在翻页也要从“全部”的第一页重新查询。
        if (categoryId && !applicationCategories.value.some((category) => category.id === categoryId)) {
          displayedCategoryId = null
          selectedCategoryId.value = null
          void scrollRef.value?.reset()
        } else {
          displayedCategoryId = categoryId
        }
        return page
      })
      .catch((error) => {
        // reset 已清空卡片，切换失败时重新加载上一次成功的分类。
        if (currentPage === 1 && isCurrentFilter() && categoryId !== displayedCategoryId) {
          selectedCategoryId.value = displayedCategoryId
          void scrollRef.value?.reset()
        }
        throw error
      })
      .finally(() => {
        if (currentPage === 1 && isCurrentFilter()) initialLoading.value = false
      })
  }

  const resetApplications = () => {
    applicationKeyword.value = ''
    searchKeyword.value = ''
    selectedCategoryId.value = null
    displayedCategoryId = null
    applicationCategories.value = []
    applications.value = []
  }

  return {
    scrollRef,
    applications,
    applicationCategories,
    applicationKeyword,
    searchKeyword,
    selectedCategoryId,
    initialLoading,
    loadApplications,
    refreshApplications,
    selectCategory,
    resetApplications,
    openApplication,
  }
}
