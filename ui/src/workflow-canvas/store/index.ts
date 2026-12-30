import type {
  ApplicationDetail,
  ChatCompletionPayload,
  Dict,
  DynamicFormField,
  KnowledgeItem,
  KnowledgeTagGroup,
  KnowledgeWorkflowAction,
  ModelItem,
  ModelProviderItem,
  PromptGeneratePayload,
  ToolItem,
  ToolType,
} from '@/api/types'
import { TOOL_TYPE } from '@/api/enums'
import { FOLDER_ENTRY_ID } from '@/constants/folder'
import { t } from '@/locales'
import { getResourceWorkspaceId } from '@/utils/resource-context'

export interface McpTool {
  args_schema: Record<string, unknown>
  description: string
  name: string
  server: string
}

// 底层 api/*/index.ts 提供的原始接口实现,不含缓存层能力。
type ApiModule = {
  getAllApplication?: (query?: Dict<unknown>) => Promise<ApplicationDetail[]>
  getApplicationDetail?: (applicationId: string) => Promise<ApplicationDetail>
  getAllTags?: (knowledgeIds: string[]) => Promise<KnowledgeTagGroup[]>
  getModelListWithShared?: (query?: Dict<unknown>) => Promise<ModelItem[]>
  getProviderList?: () => Promise<ModelProviderItem[]>
  getModelParamsForm?: (modelId: string) => Promise<DynamicFormField[]>
  getMcpTools?: (resourceType: string, resourceId: string, mcpServers: string) => Promise<McpTool[]>
  getToolListWithShared?: (query?: Dict<unknown>) => Promise<ToolItem[]>
  /** 当前范围自有工具的不分页列表，与工具选择弹窗非共享目录一致 */
  getAllTool?: (query?: Dict<unknown>) => Promise<ToolItem[]>
  /** 共享给当前范围的工具不分页列表，与工具选择弹窗共享目录一致 */
  getAllSharedTool?: (query?: Dict<unknown>) => Promise<ToolItem[]>
  /** 当前范围自有知识库的不分页列表 */
  getAllKnowledge?: () => Promise<KnowledgeItem[]>
  /** 共享给当前范围的知识库不分页列表 */
  getAllSharedKnowledge?: () => Promise<KnowledgeItem[]>
  getToolById?: (toolId: string) => Promise<ToolItem>
  getLatestKnowledgeAction?: (knowledgeId: string) => Promise<KnowledgeWorkflowAction | null>
  postPromptGenerate: (modelId: string, payload: PromptGeneratePayload) => Promise<Response>
  postChatCompletion?: (modelId: string, payload: ChatCompletionPayload, signal?: AbortSignal) => Promise<Response>
}

// 查询默认走缓存，通过 store.force.xxx() 强制刷新；生成请求始终直接转发。
export type WorkflowStoreApi = {
  /** 应用详情；当前范围不支持时返回空对象 */
  getApplicationDetail: (applicationId: string) => Promise<ApplicationDetail>
  getModelListWithShared: (query?: Dict<unknown>) => Promise<ModelItem[]>
  getProviderList: () => Promise<ModelProviderItem[]>
  getModelParamsForm: (modelId: string) => Promise<DynamicFormField[]>
  getMcpTools: (resourceType: string, resourceId: string, mcpServers: string) => Promise<McpTool[]>
  getToolListWithShared: (query?: Dict<unknown>) => Promise<ToolItem[]>
  /** 查询当前范围的自有工具，可按文件夹和工具类型筛选。 */
  getAllTool: (query?: Dict<unknown>) => Promise<ToolItem[]>
  /** AI 对话节点可挂载的自有工具（CUSTOM / WORKFLOW / INTERNAL） */
  getToolList: () => Promise<ToolItem[]>
  /** AI 对话节点可挂载的共享工具；当前范围或版本不支持共享时返回空数组 */
  getSharedToolList: () => Promise<ToolItem[]>
  /** AI 对话节点可挂载的自有 Skills */
  getSkillToolList: () => Promise<ToolItem[]>
  /** AI 对话节点可挂载的共享 Skills；当前范围或版本不支持共享时返回空数组 */
  getSharedSkillToolList: () => Promise<ToolItem[]>
  /** 查询已发布智能体，可按文件夹筛选，当前范围不支持查询时返回空数组。 */
  getAllApplication: (folderId?: string) => Promise<ApplicationDetail[]>
  /** 当前范围的自有知识库；不支持查询时返回空数组 */
  getKnowledgeList: () => Promise<KnowledgeItem[]>
  /** 共享给当前范围的知识库；当前范围或版本不支持共享时返回空数组 */
  getSharedKnowledgeList: () => Promise<KnowledgeItem[]>
  getToolById: (toolId: string) => Promise<ToolItem>
  getKnowledgeTags: (knowledgeIds: string[]) => Promise<KnowledgeTagGroup[]>
  /** 知识库工作流最近一次执行（调试或导入）的详情，不缓存；当前范围不支持或没有记录时为 null */
  getLatestKnowledgeAction: (knowledgeId: string) => Promise<KnowledgeWorkflowAction | null>
  postPromptGenerate: (modelId: string, payload: PromptGeneratePayload) => Promise<Response>
  postChatCompletion: (modelId: string, payload: ChatCompletionPayload, signal?: AbortSignal) => Promise<Response>
}

type WorkflowStore = WorkflowStoreApi & { force: WorkflowStoreApi }

const apiModules = import.meta.glob<{ default: ApiModule }>('./api/*/index.ts', { eager: true })

const apiMap = Object.fromEntries(
  Object.entries(apiModules).map(([path, mod]) => {
    const key = path.match(/\.\/api\/(.+)\/index\.ts/)?.[1] ?? ''
    return [key, mod.default]
  }),
) as Record<string, ApiModule>

/** AI 对话节点「工具」分组的工具类型，与工具选择弹窗默认值一致；Skills 单独查询 */
export const NODE_TOOL_TYPES: ToolType[] = [TOOL_TYPE.CUSTOM, TOOL_TYPE.WORKFLOW, TOOL_TYPE.INTERNAL]
const NODE_SKILL_TYPES: ToolType[] = [TOOL_TYPE.SKILL]

const cacheMap = new Map<string, Map<string, unknown>>()
const pendingMap = new Map<string, Map<string, Promise<unknown>>>()

/** 退出画布时清空查询缓存与在途请求记录，保证缓存只在一张画布内复用。 */
export function clearWorkflowStoreCache() {
  cacheMap.forEach((cache) => cache.clear())
  pendingMap.forEach((pending) => pending.clear())
}

export function useWorkflowStore(resourceScope: string): WorkflowStore {
  const api: ApiModule | undefined = apiMap[resourceScope]
  if (!api) {
    throw new Error(`[useWorkflowStore] unknown resourceScope: "${resourceScope}"`)
  }
  const requestApi: ApiModule = api

  const cache = cacheMap.get(resourceScope) ?? new Map<string, unknown>()
  cacheMap.set(resourceScope, cache)

  const pending = pendingMap.get(resourceScope) ?? new Map<string, Promise<unknown>>()
  pendingMap.set(resourceScope, pending)

  // 统一的缓存 + 请求去重逻辑。force 时跳过缓存读取并覆盖缓存,但仍复用在途请求以避免重复触发。
  function withCache<T>(key: string, fetcher: () => Promise<T>, force = false): Promise<T> {
    if (!force && cache.has(key)) return Promise.resolve(cache.get(key) as T)
    if (pending.has(key)) return pending.get(key) as Promise<T>

    // 返回时 pending 中已不是本次请求，说明画布退出时已清空，结果不写回缓存；失败请求不保留，下次调用重新查询。
    const promise: Promise<T> = fetcher().then(
      (data) => {
        if (pending.get(key) !== promise) return data
        cache.set(key, data)
        pending.delete(key)
        return data
      },
      (error: unknown) => {
        if (pending.get(key) === promise) pending.delete(key)
        throw error
      },
    )

    pending.set(key, promise)
    return promise
  }

  // System 资源管理的工具列表按资源所属工作空间查询。
  function buildToolScopeQuery(query?: Dict<unknown>): Dict<unknown> | null | undefined {
    if (resourceScope !== 'system-resource') return query
    const workspaceId = getResourceWorkspaceId()
    return workspaceId ? { ...query, workspace_id: workspaceId } : null
  }

  // 智能体查询范围：Workspace 未指定目录时查全部；System 资源管理按资源所属空间查询，未确定空间时不查询。
  function buildApplicationScopeQuery(folderId?: string): Dict<unknown> | null {
    if (resourceScope === 'workspace') return { folder_id: folderId || FOLDER_ENTRY_ID.ALL }
    if (resourceScope !== 'system-resource') return {}
    const workspaceId = getResourceWorkspaceId()
    return workspaceId ? { workspace_id: workspaceId, ...(folderId && folderId !== workspaceId ? { folder_id: folderId } : {}) } : null
  }

  function getOwnTools(query: Dict<unknown>, force: boolean): Promise<ToolItem[]> {
    const toolQuery = resourceScope === 'workspace' ? { ...query, folder_id: query.folder_id ?? FOLDER_ENTRY_ID.ALL } : buildToolScopeQuery(query)
    if (!requestApi.getAllTool || !toolQuery) return Promise.resolve([])
    return withCache(`tool-all:${JSON.stringify(toolQuery)}`, () => requestApi.getAllTool!(toolQuery), force)
  }

  function getSharedTools(toolTypes: ToolType[], force: boolean): Promise<ToolItem[]> {
    if (!requestApi.getAllSharedTool) return Promise.resolve([])
    const query = { tool_type_list: toolTypes }
    return withCache(`tool-shared:${JSON.stringify(query)}`, () => requestApi.getAllSharedTool!(query), force)
  }

  // 生成一组接口方法;force 为 true 时对应的调用会跳过缓存强制刷新。
  function build(force: boolean): WorkflowStoreApi {
    return {
      // 每次生成都需要独立的响应流，不缓存或复用在途请求。
      postPromptGenerate: requestApi.postPromptGenerate,
      postChatCompletion(modelId: string, payload: ChatCompletionPayload, signal?: AbortSignal): Promise<Response> {
        if (!requestApi.postChatCompletion)
          return Promise.reject(new Error(t('workflow.layout.streamingUnavailableMessage', { scope: resourceScope })))
        return requestApi.postChatCompletion(modelId, payload, signal)
      },
      getApplicationDetail(applicationId: string): Promise<ApplicationDetail> {
        if (!requestApi.getApplicationDetail) return Promise.resolve({} as ApplicationDetail)
        return withCache(`application:${applicationId}`, () => requestApi.getApplicationDetail!(applicationId), force)
      },
      getModelListWithShared(query?: Dict<unknown>): Promise<ModelItem[]> {
        if (!requestApi.getModelListWithShared) return Promise.resolve([])
        return withCache(`model:${JSON.stringify(query ?? {})}`, () => requestApi.getModelListWithShared!(query), force)
      },
      getProviderList(): Promise<ModelProviderItem[]> {
        if (!requestApi.getProviderList) return Promise.resolve([])
        return withCache('provider', () => requestApi.getProviderList!(), force)
      },
      getModelParamsForm(modelId: string): Promise<DynamicFormField[]> {
        if (!requestApi.getModelParamsForm) return Promise.resolve([])
        return withCache(`modelParamsForm:${modelId}`, () => requestApi.getModelParamsForm!(modelId), force)
      },
      getMcpTools(resourceType: string, resourceId: string, mcpServers: string): Promise<McpTool[]> {
        if (!requestApi.getMcpTools) return Promise.resolve([])
        return withCache(
          `mcp-tools:${resourceType}:${resourceId}:${mcpServers}`,
          () => requestApi.getMcpTools!(resourceType, resourceId, mcpServers),
          force,
        )
      },
      getToolListWithShared(query?: Dict<unknown>): Promise<ToolItem[]> {
        const toolQuery = buildToolScopeQuery(query)
        if (!requestApi.getToolListWithShared || toolQuery === null) return Promise.resolve([])
        return withCache(`tool-list:${JSON.stringify(toolQuery ?? {})}`, () => requestApi.getToolListWithShared!(toolQuery), force)
      },
      getAllTool(query: Dict<unknown> = {}): Promise<ToolItem[]> {
        return getOwnTools(query, force)
      },
      getToolList(): Promise<ToolItem[]> {
        return getOwnTools({ tool_type_list: NODE_TOOL_TYPES }, force)
      },
      getSharedToolList(): Promise<ToolItem[]> {
        return getSharedTools(NODE_TOOL_TYPES, force)
      },
      getSkillToolList(): Promise<ToolItem[]> {
        return getOwnTools({ tool_type_list: NODE_SKILL_TYPES }, force)
      },
      getSharedSkillToolList(): Promise<ToolItem[]> {
        return getSharedTools(NODE_SKILL_TYPES, force)
      },
      getAllApplication(folderId?: string): Promise<ApplicationDetail[]> {
        if (!requestApi.getAllApplication) return Promise.resolve([])
        const scopeQuery = buildApplicationScopeQuery(folderId)
        if (!scopeQuery) return Promise.resolve([])
        const query = { ...scopeQuery, publish_status: 'published' }
        return withCache(`application-list:${JSON.stringify(query)}`, () => requestApi.getAllApplication!(query), force)
      },
      getKnowledgeList(): Promise<KnowledgeItem[]> {
        if (!requestApi.getAllKnowledge) return Promise.resolve([])
        return withCache(`knowledge-all:${getResourceWorkspaceId() ?? ''}`, () => requestApi.getAllKnowledge!(), force)
      },
      getSharedKnowledgeList(): Promise<KnowledgeItem[]> {
        if (!requestApi.getAllSharedKnowledge) return Promise.resolve([])
        return withCache(`knowledge-shared:${getResourceWorkspaceId() ?? ''}`, () => requestApi.getAllSharedKnowledge!(), force)
      },
      getToolById(toolId: string): Promise<ToolItem> {
        if (!requestApi.getToolById) return Promise.resolve({} as ToolItem)
        return withCache(`tool:${toolId}`, () => requestApi.getToolById!(toolId), force)
      },
      getLatestKnowledgeAction(knowledgeId: string): Promise<KnowledgeWorkflowAction | null> {
        return requestApi.getLatestKnowledgeAction ? requestApi.getLatestKnowledgeAction(knowledgeId) : Promise.resolve(null)
      },
      getKnowledgeTags(knowledgeIds: string[]): Promise<KnowledgeTagGroup[]> {
        if (!requestApi.getAllTags) return Promise.resolve([])
        return withCache(`knowledge-tags:${JSON.stringify(knowledgeIds)}`, () => requestApi.getAllTags!(knowledgeIds), force)
      },
    }
  }

  return { ...build(false), force: build(true) }
}
