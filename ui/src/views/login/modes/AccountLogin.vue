<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'
import JSEncrypt from 'jsencrypt'
import { useI18n } from 'vue-i18n'
import type { AccountLoginForm, LoginService } from '../types'
import type { LoginConfig, LoginMethod } from '@/api/types'
import type { FormInstance, FormRules } from 'element-plus'
import { LOGIN_METHOD } from '@/api/enums'
import { buildAccountLoginRequest, resolveAccountLoginMethods, resolveInitialAccountLoginMethod, shouldShowAccountLoginForm } from '../constants'
import { LOGIN_METHOD_LABELS } from '@/constants/auth'

defineOptions({ name: 'AccountLogin' })

const props = withDefaults(
  defineProps<{
    allowManualLocalFallback?: boolean
    loginConfig?: LoginConfig
    loginService: LoginService
    preview?: boolean
  }>(),
  { allowManualLocalFallback: true, preview: false },
)

const route = useRoute()
const isManualLogin = route.query.login_mode === 'manual'
const { t } = useI18n({ useScope: 'global' })
const isSubmitting = ref(false)
const identifyCode = ref('')
const loginMethod = ref<LoginMethod>(
  resolveInitialAccountLoginMethod(
    props.loginConfig?.login_methods ?? [],
    props.loginConfig?.default_value,
    isManualLogin,
    props.allowManualLocalFallback,
  ),
)

const accountLoginMethods = computed(() =>
  resolveAccountLoginMethods(props.loginConfig?.login_methods ?? [], isManualLogin, props.allowManualLocalFallback),
)

const showAccountLoginForm = computed(() => props.preview || shouldShowAccountLoginForm(loginMethod.value))
const hasAlternativeLoginMethods = computed(() => accountLoginMethods.value.some((method) => method !== loginMethod.value))

const accountLoginFormRef = ref<FormInstance>()
const accountLoginForm = reactive<AccountLoginForm>({ captcha: '', password: '', username: '' })

const accountLoginRules = computed<FormRules<AccountLoginForm>>(() => ({
  captcha: [{ required: false, message: t('auth.fields.verificationCode.requiredMessage'), trigger: 'blur' }],
  password: [{ required: true, message: t('auth.fields.password.requiredMessage'), trigger: 'blur' }],
  username: [{ whitespace: true, required: true, message: t('auth.fields.username.requiredMessage'), trigger: 'blur' }],
}))

const handleLogin = async () => {
  if (props.preview) return
  if (!accountLoginFormRef.value) return

  await accountLoginFormRef.value.validate((valid) => {
    if (valid) {
      isSubmitting.value = true
      if (loginMethod.value === LOGIN_METHOD.LDAP) {
        props.loginService
          .ldapLogin(accountLoginForm)
          .then(() => props.loginService.onLoginSuccess())
          .catch(() => {
            isSubmitting.value = false
          })
      } else {
        const encryptor = new JSEncrypt()
        encryptor.setPublicKey(props.loginService.rsaKey)
        const encryptedData = encryptor.encrypt(JSON.stringify(accountLoginForm))
        if (!encryptedData) {
          isSubmitting.value = false
          return
        }

        props.loginService
          .login(buildAccountLoginRequest(accountLoginForm.username, encryptedData, isManualLogin))
          .then(() => props.loginService.onLoginSuccess())
          .catch(() => {
            isSubmitting.value = false
            refreshCaptcha()
          })
      }
    }
  })
}

const refreshCaptcha = () => {
  if (props.preview) return
  if (loginMethod.value === LOGIN_METHOD.LDAP) return
  props.loginService.getCaptcha(accountLoginForm.username).then((captcha) => {
    identifyCode.value = captcha
  })
}

const selectLoginMethod = (method: LoginMethod) => {
  if (props.preview) return
  if (method !== LOGIN_METHOD.LOCAL && method !== LOGIN_METHOD.LDAP) {
    void redirectExternalLogin(method)
    return
  }
  loginMethod.value = method
  Object.assign(accountLoginForm, { captcha: '', password: '', username: '' })
  identifyCode.value = ''
  accountLoginFormRef.value?.clearValidate()
}

const redirectExternalLogin = async (method: LoginMethod) => {
  const redirectUrl = await props.loginService.getExternalLoginUrl(method)
  if (!redirectUrl) return
  window.location.href = redirectUrl
}

onMounted(() => {
  if (props.preview) return
  if (!isManualLogin) {
    const defaultLoginMethod = loginMethod.value
    if ([LOGIN_METHOD.CAS, LOGIN_METHOD.OIDC, LOGIN_METHOD.OAUTH2, LOGIN_METHOD.SAML2].some((authType) => authType === defaultLoginMethod)) {
      void redirectExternalLogin(defaultLoginMethod)
    }
  }
})
</script>

<template>
  <div class="account-login flex-column h-full" :class="{ 'is-preview': preview }">
    <div class="min-h-0 flex-1">
      <h2 class="mb-4">
        {{ LOGIN_METHOD_LABELS[loginMethod] }}
      </h2>

      <el-form
        v-if="showAccountLoginForm"
        ref="accountLoginFormRef"
        :model="accountLoginForm"
        :rules="accountLoginRules"
        :validate-on-rule-change="false"
        :autocomplete="preview ? 'off' : undefined"
        class="login-form"
        size="large"
        @submit.prevent="handleLogin"
      >
        <el-form-item prop="username">
          <el-input
            v-model="accountLoginForm.username"
            :autocomplete="preview ? 'off' : 'username'"
            :disabled="preview"
            :readonly="preview"
            :placeholder="t('auth.fields.username.placeholder')"
            @blur="refreshCaptcha"
          />
        </el-form-item>
        <el-form-item prop="password">
          <el-input
            v-model="accountLoginForm.password"
            :autocomplete="preview ? 'new-password' : 'current-password'"
            :disabled="preview"
            :readonly="preview"
            :placeholder="t('auth.fields.password.placeholder')"
            show-password
            type="password"
          />
        </el-form-item>
        <div v-if="loginMethod !== LOGIN_METHOD.LDAP && identifyCode" class="flex gap-2">
          <el-form-item prop="captcha" class="flex-1">
            <el-input
              v-model="accountLoginForm.captcha"
              autocomplete="off"
              :disabled="preview"
              :placeholder="t('auth.fields.verificationCode.placeholder')"
              :readonly="preview"
            />
          </el-form-item>
          <img :src="identifyCode" class="w-35 h-10 cursor-pointer border" @click="refreshCaptcha" />
        </div>
        <el-form-item>
          <!-- 提交账号登录 -->
          <el-button :loading="isSubmitting" native-type="submit" type="primary" class="w-full">{{ t('auth.login.label') }}</el-button>
        </el-form-item>
      </el-form>
      <div v-else>
        <!-- 使用免密认证登录 -->
        <el-button type="primary" class="w-full" @click="selectLoginMethod(loginMethod)">{{ LOGIN_METHOD_LABELS[loginMethod] }}</el-button>
      </div>
      <!-- 忘记密码 -->
      <el-button
        v-if="showAccountLoginForm && loginService.forgotPassword"
        size="default"
        class="mt-3"
        link
        type="primary"
        @click="loginService.forgotPassword()"
      >
        {{ t('auth.changePassword.forgotPassword') }}?
      </el-button>
    </div>
    <div v-if="hasAlternativeLoginMethods" class="third-login flex-col-center gap-4 mt-6">
      <el-divider>{{ t('auth.login.description') }}</el-divider>
      <div class="flex gap-4">
        <template v-for="method in accountLoginMethods" :key="method">
          <el-button circle size="large" class="text-xs! font-medium!" @click="selectLoginMethod(method)" v-if="loginMethod !== method">
            <MkIcon v-if="method === LOGIN_METHOD.LOCAL" name="icon_pc_outlined" :size="22.5" />
            <span v-else>{{ method }}</span>
          </el-button>
        </template>
      </div>
    </div>
  </div>
</template>

<style scoped lang="scss">
.account-login.is-preview :deep(.el-input.is-disabled) {
  .el-input__wrapper {
    background-color: var(--el-fill-color-blank);
  }
}
</style>
