"""Run the offline agent demo programmatically."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agentkit import Agent, Memory, OfflineProvider, Tool, ToolRegistry

tools = ToolRegistry()
tools.register(
    Tool("double", "Double an integer", lambda value: int(value) * 2, {"value": "integer"})
)
tools.register(Tool("note", "Save a note", lambda text: f"noted: {text}", {"text": "text"}))
tools.deny("note")

provider = OfflineProvider([
    "I will double the input. ACT: double(value=21)",
    "I should not use the denied tool. ACT: note(text=hello)",
    "FINISH: The doubled value is 42.",
])
memory = Memory()

result = Agent("Double 21", provider, tools, max_steps=5, memory=memory).run()
for step in result.trace:
    print(f"{step.step}. {step.action} -> {step.result}")
print("Answer:", result.answer)
print("Memory:", memory.to_dict())
