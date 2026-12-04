<script lang="ts">
/** 资源详情布局直接传给当前子页面的标题栏属性。 */
export interface ResourceDetailPageProps {
  headerTarget: HTMLElement | null
  title: string
}
</script>

<script setup lang="ts">
import { computed, shallowRef } from 'vue'
import { RouterView, useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import type { LayoutMenuItem } from './types'
import ResourceDetailMenu from './sidebar/ResourceDetailMenu.vue'
import { getMatchedChildRouteList } from '@/router/admin/utils'

defineOptions({ name: 'ResourceDetailLayout' })

const props = withDefaults(defineProps<{ loading?: boolean }>(), { loading: false })

const emit = defineEmits<{ back: [] }>()

defineSlots<{ 'resource-header': () => unknown }>()

const route = useRoute()
const router = useRouter()
const { t, te } = useI18n({ useScope: 'global' })
const detailMenuItems = computed(() => getMatchedChildRouteList(route, (title) => (te(title) ? t(title) : title)))
const activeDetailMenuName = computed(() => route.meta.detailActiveMenu ?? String(route.name ?? ''))

/* 提供整个标题栏的挂载位置和当前路由标题。 */
const headerTarget = shallowRef<HTMLElement | null>(null)
const title = computed(() => {
  const routeTitle = route.meta.title ?? ''
  return te(routeTitle) ? t(routeTitle) : routeTitle
})
const detailPageRef = shallowRef<{ customHeader?: boolean; hideHeader?: boolean } | null>(null)

function navigateBack() {
  emit('back')
}

function navigateToDetailMenu(detailMenuItem: LayoutMenuItem) {
  void router.push({ name: detailMenuItem.name, params: route.params, query: route.query })
}
</script>

<template>
  <MkViewLayout class="resource-detail-layout" :loading="props.loading" title="">
    <template #aside="{ Header }">
      <component :is="Header">
        <div class="flex-align-center min-w-0 gap-2">
          <!-- 返回资源列表 -->
          <el-button class="-ml-1" text @click="navigateBack">
            <MkIcon name="icon_arrow-left_outlined" :size="20" />
          </el-button>
          <slot name="resource-header" />
        </div>
      </component>

      <el-scrollbar class="min-h-0 flex-1">
        <ResourceDetailMenu :menu-items="detailMenuItems" :active-name="activeDetailMenuName" @select="navigateToDetailMenu" />
      </el-scrollbar>
    </template>

    <template #default="{ Header }">
      <component :is="Header" v-if="!detailPageRef?.hideHeader">
        <div v-show="detailPageRef?.customHeader" ref="headerTarget" class="w-full min-w-0" />
        <h4 v-if="!detailPageRef?.customHeader">{{ title }}</h4>
      </component>
      <RouterView v-slot="{ Component }">
        <component :is="Component" ref="detailPageRef" :header-target="headerTarget" :title="title" />
      </RouterView>
    </template>
  </MkViewLayout>
</template>

<style scoped>
/* 让有独立滚动区的详情子页使用正文滚动容器的可用高度。 */
.resource-detail-layout :deep(main > .el-scrollbar > .el-scrollbar__wrap > .el-scrollbar__view:has(> .mk-scrollbar-fill-height)) {
  height: 100%;
}
</style>
