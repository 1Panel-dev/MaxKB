import threading
import time
from unittest.mock import patch

from django.test import SimpleTestCase

import application.workflow.nodes as workflow_nodes
from application.workflow.common import WorkflowType, new_instance
from application.workflow.i_node import INode, Signal
from application.workflow.status import Status
from application.workflow.workflow_manage import FINISHED_NODES_KEY, CallBack, WorkflowManage


class _OkNode(INode):
    type = "test-ok-node"

    def execute(self):
        pass


class _SlowNode(INode):
    type = "test-slow-node"

    def execute(self):
        time.sleep(0.3)


class _PauseNode(INode):
    """模拟表单节点:未提交时以 FORM 信号暂停,提交后正常结束"""

    type = "test-pause-node"

    def _run(self):
        if self.workflow_manage.get_parameters().get("submitted"):
            self.complete(Status.SUCCESS)
        else:
            self.complete(Status.SUCCESS, signal=Signal.FORM)


class _BarrierNode(INode):
    """多个上游在同一时刻结束,制造 AND 判断的并发"""

    type = "test-barrier-node"
    barrier = None

    def execute(self):
        _BarrierNode.barrier.wait(5)


class _RecordNode(INode):
    type = "test-record-node"
    executed = []

    def execute(self):
        _RecordNode.executed.append(self.node.id)


_TEST_NODES = {cls.type: cls for cls in (_OkNode, _SlowNode, _PauseNode, _BarrierNode, _RecordNode)}
_real_get_node_class = workflow_nodes.get_node_class


def _get_node_class(node_type, workflow_type):
    return _TEST_NODES.get(node_type) or _real_get_node_class(node_type, workflow_type)


def _node(node_id, node_type, **properties):
    return {
        "id": node_id,
        "type": node_type,
        "x": 0,
        "y": 0,
        "properties": {"stepName": node_id, "node_data": {}, **properties},
    }


def _edge(source, target):
    return {
        "id": f"{source}-{target}",
        "type": "app-edge",
        "sourceNodeId": source,
        "targetNodeId": target,
        "sourceAnchorId": f"{source}_right",
        "targetAnchorId": f"{target}_left",
    }


def _run(flow, start_node_id, parameters=None, context=None):
    workflow = new_instance(flow)
    finished = threading.Event()

    def get_start_node(wf, manage):
        node = wf.get_node(start_node_id)
        return _get_node_class(node.type, WorkflowType.APPLICATION)(
            node, manage, lambda n: n.properties.get("node_data", {})
        )

    call_back = CallBack(lambda *_: None, lambda *_: finished.set())
    with patch.object(workflow_nodes, "get_node_class", _get_node_class):
        if context is None:
            manage = WorkflowManage(workflow, parameters or {}, WorkflowType.APPLICATION, call_back, get_start_node)
        else:
            manage = WorkflowManage.from_context(
                lambda: context, workflow, parameters or {}, WorkflowType.APPLICATION, call_back, get_start_node
            )
        manage.run()
        assert finished.wait(10), "workflow did not finish"
    return manage


class AndConditionTests(SimpleTestCase):
    def setUp(self):
        _RecordNode.executed = []

    def _flow(self, slow_type=_SlowNode.type):
        # start -> slow ─┐
        #       -> form ─┴─(AND)-> join
        nodes = [
            _node("start", _OkNode.type),
            _node("slow", slow_type),
            _node("form", _PauseNode.type),
            _node("join", _RecordNode.type, condition="AND"),
        ]
        edges = [_edge("start", "slow"), _edge("start", "form"), _edge("slow", "join"), _edge("form", "join")]
        return {"nodes": nodes, "edges": edges}

    def test_and_waits_for_unsubmitted_form(self):
        manage = _run(self._flow(), "start")

        self.assertEqual(_RecordNode.executed, [])
        self.assertNotIn("form", manage.context[FINISHED_NODES_KEY])
        self.assertIn("slow", manage.context[FINISHED_NODES_KEY])

    def test_and_runs_after_form_resume_using_previous_run_status(self):
        first = _run(self._flow(), "start")
        self.assertEqual(_RecordNode.executed, [])

        # 续跑只从表单节点开始,slow 不在本轮 node_dict 中,需靠 context 中的历史结束记录
        second = _run(self._flow(), "form", parameters={"submitted": True}, context=first.context)

        self.assertEqual(_RecordNode.executed, ["join"])
        self.assertNotIn("slow", second.node_dict)
        self.assertIn("join", second.context[FINISHED_NODES_KEY])

    def test_and_runs_once_when_all_upstream_finish_in_one_run(self):
        _run(self._flow(slow_type=_OkNode.type), "start", parameters={"submitted": True})

        self.assertEqual(_RecordNode.executed, ["join"])

    def test_and_runs_once_when_upstreams_finish_concurrently(self):
        ups = [f"up{i}" for i in range(4)]
        flow = {
            "nodes": [
                _node("start", _OkNode.type),
                *[_node(up, _BarrierNode.type) for up in ups],
                _node("join", _RecordNode.type, condition="AND"),
            ],
            "edges": [*[_edge("start", up) for up in ups], *[_edge(up, "join") for up in ups]],
        }
        for _ in range(20):
            _RecordNode.executed = []
            _BarrierNode.barrier = threading.Barrier(len(ups))
            _run(flow, "start")
            self.assertEqual(_RecordNode.executed, ["join"])

    def test_and_is_not_dispatched_again_in_the_same_run(self):
        manage = _run(self._flow(slow_type=_OkNode.type), "start", parameters={"submitted": True})
        join = manage.workflow.get_node("join")

        with patch.object(workflow_nodes, "get_node_class", _get_node_class):
            manage.next_nodes([join])

        self.assertEqual([n.node.id for n in manage.nodes].count("join"), 1)
