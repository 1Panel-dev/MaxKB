<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Component } from 'vue'
import PortalApplicationCategory from './application-category/index.vue'
import PortalBasicSetting from './setting/index.vue'

interface PortalSettingTab {
  component: Component
  label: string
  name: string
}

const { t } = useI18n({ useScope: 'global' })
const activeName = ref('setting')
const portalSettingTabs = computed<PortalSettingTab[]>(() => [
  { label: t('portal.title'), name: 'setting', component: PortalBasicSetting },
  { label: t('portal.applicationCategory.title'), name: 'applicationCategory', component: PortalApplicationCategory },
])
const activePortalSettingComponent = computed(() => portalSettingTabs.value.find((tab) => tab.name === activeName.value)?.component)
</script>

<template>
  <MkViewLayout :title="t('portal.title')">
    <template #default="{ title, Header }">
      <component :is="Header">
        <div class="w-full">
          <h4 class="mb-4">{{ title }}</h4>
          <el-tabs v-model="activeName">
            <el-tab-pane
              v-for="portalSettingTab in portalSettingTabs"
              :key="portalSettingTab.name"
              :label="portalSettingTab.label"
              :name="portalSettingTab.name"
            />
          </el-tabs>
        </div>
      </component>

      <KeepAlive>
        <component :is="activePortalSettingComponent" />
      </KeepAlive>
    </template>
  </MkViewLayout>
</template>
