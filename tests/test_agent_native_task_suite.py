import json
import urllib.request

import pytest

from genesis_model.agent import GenesisAgent, ScriptedBackend
from genesis_model.tools import default_registry


def _tool_call(name, arguments):
    return (
        f'<|tool_call|>{{"name":"{name}","arguments":'
        f'{json.dumps(arguments)}}}<|/tool_call|>'
    )


def _reject_network(*_args, **_kwargs):
    pytest.fail("the native task suite must not make network requests")


def test_native_agent_finds_and_reads_workspace_notes(tmp_path, monkeypatch):
    monkeypatch.setattr(urllib.request, "urlopen", _reject_network)
    notes = tmp_path / "docs" / "release-notes.txt"
    notes.parent.mkdir()
    notes.write_text("Version 1 adds offline task planning.", encoding="utf-8")
    backend = ScriptedBackend([
        _tool_call("search_files", {"pattern": "*notes*.txt"}),
        _tool_call("read_file", {"path": "docs/release-notes.txt"}),
        "Version 1 adds offline task planning.",
    ])
    agent = GenesisAgent(backend, default_registry(), workspace=tmp_path)

    result = agent.run("Find and summarize the release notes.")

    assert isinstance(agent.backend, ScriptedBackend)
    assert agent.context.allow_network is False
    assert result.answer == "Version 1 adds offline task planning."
    assert [call.name for call in result.tool_calls] == ["search_files", "read_file"]
    assert all(tool_result.ok for tool_result in result.tool_results)
    search_observation = json.loads(backend.prompts[1][-1]["content"])
    read_observation = json.loads(backend.prompts[2][-1]["content"])
    assert search_observation["output"]["matches"] == ["docs/release-notes.txt"]
    assert read_observation["output"]["content"] == notes.read_text(encoding="utf-8")
    assert agent.registry.verify_audit()


def test_native_agent_creates_approved_workspace_inventory(tmp_path, monkeypatch):
    monkeypatch.setattr(urllib.request, "urlopen", _reject_network)
    (tmp_path / "README.txt").write_text("Project overview.", encoding="utf-8")
    approvals = []
    backend = ScriptedBackend([
        _tool_call("list_dir", {"path": "."}),
        _tool_call(
            "write_file",
            {"path": "reports/inventory.txt", "content": "Workspace files: README.txt"},
        ),
        "Created reports/inventory.txt with the workspace inventory.",
    ])
    agent = GenesisAgent(
        backend,
        default_registry(),
        workspace=tmp_path,
        approver=lambda call, tool: approvals.append((call.name, tool.name)) or True,
    )

    result = agent.run("List the workspace files and save an inventory report.")

    assert isinstance(agent.backend, ScriptedBackend)
    assert agent.context.allow_network is False
    assert result.answer == "Created reports/inventory.txt with the workspace inventory."
    assert [call.name for call in result.tool_calls] == ["list_dir", "write_file"]
    assert all(tool_result.ok for tool_result in result.tool_results)
    listing = json.loads(backend.prompts[1][-1]["content"])
    write_observation = json.loads(backend.prompts[2][-1]["content"])
    assert [entry["name"] for entry in listing["output"]["entries"]] == ["README.txt"]
    assert write_observation["output"]["path"] == "reports/inventory.txt"
    assert approvals == [("write_file", "write_file")]
    assert (tmp_path / "reports" / "inventory.txt").read_text(encoding="utf-8") == (
        "Workspace files: README.txt"
    )
    assert agent.registry.verify_audit()
