<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import type { PortalApplicationCategory } from '@/api/types'

defineOptions({ name: 'PortalApplicationCategories' })

defineProps<{ categories: PortalApplicationCategory[]; selectedCategoryId: string | null }>()
const emit = defineEmits<{ select: [categoryId: string | null] }>()
const { t } = useI18n({ useScope: 'global' })
</script>

<template>
  <MkHorizontalScroll v-if="categories.length > 1" class="mb-4 shrink-0">
    <div class="flex-align-center gap-1 text-N600">
      <template v-for="category in categories" :key="category.id ?? 'all'">
        <!-- 选择智能体分类 -->
        <MkListItem
          v-slot="{ active }"
          class="h-8 max-w-30 shrink-0 px-3 py-0"
          :active="selectedCategoryId === category.id"
          @click="emit('select', category.id)"
        >
          <span v-if="category.id" class="truncate" :title="category.name">{{ category.name }}</span>
          <template v-else>{{ t('common.labels.all') }}</template>
          <span v-if="active" class="shrink-0">({{ category.total }})</span>
        </MkListItem>
      </template>
    </div>
  </MkHorizontalScroll>
</template>
