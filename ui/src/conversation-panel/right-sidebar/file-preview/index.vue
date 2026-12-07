<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import type { FilePreviewType } from './index'
import type { Component } from 'vue'
import { useFileRequestHeaders, useViewType } from '@/conversation-panel/view/index'
import { useRightSidebarStore } from '../index'
import { createFullscreenToggle } from '../knowledge-source/document-preview/index'
import CodeItem from './items/code/index.vue'
import CsvItem from './items/csv/index.vue'
import ExcelItem from './items/excel/index.vue'
import HtmlItem from './items/html/index.vue'
import MarkdownItem from './items/markdown/index.vue'
import PdfItem from './items/pdf/index.vue'
import PptItem from './items/ppt/index.vue'
import TextItem from './items/text/index.vue'
import WordItem from './items/word/index.vue'
import { downloadChatFile } from './loader'

defineOptions({ name: 'FilePreview' })

const { t } = useI18n({ useScope: 'global' })
const viewType = useViewType()
const getFileRequestHeaders = useFileRequestHeaders()
const { filePreview, closeRightSide } = useRightSidebarStore()
const { previewFile, previewType } = filePreview
const fullscreen = createFullscreenToggle()
const viewerRef = useTemplateRef<HTMLElement>('viewerRef')

/** 各类型的预览实现，组件接收 file，自行加载、绘制并显示加载与失败状态。新增格式时在 index.ts 登记扩展名，在此登记组件。 */
const previewRenderers: Record<FilePreviewType, Component> = {
  PDF: PdfItem,
  HTML: HtmlItem,
  MARKDOWN: MarkdownItem,
  TEXT: TextItem,
  CODE: CodeItem,
  EXCEL: ExcelItem,
  CSV: CsvItem,
  WORD: WordItem,
  PPT: PptItem,
}

const previewRenderer = computed(() => (previewType.value ? previewRenderers[previewType.value] : undefined))

// 下载当前预览的原文件
const downloadFile = () => {
  const file = previewFile.value
  if (file?.url) void downloadChatFile(file.url, file.name, getFileRequestHeaders())
}

// 全屏只作用于预览区域
onMounted(() => {
  if (viewerRef.value) fullscreen.bind(viewerRef.value)
})
onBeforeUnmount(() => fullscreen.unbind())
</script>

<template>
  <!-- 右侧内容区:文件预览。数据来自回答中的文件内容点击写入 -->
  <div class="file-preview-panel flex-column h-full">
    <div class="flex-between shrink-0 gap-2 px-6 py-4 border-b">
      <div class="flex-align-center min-w-0 gap-1">
        <el-button v-if="viewType === 'EMBED'" text class="-ml-2 shrink-0" @click="closeRightSide()">
          <MkIcon name="icon_arrow-left_outlined" size="18" />
        </el-button>
        <h4 class="min-w-0 truncate" :title="previewFile?.name">{{ previewFile?.name }}</h4>
      </div>
      <div class="flex-align-center gap-2 shrink-0">
        <!-- 下载 -->
        <MkTooltip :content="t('common.actions.download')">
          <el-button text :disabled="!previewFile?.url" @click="downloadFile">
            <MkIcon name="icon_download_outlined" size="18" />
          </el-button>
        </MkTooltip>
        <!-- 全屏预览；浏览器不允许全屏时不显示 -->
        <MkTooltip v-if="fullscreen.enabled" :content="t('common.actions.fullscreen')">
          <el-button text class="ml-0!" @click="fullscreen.toggle()">
            <MkIcon name="icon_window-new_outlined" size="18" />
          </el-button>
        </MkTooltip>
        <template v-if="viewType !== 'EMBED'">
          <el-divider direction="vertical" class="mx-1!" />
          <!-- 关闭文件预览 -->
          <el-button text @click="closeRightSide()">
            <MkIcon name="icon_close_outlined" size="18" />
          </el-button>
        </template>
        <!-- 占位：嵌入脚本在 iframe 外层右上角叠加放大/还原与关闭按钮，空出这两个按钮的位置，避免遮挡下载与全屏 -->
        <template v-else>
          <el-button text tabindex="-1" class="invisible pointer-events-none ml-0!">
            <MkIcon name="icon_magnify_outlined" size="18" />
          </el-button>
          <el-button text tabindex="-1" class="invisible pointer-events-none ml-0!">
            <MkIcon name="icon_close_outlined" size="18" />
          </el-button>
        </template>
      </div>
    </div>
    <!-- 预览区域：按文件地址重建预览组件，切换文件时旧文件的加载与绘制随组件卸载取消 -->
    <div ref="viewerRef" class="relative min-h-0 flex-1 bg-white">
      <component :is="previewRenderer" v-if="previewFile && previewRenderer" :key="previewFile.url" :file="previewFile" />
    </div>
  </div>
</template>
