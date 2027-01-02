import json
import urllib.error
from unittest.mock import patch

import pytest

from genesis_model.agent import GenesisAgent
from genesis_model import OpenAICompatibleBackend as PublicOpenAICompatibleBackend
from genesis_model.cli import build_parser, main
from genesis_model.openai_compatible_backend import (
    OpenAICompatibleBackend,
    backend_from_environment,
)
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


def _completion(content="", tool_calls=None):
    return {
        "choices": [{
            "message": {
                "role": "assistant",
                "content": content,
                "tool_calls": tool_calls or [],
            }
        }]
    }


def test_remote_backend_runs_agent_tool_loop_and_maps_provider_calls(tmp_path):
    (tmp_path / "README.md").write_text("hello", encoding="utf-8")
    backend = PublicOpenAICompatibleBackend(
        "deepseek-v4-pro",
        base_url="https://api.deepseek.com",
        api_key="test-key",
    )
    responses = [
        FakeResponse(_completion(tool_calls=[{
            "id": "provider-id",
            "type": "function",
            "function": {
                "name": "read_file",
                "arguments": '{"path":"README.md"}',
            },
        }])),
        FakeResponse(_completion("The README says hello.")),
    ]
    with patch.object(backend._opener, "open", side_effect=responses) as open_request:
        agent = GenesisAgent(
            backend,
            read_only_registry(),
            workspace=tmp_path,
        )
        result = agent.run("Read README.md.")

    first_request = open_request.call_args_list[0].args[0]
    first_payload = json.loads(first_request.data)
    assert first_request.full_url == "https://api.deepseek.com/chat/completions"
    assert first_request.get_header("Authorization") == "Bearer test-key"
    assert first_payload["model"] == "deepseek-v4-pro"
    assert "read_file" in {
        tool["function"]["name"] for tool in first_payload["tools"]
    }
    assert result.answer == "The README says hello."
    assert result.tool_results[0].output["content"] == "hello"

    second_payload = json.loads(open_request.call_args_list[1].args[0].data)
    assistant_call = next(
        message for message in second_payload["messages"]
        if message["role"] == "assistant"
    )
    tool_message = second_payload["messages"][-1]
    call_id = assistant_call["tool_calls"][0]["id"]
    assert call_id.startswith("genesis-")
    assert tool_message["tool_call_id"] == call_id
    assert json.loads(tool_message["content"])["output"]["content"] == "hello"


@pytest.mark.parametrize("base_url", [
    "http://api.example.com/v1",
    "https://user:password@api.example.com/v1",
    "https://api.example.com/v2",
    "https://api.example.com/v1?key=value",
])
def test_remote_backend_rejects_unsafe_or_unsupported_base_urls(base_url):
    with pytest.raises(ValueError, match="HTTPS"):
        OpenAICompatibleBackend("model", base_url=base_url, api_key="secret")


def test_remote_backend_does_not_follow_redirects_or_echo_api_key():
    backend = OpenAICompatibleBackend(
        "model",
        base_url="https://api.example.com/v1",
        api_key="secret-token",
    )
    error = urllib.error.HTTPError(
        backend.endpoint, 302, "redirect", {}, None,
    )
    with patch.object(backend._opener, "open", side_effect=error):
        with pytest.raises(RuntimeError, match="HTTP 302") as caught:
            backend.generate([{"role": "user", "content": "hello"}], [])
    assert "secret-token" not in str(caught.value)


def test_remote_backend_requires_explicit_api_key(monkeypatch):
    monkeypatch.delenv("GENESIS_API_KEY", raising=False)
    with pytest.raises(ValueError, match="GENESIS_API_KEY"):
        backend_from_environment("model", base_url="https://api.example.com/v1")


def test_agent_cli_remote_provider_is_explicit_and_requires_workspace():
    args = build_parser().parse_args([
        "agent",
        "--api-compatible-model", "deepseek-v4-pro",
        "--task", "Summarize this repository.",
        "--workspace", ".",
        "--api-compatible-base-url", "https://api.deepseek.com",
    ])
    assert args.api_compatible_model == "deepseek-v4-pro"
    assert args.checkpoint is None

    with pytest.raises(SystemExit, match="--workspace is required"):
        main([
            "agent",
            "--api-compatible-model", "deepseek-v4-pro",
            "--task", "Summarize this repository.",
        ])
