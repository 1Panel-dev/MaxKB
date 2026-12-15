/** Admin 与 Chat 的 API 部署路径配置。 */
const trimTrailingSlash = (value: string) => value.replace(/\/+$/, '')

/** Chat 入口的 prefix 即对话端自身路径；Admin 入口通过 chatPrefix 获取对话端路径。 */
const isChatEntry = import.meta.env.VITE_APP_NAME === 'chat'

export const ADMIN_API_BASE_PATH = trimTrailingSlash(window.MaxKB?.prefix || import.meta.env.VITE_BASE_PATH || '/admin/') + '/api'

export const CHAT_API_BASE_PATH = trimTrailingSlash((isChatEntry ? window.MaxKB?.prefix : window.MaxKB?.chatPrefix) || '/chat/') + '/api'
