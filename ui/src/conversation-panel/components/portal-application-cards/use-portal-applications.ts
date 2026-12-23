import { ref, watch } from 'vue'
import type { ParamsPage } from '@/api/chat/core/types'
import type { ChatApplicationProfile, PortalApplicationCategory } from '@/api/types'
import type { Ref } from 'vue'
import { usePortalConversationListStore } from '../../left-sidebar/portal-conversation-list/index'

// 全部智能体页和选择抽屉分别维护自己的分类、搜索词和查询结果。
export function usePortalApplications(visible: Ref<boolean> = ref(true)) {
  const { fetchApplications, getApplicationCategories, openApplication } = usePortalConversationListStore()
  const scrollRef = ref<{ reset: () => Promise<void> }>()
  const applications = ref<ChatApplicationProfile[]>([])
  const applicationCategories = ref<PortalApplicationCategory[]>([])
  const selectedCategoryId = ref<string | null>(null)
  const applicationKeyword = ref('')
  const searchKeyword = ref('')
  const initialLoading = ref(true)
  let displayedCategoryId: string | null = null

  // 进入全部智能体页或打开选择抽屉时，独立加载分类，不阻塞首屏卡片。
  const loadApplicationCategories = () =>
    getApplicationCategories()
      .then((categories) => {
        if (!visible.value) return
        applicationCategories.value = categories
        if (selectedCategoryId.value && !categories.some((category) => category.id === selectedCategoryId.value)) {
          displayedCategoryId = null
          selectedCategoryId.value = null
          void scrollRef.value?.reset()
        }
      })
      .catch(() => {
        // 分类查询失败时保留已有分类，智能体列表仍可使用。
      })

  watch(
    visible,
    (isVisible) => {
      if (isVisible) void loadApplicationCategories()
    },
    { immediate: true },
  )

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

  const loadApplications = ({ currentPage }: ParamsPage) => {
    const categoryId = selectedCategoryId.value
    const keyword = searchKeyword.value
    const isCurrentFilter = () => visible.value && categoryId === selectedCategoryId.value && keyword === searchKeyword.value
    if (currentPage === 1) initialLoading.value = true
    return fetchApplications(currentPage, keyword, categoryId)
      .then((page) => {
        if (!isCurrentFilter()) return page
        displayedCategoryId = categoryId
        // 结果为空时复查分类，只有分类确实失效才回到“全部”。
        if (categoryId && page.total === 0) return loadApplicationCategories().then(() => page)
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
