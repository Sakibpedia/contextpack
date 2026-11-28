import json
import tempfile
import unittest
from pathlib import Path

from agentkit import (
    Agent,
    GuardrailError,
    Memory,
    OfflineProvider,
    Tool,
    ToolRegistry,
)
from agentkit.cli import _safe_calc, demo_tools
from agentkit.engine import AgentResult


def double(value: str) -> int:
    return int(value) * 2


class AgentKitTests(unittest.TestCase):
    def setUp(self):
        self.registry = ToolRegistry()

    def test_registry_registers_and_describes(self):
        self.registry.register(Tool("double", "Double a number", double, {"value": "integer"}))
        self.assertIn("double(value)", self.registry.describe())

    def test_invalid_tool_name_rejected(self):
        with self.assertRaises(ValueError):
            self.registry.register(Tool("Bad-Name", "x", double))

    def test_tool_parses_arguments(self):
        tool = Tool("double", "x", double, {"value": "n"})
        self.assertEqual(tool.parse_args("value=21"), {"value": "21"})

    def test_tool_rejects_missing_and_unknown_arguments(self):
        tool = Tool("double", "x", double, {"value": "n"})
        self.assertFalse(tool.invoke("").ok)
        self.assertFalse(tool.invoke("wrong=1").ok)

    def test_tool_failure_is_a_result_not_an_exception(self):
        tool = Tool("double", "x", double, {"value": "n"})
        result = tool.invoke("value=abc")
        self.assertFalse(result.ok)
        self.assertIn("ValueError", result.value)

    def test_registry_executes(self):
        self.registry.register(Tool("double", "x", double, {"value": "n"}))
        result = self.registry.execute("double", "value=6")
        self.assertTrue(result.ok)
        self.assertEqual(result.value, "12")
        self.assertEqual(self.registry.calls, 1)

    def test_unknown_tool_blocked(self):
        with self.assertRaises(GuardrailError):
            self.registry.execute("nope")

    def test_denied_tool_blocked(self):
        self.registry.register(Tool("double", "x", double, {"value": "n"}))
        self.registry.deny("double")
        with self.assertRaises(GuardrailError):
            self.registry.execute("double", "value=1")

    def test_destructive_tool_blocked_by_default(self):
        self.registry.register(Tool("wipe", "x", lambda: "gone", {}, destructive=True))
        with self.assertRaises(GuardrailError):
            self.registry.execute("wipe")

    def test_destructive_tool_allowed_when_enabled(self):
        registry = ToolRegistry(allow_destructive=True)
        registry.register(Tool("wipe", "x", lambda: "gone", {}, destructive=True))
        self.assertTrue(registry.execute("wipe").ok)

    def test_registry_serialization(self):
        self.registry.register(Tool("double", "x", double, {"value": "n"}))
        self.assertEqual(json.loads(json.dumps(self.registry.to_dict()))["tools"][0]["name"], "double")

    def test_safe_calculator(self):
        self.assertEqual(_safe_calc("6*7"), 42)
        self.assertEqual(_safe_calc("-3 + 5"), 2)
        with self.assertRaises(ValueError):
            _safe_calc("__import__('os')")

    def test_memory_episodes_and_facts(self):
        memory = Memory()
        memory.remember("step 1")
        memory.learn("answer", "42")
        self.assertIn("step 1", memory.recall())
        self.assertIn("answer=42", memory.recall())

    def test_memory_capacity(self):
        memory = Memory(capacity=2)
        for i in range(5):
            memory.remember(f"event {i}")
        self.assertEqual(len(memory.episodes), 2)

    def test_memory_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "memory.json"
            memory = Memory()
            memory.remember("saved")
            memory.learn("k", "v")
            memory.save(path)
            restored = Memory.load(path)
            self.assertEqual(restored.episodes, ["saved"])
            self.assertEqual(restored.facts, {"k": "v"})

    def test_agent_runs_scripted_plan(self):
        provider = OfflineProvider([
            "ACT: double(value=21)",
            "FINISH: The answer is 42.",
        ])
        registry = ToolRegistry()
        registry.register(Tool("double", "x", double, {"value": "n"}))
        result = Agent("double 21", provider, registry).run()
        self.assertIsInstance(result, AgentResult)
        self.assertTrue(result.success)
        self.assertEqual(result.answer, "The answer is 42.")
        self.assertEqual(result.tool_calls, 1)
        self.assertEqual(len(result.trace), 2)

    def test_agent_guardrail_is_recorded_not_fatal(self):
        provider = OfflineProvider([
            "ACT: wipe()",
            "FINISH: Done.",
        ])
        registry = ToolRegistry()
        registry.register(Tool("wipe", "x", lambda: "gone", {}, destructive=True))
        result = Agent("test", provider, registry).run()
        self.assertTrue(result.success)
        self.assertIn("blocked", result.trace[0].result)

    def test_agent_stops_at_step_budget(self):
        provider = OfflineProvider(["ACT: double(value=1)"] * 10)
        registry = ToolRegistry()
        registry.register(Tool("double", "x", double, {"value": "n"}))
        result = Agent("loop", provider, registry, max_steps=2).run()
        self.assertFalse(result.success)
        self.assertEqual(result.steps, 2)
        self.assertIn("step budget", result.reason)

    def test_agent_stops_at_tool_budget(self):
        provider = OfflineProvider(["ACT: double(value=1)"] * 10)
        registry = ToolRegistry()
        registry.register(Tool("double", "x", double, {"value": "n"}))
        result = Agent("loop", provider, registry, max_steps=5, max_tool_calls=1).run()
        self.assertIn("budget exhausted", " ".join(step.result for step in result.trace))

    def test_agent_invalid_action_reports_reason(self):
        result = Agent("x", OfflineProvider(["thinking out loud"]), ToolRegistry()).run()
        self.assertFalse(result.success)
        self.assertIn("valid action", result.reason)

    def test_agent_result_serialization(self):
        result = Agent("x", OfflineProvider(["FINISH: ok"]), ToolRegistry()).run()
        data = json.loads(json.dumps(result.to_dict()))
        self.assertEqual(data["answer"], "ok")

    def test_demo_cli(self):
        from unittest.mock import patch

        with patch("sys.stdout") as out:
            from agentkit.cli import main

            self.assertEqual(main(["Calculate 6 times 7"]), 0)
        self.assertTrue(out.write.called)


if __name__ == "__main__":
    unittest.main()
