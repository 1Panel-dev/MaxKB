import { computed, inject, toValue } from 'vue'
import type { SidePanelMode } from '../core/layout/types'
import type { ChatUserProfile } from '@/api/types'
import type { InjectionKey, MaybeRefOrGetter, Ref } from 'vue'

export const VIEW_TYPE = {
  CHAT: 'CHAT',
  /** 第三方页面嵌入的单应用对话；复用 chat 装配，仅头部不同。 */
  EMBED: 'EMBED',
  DEBUG: 'DEBUG',
  SIMPLE_DEBUG: 'SIMPLE_DEBUG',
  PORTAL: 'PORTAL',
  LOG: 'LOG',
  SHARE: 'SHARE',
} as const
export type ViewType = (typeof VIEW_TYPE)[keyof typeof VIEW_TYPE]

export const VIEW_KEY: InjectionKey<ViewType> = Symbol('conversation-view')

export function useViewType(): ViewType {
  const type = inject(VIEW_KEY)
  if (!type) throw new Error('useViewType 必须在 conversation view 内使用')
  return type
}

/** 对话面板设备类型；平板暂未区分。 */
export const DEVICE_TYPE = {
  PC: 'PC',
  MOBILE: 'MOBILE',
  TABLET: 'TABLET',
} as const
export type DeviceType = (typeof DEVICE_TYPE)[keyof typeof DEVICE_TYPE]

export const DEVICE_KEY: InjectionKey<Readonly<Ref<DeviceType>>> = Symbol('conversation-device')

/** 由左栏模式推导设备类型：左栏为抽屉即手机端，否则为 PC 端。 */
export function createDeviceType(leftMode: MaybeRefOrGetter<SidePanelMode>): Readonly<Ref<DeviceType>> {
  return computed(() => (toValue(leftMode) === 'drawer' ? DEVICE_TYPE.MOBILE : DEVICE_TYPE.PC))
}

export function useDeviceType(): Readonly<Ref<DeviceType>> {
  const device = inject(DEVICE_KEY)
  if (!device) throw new Error('useDeviceType 必须在 conversation view 内使用')
  return device
}

/** HTML 内容 iframe 内 chatUserProfile() 的数据来源；仅 Chat 入口提供，Admin 调试、日志拿到 null。 */
export type GetChatUserProfile = () => Promise<ChatUserProfile | null>

export const CHAT_USER_PROFILE_KEY: InjectionKey<GetChatUserProfile> = Symbol('chat-user-profile')

export function useChatUserProfileGetter(): GetChatUserProfile {
  return inject(CHAT_USER_PROFILE_KEY, () => Promise.resolve(null))
}

/**
 * 读取对话中文件（预览、下载）时附带的请求头。对话页以 iframe 嵌入第三方页面时，浏览器可能不发送跨站的文件凭证 cookie，
 * 由 Chat 入口提供当前 token；Admin 调试、日志不嵌入第三方页面，不提供，只依赖 cookie。
 */
export type GetFileRequestHeaders = () => Record<string, string>

export const FILE_REQUEST_HEADERS_KEY: InjectionKey<GetFileRequestHeaders> = Symbol('conversation-file-request-headers')

export function useFileRequestHeaders(): GetFileRequestHeaders {
  return inject(FILE_REQUEST_HEADERS_KEY, () => () => ({}), true)
}

/** 是否显示进入分享选择的入口；Chat、Portal 视图按智能体的 show_share 提供，调试、日志等视图不提供即不显示。 */
export const SHOW_SHARE_KEY: InjectionKey<Readonly<Ref<boolean>>> = Symbol('conversation-show-share')

export function useShowShare(): Readonly<Ref<boolean>> {
  return inject(SHOW_SHARE_KEY, () => computed(() => false), true)
}
