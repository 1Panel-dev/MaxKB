<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ChatContent } from '@/api/types'
import ConversationLoading from '@/conversation-panel/components/loading/index.vue'
import { extractPartialJsonField } from './extract-partial-json'
import { getFileUrl } from '@/utils/common'

defineOptions({ name: 'ConversationViewImageContent' })

const { t } = useI18n({ useScope: 'global' })
const props = defineProps<{ content: ChatContent; loading: boolean }>()
const expanded = defineModel<boolean>('expanded', { required: true })

const PATHS_ARRAY_START = /"paths"\s*:\s*\[/
const JSON_STRING_OR_ARRAY_END = /"((?:[^"\\]|\\.)*)"|\]/g

// paths 是字符串数组，流式期间参数可能不完整：完整时直接解析，否则只取已闭合的路径。
const imagePaths = computed<string[]>(() => {
  const raw = props.content.arguments
  if (!raw) return []
  try {
    const parsed: unknown = JSON.parse(raw)
    const paths = (parsed as { paths?: unknown } | null)?.paths
    return Array.isArray(paths) ? paths.filter((path): path is string => typeof path === 'string') : []
  } catch {
    const start = raw.match(PATHS_ARRAY_START)
    if (!start || start.index == null) return []
    const partialPaths: string[] = []
    for (const match of raw.slice(start.index + start[0].length).matchAll(JSON_STRING_OR_ARRAY_END)) {
      if (match[1] === undefined) break
      try {
        partialPaths.push(JSON.parse(`"${match[1]}"`))
      } catch {
        partialPaths.push(match[1])
      }
    }
    return partialPaths
  }
})

const question = computed(() => extractPartialJsonField(props.content.arguments, 'question'))

// 查看图片 + 对象：单张图跟路径，多张图显示数量，参数未到时只显示动作
const title = computed(() => {
  const count = imagePaths.value.length
  if (count > 1) return t('chat.message.viewImageCount', { count }, count)
  const action = t('chat.message.viewImage')
  return count === 1 ? `${action} ${imagePaths.value[0]}` : action
})

const fileName = (path: string) => path.replace(/\/$/, '').split('/').pop() || path

const OSS_FILE_PREFIX = './oss/file'
const LIST_LITERAL = /^\s*\[[\s\S]*\]\s*$/
const QUOTED_STRING = /"([^"]*)"|'([^']*)'/g

// 结果可能是 JSON 数组，也可能是 Python 列表字面量（单引号），如 ['id1', 'id2']
function parseFileIds(raw: unknown): unknown[] {
  if (Array.isArray(raw)) return raw
  if (typeof raw !== 'string' || !LIST_LITERAL.test(raw)) return []
  try {
    const parsed: unknown = JSON.parse(raw)
    if (Array.isArray(parsed)) return parsed
  } catch {
    // 非 JSON 时按引号提取各项
  }
  return Array.from(raw.matchAll(QUOTED_STRING), (match) => match[1] ?? match[2] ?? '')
}

// 结果为 file_id 数组；已带 ./oss/file 前缀的直接使用，否则拼接为文件地址
const imageSources = computed<string[]>(() => {
  return parseFileIds(props.content.content)
    .filter((fileId): fileId is string => typeof fileId === 'string' && fileId !== '')
    .map((fileId) => (fileId.startsWith(OSS_FILE_PREFIX) ? fileId : getFileUrl(fileId)))
})
</script>

<template>
  <!-- 展开或收起查看图片详情 -->
  <MkCollapse
    class="w-full"
    v-model:expanded="expanded"
    indicator-position="after"
    trigger-class="group text-N500! mb-2 w-fit max-w-full hover:text-N900!"
  >
    <template #indicator="{ expanded }">
      <MkIcon
        name="icon_right_outlined"
        :size="12"
        class="transition-transform text-N500! group-hover:text-N900!"
        :class="{ 'rotate-90': expanded }"
      />
    </template>
    <template #label>
      <ConversationLoading v-if="loading" class="shrink-0" :size="16" />
      <MkIcon name="icon_image2_outlined" />
      <span class="min-w-0 max-w-[300px] truncate" :title="imagePaths.join('\n') || title">{{ title }}</span>
    </template>

    <div class="space-y-2 py-1">
      <div v-if="question" class="vi-question">{{ question }}</div>
      <div v-if="imageSources.length" class="flex max-w-full flex-wrap gap-2">
        <!-- 查看大图 -->
        <el-image
          v-for="(src, index) in imageSources"
          :key="src"
          :src="src"
          :alt="imagePaths[index] ? fileName(imagePaths[index]) : ''"
          :title="imagePaths[index]"
          :preview-src-list="imageSources"
          :initial-index="index"
          fit="contain"
          preview-teleported
          class="vi-image"
        />
      </div>
      <div v-else-if="imagePaths.length" class="flex flex-wrap gap-2">
        <div v-for="path in imagePaths" :key="path" class="vi-path" :title="path">
          <MkIcon name="icon_image2_outlined" :size="14" class="shrink-0" />
          <span class="truncate">{{ fileName(path) }}</span>
        </div>
      </div>
      <div v-if="content.content && !imageSources.length" class="vi-block">
        <pre class="vi-result">{{ content.content }}</pre>
      </div>
    </div>
  </MkCollapse>
</template>

<style scoped>
.vi-question {
  padding-left: 10px;
  border-left: 2px solid var(--mk-N300);
  color: var(--mk-N700);
  font-size: 13px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-word;
}

.vi-path {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  max-width: 240px;
  padding: 4px 10px;
  background: var(--mk-N100);
  border: 1px solid var(--mk-N300);
  border-radius: 6px;
  color: var(--mk-N900);
  font-family: 'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace;
  font-size: 12px;
  cursor: default;
}

.vi-image {
  width: 160px;
  height: 120px;
  background: var(--mk-N100);
  border: 1px solid var(--mk-N300);
  border-radius: 6px;
  cursor: pointer;
}

.vi-block {
  background: var(--mk-N100);
  border: 1px solid var(--mk-N300);
  border-radius: 6px;
  padding: 8px 12px;
  max-height: 360px;
  overflow-y: auto;
}

.vi-result {
  margin: 0;
  font-family: 'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace;
  font-size: 12px;
  line-height: 1.5;
  color: var(--mk-N900);
  white-space: pre-wrap;
  word-break: break-all;
}
</style>
