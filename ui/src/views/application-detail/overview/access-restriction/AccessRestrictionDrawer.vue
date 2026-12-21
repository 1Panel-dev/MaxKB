<script setup lang="ts">
import { computed, onMounted, reactive, ref, useTemplateRef } from 'vue'
import { cloneDeep } from 'lodash'
import { useI18n } from 'vue-i18n'
import type { ApplicationAccessTokenPayload, ApplicationAuthenticationConfig, LoginMethod, OptionItem } from '@/api/types'
import type { ApplicationAccessToken } from '@/api/types'
import type { FormInstance, FormRules } from 'element-plus'
import { LOGIN_METHOD } from '@/api/enums'
import ChatUserAuthApi from '@/api/admin/system/chat-management/chat-user-auth'
import { useApplicationDetailContext } from '../../context'
import { LOGIN_METHOD_LABELS } from '@/constants/auth'
import { useStore } from '@/stores/admin'
import { MsgSuccess } from '@/utils/message'

defineOptions({ name: 'AccessRestrictionDrawer' })

const { t } = useI18n({ useScope: 'global' })

const props = defineProps<{ initialConfig?: ApplicationAccessToken }>()
const emit = defineEmits<{ closed: []; updated: [config: ApplicationAccessToken] }>()
const { auth } = useStore()
const { applicationId, resourceApi } = useApplicationDetailContext()
const visible = ref(true)
const loading = ref(false)
const loginMethodOptions = ref<OptionItem<string>[]>([])
const formRef = useTemplateRef<FormInstance>('formRef')
const form = reactive({
  authentication_value: {} as ApplicationAuthenticationConfig,
  access_num: 100,
  authentication: false,
  show_login_button: false,
  white_active: false,
  white_list: '',
})
const defaultLoginLimits = { max_attempts: 1, failed_attempts: 5, lock_time: 10 }

const defaultLoginMethodOptions = computed(() =>
  loginMethodOptions.value.filter((option) => form.authentication_value.login_value?.includes(option.value)),
)
const rules = computed<FormRules<typeof form>>(() => ({
  'authentication_value.login_value': [
    { required: true, type: 'array', min: 1, message: t('auth.loginSettings.method.minSelectionMessage'), trigger: 'change' },
  ],
  'authentication_value.default_value': [{ required: true, message: t('auth.loginSettings.defaultMethod.requiredMessage'), trigger: 'change' }],
}))

function handleLoginMethodsChange() {
  const loginMethods = form.authentication_value.login_value ?? []
  if (!loginMethods.includes(form.authentication_value.default_value ?? '')) {
    form.authentication_value.default_value = loginMethods[0] ?? ''
  }
}

function loadAccessRestriction() {
  if (loading.value) return
  loading.value = true
  // 优先复用概览页已获取的配置，避免重复请求 access_token 接口。
  const fetchConfig = () => (props.initialConfig ? Promise.resolve(props.initialConfig) : resourceApi.application.getAccessToken(applicationId.value))
  return fetchConfig()
    .then((config) => {
      Object.assign(form, {
        authentication_value: cloneDeep(config.authentication_value ?? {}),
        access_num: config.access_num,
        authentication: config.authentication ?? false,
        show_login_button: config.show_login_button ?? false,
        white_active: config.white_active,
        white_list: config.white_list?.join('\n') ?? '',
      })
      if (auth.isPE || auth.isEE) {
        return ChatUserAuthApi.getChatUserAuthType().then((options) => {
          loginMethodOptions.value = options
          const authConfig = config.authentication_value
          form.authentication_value = {
            ...cloneDeep(authConfig ?? {}),
            type: authConfig?.type ?? 'login',
            login_value: [
              ...(authConfig?.login_value ?? (options.some((option) => option.value === LOGIN_METHOD.LOCAL) ? [LOGIN_METHOD.LOCAL] : [])),
            ],
            default_value: authConfig?.default_value ?? '',
            max_attempts: authConfig?.max_attempts ?? defaultLoginLimits.max_attempts,
            failed_attempts: authConfig?.failed_attempts ?? defaultLoginLimits.failed_attempts,
            lock_time: authConfig?.lock_time ?? defaultLoginLimits.lock_time,
          }
          handleLoginMethodsChange()
        })
      }
    })
    .finally(() => {
      loading.value = false
    })
}

function handleSave() {
  if (loading.value) return
  formRef.value?.validate((valid) => {
    if (!valid || loading.value) return
    const payload: ApplicationAccessTokenPayload = {
      access_num: form.access_num,
      white_active: form.white_active,
      white_list: form.white_list
        .split('\n')
        .map((origin) => origin.trim())
        .filter(Boolean),
      authentication: form.authentication,
      authentication_value: cloneDeep(form.authentication_value),
    }
    if (!form.authentication) payload.show_login_button = form.show_login_button
    loading.value = true
    return resourceApi.application
      .putAccessToken(applicationId.value, payload)
      .then((config: ApplicationAccessToken) => {
        emit('updated', config)
        MsgSuccess(t('common.messages.saveSuccess'))
        visible.value = false
      })
      .finally(() => {
        loading.value = false
      })
  })
}

onMounted(loadAccessRestriction)
</script>

<template>
  <MkDrawer size="730" v-model="visible" :title="t('application.overview.accessRestriction.title')" @closed="emit('closed')">
    <div v-loading="loading">
      <el-form
        ref="formRef"
        :model="form"
        :rules="rules"
        :validate-on-rule-change="false"
        label-position="top"
        require-asterisk-position="right"
        @submit.prevent
      >
        <el-form-item :label="t('application.overview.accessRestriction.questionLimit')">
          <el-input-number
            v-model="form.access_num"
            class="w-32!"
            :min="0"
            :max="10000000"
            :step="1"
            :value-on-clear="0"
            step-strictly
            controls-position="right"
            align="left"
          />
          <span class="ml-2">{{ t('application.overview.accessRestriction.perDay') }}</span>
        </el-form-item>
        <el-form-item>
          <template #label>
            <span class="flex-align-center gap-1">
              {{ t('application.overview.accessRestriction.authentication') }}
              <MkTooltip placement="right" :content="t('application.overview.accessRestriction.authenticationHint')">
                <MkIcon name="icon_info_outlined" class="text-N600!" />
              </MkTooltip>
            </span>
          </template>
          <!-- 设置身份认证 -->
          <el-switch v-model="form.authentication" />
        </el-form-item>
        <el-form-item v-if="!form.authentication">
          <template #label>
            <span class="flex-align-center gap-1">
              {{ t('application.overview.accessRestriction.loginButton') }}
              <MkTooltip placement="right" :content="t('application.overview.accessRestriction.loginButtonHint')">
                <MkIcon name="icon_info_outlined" class="text-N600!" />
              </MkTooltip>
            </span>
          </template>
          <!-- 设置匿名访问时是否显示登录按钮 -->
          <el-switch v-model="form.show_login_button" />
        </el-form-item>
        <template v-if="(auth.isPE || auth.isEE) && form.authentication">
          <el-form-item :label="t('auth.loginSettings.method.label')" prop="authentication_value.login_value">
            <!-- 选择允许的登录方式 -->
            <el-checkbox-group v-model="form.authentication_value.login_value" class="flex-wrap gap-x-6" @change="handleLoginMethodsChange">
              <template v-for="option in loginMethodOptions" :key="option.value">
                <el-checkbox :value="option.value" :disabled="option.disabled" class="w-32">
                  {{ LOGIN_METHOD_LABELS[option.value as LoginMethod] ?? option.label }}
                </el-checkbox>
              </template>
            </el-checkbox-group>
          </el-form-item>
          <el-form-item :label="t('auth.loginSettings.defaultMethod.label')" prop="authentication_value.default_value">
            <el-select v-model="form.authentication_value.default_value" :placeholder="t('auth.loginSettings.defaultMethod.placeholder')">
              <template v-for="option in defaultLoginMethodOptions" :key="option.value">
                <el-option :value="option.value" :label="LOGIN_METHOD_LABELS[option.value as LoginMethod] ?? option.label" />
              </template>
            </el-select>
          </el-form-item>
          <el-form-item
            v-if="form.authentication_value.login_value?.includes(LOGIN_METHOD.LOCAL)"
            :label="t('auth.loginSettings.captcha.label')"
            required
          >
            <div class="mk-gray-card-lg w-full space-y-4">
              <div class="flex-align-center gap-2">
                <span class="shrink-0">{{ t('auth.loginSettings.failurePrefix') }}</span>
                <el-input-number
                  :model-value="form.authentication_value.max_attempts"
                  class="w-32! shrink-0"
                  :min="-1"
                  :max="10"
                  :precision="0"
                  :value-on-clear="defaultLoginLimits.max_attempts"
                  step-strictly
                  @update:model-value="form.authentication_value.max_attempts = $event ?? defaultLoginLimits.max_attempts"
                />
                <span class="shrink-0">
                  {{ t('auth.loginSettings.captcha.failureSuffix', form.authentication_value.max_attempts ?? defaultLoginLimits.max_attempts) }}
                </span>
              </div>
              <div class="flex-align-center gap-2">
                <span class="shrink-0">{{ t('auth.loginSettings.failurePrefix') }}</span>
                <el-input-number
                  :model-value="form.authentication_value.failed_attempts"
                  class="w-32! shrink-0"
                  :min="-1"
                  :max="100"
                  :precision="0"
                  :value-on-clear="defaultLoginLimits.failed_attempts"
                  step-strictly
                  @update:model-value="form.authentication_value.failed_attempts = $event ?? defaultLoginLimits.failed_attempts"
                />
                <span class="shrink-0">
                  {{ t('auth.loginSettings.lockout.failureSuffix', form.authentication_value.failed_attempts ?? defaultLoginLimits.failed_attempts) }}
                </span>
                <span class="shrink-0">{{ t('auth.loginSettings.lockout.durationPrefix') }}</span>
                <el-input-number
                  :model-value="form.authentication_value.lock_time"
                  class="w-32! shrink-0"
                  :min="1"
                  :max="1440"
                  :precision="0"
                  :value-on-clear="defaultLoginLimits.lock_time"
                  step-strictly
                  @update:model-value="form.authentication_value.lock_time = $event ?? defaultLoginLimits.lock_time"
                />
                <span class="shrink-0">{{ t('common.schedule.units.minutes') }}</span>
              </div>
            </div>
          </el-form-item>
        </template>
        <el-form-item :label="t('application.overview.accessRestriction.whitelist')">
          <div class="w-full space-y-2">
            <!-- 设置嵌入白名单 -->
            <el-switch v-model="form.white_active" />
            <el-input
              v-if="form.white_active"
              v-model="form.white_list"
              type="textarea"
              :rows="8"
              :placeholder="`${t('application.overview.accessRestriction.whitelistPlaceholder')}\nhttp://127.0.0.1:5678\nhttps://dataease.io`"
            />
          </div>
        </el-form-item>
      </el-form>
    </div>
    <template #footer>
      <!-- 取消访问限制设置 -->
      <el-button plain :disabled="loading" @click="visible = false">{{ t('common.actions.cancel') }}</el-button>
      <!-- 保存访问限制设置 -->
      <el-button type="primary" :loading="loading" @click="handleSave">{{ t('common.actions.save') }}</el-button>
    </template>
  </MkDrawer>
</template>
