<script setup lang="ts">
import { computed, nextTick, reactive, ref, watch } from 'vue'
import JSEncrypt from 'jsencrypt'
import { useI18n } from 'vue-i18n'
import type { ListItem, SystemUser, SystemUserPayload, SystemUserRoleAssignment } from '@/api/types/index.ts'
import type { FormInstance, FormRules } from 'element-plus'
import { ROLE_TYPE } from '@/api/enums'
import CurrentUserApi from '@/api/admin/auth/current-user'
import CommonSystemApi from '@/api/admin/system/common'
import UserManageApi from '@/api/admin/system/user-manage'
import UserGroupSetting from './components/UserGroupSetting.vue'
import { useStore } from '@/stores'
import { copyText } from '@/utils/clipboard'
import { MsgSuccess } from '@/utils/message'
import { getRoleName } from '@/utils/role-name'

defineOptions({ name: 'UserFromDrawer' })

const { t } = useI18n({ useScope: 'global' })
const { auth } = useStore()
const DEFAULT_WORKSPACE_ID = 'default'

const emit = defineEmits<{
  refresh: [resetQuery: boolean] //是否从第一页刷新
}>()

const hasRoleSetting = computed(() => auth.isEE || auth.isPE)
const userFormRef = ref<FormInstance>()
const drawerVisible = ref(false)
const isEdit = ref(false)
const userSubmitting = ref(false)
type SystemUserForm = Omit<SystemUserPayload, 'role_setting'> & { role_setting: SystemUserRoleAssignment[] }
const userForm = reactive<SystemUserForm>({
  email: '',
  nick_name: '',
  password: '',
  phone: '',
  role_setting: [{ role_id: '', workspace_ids: [] }],
  username: '',
  user_group_ids: [],
})

const drawerTitle = computed(() => t(isEdit.value ? 'user.editTitle' : 'user.createTitle'))
const submitText = computed(() => t(isEdit.value ? 'common.actions.save' : 'common.actions.create'))

const userFormRules = computed<FormRules<SystemUserForm>>(() => ({
  username: [
    { whitespace: true, required: true, message: t('user.username.requiredMessage'), trigger: 'blur' },
    { min: 4, max: 64, message: t('common.validation.lengthRange', { min: 4, max: 64 }), trigger: 'blur' },
  ],
  nick_name: [
    { whitespace: true, required: true, message: t('user.name.requiredMessage'), trigger: 'blur' },
    { min: 1, max: 64, message: t('common.validation.lengthRange', { min: 1, max: 64 }), trigger: 'blur' },
  ],
  email: [
    { whitespace: true, required: true, message: t('user.email.requiredMessage'), trigger: 'blur' },
    { type: 'email', message: t('user.email.invalidMessage'), trigger: 'blur' },
  ],
  phone: [{ pattern: /^1[3-9]\d{9}$/, message: t('user.phone.invalidMessage'), trigger: 'blur' }],
}))

// 角色与工作空间选项
const roleSettingOptionsLoading = ref(false)
const roleOptions = ref<ListItem[]>([])
const workspaceOptions = ref<ListItem[]>([])

function isAdminRole(roleId: string) {
  return roleOptions.value.find(({ id }) => id === roleId)?.type === ROLE_TYPE.ADMIN
}

function isUserRole(roleId: string) {
  if (!hasRoleSetting.value) {
    return roleId !== ROLE_TYPE.ADMIN
  }
  return roleOptions.value.find(({ id }) => id === roleId)?.type === ROLE_TYPE.USER
}

function handleRoleChange(roleAssignment: SystemUserRoleAssignment, index: number) {
  if (isAdminRole(roleAssignment.role_id)) {
    roleAssignment.workspace_ids = []
    nextTick(() => userFormRef.value?.clearValidate(`role_setting.${index}.workspace_ids`))
  }
}

function loadRoleSettingOptions() {
  roleSettingOptionsLoading.value = true
  const roleSettingOptionRequests: Promise<void>[] = []

  roleSettingOptionRequests.push(
    CurrentUserApi.getCurrentUserRoleList().then((roles) => {
      roleOptions.value = roles
    }),
  )
  if (auth.isEE) {
    roleSettingOptionRequests.push(
      CurrentUserApi.getCurrentUserWorkspaceList().then((workspaces) => {
        workspaceOptions.value = workspaces
      }),
    )
  }

  return Promise.all(roleSettingOptionRequests).finally(() => {
    roleSettingOptionsLoading.value = false
  })
}

// 用户组相关
const selectedWorkspaceIds = computed(() => {
  if (!hasRoleSetting.value || auth.isPE) {
    return [DEFAULT_WORKSPACE_ID]
  }
  return [...new Set(userForm.role_setting.flatMap(({ workspace_ids }) => workspace_ids))]
})

// CE 没有角色配置，用户组固定展示；商业版仅在选择普通用户角色时展示。
const showUserGroup = computed(() => !hasRoleSetting.value || userForm.role_setting.some(({ role_id }) => isUserRole(role_id)))

// 移除普通用户角色后清空已选用户组，避免随角色变更残留提交。
watch(showUserGroup, (visible) => {
  if (!visible) {
    userForm.user_group_ids = []
  }
})

// 默认密码
function loadDefaultPassword() {
  return CommonSystemApi.getDefaultPassword().then(({ password }) => {
    userForm.password = password
  })
}

function getSubmitPayload(): SystemUserPayload {
  if (hasRoleSetting.value) {
    return {
      ...userForm,
      role_setting: userForm.role_setting.map((roleAssignment) => ({
        ...roleAssignment,
        workspace_ids:
          auth.isPE && !isAdminRole(roleAssignment.role_id) ? [DEFAULT_WORKSPACE_ID] : [...roleAssignment.workspace_ids],
      })),
    }
  }
  const payload: SystemUserPayload = { ...userForm }
  delete payload.role_setting
  return payload
}

async function submitUser() {
  if (!userFormRef.value) return
  await userFormRef.value.validate((valid) => {
    if (valid) {
      userSubmitting.value = true
      const payload = getSubmitPayload()

      if (isEdit.value) {
        UserManageApi.putUser(userForm.id as string, payload)
          .then(() => {
            MsgSuccess(t('common.messages.editSuccess'))
            emit('refresh', false)
            drawerVisible.value = false
          })
          .finally(() => {
            userSubmitting.value = false
          })
      } else {
        const encryptor = new JSEncrypt()
        encryptor.setPublicKey(auth.baseProfile?.rsa ?? '')
        const encryptedPassword = encryptor.encrypt(userForm.password as string)
        UserManageApi.postUser({ ...payload, encrypted: true, password: encryptedPassword as string })
          .then(() => {
            MsgSuccess(t('common.messages.createSuccess'))
            emit('refresh', true)
            drawerVisible.value = false
          })
          .finally(() => {
            userSubmitting.value = false
          })
      }
    }
  })
}

function open(user?: SystemUser) {
  resetData()
  if (user) {
    Object.assign(userForm, {
      id: user.id,
      username: user.username,
      email: user.email,
      nick_name: user.nick_name,
      phone: user.phone,
      role_setting: user.role_setting?.length
        ? user.role_setting.map((item: SystemUserRoleAssignment) => ({
            ...item,
            workspace_ids: item.workspace_ids.includes('None') ? [] : item.workspace_ids,
          }))
        : [{ role_id: '', workspace_ids: [] }],
      user_group_ids: user.user_group_ids ?? [],
    })
    isEdit.value = true
  }
  if (hasRoleSetting.value) {
    loadRoleSettingOptions()
  }
  if (!isEdit.value) {
    loadDefaultPassword()
  }
  drawerVisible.value = true
}

function resetData() {
  Object.assign(userForm, {
    email: '',
    id: undefined,
    nick_name: '',
    password: '',
    phone: '',
    role_setting: [{ role_id: '', workspace_ids: [] }],
    user_group_ids: [],
    username: '',
  })
  isEdit.value = false
  roleSettingOptionsLoading.value = false
  userSubmitting.value = false
  roleOptions.value = []
  workspaceOptions.value = hasRoleSetting.value ? [] : [{ id: DEFAULT_WORKSPACE_ID, name: t('workspace.default') }]
  userFormRef.value?.clearValidate()
}

defineExpose({ open })
</script>

<template>
  <MkDrawer v-model="drawerVisible" :title="drawerTitle" @closed="resetData">
    <el-form
      ref="userFormRef"
      :model="userForm"
      :rules="userFormRules"
      :validate-on-rule-change="false"
      label-position="top"
      require-asterisk-position="right"
      @submit.prevent="submitUser"
    >
      <section>
        <h4 class="mk-title-decoration mb-4">{{ t('common.labels.basicInfo') }}</h4>
        <el-form-item :label="t('user.username.label')" prop="username">
          <el-input
            v-model="userForm.username"
            :disabled="isEdit"
            maxlength="64"
            minlength="4"
            :placeholder="t('user.username.placeholder')"
            show-word-limit
          />
        </el-form-item>
        <el-form-item :label="t('user.name.label')" prop="nick_name">
          <el-input v-model="userForm.nick_name" maxlength="64" :placeholder="t('user.name.placeholder')" show-word-limit />
        </el-form-item>

        <el-form-item :label="t('user.email.label')" prop="email">
          <el-input v-model="userForm.email" type="email" :placeholder="t('user.email.placeholder')" />
        </el-form-item>

        <el-form-item :label="t('user.phone.label')" prop="phone">
          <el-input v-model="userForm.phone" maxlength="11" :placeholder="t('user.phone.placeholder')" />
        </el-form-item>

        <el-form-item v-if="!isEdit" :label="t('user.password.defaultLabel')">
          <el-input v-model="userForm.password" readonly>
            <template #suffix>
              <!-- 复制默认密码 -->
              <el-button text @click="copyText(userForm.password, t('common.messages.copied'))" class="-mr-1">
                <MkIcon name="icon_copy_outlined" />
              </el-button>
            </template>
          </el-input>
        </el-form-item>
      </section>
      <section v-if="hasRoleSetting">
        <h4 class="mk-title-decoration mb-4 mt-4">{{ t('user.role.settingsTitle') }}</h4>
        <MkFormList v-model="userForm.role_setting" :add-text="t('user.role.add')" :default-item="{ role_id: '', workspace_ids: [] }">
          <template #default="{ index, item: roleAssignment }">
            <el-form-item
              class="min-w-0 flex-1 small"
              :label="index === 0 ? t('user.role.label') : ''"
              :prop="`role_setting.${index}.role_id`"
              :rules="{ required: true, message: t('user.role.requiredMessage'), trigger: 'change' }"
            >
              <el-select
                v-model="roleAssignment.role_id"
                :placeholder="t('user.role.placeholder')"
                :loading="roleSettingOptionsLoading"
                clearable
                filterable
                fit-input-width
                @change="handleRoleChange(roleAssignment, index)"
              >
                <el-option
                  v-for="roleOption in roleOptions"
                  :key="roleOption.id"
                  :label="getRoleName(roleOption.id, roleOption.name)"
                  :title="getRoleName(roleOption.id, roleOption.name)"
                  :value="roleOption.id"
                />
              </el-select>
            </el-form-item>

            <!-- 企业版用户的非系统管理员角色需要指定工作空间。 -->
            <el-form-item
              v-if="auth.isEE"
              class="min-w-0 flex-1 small"
              :label="index === 0 ? t('workspace.title') : ''"
              :prop="`role_setting.${index}.workspace_ids`"
              :rules="
                isAdminRole(roleAssignment.role_id)
                  ? []
                  : { required: true, type: 'array', min: 1, message: t('user.workspace.requiredMessage'), trigger: 'change' }
              "
            >
              <el-select
                v-model="roleAssignment.workspace_ids"
                :placeholder="isAdminRole(roleAssignment.role_id) ? '' : t('user.workspace.placeholder')"
                :loading="roleSettingOptionsLoading"
                :disabled="isAdminRole(roleAssignment.role_id)"
                :validate-event="!isAdminRole(roleAssignment.role_id)"
                clearable
                filterable
                fit-input-width
                multiple
                collapse-tags
                collapse-tags-tooltip
                :reserve-keyword="false"
              >
                <el-option
                  v-for="workspaceOption in workspaceOptions"
                  :key="workspaceOption.id"
                  :label="workspaceOption.name"
                  :title="workspaceOption.name"
                  :value="workspaceOption.id"
                />
              </el-select>
            </el-form-item>
          </template>
        </MkFormList>
      </section>
      <section v-if="showUserGroup">
        <h4 class="mk-title-decoration mb-4 mt-4">{{ t('userGroup.title') }}</h4>
        <UserGroupSetting v-model="userForm.user_group_ids" :workspace-ids="selectedWorkspaceIds" :workspace-options="workspaceOptions" />
      </section>
    </el-form>

    <template #footer>
      <!-- 取消用户编辑 -->
      <el-button plain @click="drawerVisible = false">{{ t('common.actions.cancel') }}</el-button>
      <!-- 保存用户 -->
      <el-button :loading="userSubmitting" type="primary" @click="submitUser">
        {{ submitText }}
      </el-button>
    </template>
  </MkDrawer>
</template>
