<script setup lang="ts">
import { computed } from 'vue'
import EchartsItem from '../../content/items/echarts.vue'
import { toEchartsScript } from './option-script'

defineOptions({ name: 'MarkdownEchartsRender' })

// <echarts_rander> 标签：内容为图表配置 JSON，转为图表脚本后与 ECHARTS 内容项一样在沙箱 iframe 中渲染，
// ECharts 渲染的 HTML（如 tooltip.formatter）不会在主页面执行
const props = withDefaults(defineProps<{ option?: string }>(), { option: '' })
const chartScript = computed(() => toEchartsScript(props.option))
</script>

<template>
  <EchartsItem v-if="chartScript" :content="{ content: chartScript }" />
</template>
