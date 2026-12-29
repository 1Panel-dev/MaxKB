# coding=utf-8
"""
@project: MaxKB
@Author：虎虎虎
@file： loop_node.py
@date：2026/7/2 10:00
@desc:
"""

import time

from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from application.workflow.common import WorkflowType, new_instance
from application.workflow.i_node import INode, Signal
from application.workflow.loop_workflow_manage import LoopWorkFlowManage, get_loop_variable_fields
from application.workflow.message.struct.content import Position
from application.workflow.status import Status
from common.exception.app_exception import AppApiException
from common.utils.logger import maxkb_logger
from maxkb.const import CONFIG

DEFAULT_MAX_LOOP_COUNT = 500
# 本节点自身写入上下文的 key;循环变量也存放在本节点的上下文里,不能与它们重名
LOOP_RESERVED_FIELDS = ("index", "item", "last_context", "error_message", "exception_message")


def _get_loop_variable_fields(loop_body):
    """
    获取循环体声明的循环变量名(声明在循环体的 loop-start-node 上)
    """
    for node in (loop_body or {}).get("nodes") or []:
        if node.get("id") == "loop-start-node":
            return get_loop_variable_fields(node.get("properties"))
    return []


class LoopNodeSerializer(serializers.Serializer):
    loop_type = serializers.CharField(required=True, label=_("loop_type"))
    array = serializers.ListField(required=False, allow_null=True, label=_("array"))
    number = serializers.IntegerField(required=False, allow_null=True, label=_("number"))
    loop_body = serializers.DictField(required=True, label="循环体")

    def is_valid(self, *, raise_exception=False):
        super().is_valid(raise_exception=True)
        loop_type = self.data.get("loop_type")
        if loop_type == "ARRAY":
            array = self.data.get("array")
            if array is None or len(array) == 0:
                message = _("{field}, this field is required.", field="array")
                raise AppApiException(500, message)
        elif loop_type == "NUMBER":
            number = self.data.get("number")
            if number is None:
                message = _("{field}, this field is required.", field="number")
                raise AppApiException(500, message)
        # 循环变量存放在循环节点的上下文里,不能和循环节点自身的字段重名
        for field in _get_loop_variable_fields(self.data.get("loop_body")):
            if field in LOOP_RESERVED_FIELDS:
                raise AppApiException(500, _("Loop variable name is reserved: {field}").format(field=field))


def _generate_loop_number(number, start_index=0):
    return iter([(i, i) for i in range(start_index, number)])


def _generate_loop_array(array, start_index=0):
    # array 是引用字段的运行时值，类型不受 serializer 约束：
    # 字符串会被逐字迭代、dict 迭代 key、数字/None 直接 TypeError 崩节点，
    # 这里统一校验并给出明确报错。
    if not isinstance(array, (list, tuple)):
        raise AppApiException(500, _("Loop node array must be a list, got {type}").format(type=type(array).__name__))
    return iter([(item, i) for i, item in enumerate(array) if i >= start_index])


def get_max_loop_count():
    """
    无限循环的最大执行次数,环境变量 MAXKB_WORKFLOW_LOOP_NODE_MAX_LOOP_COUNT,非法值回退为默认值
    """
    value = CONFIG.get("WORKFLOW_LOOP_NODE_MAX_LOOP_COUNT", DEFAULT_MAX_LOOP_COUNT)
    try:
        count = int(value)
    except (TypeError, ValueError):
        count = 0
    if count <= 0:
        maxkb_logger.warning(
            f"Invalid WORKFLOW_LOOP_NODE_MAX_LOOP_COUNT: {value}, fallback to {DEFAULT_MAX_LOOP_COUNT}"
        )
        return DEFAULT_MAX_LOOP_COUNT
    return count


def _generate_while_loop(number, start_index=0):
    return iter([(i, i) for i in range(start_index, number)])


class LoopNode(INode):
    serializer_class = LoopNodeSerializer
    supported_workflow_type_list = [WorkflowType.APPLICATION, WorkflowType.KNOWLEDGE, WorkflowType.TOOL]
    type = "loop-node"
    _workflow_params = None
    _iterator = None

    def __init__(self, node, workflow_manage, get_node_parameters):
        super().__init__(node, workflow_manage, get_node_parameters)
        self._current_loop_manage = None

    def cancel(self):
        super().cancel()
        manage = self._current_loop_manage
        if manage:
            manage.cancel()

    def _run(self):
        self.execute()

    def execute(self):
        node_params = self.get_parameters()
        workflow_params = self.get_workflow_parameters()

        loop_type = node_params.get("loop_type")
        array = node_params.get("array")
        number = node_params.get("number")
        loop_body = node_params.get("loop_body")

        # 从 position 获取 start_index
        position = workflow_params.get("position") or {}
        start_index = position.get("index") or 0 if position.get("id") == self.node.id else 0

        if loop_type == "ARRAY" and isinstance(array, list) and len(array) >= 2:
            array = self.workflow_manage.get_reference_field(array[0], array[1:])

        self.data["params"] = {"loop_type": loop_type, "array": array, "number": number}

        # 循环变量存放在本节点的上下文里;全新执行(非断点续跑)时清空,保证初始为空
        if position.get("id") != self.node.id:
            node_context = self.workflow_manage.context.setdefault(self.node.id, {})
            for field in _get_loop_variable_fields(loop_body):
                node_context.pop(field, None)

        # 根据 start_index 构建迭代器
        if loop_type == "ARRAY":
            iterator = _generate_loop_array(array, start_index=start_index)
        elif loop_type == "LOOP":
            # 无限循环以 MAXKB_WORKFLOW_LOOP_NODE_MAX_LOOP_COUNT 作为上限(默认 500)
            iterator = _generate_while_loop(get_max_loop_count(), start_index=start_index)
        else:
            iterator = _generate_loop_number(number, start_index=start_index)
        self._workflow_params = workflow_params
        self.data["loop_body"] = loop_body
        self._iterator = iterator

        self._run_next()

    def _run_next(self):
        if self.status == Status.CANCELLED or self.workflow_manage.signal == Signal.CANCELLED:
            self.complete(Status.CANCELLED)
            return
        try:
            item, index = next(self._iterator)
        except StopIteration:
            self.data["run_time"] = time.time() - self.data.get("start_time", time.time())
            self.complete(Status.SUCCESS)
            return
        workflow = new_instance(self.data["loop_body"], self.get_workflow_type())

        chunk_list = []

        def on_next(wf_manage, content):
            chunk_list.append(content)
            content.position = Position(self.get_node_id(), index, content.position)
            self.write(content)

        def on_complete(wf_manage, error):
            self._current_loop_manage = None
            loop_details_list = self.data.setdefault("loop_details_list", [])
            loop_details_list.append(wf_manage.get_details())
            usage = wf_manage.get_usage()
            self.data["message_tokens"] = (self.data.get("message_tokens") or 0) + usage["prompt_tokens"]
            self.data["answer_tokens"] = (self.data.get("answer_tokens") or 0) + usage["completion_tokens"]
            self.write_context("index", index)
            self.write_context("item", item)
            last_context = self.workflow_manage.get_context(self.node.id, "last_context")
            if last_context:
                self.write_context("last_context", {**last_context, **wf_manage.context})
            else:
                self.write_context("last_context", wf_manage.context)

            if wf_manage.signal == Signal.CANCELLED:
                self.complete(Status.CANCELLED)
                return

            if wf_manage.signal == Signal.BREAK:
                self.data["run_time"] = time.time() - self.data.get("start_time", time.time())
                self.complete(Status.SUCCESS)
                return

            # 循环体命中表单：向上传播中断，暂停父工作流，等用户提交后按 position 恢复到本轮
            if wf_manage.signal == Signal.FORM:
                self.data["run_time"] = time.time() - self.data.get("start_time", time.time())
                self.complete(Status.SUCCESS, signal=Signal.FORM)
                return

            if wf_manage.signal == Signal.CONTINUE:
                self._run_next()
                return

            if error:
                self.write_context("error_message", str(error))
                self.complete(Status.FAIL, error=error)
                return

            self._run_next()

        from application.workflow.workflow_manage import CallBack
        from application.workflow.nodes import get_node_class

        call_back = CallBack(on_next, on_complete)

        loop_start_class = get_node_class("loop-start-node", self.get_workflow_type())

        # 获取 position，当前 index 和 position.index 一致时传入 children
        position = self._workflow_params.get("position") or {}
        child_position = None
        if position.get("id") == self.node.id and position.get("index") == index:
            child_position = position.get("children")

        def get_start_node_fn(wf, wf_manage):
            # 如果有 child_position，从指定节点开始
            if child_position and child_position.get("id"):
                node_id = child_position.get("id")
                node = wf.get_node(node_id)
                if node:
                    node_class = get_node_class(node.type, self.get_workflow_type())
                    return node_class(node, wf_manage, lambda n: n.properties.get("node_data", {}))

            # 默认从 loop-start-node 开始
            start_node = wf.get_node("loop-start-node")
            return loop_start_class(start_node, wf_manage, lambda n: n.properties.get("node_data", {}))

        def get_context():
            last_context = self.workflow_manage.get_context(self.node.id, "last_context") or {}
            if not child_position:
                # 新一轮迭代:上一轮的节点结束记录不能带入,否则循环体内的 AND 节点会被提前放行
                from application.workflow.workflow_manage import FINISHED_NODES_KEY

                last_context = {k: v for k, v in last_context.items() if k != FINISHED_NODES_KEY}
            return last_context

        # 构建子工作流参数，第一次迭代传入 child_position
        loop_workflow_params = dict(self._workflow_params)
        if child_position:
            loop_workflow_params["position"] = child_position
        else:
            loop_workflow_params.pop("position", None)
        loop_workflow_params["index"] = index
        loop_workflow_params["item"] = item
        loop_manage = LoopWorkFlowManage.from_context(
            workflow=workflow,
            parameters=loop_workflow_params,
            workflow_type=self.get_workflow_type(),
            call_back=call_back,
            get_start_node=get_start_node_fn,
            parent_workflow_manage=self.workflow_manage,
            loop_node_id=self.node.id,
            get_context=get_context,
        )
        if loop_manage:
            self._current_loop_manage = loop_manage
        # 实例已创建但尚未 run():若取消发生在这期间,这一轮不再启动
        if self.status == Status.CANCELLED or self.workflow_manage.signal == Signal.CANCELLED:
            self.complete(Status.CANCELLED)
            return
        loop_manage.run()

    def get_details(self, index: int = 0, position: dict = None, old_details: dict = None, **kwargs):
        details = super().get_details(index, position, old_details, **kwargs)
        details.update(
            {
                "params": self.data.get("params"),
                "current_item": self.get_context("item"),
                "current_index": self.get_context("index"),
                "message_tokens": self.data.get("message_tokens"),
                "answer_tokens": self.data.get("answer_tokens"),
            }
        )
        loop_details = []
        position_index = 0
        loop_position_index = 0
        if old_details and position:
            for index, item in enumerate(old_details.get("children") or []):
                loop_position_index = index
                loop_details.append(item)
            current_details = loop_details[loop_position_index]
            for index, value in enumerate(current_details):
                if position.get("children").get("id") == value.get("node_id"):
                    position_index = index

        for index, _loop_details in enumerate(self.data.get("loop_details_list") or []):
            if position and index == 0:
                for inner_index, item in enumerate(_loop_details):
                    if position is not None and inner_index == 0 and index == 0:
                        loop_details[loop_position_index][position_index] = item
                    else:
                        _child = []
                        if len(loop_details) > loop_position_index:
                            _child = loop_details[loop_position_index]
                        else:
                            loop_details.insert(loop_position_index, _child)
                        _child.append(item)
            else:
                loop_details.append(_loop_details)

        details["children"] = loop_details
        return details
