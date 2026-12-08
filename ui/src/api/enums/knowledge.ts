/** 后端知识库类型。 */
export const KNOWLEDGE_TYPE = { BASE: 0, WEB: 1, LARK: 2, WORKFLOW: 4 } as const

/** 知识库所属范围。 */
export const KNOWLEDGE_SCOPE = { WORKSPACE: 'WORKSPACE', SHARED: 'SHARED' } as const

/** Web 知识库同步方式。 */
export const KNOWLEDGE_SYNC_TYPE = { INCREMENTAL: 'incremental', REPLACE: 'replace', COMPLETE: 'complete' } as const

/** 知识库同步日志状态。 */
export const KNOWLEDGE_SYNC_STATUS = { RUNNING: 'running', SUCCESS: 'success', FAILURE: 'failure', SKIPPED: 'skipped' } as const

/** 知识库分段检索模式。 */
export const KNOWLEDGE_SEARCH_MODE = { EMBEDDING: 'embedding', KEYWORDS: 'keywords', BLEND: 'blend' } as const

/** 召回结果实际命中的向量类型，与来源文档类型无关。 */
export const KNOWLEDGE_HIT_UNIT_TYPE = { TEXT: 'text', IMAGE: 'image' } as const
