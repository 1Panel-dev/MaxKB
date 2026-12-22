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
  applications,
  applicationCategories,
  applicationKeyword,
  selectedCategoryId,
  isApplicationsLoading,
  loadApplications,
  selectCategory,
  resetApplications,
  openApplication,
} = usePortalApplications(visible)

const open = () => {
  visible.value = true
  loadApplications()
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
    content-class="max-md:pt-0"
    :close-on-click-modal="true"
    :close-on-press-escape="true"
    @closed="resetApplications"
  >
    <template #header>
      <div class="flex w-full flex-col gap-4 md:flex-row">
        <h4>{{ t('portal.selectApplicationTitle') }}</h4>
        <div class="w-full md:absolute-center md:w-85">
          <!-- 搜索智能体 -->
          <MkSearchInput v-model="applicationKeyword" @change="loadApplications" />
        </div>
      </div>
    </template>

    <PortalApplicationCategories :categories="applicationCategories" :selected-category-id="selectedCategoryId" @select="selectCategory" />
    <div v-loading="isApplicationsLoading">
      <MkEmpty
        v-if="!isApplicationsLoading && applications.length === 0"
        :type="applicationKeyword ? 'search' : 'default'"
        :description="applicationKeyword ? t('portal.noMatchingApplications') : t('portal.noAvailableApplications')"
        class="mt-10"
      />
      <PortalApplicationCards v-else :applications="applications" @select="handleSelect" />
    </div>
  </MkDrawer>
</template>

<style lang="scss" scoped>
/* 移动端选择智能体标题栏 */
@media (width < 768px) {
  :global(.select-application-drawer .el-drawer__header) {
    align-items: flex-start;
    border-bottom: none;
  }
}
</style>
