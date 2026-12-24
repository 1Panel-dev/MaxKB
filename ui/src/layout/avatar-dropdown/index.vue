<script setup lang="ts">
import { computed, ref, useTemplateRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import type { Locale } from '@/locales/config'
import { LOGIN_METHOD } from '@/api/enums'
import BaseInfoApi from '@/api/admin/auth/base-info'
import CurrentUserApi from '@/api/admin/auth/current-user'
import LoginApi from '@/api/admin/auth/login'
import AboutDialog from './AboutDialog.vue'
import ApiKeyDialog from './ApiKeyDialog.vue'
import ChangePasswordDialog from './ChangePasswordDialog.vue'
import { LOCALE_OPTIONS, resolveSupportedLocale } from '@/locales/config'
import { useStore } from '@/stores'
import { isPasswordlessLoginMethod } from '@/utils/login'
import { getWorkspaceId } from '@/utils/resource-context'
import { getRoleName } from '@/utils/role-name'
import perm from '@/permission/index.ts'

defineOptions({ name: 'AvatarDropdown' })

const { t } = useI18n({ useScope: 'global' })

const isChangingLanguage = ref(false)
const route = useRoute()
const router = useRouter()
const { auth, user, theme } = useStore()
const currentLocale = computed(() => resolveSupportedLocale(user.language))

// 保存账号偏好后同步界面，不刷新页面，避免丢失未保存内容。
function handleChangeLanguage(language: Locale) {
  if (isChangingLanguage.value || language === user.language) return
  isChangingLanguage.value = true
  return CurrentUserApi.postCurrentUserLanguage(language)
    .then(() => {
      user.setLanguage(language)
      if (user.userInfo) user.userInfo.language = language
    })
    .finally(() => {
      isChangingLanguage.value = false
    })
}

// 修改当前账号密码。
const changePasswordDialogRef = ref<InstanceType<typeof ChangePasswordDialog>>()

function handleOpenChangePassword() {
  changePasswordDialogRef.value?.open()
}

// 用户资料和弹窗就绪、工作空间与系统管理切换时检查默认密码；刷新后仍会重新检查。
watch(
  [() => user.userInfo?.is_edit_password, changePasswordDialogRef, () => route.meta.scope],
  ([isDefaultPassword]) => {
    if (isDefaultPassword === true) handleOpenChangePassword()
  },
  { flush: 'post' },
)

// 查看平台版本与授权信息。
const aboutDialogRef = ref<InstanceType<typeof AboutDialog>>()

function handleOpenAbout() {
  aboutDialogRef.value?.open()
}

const apiKeyDialogRef = useTemplateRef<InstanceType<typeof ApiKeyDialog>>('apiKeyDialogRef')

function handleOpenApiKey() {
  apiKeyDialogRef.value?.open()
}

// 保留当前工作空间的回跳地址，避免退出后立即触发第三方免密登录。
function handleLogout() {
  const workspaceId = getWorkspaceId()
  const query: Record<string, string> = {}
  if (workspaceId) query.redirect = `/workspace/${encodeURIComponent(workspaceId)}`
  LoginApi.postLogout().then(async () => {
    auth.clearToken()
    const loginConfig = auth.isPE || auth.isEE ? await BaseInfoApi.getLoginConfig() : undefined
    if (isPasswordlessLoginMethod(loginConfig?.default_value)) query.login_mode = 'manual'
    router.push({ name: 'login', ...(Object.keys(query).length ? { query } : {}) })
  })
}

function toUrl(url?: string) {
  if (!url) return
  window.open(url, '_blank')
}
</script>

<template>
  <MkDropdown ref="dropdownRef" trigger="click" placement="bottom-end">
    <el-avatar :size="32" class="cursor-pointer bg-primary-gradient!">
      <img src="@/assets/mk_icon_user_gradient.svg" alt="" style="width: 54%" />
    </el-avatar>

    <template #dropdown>
      <div class="w-52">
        <div class="flex items-start gap-2 p-3">
          <el-avatar :size="40" class="bg-primary-gradient! mt-1">
            <img src="@/assets/mk_icon_user_gradient.svg" alt="" style="width: 54%" />
          </el-avatar>
          <div class="min-w-0">
            <h4>{{ user.userInfo?.nick_name }}</h4>
            <div class="text-N600">{{ user.userInfo?.username }}</div>
            <MkTagGroup
              v-if="user.userInfo?.role_info?.length"
              :tags="user.userInfo.role_info"
              :format-label="(role) => getRoleName(role.role_id, role.role_name)"
              size="small"
              class="mt-2"
              type="primary"
            />
          </div>
        </div>
        <el-divider />
        <MkDropdownMenu>
          <!-- 修改密码 -->
          <MkDropdownItem @click="handleOpenChangePassword" v-if="perm.system.other.changePassword() && user.userInfo?.source === LOGIN_METHOD.LOCAL">
            <template #icon><MkIcon name="icon-key_outlined" /></template>
            <span>{{ t('auth.changePassword.title') }}</span>
          </MkDropdownItem>
          <!-- 管理系统 API Key -->
          <MkDropdownItem v-if="perm.system.other.systemApiKey()" @click="handleOpenApiKey">
            <template #icon><MkIcon name="icon_passkeys_outlined" /></template>
            <span>API Key</span>
          </MkDropdownItem>
          <!-- 切换账号界面语言 -->
          <MkDropdownItem @click.stop class="p-0!" v-if="perm.system.other.SWITCH_LANGUAGE()">
            <MkDropdown class="w-full" trigger="hover" placement="left-start">
              <div class="flex-between w-full gap-2 py-[5px] px-2">
                <div class="flex-align-center gap-2">
                  <MkIcon name="icon_internet_outlined" class="text-N600!" />
                  <span>{{ t('common.labels.language') }}</span>
                </div>

                <MkIcon name="icon_right_outlined" class="text-N500!" />
              </div>
              <template #dropdown>
                <MkDropdownMenu class="w-52">
                  <MkDropdownItem
                    v-for="language in LOCALE_OPTIONS"
                    :key="language.value"
                    selectable
                    :selected="currentLocale === language.value"
                    :disabled="isChangingLanguage"
                    @click="handleChangeLanguage(language.value)"
                  >
                    {{ language.label }}
                  </MkDropdownItem>
                </MkDropdownMenu>
              </template>
            </MkDropdown>
          </MkDropdownItem>
          <MkDropdownItem divided @click="toUrl(theme.themeInfo?.projectUrl)" v-if="theme.themeInfo?.showProject">
            <template #icon><MkIcon name="icon_github_filled" /></template>
            <span>{{ t('layout.project') }}</span>
          </MkDropdownItem>
          <MkDropdownItem @click="toUrl(theme.themeInfo?.userManualUrl)" v-if="theme.themeInfo?.showUserManual">
            <template #icon><MkIcon name="icon_add-dictionary_outlined" /></template>
            <span>{{ t('layout.userManual') }}</span>
          </MkDropdownItem>
          <MkDropdownItem @click="toUrl(theme.themeInfo?.forumUrl)" v-if="theme.themeInfo?.showForum">
            <template #icon><MkIcon name="icon-maybe_outlined" /></template>
            <span>{{ t('layout.forum') }}</span>
          </MkDropdownItem>
          <!-- 查看版本与授权信息 -->
          <MkDropdownItem v-if="perm.system.other.about()" @click="handleOpenAbout">
            <template #icon><MkIcon name="icon_info_outlined" /></template>
            <span>{{ t('layout.about.title') }}</span>
          </MkDropdownItem>
          <!-- 退出登录 -->
          <MkDropdownItem divided @click="handleLogout">
            <template #icon><MkIcon name="icon_logout_outlined" /></template>
            <span>{{ t('auth.logout.label') }}</span>
          </MkDropdownItem>
        </MkDropdownMenu>
      </div>
    </template>
  </MkDropdown>
  <ChangePasswordDialog ref="changePasswordDialogRef" />
  <AboutDialog ref="aboutDialogRef" />
  <ApiKeyDialog ref="apiKeyDialogRef" />
</template>
