<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useIframeBridge } from '../../markdown-renderer/iframe-bridge'

defineOptions({ name: 'ContentEchartsItem' })

const props = defineProps<{
  // content 为 ECharts 官方示例式脚本：给 option 赋值，或自行调用 myChart.setOption
  content: { content?: string | null }
}>()

// 图表脚本在沙箱 iframe 中执行并直接渲染，函数、echarts.graphic、registerMap 等均在 iframe 内生效
const iframeRef = ref<HTMLIFrameElement>()
const { buildSrcdoc } = useIframeBridge(iframeRef, { extended: false })

// 沙箱 iframe 为不透明源，浏览器会拦截其向本机、内网地址加载脚本，echarts 源码由父页面按需加载后内联（模块只加载一次）
const echartsSource = ref('')
import('echarts/dist/echarts.min.js?raw').then((module) => (echartsSource.value = module.default))

// 沙箱未开放 allow-downloads，ECharts 保存图片（a[download] 点击）会被拦截；
// iframe 内截获图片下载交给父页面执行，只放行图片 data URL，不开放任意文件下载
const IMAGE_DATA_URL = /^data:image\/(png|jpeg|webp|svg\+xml)[;,]/
const FORWARD_DOWNLOAD_SCRIPT = `
(function () {
  var IMAGE_DATA_URL = ${IMAGE_DATA_URL};
  function forwardDownload(anchor) {
    if (!anchor.download || !IMAGE_DATA_URL.test(anchor.href)) return false;
    parent.postMessage({ type: 'chartDownload', name: anchor.download, url: anchor.href }, '*');
    return true;
  }
  var dispatchEvent = HTMLAnchorElement.prototype.dispatchEvent;
  HTMLAnchorElement.prototype.dispatchEvent = function (event) {
    if (event.type === 'click' && forwardDownload(this)) return true;
    return dispatchEvent.call(this, event);
  };
  var click = HTMLAnchorElement.prototype.click;
  HTMLAnchorElement.prototype.click = function () {
    if (!forwardDownload(this)) click.call(this);
  };
})();`

function onChartDownload(event: MessageEvent) {
  if (!iframeRef.value || event.source !== iframeRef.value.contentWindow || event.data?.type !== 'chartDownload') return
  const { name, url } = event.data
  if (typeof url !== 'string' || !IMAGE_DATA_URL.test(url)) return
  const link = document.createElement('a')
  link.href = url
  // 文件名去掉路径与非法字符
  link.download = String(name || 'echarts.png').replace(/[\\/:*?"<>|]/g, '_').slice(0, 100)
  link.click()
}
onMounted(() => window.addEventListener('message', onChartDownload))
onBeforeUnmount(() => window.removeEventListener('message', onChartDownload))

// 脚本中的 script 结束标签会提前结束标签，转义后语义不变
const escapeScript = (script: string) => script.replace(/<\/script/gi, '<\\/script')

const srcdoc = computed(() => {
  const script = props.content.content ?? ''
  if (!script.trim() || !echartsSource.value) return ''
  return buildSrcdoc(`<div id="main" style="width: 100%; height: 300px"></div>
<script>${escapeScript(echartsSource.value)}<\/script>
<script>${FORWARD_DOWNLOAD_SCRIPT}
var myChart = echarts.init(document.getElementById('main'));
new ResizeObserver(function () { myChart.resize(); }).observe(document.getElementById('main'));
<\/script>
<script>
${escapeScript(script)}
<\/script>
<script>
if (typeof option !== 'undefined' && option && typeof option === 'object') myChart.setOption(option);
<\/script>`)
})
</script>

<template>
  <iframe v-if="srcdoc" ref="iframeRef" class="w-full border-0" :srcdoc="srcdoc" sandbox="allow-scripts" />
</template>
