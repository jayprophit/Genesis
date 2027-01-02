import io
import json
from email.message import Message

import pytest

from genesis_model import decentralized
from genesis_model.decentralized import (
    DecentralizedConfig,
    register_decentralized_tools,
)
from genesis_model.tools import ToolContext, ToolError, ToolRegistry, default_registry


def test_decentralized_config_requires_secure_explicit_endpoints():
    with pytest.raises(ValueError):
        DecentralizedConfig(nostr_relays={"public": "ws://relay.example"})
    with pytest.raises(ValueError):
        DecentralizedConfig(evm_rpc_endpoints={"mainnet": "http://rpc.example"})
    with pytest.raises(ValueError):
        DecentralizedConfig(ipfs_gateway="https://user:secret@gateway.example")


def test_tools_register_only_configured_protocols():
    registry = ToolRegistry()
    register_decentralized_tools(
        registry,
        DecentralizedConfig(evm_rpc_endpoints={"test": "https://rpc.example"}),
    )

    assert "evm_block_number" in registry.names()
    assert "nostr_read_events" not in registry.names()
    assert "ipfs_read_text" not in registry.names()
    assert "url" not in registry.get("evm_block_number").parameters["properties"]


def test_evm_read_uses_configured_endpoint_and_requires_network(tmp_path, monkeypatch):
    registry = default_registry()
    register_decentralized_tools(
        registry,
        DecentralizedConfig(evm_rpc_endpoints={"test": "https://rpc.example"}),
    )
    denied = registry.call(
        "evm_block_number",
        {"network": "test"},
        ToolContext(workspace=tmp_path),
    )
    assert denied.error_code == "network_denied"

    requests = []

    def fake_open(request):
        requests.append(request)
        payload = json.loads(request.data)
        return io.BytesIO(json.dumps({
            "jsonrpc": "2.0", "id": payload["id"], "result": "0x2a",
        }).encode())

    monkeypatch.setattr(decentralized, "_open_http", fake_open)
    result = registry.call(
        "evm_block_number",
        {"network": "test"},
        ToolContext(workspace=tmp_path, allow_network=True),
    )

    assert result.ok
    assert result.output == {"network": "test", "result": "0x2a"}
    assert requests[0].full_url == "https://rpc.example"
    assert requests[0].get_method() == "POST"


def test_nostr_and_ipfs_validate_inputs_before_network(tmp_path):
    registry = ToolRegistry()
    register_decentralized_tools(
        registry,
        DecentralizedConfig(
            nostr_relays={"public": "wss://relay.example"},
            ipfs_gateway="https://gateway.example",
        ),
    )

    invalid_limit = registry.call(
        "nostr_read_events",
        {"relay": "public", "limit": 500},
        ToolContext(workspace=tmp_path, allow_network=True),
    )
    invalid_cid = registry.call(
        "ipfs_read_text",
        {"cid": "not-a-cid"},
        ToolContext(workspace=tmp_path, allow_network=True),
    )

    assert invalid_limit.error_code == "invalid_arguments"
    assert invalid_cid.error_code == "invalid_arguments"


def test_nostr_reads_from_configured_relay_and_marks_event_unverified(tmp_path, monkeypatch):
    registry = ToolRegistry()
    register_decentralized_tools(
        registry,
        DecentralizedConfig(nostr_relays={"public": "wss://relay.example"}),
    )
    event = {
        "id": "a" * 64,
        "pubkey": "b" * 64,
        "created_at": 1,
        "kind": 1,
        "tags": [["t", "example"]],
        "content": "untrusted note",
        "sig": "c" * 128,
    }
    sent = []

    class FakeWebSocket:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def send(self, value):
            sent.append(json.loads(value))

        def recv(self, timeout):
            return json.dumps(["EVENT", sent[0][1], event])

    connected = []
    monkeypatch.setattr(
        "websockets.sync.client.connect",
        lambda url, **kwargs: connected.append((url, kwargs)) or FakeWebSocket(),
    )
    result = registry.call(
        "nostr_read_events",
        {"relay": "public", "authors": ["b" * 64], "limit": 1},
        ToolContext(workspace=tmp_path, allow_network=True),
    )

    assert result.ok
    assert connected[0][0] == "wss://relay.example"
    assert sent[0][0] == "REQ"
    assert sent[0][2] == {"limit": 1, "authors": ["b" * 64]}
    assert result.output["events"][0]["content"] == "untrusted note"
    assert result.output["signature_verified"] is False


def test_ipfs_reads_only_bounded_text_from_configured_gateway(tmp_path, monkeypatch):
    registry = ToolRegistry()
    register_decentralized_tools(
        registry,
        DecentralizedConfig(ipfs_gateway="https://gateway.example"),
    )
    requests = []

    class FakeResponse:
        headers = Message()

        def __init__(self):
            self.headers["Content-Type"] = "text/plain; charset=utf-8"
            self._body = io.BytesIO(b"public content")

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def read(self, size):
            return self._body.read(size)

    def fake_open(request):
        requests.append(request)
        return FakeResponse()

    monkeypatch.setattr(decentralized, "_open_http", fake_open)
    result = registry.call(
        "ipfs_read_text",
        {"cid": "Qm" + "1" * 44},
        ToolContext(workspace=tmp_path, allow_network=True),
    )

    assert result.ok
    assert requests[0].full_url == "https://gateway.example/ipfs/" + "Qm" + "1" * 44
    assert result.output["text"] == "public content"
    assert result.output["integrity_verified"] is False


def test_nostr_event_output_is_marked_unverified():
    event = {
        "id": "a" * 64,
        "pubkey": "b" * 64,
        "created_at": 1,
        "kind": 1,
        "tags": [["t", "example"]],
        "content": "untrusted note",
        "sig": "c" * 128,
    }

    validated = decentralized._validated_nostr_event(event)

    assert validated["content"] == "untrusted note"
    assert validated["sig"] == "c" * 128
    with pytest.raises(ToolError, match="invalid signature"):
        decentralized._validated_nostr_event({**event, "sig": "bad"})
