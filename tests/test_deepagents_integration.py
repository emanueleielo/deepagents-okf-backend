"""Drive OKFBackend through a real deep agent's filesystem tools.

A scripted fake chat model issues tool calls, so this runs offline but exercises
the same middleware path (argument handling, result formatting, error mapping)
an LLM-driven agent uses. It guards against deepagents protocol drift.
"""

from pathlib import Path
from typing import Any

from deepagents import create_deep_agent
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, ToolMessage

from deepagents_okf_backend import OKFBackend

DOC = "---\ntype: BigQuery Table\ntitle: Orders\n---\n# Orders\norder_id STRING\n"


class _ScriptedModel(GenericFakeChatModel):
    def bind_tools(self, tools: Any, **kwargs: Any) -> "_ScriptedModel":
        return self


def _run(backend: OKFBackend, calls: list[tuple[str, dict[str, Any]]]) -> list[str]:
    script = [
        AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"call{i}"}])
        for i, (name, args) in enumerate(calls)
    ]
    script.append(AIMessage(content="done"))
    agent = create_deep_agent(model=_ScriptedModel(messages=iter(script)), backend=backend)
    result = agent.invoke({"messages": [{"role": "user", "content": "go"}]})
    return [str(m.content) for m in result["messages"] if isinstance(m, ToolMessage)]


def test_agent_tools_round_trip(tmp_path: Path) -> None:
    backend = OKFBackend(tmp_path, auto_timestamp=False)
    out = _run(
        backend,
        [
            ("write_file", {"file_path": "/tables/orders.md", "content": DOC}),
            ("write_file", {"file_path": "/tables/bad.md", "content": "# no type"}),
            ("glob", {"pattern": "*.md"}),
            ("grep", {"pattern": "order_id"}),
            ("read_file", {"file_path": "/tables/orders.md", "offset": -1, "limit": 1}),
            (
                "edit_file",
                {"file_path": "/tables/orders.md", "old_string": "STRING", "new_string": "INT64"},
            ),
            ("ls", {"path": "/"}),
        ],
    )
    write_ok, write_bad, glob, grep, read, edit, ls = out

    assert "Error" not in write_ok
    assert "OKF validation failed" in write_bad
    assert not (tmp_path / "tables" / "bad.md").exists()
    assert "/tables/orders.md" in glob  # bare pattern matches nested docs
    assert "/tables/orders.md" in grep
    # offset=-1 is clamped to the first line rather than rejected
    assert "Error" not in read and "---" in read and "BigQuery" not in read
    assert "Error" not in edit
    assert "/tables" in ls
    assert "INT64" in (tmp_path / "tables" / "orders.md").read_text()
