<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import PortalApplicationCards from '../../components/portal-application-cards/index.vue'
import { usePortalApplications } from '../../components/portal-application-cards/use-portal-applications'
import PortalApplicationCategories from '../../components/portal-application-categories/index.vue'

defineOptions({ name: 'SelectApplicationDrawer' })

const { t } = useI18n({ useScope: 'global' })
const visible = ref(false)
const {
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
} = usePortalApplications(visible)

const open = () => {
  visible.value = true
}

const handleSelect = (applicationId: string) => {
  visible.value = false
  openApplication(applicationId)
}

defineExpose({ open })
</script>

<template>
  <MkDrawer
    v-model="visible"
    direction="btt"
    class="select-application-drawer"
    content-class="pt-0!"
    :close-on-click-modal="true"
    :close-on-press-escape="true"
    @closed="resetApplications"
  >
    <template #header>
      <div class="flex w-full flex-col gap-4 md:flex-row">
        <h4>{{ t('portal.selectApplicationTitle') }}</h4>
        <div class="w-full md:absolute-center md:w-85">
          <!-- 搜索智能体 -->
          <MkSearchInput v-model="applicationKeyword" @change="refreshApplications" />
        </div>
      </div>
    </template>

    <div class="sticky top-0 z-10 -mx-6 flex-column bg-white px-6 pt-2 md:pt-4">
      <PortalApplicationCategories :categories="applicationCategories" :selected-category-id="selectedCategoryId" @select="selectCategory" />
    </div>
    <el-skeleton v-if="initialLoading" animated />
    <MkInfiniteScroll ref="scrollRef" v-model="applications" :load="loadApplications" :class="{ invisible: initialLoading }">
      <PortalApplicationCards :applications="applications" @select="handleSelect" />
      <template #empty>
        <MkEmpty
          :type="searchKeyword ? 'search' : 'default'"
          :description="searchKeyword ? t('portal.noMatchingApplications') : t('portal.noAvailableApplications')"
          class="mt-10"
        />
      </template>
    </MkInfiniteScroll>
  </MkDrawer>
</template>

<style lang="scss" scoped>
/* 移动端选择智能体标题栏 */
@media (width < 768px) {
  :global(.select-application-drawer .el-drawer__header) {
    align-items: flex-start;
    padding-bottom: calc(var(--spacing) * 2);
    border-bottom: none;
  }
}
</style>
