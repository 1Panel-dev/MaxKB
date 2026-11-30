<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, useTemplateRef, watch } from 'vue'
import { reaction } from '@logicflow/core'
import { useFormItem } from 'element-plus'
import { useI18n } from 'vue-i18n'
import type { WorkflowNodeModel } from '@/workflow-canvas/core/workflow-node'
import type { WorkflowNodeField } from '@/workflow-canvas/types'
import type { BaseNodeModel } from '@logicflow/core'
import type { CascaderInstance } from 'element-plus'
import { createAnchorGuard, handleNodeWheel } from '@/workflow-canvas/core/utils'
import { iconComponent } from '../../icons/utils'
import { getNodeReferenceError, getNodeReferenceOptions } from './node-reference'

defineOptions({ name: 'WorkflowNodeCascader', inheritAttrs: false })

const { t } = useI18n({ useScope: 'global' })

const props = withDefaults(defineProps<{ global?: boolean; modelValue: string[]; nodeModel: BaseNodeModel; validateEvent?: boolean }>(), {
  global: false,
  validateEvent: true,
})

const emit = defineEmits<{ 'update:modelValue': [value: string[]] }>()
const { formItem } = useFormItem()

const options = ref<WorkflowNodeField[]>([])
const cascaderRootRef = useTemplateRef<HTMLElement>('cascaderRootRef')
const cascaderRef = useTemplateRef<CascaderInstance>('cascaderRef')
const nodeModel = computed(() => props.nodeModel as WorkflowNodeModel)

const selectedValue = computed({
  get: () => props.modelValue ?? [],
  set: (value: string[] | null | undefined) => emit('update:modelValue', value ?? []),
})

// 节点可能整体替换表单数据，等待新值传回表单与引用校验器后再校验。
async function validateFormItem(trigger: 'change' | 'blur') {
  if (!props.validateEvent || !formItem) return
  await nextTick()
  await formItem.validate(trigger).catch(() => undefined)
}
const selectedNodeField = computed(() => {
  const [nodeValue, fieldValue] = selectedValue.value ?? []
  if (!nodeValue || !fieldValue) return undefined

  const fieldGroup = options.value.find((field) => field.value === nodeValue)
  return fieldGroup?.children?.some((field) => field.value === fieldValue) ? fieldGroup : undefined
})

function refreshOptions(visible = true) {
  if (visible) options.value = getNodeReferenceOptions(nodeModel.value, props.global)
}

// 捕获外部点击，避免节点容器的 mousedown.stop 阻断原生关闭逻辑。
function handleOutsidePointerDown(event: PointerEvent) {
  const root = cascaderRootRef.value
  if (!root || event.composedPath().includes(root)) return
  cascaderRef.value?.togglePopperVisible(false)
}

// 下拉展开期间监听外部点击并隐藏 SVG 锚点，关闭或卸载时清理。
const anchorGuard = createAnchorGuard(props.nodeModel)
function handleVisibleChange(visible: boolean) {
  anchorGuard.setOverlayVisible('cascader', visible)
  refreshOptions(visible)
  if (visible) {
    document.addEventListener('pointerdown', handleOutsidePointerDown, true)
  } else {
    document.removeEventListener('pointerdown', handleOutsidePointerDown, true)
  }
}

function validate() {
  const error = getNodeReferenceError(nodeModel.value, selectedValue.value, props.global)
  if (error === 'missingMessage') selectedValue.value = []
  if (error) return Promise.reject(t(`workflow.referenceVariable.${error}`))
  return Promise.resolve()
}

// 用 LogicFlow 的响应式状态跟踪上游字段，避免 Vue 监听遍历时写入的节点缓存。
watch(
  [nodeModel, () => props.global],
  ([model, global], _previous, onCleanup) => {
    onCleanup(
      reaction(
        () => getNodeReferenceOptions(model, global),
        (fields) => (options.value = fields),
        { fireImmediately: true, scheduler: (run) => void nextTick(run) },
      ),
    )
  },
  { immediate: true },
)
onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', handleOutsidePointerDown, true)
  anchorGuard.reset()
})
defineExpose({ validate })
</script>

<template>
  <div ref="cascaderRootRef" class="contents">
    <!-- 选择上游变量 -->
    <el-cascader
      ref="cascaderRef"
      v-model="selectedValue"
      v-bind="$attrs"
      :validate-event="false"
      :options="options"
      :teleported="false"
      clearable
      separator="/"
      @visible-change="handleVisibleChange"
      @change="validateFormItem('change')"
      @blur="validateFormItem('blur')"
      @wheel.stop
      fit-input-width
      class="w-full"
    >
      <template v-if="selectedNodeField" #prefix>
        <component :is="iconComponent(`${selectedNodeField.type}-icon`)" :size="20" :item="selectedNodeField" class="small" />
      </template>
      <template #default="{ data }">
        <span class="flex-align-center min-w-0 gap-1" @wheel="handleNodeWheel">
          <component :is="iconComponent(`${data.type}-icon`)" :size="16" :item="data" class="small shrink-0" />
          <span class="truncate" :title="data.label">{{ data.label }}</span>
        </span>
      </template>
    </el-cascader>
  </div>
</template>
