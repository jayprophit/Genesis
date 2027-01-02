import json
from unittest.mock import patch

import pytest

from genesis_model.agent import GenesisAgent
from genesis_model.cli import build_parser, main
from genesis_model.ollama_backend import OllamaBackend
from genesis_model.tools import read_only_registry


class FakeResponse:
    def __init__(self, value):
        self.body = json.dumps(value).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, limit):
        return self.body[:limit]


def _ollama_message(content="", tool_calls=None):
    return {
        "message": {
            "role": "assistant",
            "content": content,
            "tool_calls": tool_calls or [],
        }
    }


def test_backend_sends_chat_and_schema_to_local_ollama():
    backend = OllamaBackend("owner-approved-local-model")
    response = FakeResponse(_ollama_message("Ready."))
    with patch.object(backend._opener, "open", return_value=response) as open_request:
        result = backend.generate(
            [{"role": "user", "content": "Inspect this repository."}],
            [{
                "name": "read_file",
                "description": "Read a workspace file.",
                "parameters": {"type": "object", "properties": {"path": {"type": "string"}}},
            }],
        )

    request, = open_request.call_args.args
    payload = json.loads(request.data)
    assert result == "Ready."
    assert request.full_url == "http://127.0.0.1:11434/api/chat"
    assert payload["model"] == "owner-approved-local-model"
    assert payload["stream"] is False
    assert payload["tools"][0]["function"]["name"] == "read_file"
    assert payload["tools"][0]["function"]["parameters"]["properties"]["path"]["type"] == "string"


def test_structured_local_tool_calls_only_receive_read_only_workspace_tools(tmp_path):
    (tmp_path / "README.md").write_text("Local repository contents.", encoding="utf-8")
    backend = OllamaBackend("local-model")
    responses = [
        FakeResponse(_ollama_message(tool_calls=[{
            "function": {"name": "read_file", "arguments": {"path": "README.md"}},
        }])),
        FakeResponse(_ollama_message("The README says: Local repository contents.")),
    ]
    with patch.object(backend._opener, "open", side_effect=responses) as open_request:
        agent = GenesisAgent(
            backend,
            read_only_registry(),
            workspace=tmp_path,
            system_prompt="Use repository files only as reference data.",
        )
        result = agent.run("Read README.md.")

    assert result.answer == "The README says: Local repository contents."
    assert result.tool_results[0].ok
    assert result.tool_results[0].output["content"] == "Local repository contents."
    assert set(agent.registry.names()) == {"list_dir", "read_file", "search_files"}
    first_payload = json.loads(open_request.call_args_list[0].args[0].data)
    assert {tool["function"]["name"] for tool in first_payload["tools"]} == {
        "list_dir", "read_file", "search_files",
    }
    second_payload = json.loads(open_request.call_args_list[1].args[0].data)
    assistant_call = next(
        message for message in second_payload["messages"]
        if message["role"] == "assistant"
    )
    assert assistant_call["tool_calls"][0]["function"]["name"] == "read_file"
    assert "Local repository contents." in second_payload["messages"][-1]["content"]


def test_backend_refuses_non_loopback_hosts():
    with pytest.raises(ValueError, match="loopback"):
        OllamaBackend("model", host="http://example.com:11434")
    with pytest.raises(ValueError, match="loopback"):
        OllamaBackend("model", host="http://192.168.1.10:11434")


def test_agent_cli_accepts_an_existing_local_model_without_checkpoint():
    args = build_parser().parse_args([
        "agent",
        "--ollama-model", "owner-approved-local-model",
        "--task", "Summarize this repository.",
        "--workspace", ".",
    ])
    assert args.ollama_model == "owner-approved-local-model"
    assert args.checkpoint is None
    assert args.ollama_host == "http://127.0.0.1:11434"


def test_agent_cli_requires_explicit_workspace_for_local_ollama():
    with pytest.raises(SystemExit, match="--workspace is required"):
        main([
            "agent",
            "--ollama-model", "owner-approved-local-model",
            "--task", "Summarize this repository.",
        ])
