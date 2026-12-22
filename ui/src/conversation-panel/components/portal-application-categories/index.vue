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
    <template v-for="category in categories" :key="category.id ?? 'all'">
      <!-- 选择智能体分类 -->
      <el-card
        shadow="hover"
        class="small max-w-45 shrink-0 cursor-pointer"
        :class="{ 'border-primary! bg-primary/10!': selectedCategoryId === category.id }"
        @click="emit('select', category.id)"
      >
        <span v-if="category.id" class="block truncate" :title="category.name">{{ category.name }}</span>
        <template v-else>{{ t('common.labels.all') }}</template>
      </el-card>
    </template>
  </MkHorizontalScroll>
</template>
