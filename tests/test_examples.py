"""The agent demo imports cleanly and its tools answer without an API key."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_demo():
    spec = importlib.util.spec_from_file_location("agent_demo", ROOT / "examples" / "agent_demo.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_tools_are_strict_and_complete():
    demo = load_demo()
    names = {t["name"] for t in demo.TOOLS}
    assert {"verify_quote", "trace_chain", "chain_surgery"} <= names
    assert all(t["strict"] and t["input_schema"]["additionalProperties"] is False for t in demo.TOOLS)


def test_tools_run_locally(store):
    demo = load_demo()
    assert demo.run_tool("chain_surgery", {"report": "bukhari 1", "remove": "Yahya ibn Sa'id al-Ansari"})["surviving"] == 0
    assert demo.run_tool("verify_quote", {"text": "Whoever shares this message with ten people will receive good news soon."})["verdict"] == "NOT_FOUND"
