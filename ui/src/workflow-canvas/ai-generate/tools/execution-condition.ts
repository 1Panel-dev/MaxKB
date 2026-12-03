import type { JsonSchema } from '../type'
import type { BaseNodeModel } from '@logicflow/core'
import { writeNodeProperties } from './canvas'

/**
 * 节点执行条件（所有 / 任一）：所有可执行节点共用的顶层属性 properties.condition。
 * UI 由 NodeConditionDropdown 维护，AI 生成在 add_node / configure_node 时通过这里写入。
 */

export type ExecutionCondition = 'AND' | 'OR'

export const EXECUTION_CONDITION_SCHEMA: JsonSchema = {
  type: 'string',
  enum: ['AND', 'OR'],
  description: '执行条件：AND=所有上游节点都执行完才执行（所有）；OR=任一上游节点执行完就执行（任一）。单上游默认 AND，仅多路上游汇合时才有意义',
}

/** 解析模型给的执行条件，非法值返回 undefined */
export function parseExecutionCondition(value: unknown): ExecutionCondition | undefined {
  return value === 'AND' || value === 'OR' ? value : undefined
}

/** 把执行条件写回节点顶层属性，经 reactive 代理同步到节点视图 */
export function writeExecutionCondition(node: BaseNodeModel, condition: ExecutionCondition) {
  writeNodeProperties(node, { condition })
}
