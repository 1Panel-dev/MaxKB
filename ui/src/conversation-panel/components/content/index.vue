<script setup lang="ts">
import { computed } from 'vue'
import type { Component } from 'vue'
import EchartsItem from './items/echarts.vue'
import FailureItem from './items/failure.vue'
import FileItem from './items/file/index.vue'
import FormItem from './items/form.vue'
import GroupToolItem from './items/group-tool/index.vue'
import GroupItem from './items/group/index.vue'
import HtmlItem from './items/html.vue'
import QuestionItem from './items/question/index.vue'
import ReasoningItem from './items/reasoning.vue'
import ReplacedItem from './items/replaced.vue'
import TextItem from './items/text.vue'
import ToolItem from './items/tool/index.vue'

defineOptions({ name: 'ConversationContent' })

const props = defineProps<{
  content: { type: string; [key: string]: unknown }
}>()

const typeRenderers: Partial<Record<string, Component>> = {
  TEXT: TextItem,
  HTML: HtmlItem,
  FILE: FileItem,
  ECHARTS: EchartsItem,
  REASONING: ReasoningItem,
  TOOL: ToolItem,
  GROUP_TOOL: GroupToolItem,
  GROUP: GroupItem,
  FORM: FormItem,
  FAILURE: FailureItem,
  REPLACED: ReplacedItem,
  QUESTION: QuestionItem,
}

// 未识别的内容类型继续按正文展示。
const contentRenderer = computed(() => typeRenderers[props.content.type] ?? TextItem)
</script>

<template>
  <component :is="contentRenderer" :content="content" />
</template>
