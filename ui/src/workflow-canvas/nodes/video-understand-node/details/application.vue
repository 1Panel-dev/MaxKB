<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import type { ExecutionNodeDetail } from '@/workflow-canvas/execution-details/types'
import MkVideo from '@/components/global/mk-media-preview/MkVideo.vue'
import BaseHeader from '@/workflow-canvas/execution-details/BaseHeader.vue'
import DetailContainer from '@/workflow-canvas/execution-details/DetailContainer.vue'
import { getFileIconUrl } from '@/utils/icon'

defineOptions({ name: 'VideoUnderstandApplicationDetails' })

const { t } = useI18n({ useScope: 'global' })

defineProps<{
  data: ExecutionNodeDetail
}>()
</script>

<template>
  <DetailContainer :data="data">
    <template #header>
      <BaseHeader :data="data" show-tokens />
    </template>

    <div class="mk-gray-card-sm">
      <h6 class="mb-2">{{ t('workflow.systemPrompt.label') }}</h6>
      <div>{{ data.system || '-' }}</div>
    </div>

    <div class="mk-gray-card-sm">
      <h6 class="mb-2">{{ t('execution.details.history') }}</h6>
      <div class="space-y-2">
        <template v-if="data.history_message?.length > 0">
          <div v-for="(history, historyIndex) in data.history_message" :key="historyIndex" class="mb-2 last:mb-0">
            <span class="text-N600">{{ history.role }}：</span>
            <template v-if="Array.isArray(history.content)">
              <div v-for="(h, i) in history.content" :key="i">
                <!-- 点击卡片播放历史对话视频 -->
                <MkVideo v-if="h.type === 'video_url'" :src="h.video_url.url" :name="t('upload.types.video')" class="w-full">
                  <el-card shadow="never" class="small cursor-pointer">
                    <div class="flex-align-center gap-2">
                      <img :src="getFileIconUrl('video.mp4')" alt="" width="24" class="shrink-0" />
                      <span class="min-w-0 truncate">{{ t('upload.types.video') }}</span>
                    </div>
                  </el-card>
                </MkVideo>
                <span v-else>
                  {{ h.text }}
                  <br />
                </span>
              </div>
            </template>
            <span v-else>{{ history.content }}</span>
          </div>
        </template>
        <template v-else>-</template>
      </div>
    </div>

    <div class="mk-gray-card-sm">
      <h6 class="mb-2">{{ t('execution.details.currentChat') }}</h6>
      <div class="whitespace-pre-wrap space-y-2">
        <div v-if="data.video_list?.length > 0">
          <!-- 点击卡片播放本次对话视频 -->
          <MkVideo v-for="(file, index) in data.video_list" :key="index" :src="file.url" :name="file.name || t('upload.types.video')" class="w-full">
            <el-card shadow="never" class="small cursor-pointer">
              <div class="flex-align-center gap-2">
                <img :src="getFileIconUrl(file.name || 'video.mp4')" alt="" width="24" class="shrink-0" />
                <span class="min-w-0 truncate" :title="file.name || t('upload.types.video')">{{ file.name || t('upload.types.video') }}</span>
              </div>
            </el-card>
          </MkVideo>
        </div>
        <div>{{ data.question || '-' }}</div>
      </div>
    </div>

    <!-- <div class="mk-gray-card-sm">
      <h6 class="mb-2">{{ t('workflow.thinking.process') }}</h6>
      <div class="space-y-2">
        <MdPreview v-if="data.reasoning_content" :model-value="data.reasoning_content" noImgZoomIn />
        <template v-else>-</template>
      </div>
    </div> -->

    <div class="mk-gray-card-sm">
      <h6 class="mb-2">{{ t('workflow.answer.aiLabel') }}</h6>
      <el-scrollbar max-height="500" class="-mr-3" view-class="pr-3">
        <MdPreview v-if="data.answer" :model-value="data.answer" noImgZoomIn />
        <template v-else>-</template>
      </el-scrollbar>
    </div>
  </DetailContainer>
</template>
