import { toRaw } from 'vue'
import type { WorkflowNodeModel } from '@/workflow-canvas/core/workflow-node'
import type { FormItemRule } from 'element-plus'
import { t } from '@/locales'

export function getNodeReferenceOptions(model: WorkflowNodeModel, global = false) {
  const fieldGroups = toRaw(model).getUpNodeFieldList(false, false)
  return fieldGroups.filter(({ value, children }) => children?.length && (!global || ['global', 'chat', 'output', 'loop'].includes(value)))
}

export function getNodeReferenceError(model: WorkflowNodeModel, reference: string[], global = false) {
  if (reference.length === 0) return 'requiredMessage'
  if (reference.length < 2) return 'invalidMessage'

  const [nodeId, fieldValue] = reference
  const fieldGroup = getNodeReferenceOptions(model, global).find(({ value }) => value === nodeId)
  if (!fieldGroup?.children?.some(({ value }) => value === fieldValue)) return 'missingMessage'
}

export function getRequiredReferenceRules(model: WorkflowNodeModel): FormItemRule[] {
  const message = t('common.validation.selectRequired')
  const trigger = ['change', 'blur']
  return [
    { type: 'array', required: true, message, trigger },
    {
      trigger,
      validator: (_rule, reference: string[]) => (getNodeReferenceError(model, reference) ? new Error(message) : true),
    },
  ]
}
