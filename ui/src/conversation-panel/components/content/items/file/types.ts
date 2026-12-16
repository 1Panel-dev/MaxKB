import type { ChatFile } from '@/api/types'

/** 回复文件的渲染方式：图片直接展示，音视频内嵌播放，其余文件预览或下载。 */
export type ReplyFileKind = 'image' | 'audio' | 'video' | 'file'

/** 补齐渲染所需字段的回复文件，status 供 FileUploadCard 使用。 */
export type ReplyFile = ChatFile & { status: 'success'; key: string; kind: ReplyFileKind; src: string }

/** 连续的图片、普通文件各自成行，音视频独占一行。 */
export type ReplyFileGroup = { key: string; kind: 'image' | 'file'; files: ReplyFile[] } | { key: string; kind: 'audio' | 'video'; file: ReplyFile }
