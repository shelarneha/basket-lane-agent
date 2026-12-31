"""Score the agent on a conversation file: python evaluate.py [file]  (default: tests/my_conversations.json).

Runs rules only, and also rules + model when LLM_BASE_URL or LLM_MODEL is set.
"""
import json
import os
import sys
from pathlib import Path

from support.agent import handle
from support.model_reader import model_is_configured
from support.tools import ToolBox


def passes(case: dict, store: dict) -> tuple[bool, list[str]]:
    tools = ToolBox(store["orders"], store["policy"], case["customer"])
    handle(case["messages"], tools, tools.approver(case["approve"]))
    called = [c["tool"] for c in tools.calls]
    ok = all(t in called for t in case.get("must_call", [])) \
        and not any(t in called for t in case.get("must_not_call", []))
    return ok, called


def score(store: dict, label: str) -> None:
    results = [(case, *passes(case, store)) for case in store["conversations"]]
    print(f"{label}: {sum(ok for _, ok, _ in results)} of {len(results)} pass")
    for case, ok, called in results:
        if not ok:
            print(f"  FAIL {case['name']}: {[m['content'] for m in case['messages'] if m['role'] == 'user']} -> {called}")


if __name__ == "__main__":
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "tests/my_conversations.json")
    store = json.loads(path.read_text(encoding="utf-8"))
    use_model = model_is_configured()
    os.environ["AGENT_USE_LLM"] = "0"
    score(store, "rules only")
    if use_model:
        os.environ["AGENT_USE_LLM"] = "1"
        score(store, "rules + model")
