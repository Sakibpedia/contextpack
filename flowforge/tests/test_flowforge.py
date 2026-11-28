import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from flowforge import Edge, Node, Workflow, WorkflowError, evaluate, run
from flowforge.cli import main


def simple_workflow() -> Workflow:
    return Workflow(
        "greeting",
        nodes=[
            Node("start", "start", {"values": {"name": "Sakib"}}),
            Node("make", "transform", {"template": "Hello {name}!", "assign": "message"}),
            Node("end", "end", {"template": "{message}"}),
        ],
        edges=[
            Edge("start", "make"),
            Edge("make", "end"),
        ],
    )


def branching_workflow() -> Workflow:
    return Workflow(
        "gate",
        nodes=[
            Node("start", "start", {"values": {"score": 90}}),
            Node("check", "condition", {"expr": "score >= 80"}),
            Node("pass", "transform", {"template": "passed: {score}", "assign": "result"}),
            Node("fail", "transform", {"template": "failed: {score}", "assign": "result"}),
            Node("end", "end", {"template": "{result}"}),
        ],
        edges=[
            Edge("start", "check"),
            Edge("check", "pass", "true"),
            Edge("check", "fail", "false"),
            Edge("pass", "end"),
            Edge("fail", "end"),
        ],
    )


class FlowForgeTests(unittest.TestCase):
    def test_workflow_serialization(self):
        restored = Workflow.from_dict(json.loads(json.dumps(simple_workflow().to_dict())))
        self.assertEqual(len(restored.nodes), 3)
        self.assertEqual(restored.name, "greeting")

    def test_validation_accepts_simple_workflow(self):
        simple_workflow().validate()

    def test_validation_rejects_duplicate_ids(self):
        workflow = simple_workflow()
        workflow.nodes.append(Node("start", "end"))
        with self.assertRaises(WorkflowError):
            workflow.validate()

    def test_validation_rejects_unknown_node_type(self):
        workflow = simple_workflow()
        workflow.nodes[1] = Node("make", "magic")
        with self.assertRaises(WorkflowError):
            workflow.validate()

    def test_validation_rejects_unreachable_nodes(self):
        workflow = simple_workflow()
        workflow.nodes.append(Node("orphan", "end"))
        with self.assertRaises(WorkflowError):
            workflow.validate()

    def test_validation_requires_one_start(self):
        workflow = simple_workflow()
        workflow.nodes.append(Node("start2", "start"))
        with self.assertRaises(WorkflowError):
            workflow.validate()

    def test_validation_rejects_bad_branch_label(self):
        workflow = branching_workflow()
        workflow.edges[1] = Edge("check", "pass", "maybe")
        with self.assertRaises(WorkflowError):
            workflow.validate()

    def test_evaluate_comparisons(self):
        ctx = {"score": 90, "name": "Sakib"}
        self.assertTrue(evaluate("score >= 80", ctx))
        self.assertTrue(evaluate("name == 'Sakib'", ctx))
        self.assertFalse(evaluate("score < 10", ctx))

    def test_evaluate_boolean_logic(self):
        ctx = {"a": True, "b": False}
        self.assertTrue(evaluate("a or b", ctx))
        self.assertFalse(evaluate("a and b", ctx))
        self.assertTrue(evaluate("not b", ctx))

    def test_evaluate_membership_and_lists(self):
        self.assertTrue(evaluate("2 in [1, 2, 3]", {}))
        self.assertFalse(evaluate("9 in [1, 2]", {}))

    def test_evaluate_rejects_calls(self):
        with self.assertRaises(WorkflowError):
            evaluate("__import__('os')", {})

    def test_evaluate_unknown_variable(self):
        with self.assertRaises(WorkflowError):
            evaluate("missing > 1", {})

    def test_run_simple_workflow(self):
        execution = run(simple_workflow())
        self.assertTrue(execution.success)
        self.assertEqual(execution.output, "Hello Sakib!")
        self.assertEqual(execution.steps, 3)
        self.assertEqual(len(execution.events), 4)

    def test_run_branching_workflow(self):
        execution = run(branching_workflow())
        self.assertTrue(execution.success)
        self.assertEqual(execution.output, "passed: 90")
        self.assertIn("pass", [event.node for event in execution.events])
        self.assertNotIn("fail", [event.node for event in execution.events])

    def test_run_false_branch(self):
        workflow = branching_workflow()
        workflow.nodes[0] = Node("start", "start", {"values": {"score": 10}})
        execution = run(workflow)
        self.assertEqual(execution.output, "failed: 10")

    def test_tool_node(self):
        workflow = simple_workflow()
        workflow.nodes.insert(2, Node("shout", "tool", {"name": "upper", "args": {"text": "{message}"}, "assign": "loud"}))
        workflow.nodes[-1] = Node("end", "end", {"template": "{loud}"})
        workflow.edges = [
            Edge("start", "make"),
            Edge("make", "shout"),
            Edge("shout", "end"),
        ]
        execution = run(workflow, {"upper": lambda text: text.upper()})
        self.assertEqual(execution.output, "HELLO SAKIB!")

    def test_unknown_tool_fails_run(self):
        workflow = Workflow(
            "broken",
            nodes=[
                Node("start", "start", {"values": {}}),
                Node("call", "tool", {"name": "missing"}),
                Node("end", "end"),
            ],
            edges=[Edge("start", "call"), Edge("call", "end")],
        )
        execution = run(workflow)
        self.assertFalse(execution.success)
        self.assertIn("Unknown tool", execution.error)

    def test_retry_then_success(self):
        attempts = []

        def flaky(text):
            attempts.append(text)
            if len(attempts) == 1:
                raise ValueError("first call fails")
            return text

        workflow = simple_workflow()
        workflow.nodes.insert(2, Node("call", "tool", {"name": "flaky", "args": {"text": "{message}"}, "assign": "out", "retries": 1}))
        workflow.nodes[-1] = Node("end", "end", {"template": "{out}"})
        workflow.edges = [Edge("start", "make"), Edge("make", "call"), Edge("call", "end")]
        execution = run(workflow, {"flaky": flaky}, sleep=lambda _: None)
        self.assertTrue(execution.success)
        self.assertEqual(len(attempts), 2)
        self.assertTrue(any(event.status == "retry" for event in execution.events))

    def test_step_budget_halts_long_workflow(self):
        workflow = Workflow(
            "long",
            nodes=[
                Node("start", "start", {"values": {}}),
                Node("a", "transform", {"template": "x", "assign": "v"}),
                Node("b", "transform", {"template": "y", "assign": "v"}),
                Node("end", "end"),
            ],
            edges=[Edge("start", "a"), Edge("a", "b"), Edge("b", "end")],
            max_steps=2,
        )
        execution = run(workflow)
        self.assertFalse(execution.success)
        self.assertIn("budget", execution.error)

    def test_execution_serialization(self):
        data = json.loads(json.dumps(run(simple_workflow()).to_dict()))
        self.assertTrue(data["success"])
        self.assertEqual(len(data["events"]), 4)

    def test_cli_validate_run_explain(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "workflow.json"
            path.write_text(json.dumps(simple_workflow().to_dict()), encoding="utf-8")
            with patch("sys.stdout") as out:
                self.assertEqual(main(["validate", str(path)]), 0)
                self.assertEqual(main(["explain", str(path)]), 0)
                self.assertEqual(main(["run", str(path)]), 0)
            self.assertTrue(out.write.called)


if __name__ == "__main__":
    unittest.main()
