<script setup lang="ts">
import { onBeforeMount, ref } from 'vue'
import { useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import type { LoginConfig } from '@/api/types'
import { LOGIN_METHOD } from '@/api/enums'
import BaseInfoApi from '@/api/admin/auth/base-info.ts'
import { useAdminLoginService } from './admin-login-service'
import LoginLayout from './components/LoginLayout.vue'
import LoginModePanel from './components/LoginModePanel.vue'
import { getDingTalkClientAuthCode } from './dingtalk-client-login'
import { getLarkClientAuthCode } from './lark-client-login'
import { useStore } from '@/stores'

const route = useRoute()
const { t } = useI18n({ useScope: 'global' })
const { auth } = useStore()
const loginService = useAdminLoginService()

const isLoading = ref(true)
const loginConfig = ref<LoginConfig>({ default_value: LOGIN_METHOD.LOCAL, login_methods: [LOGIN_METHOD.LOCAL], max_attempts: 1 })

// 平台配置加载及客户端授权期间暂停普通登录，失败后恢复原登录方式。
onBeforeMount(async () => {
  isLoading.value = true
  try {
    await auth.loadPlatformProfile()
    if (auth.isPE || auth.isEE) {
      const config = await BaseInfoApi.getLoginConfig()
      if (Object.keys(config).length > 0) loginConfig.value = config
    }

    if (route.query.client === 'lark') {
      const code = await getLarkClientAuthCode(route.query, {
        missingCode: t('auth.larkClient.messages.missingCode'),
        authorizationFailed: t('auth.larkClient.messages.authorizationFailed'),
      })
      if (!code) return
      await auth.loginWithLarkClient(code)
    } else {
      const code = await getDingTalkClientAuthCode(route.query, {
        missingCode: t('auth.dingtalkClient.messages.missingCode'),
        authorizationFailed: t('auth.dingtalkClient.messages.authorizationFailed'),
      })
      if (!code) return
      await auth.loginWithDingTalkClient(code)
    }
    await loginService.onLoginSuccess()
  } catch {
    // 接口错误由请求层提示，保留普通登录入口。
  } finally {
    isLoading.value = false
  }
})
</script>

<template>
  <LoginLayout v-if="!isLoading">
    <LoginModePanel :allow-manual-local-fallback="true" :login-config="loginConfig" :login-service="loginService" />
  </LoginLayout>
</template>
