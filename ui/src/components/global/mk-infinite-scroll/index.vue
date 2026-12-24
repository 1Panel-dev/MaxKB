<script setup lang="ts" generic="T">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ResponsePage } from '@/api/admin/core/types'

defineOptions({ name: 'MkInfiniteScroll' })

const { t } = useI18n({ useScope: 'global' })

interface InfiniteScrollPagination {
  currentPage: number
  pageSize: number
}

const dataList = defineModel<T[]>({ required: true })
const props = withDefaults(defineProps<{ load: (pagination: InfiniteScrollPagination) => Promise<ResponsePage<T>>; pageSize?: number }>(), {
  pageSize: 30,
})

defineSlots<{ default?: () => unknown; empty?: () => unknown }>()

const triggerRef = ref<HTMLElement>()
const loading = ref(false)
const initialLoading = computed(() => loading.value && !dataList.value.length)
const firstPageLoaded = ref(false)
// 是否到可见区域。
const isTriggerVisible = ref(false)

const pagination = ref({ currentPage: 0, pageSize: props.pageSize, total: 0 })
const finished = computed(
  () => pagination.value.currentPage > 0 && pagination.value.currentPage * pagination.value.pageSize >= pagination.value.total,
)
const showFinishedText = computed(() => finished.value && pagination.value.total > pagination.value.pageSize)
// 查询条件快速变化时可能并发 reset，只有最新版本的请求可以更新列表。
let requestVersion = 0
let infiniteScrollObserver: IntersectionObserver | undefined

function loadPage(currentPage: number) {
  const currentRequestVersion = ++requestVersion
  let pageLoaded = false
  loading.value = true

  return props
    .load({ currentPage, pageSize: pagination.value.pageSize })
    .then((page) => {
      if (currentRequestVersion !== requestVersion) return

      // 第一页替换旧列表，滚动加载的后续页追加到现有列表。
      dataList.value = currentPage === 1 ? page.records : [...dataList.value, ...page.records]
      pagination.value = { currentPage: page.current, pageSize: page.size, total: page.total }
      pageLoaded = page.records.length > 0 && page.current === currentPage
    })
    .catch(() => {})
    .finally(async () => {
      // 旧请求不能关闭新请求正在显示的 loading。
      if (currentRequestVersion === requestVersion) {
        if (currentPage === 1) firstPageLoaded.value = true
        loading.value = false
        // 内容不足一屏时哨兵可能一直可见；渲染后重新观察，按最新布局决定是否补页。
        // 失败或空页不自动续载，避免重复请求。
        if (!pageLoaded || finished.value) return
        await nextTick()
        if (currentRequestVersion !== requestVersion || !triggerRef.value || !infiniteScrollObserver) return
        infiniteScrollObserver.unobserve(triggerRef.value)
        infiniteScrollObserver.observe(triggerRef.value)
      }
    })
}

function tryLoadNextPage() {
  // 只有底部哨兵可见、当前无请求且仍有下一页时才继续加载。
  if (!isTriggerVisible.value || loading.value || finished.value) return
  return loadPage(pagination.value.currentPage + 1)
}

function reset() {
  // 搜索或筛选条件变化后清空旧数据，并从第一页重新查询。
  firstPageLoaded.value = false
  dataList.value = []
  pagination.value = { currentPage: 0, pageSize: props.pageSize, total: 0 }
  return loadPage(1)
}

onMounted(() => {
  infiniteScrollObserver = new IntersectionObserver(
    ([entry]) => {
      if (!infiniteScrollObserver) return
      isTriggerVisible.value = entry?.isIntersecting ?? false
      tryLoadNextPage()
    },
    // 在哨兵到达可视区域前 200px 提前请求，减少滚动到底后的等待时间。
    { rootMargin: '0px 0px 200px' },
  )

  if (triggerRef.value) infiniteScrollObserver.observe(triggerRef.value)
  reset()
})

onBeforeUnmount(() => {
  requestVersion += 1
  infiniteScrollObserver?.disconnect()
  infiniteScrollObserver = undefined
})

defineExpose({ reset })
</script>

<template>
  <div v-loading="initialLoading" element-loading-background="transparent" class="min-h-full">
    <slot v-if="dataList.length" />
    <slot v-else-if="firstPageLoaded" name="empty" />
    <!-- 父容器高度由内容撑开时，首屏为加载图标留出完整高度。 -->
    <div ref="triggerRef" aria-live="polite" class="flex-center py-4 shrink-0" :class="{ 'min-h-(--el-loading-spinner-size)': initialLoading }">
      <span v-if="loading && dataList.length"><span class="mk-conversation-loading" /></span>
      <span v-else-if="showFinishedText" class="text-sm text-N600">{{ t('common.empty.noMore') }}</span>
    </div>
  </div>
</template>
