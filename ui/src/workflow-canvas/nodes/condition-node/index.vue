<script setup lang="ts">
import { computed, inject, onBeforeUnmount, onMounted, useTemplateRef } from 'vue'
import { cloneDeep } from 'lodash'
import { useI18n } from 'vue-i18n'
import type { BaseNodeModel } from '@logicflow/core'
import type { FormInstance } from 'element-plus'
import type { Directive } from 'vue'
import NodeCascader from '@/workflow-canvas/component/node-cascader/index.vue'
import { compareList } from '@/workflow-canvas/config/constants'
import NodeContainer from '@/workflow-canvas/core/node-container/index.vue'
import { createAnchorGuard, handleNodeWheel } from '@/workflow-canvas/core/utils'
import { randomId } from '@/utils/common'
import { useSortable } from '@/utils/use-sortable'

const { t } = useI18n({ useScope: 'global' })

defineOptions({ name: 'WorkflowConditionNode' })
const getModel = inject('getModel') as () => BaseNodeModel
const model = getModel() as BaseNodeModel & { refreshBranch: () => void }

interface ConditionItem {
  field: string[]
  compare: string
  value: string | number
}
interface BranchItem {
  conditions: ConditionItem[]
  id: string
  type: string
  condition: string
}
interface BranchConditionListItem {
  height: number
  id: string
  index: number
}

// 表单初始化与条件校验。
const valueLessComparisons = new Set(['is_null', 'is_not_null', 'is_true', 'is_not_true'])
const createCondition = (): ConditionItem => ({ field: [], compare: '', value: '' })

if (!model.properties.node_data) {
  model.properties.node_data = {
    branch: [
      { conditions: [createCondition()], id: randomId(), type: 'IF', condition: 'and' },
      { conditions: [], id: randomId(), type: 'ELSE', condition: 'and' },
    ],
  }
}
const initialNodeData = model.properties.node_data as { branch: BranchItem[] }
initialNodeData.branch.slice(0, -1).forEach((branch) => {
  if (!Array.isArray(branch.conditions) || branch.conditions.length === 0) branch.conditions = [createCondition()]
})
const formData = computed(() => model.properties.node_data as { branch: BranchItem[] })
const conditionNodeFormRef = useTemplateRef<FormInstance>('conditionNodeFormRef')
const nodeCascaderRefs = useTemplateRef<InstanceType<typeof NodeCascader>[]>('nodeCascaderRefs')

// 仅排序条件分支，ELSE 保留在独立容器和数据末尾。
const branchListRef = useTemplateRef<HTMLElement>('branchListRef')
const elseBranch = computed(() => formData.value.branch.at(-1))
const sortableBranches = computed({
  get: () => formData.value.branch.slice(0, -1),
  set: (branches: BranchItem[]) => {
    const reorderedBranches = cloneDeep([...branches, ...formData.value.branch.slice(-1)])
    reorderedBranches.slice(0, -1).forEach((branch, index) => {
      branch.type = index === 0 ? 'IF' : `ELSE IF ${index}`
    })
    formData.value.branch = reorderedBranches
    refreshBranchAnchors()
  },
})
useSortable(branchListRef, sortableBranches, () => ({
  disabled: sortableBranches.value.length < 2,
  handle: '.paragraphcondition-branch__handlecontent__handle',
  draggable: '> .condition-branch',
}))

// 新分支插入 ELSE 之前，并保留稳定的锚点 ID。
function addBranch() {
  const branches = cloneDeep(formData.value.branch)
  branches.splice(branches.length - 1, 0, {
    conditions: [createCondition()],
    type: `ELSE IF ${branches.length - 1}`,
    id: randomId(),
    condition: 'and',
  })
  formData.value.branch = branches
  refreshBranchAnchors()
}

function deleteBranch(branchIndex: number) {
  const branches = cloneDeep(formData.value.branch)
  if (branches.length <= 2 || branchIndex >= branches.length - 1) return

  const [deletedBranch] = branches.splice(branchIndex, 1)
  if (!deletedBranch) return

  const anchorId = `${model.id}_${deletedBranch.id}_right`
  const edgeIds = model.outgoing.edges.filter((edge) => edge.sourceAnchorId === anchorId).map((edge) => edge.id)
  if (edgeIds.length > 0) model.graphModel.eventCenter.emit('delete_edge', edgeIds)

  branches.slice(0, -1).forEach((branch, index) => {
    branch.type = index === 0 ? 'IF' : `ELSE IF ${index}`
  })
  formData.value.branch = branches
  refreshBranchAnchors()
}

function changeComparison(condition: ConditionItem) {
  // 无比较值的运算仍按现有节点协议写入占位值。
  if (valueLessComparisons.has(condition.compare)) condition.value = 1
}

// 根据卡片实际高度刷新分支锚点；通过 ID 查找当前顺序，避免删除后沿用旧索引。
function refreshBranchAnchors(branchId?: string, height?: number) {
  const previousBranches = (model.properties.branch_condition_list as BranchConditionListItem[] | undefined) ?? []
  model.properties.branch_condition_list = formData.value.branch.map((branch, index) => ({
    id: branch.id,
    index,
    height: branch.id === branchId && height !== undefined ? height : (previousBranches.find((previous) => previous.id === branch.id)?.height ?? 12),
  }))
  model.refreshBranch()
}

const branchObservers = new Map<HTMLElement, ResizeObserver>()
const vBranchResize: Directive<HTMLElement, string> = {
  mounted(element, { value: branchId }) {
    const observer = new ResizeObserver(() => {
      // 折叠时保留展开高度，避免隐藏卡片把锚点高度覆盖为 0。
      if (element.offsetHeight > 0) refreshBranchAnchors(branchId, element.offsetHeight)
    })
    branchObservers.set(element, observer)
    observer.observe(element)
  },
  unmounted(element) {
    branchObservers.get(element)?.disconnect()
    branchObservers.delete(element)
  },
}

async function validate() {
  return conditionNodeFormRef.value?.validate().catch((error) => Promise.reject({ node: model, errMessage: error }))
}

const anchorGuard = createAnchorGuard(model)
onMounted(() => {
  model.validate = validate
  refreshBranchAnchors()
})
onBeforeUnmount(() => {
  branchObservers.forEach((observer) => observer.disconnect())
  branchObservers.clear()
  anchorGuard.reset()
})
</script>

<template>
  <NodeContainer :node-model="model">
    <el-form
      ref="conditionNodeFormRef"
      :model="formData"
      :validate-on-rule-change="false"
      label-position="top"
      require-asterisk-position="right"
      @submit.prevent
    >
      <div ref="branchListRef">
        <div v-for="(branch, branchIndex) in sortableBranches" :key="branch.id" class="condition-branch mb-2 flex-align-center gap-1">
          <div v-branch-resize="branch.id" class="mk-gray-card group/branch min-w-0 flex-1">
            <div class="paragraphcondition-branch__handlecontent__handle flex-between min-h-6">
              <div class="flex-align-center">
                <!-- 拖拽排序分支 -->
                <el-button v-if="sortableBranches.length > 1" link class="hidden! group-hover/branch:inline-flex!">
                  <MkIcon name="icon_drag_outlined" />
                </el-button>
                <span>{{ branch.type }}</span>
              </div>
              <div v-if="branch.conditions.length > 1" class="flex-align-center gap-2 text-N600">
                <span>{{ t('workflow.condition.match.prefix') }}</span>
                <!-- 选择条件匹配方式 -->
                <el-select
                  v-model="branch.condition"
                  :teleported="false"
                  size="small"
                  class="w-15!"
                  @visible-change="anchorGuard.setOverlayVisible(`${branch.id}:condition`, $event)"
                  @wheel="handleNodeWheel"
                >
                  <el-option :label="t('workflow.condition.match.all')" value="and" />
                  <el-option :label="t('workflow.condition.match.any')" value="or" />
                </el-select>
                <span>{{ t('workflow.condition.match.suffix') }}</span>
              </div>
            </div>

            <div class="mt-2">
              <MkFormList
                v-model="branch.conditions"
                :default-item="createCondition()"
                :first-row-has-label="false"
                :add-text="t('workflow.condition.actions.addCondition')"
              >
                <template #default="{ item: condition, index: conditionIndex }">
                  <el-form-item
                    class="small min-w-0 flex-2"
                    :prop="`branch.${branchIndex}.conditions.${conditionIndex}.field`"
                    :rules="{ type: 'array', required: true, message: t('workflow.variable.selectRequiredMessage'), trigger: 'change' }"
                  >
                    <NodeCascader
                      ref="nodeCascaderRefs"
                      v-model="condition.field"
                      :node-model="model"
                      :placeholder="t('workflow.variable.selectPlaceholder')"
                    />
                  </el-form-item>
                  <el-form-item
                    class="small min-w-0 flex-1"
                    :prop="`branch.${branchIndex}.conditions.${conditionIndex}.compare`"
                    :rules="{ required: true, message: t('common.validation.selectRequired'), trigger: 'change' }"
                  >
                    <el-select
                      v-model="condition.compare"
                      :teleported="false"
                      :placeholder="t('common.placeholders.select')"
                      clearable
                      @change="changeComparison(condition)"
                      @visible-change="anchorGuard.setOverlayVisible(`${branch.id}:${conditionIndex}:compare`, $event)"
                      @wheel="handleNodeWheel"
                    >
                      <el-option v-for="comparison in compareList" :key="comparison.value" :label="comparison.label" :value="comparison.value" />
                    </el-select>
                  </el-form-item>
                  <div class="min-w-0 flex-1">
                    <el-form-item
                      v-if="!valueLessComparisons.has(condition.compare)"
                      :prop="`branch.${branchIndex}.conditions.${conditionIndex}.value`"
                      :rules="{ required: true, message: t('dynamicForm.fields.comparisonValue.requiredMessage'), trigger: 'blur' }"
                      class="small"
                    >
                      <el-input v-model="condition.value" :placeholder="t('dynamicForm.fields.comparisonValue.placeholder')" />
                    </el-form-item>
                  </div>
                </template>
              </MkFormList>
            </div>
          </div>
          <div v-if="formData.branch.length > 2" class="h-6 w-6 shrink-0">
            <!-- 删除分支 -->
            <el-button text class="h-6! w-6! p-0!" @click="deleteBranch(branchIndex)">
              <MkIcon name="icon_delete-trash_outlined" />
            </el-button>
          </div>
        </div>
      </div>
      <div v-if="elseBranch" class="mb-2 flex-align-center gap-1">
        <div :key="elseBranch.id" v-branch-resize="elseBranch.id" class="mk-gray-card min-w-0 flex-1">
          <div class="flex-between min-h-6">
            <span>{{ elseBranch.type }}</span>
          </div>
        </div>
        <div v-if="formData.branch.length > 2" class="h-6 w-6 shrink-0" />
      </div>

      <!-- 添加条件分支 -->
      <el-button link type="primary" @click="addBranch">
        <MkIcon name="icon_add_outlined" />
        <span>{{ t('workflow.condition.actions.addBranch') }}</span>
      </el-button>
    </el-form>
  </NodeContainer>
</template>
