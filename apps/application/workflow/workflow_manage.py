# coding=utf-8
"""
@project: MaxKB
@Author：虎虎虎
@file： workflow_manage.py
@date：2026/6/29 10:30
@desc:
"""

from __future__ import annotations

import threading
import time
from typing import List, Dict, Optional, Callable

from application.workflow.common import Workflow, WorkflowType, Node, get_node_parameters
from application.workflow.i_node import INode, Signal
from application.workflow.message.struct.content import Content

from application.workflow.status import Status
from common.utils.prompt_template import render_prompt
from common.utils.thread_pool import release_connection_before_wait, run_db_task

# context 中记录已执行结束节点的保留 key
FINISHED_NODES_KEY = "__finished_nodes__"


class CallBack:
    def __init__(
        self,
        on_next: Callable[[WorkflowManage, Content], None],
        on_complete: Callable[[WorkflowManage, Optional[Exception]], None],
    ):
        self.on_next = on_next
        self.on_complete = on_complete


class WorkflowManage:
    # 工作流节点数据
    context: Dict[Dict[str, any]]
    # 运行的节点
    nodes: List[INode]
    # 是否结束
    done: bool

    def __init__(
        self,
        workflow: Workflow,
        parameters: Dict,
        workflow_type: WorkflowType,
        call_back: CallBack,
        get_start_node: Callable[[Workflow, WorkflowManage], INode],
    ):
        """

        @param workflow:      工作流对象
        @param workflow_type: 工作流类型
        @param parameters:    工作流使用到的其他数据
        """
        self._lock = threading.Lock()
        self.done = False
        # 第一个未被捕获的节点异常,工作流结束时统一回调
        self.error = None
        self.call_back = call_back
        self.workflow = workflow
        self.workflow_type = workflow_type
        self.parameters = parameters
        self.context = {}
        self.nodes = []
        self.node_dict = {}
        self.signal = None
        self.details = {"position": {}, "details": {}}
        self.start_node = get_start_node(workflow, self)
        self.start_time = time.time()

    def run(self):
        """
        工作流执行
        @return: None
        """
        self.nodes.append(self.start_node)
        self.node_dict = {node.node.id: node for node in self.nodes}
        self.mark_node_started(self.start_node.node.id)
        # 调用方即将等待节点输出，节点和回调在各自的线程中取用连接。
        release_connection_before_wait()
        self._run_async(self.start_node)

    def _run(self, node):
        node.run()

    def next_nodes(self, nodes: Optional[List[Node]]):
        """
        继续执行下面的节点
        @param nodes: 执行下面要执行的节点
        @return:
        """
        # FORM 只阻断表单节点自身的下游(表单节点以空锚点结束),其它分支照常执行到结束
        if self.signal == Signal.CANCELLED:
            return
        if nodes is None or len(nodes) == 0:
            return
        with self._lock:
            from application.workflow.nodes import get_node_class

            # 校验是否可执行:判断与登记需在同一把锁内完成,避免多个上游同时结束时 AND 节点被重复派发
            nodes = self.filter_exec_nodes(nodes)

            instances = [
                get_node_class(n.type, self.workflow_type)(n, self, get_node_parameters)
                for n in nodes
                if (n.properties.get("disabled") != True)
            ]
            self.nodes.extend(instances)
            for node in instances:
                self.node_dict[node.node.id] = node
                self.mark_node_started(node.node.id)
        for inst in instances:
            self._run_async(inst)

    def _finished_nodes(self) -> Dict[str, str]:
        """
        已执行结束的节点 {node_id: status}。存放在 context 中,随 context 持久化,
        表单提交续跑时由 from_context 一并恢复,AND 汇聚节点据此识别上一轮已跑完的上游节点。
        """
        return self.context.setdefault(FINISHED_NODES_KEY, {})

    def mark_node_started(self, node_id):
        """节点(重新)开始执行:清掉上一次的结束记录"""
        self._finished_nodes().pop(node_id, None)

    def mark_node_finished(self, node_id, status: Status):
        """节点执行结束(表单等待提交不算结束)"""
        self._finished_nodes()[node_id] = status.value

    def filter_exec_nodes(self, nodes: List[Node]):
        """
        过滤可执行节点:AND 汇聚节点需等所有上游节点都执行结束(含表单续跑前上一轮已结束的节点),
        且本轮只派发一次。需在 self._lock 内调用。
        """
        finished_nodes = self._finished_nodes()
        return [
            n
            for n in nodes
            if n.properties.get("condition") != "AND"
            or (n.id not in self.node_dict and all(up.id in finished_nodes for up in self.workflow.get_up_nodes(n.id)))
        ]

    def assertion_end(self, error=None):
        with self._lock:
            if error and self.error is None:
                self.error = error
            if self.done:
                return
            if not self.is_end():
                return
            self.done = True  # 锁内抢占,保证只有一个线程能往下走
        self.end(self.error)  # 回调放到锁外,避免回调里再触碰本 manage 造成重入/死锁

    def is_end(self):
        """
        工作流是否执行结束
        @return: 是否执行结束
        """
        unfinished = {Status.BEFORE_RUNNING, Status.RUNNING}
        return not any(node.status in unfinished for node in self.nodes)

    def write_context(self, node_id, key, value, append=False):
        """
        写入上下文
        @param node_id: 节点id
        @param key:     数据key
        @param value:   数据value
        @param append:  是否追加
        @return: None
        """
        node_context = self.context.setdefault(node_id, {})
        if append and key in node_context:
            node_context[key] += value
        else:
            node_context[key] = value

    def get_context(self, node_id, key):
        """
        获取节点上下文的指定key的内容
        @param node_id:  节点id
        @param key:      key
        @return: 数据
        """
        node_context = self.context.get(node_id)
        if node_context is None:
            return None
        return node_context.get(key)

    def _run_async(self, node):
        t = threading.Thread(target=run_db_task, args=(self._run, node))
        t.start()
        return t

    def invoke(self):
        """
        非流式响应
        @return: 没个节点的 块数据
        """
        self.run()

    def write(self, message: Content):
        """
        写入数据
        @param message: 节点输出内容
        @return: None
        """
        self.call_back.on_next(self, message)

    def end(self, error=None):
        """
        工作流输出结束的时候调用
        @return: None
        """
        self.call_back.on_complete(self, error)

    def get_parameters(self):
        """
        获取工作流的参数信息
        @return: 工作流参数信息
        """
        return self.parameters

    def get_details(self, position: Dict = None, old_details=None):
        """
        获取所有节点的运行详情
        @param position: 位置信息，用于表单节点等需要断点续跑的场景
        @param old_details: 旧的详情数据，用于表单节点等断点续跑场景
        @return: 包含position和details的字典
        """
        details_result = []
        position_index = 0
        if old_details and position:
            for index, value in enumerate(old_details):
                details_result.append(value)
                if position.get("id") == value.get("node_id"):
                    position_index = index
        for index, node in enumerate(self.nodes):
            if position is not None and node.node.id == position.get("id") and index == 0:
                details = node.get_details(
                    index + position_index, position=position, old_details=old_details[position_index]
                )
                details_result[position_index] = details
            else:
                details = node.get_details(index + position_index)
                details_result.append(details)
        return details_result

    def get_usage(self):
        """
        汇总本工作流已运行节点的 token 用量(节点把 token 写在自己的 data 里)
        @return: {"prompt_tokens": int, "completion_tokens": int}
        """
        prompt_tokens = sum((node.data.get("message_tokens") or 0) for node in self.nodes)
        completion_tokens = sum((node.data.get("answer_tokens") or 0) for node in self.nodes)
        return {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens}

    def generate_prompt(self, prompt):
        """
        处理提示词
        @param prompt: 提示词
        @return: 处理后的提示词
        """
        input_template = self.reset_prompt(prompt)
        return render_prompt(input_template, self.get_merged_context())

    def reset_prompt(self, prompt):
        """
        把提示词里的变量引用替换成对 context 的取值表达式
        @param prompt: 提示词
        @return: 替换后的模板
        """
        return self.workflow.reset_prompt(prompt)

    def get_merged_context(self):
        """
        获取当前工作流可见的全部上下文;子工作流(循环体)会把祖先工作流的上下文合并进来
        @return: 上下文
        """
        return self.context

    def get_reference_field(self, node_id, fields):
        """
        获取引用字段
        @param node_id: 节点id
        @param fields:   字段
        @return: 引用数据
        """
        node_context = self.context.get(node_id)
        if node_context is None:
            return None
        obj = node_context
        for field in fields:
            if isinstance(obj, dict):
                obj = obj.get(field)
            else:
                return None
        return obj

    @classmethod
    def from_context(cls, get_context, workflow, parameters, workflow_type, call_back, get_start_node):
        """
        恢复 WorkflowManage:调用 get_context() 拿到历史 context 并用它重建实例。
        context 从何而来(DB、缓存或其它)由调用方通过 get_context 决定,引擎不关心其业务来源;
        get_context 返回空或抛异常则返回 None,调用方可据此回退为全新执行。
        """
        try:
            context = get_context()
            if not context:
                return None
            instance = cls(
                workflow=workflow,
                parameters=parameters,
                workflow_type=workflow_type,
                call_back=call_back,
                get_start_node=get_start_node,
            )
            # 恢复全局 context
            instance.context = context
            return instance
        except Exception:
            import traceback

            traceback.print_exc()
            return None

    def cancel(self):
        with self._lock:
            if self.signal == Signal.CANCELLED:
                return
            self.signal = Signal.CANCELLED
            nodes = list(self.nodes)
        for node in nodes:
            node.cancel()
