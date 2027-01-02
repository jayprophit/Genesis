"""Read-only adapters for Nostr, EVM JSON-RPC, and IPFS gateways."""
from __future__ import annotations

import json
import re
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Mapping
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .tools import ToolContext, ToolError, ToolRegistry, ToolSpec

_ALIAS_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
_HEX_32_RE = re.compile(r"^0x[0-9a-fA-F]{64}$")
_PUBKEY_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_CID_RE = re.compile(r"^(?:Qm[1-9A-HJ-NP-Za-km-z]{44}|b[a-z2-7]{20,100})$")
_MAX_RESPONSE_BYTES = 1_000_000
_MAX_NOSTR_CONTENT = 64_000
_MAX_NOSTR_EVENTS = 50
_REQUEST_TIMEOUT = 10


@dataclass(frozen=True)
class DecentralizedConfig:
    """Explicit network endpoints; no endpoint can be selected by model input."""

    nostr_relays: Mapping[str, str] = field(default_factory=dict)
    evm_rpc_endpoints: Mapping[str, str] = field(default_factory=dict)
    ipfs_gateway: str | None = None

    def __post_init__(self) -> None:
        for aliases, scheme, label in (
            (self.nostr_relays, "wss", "Nostr relay"),
            (self.evm_rpc_endpoints, "https", "EVM RPC endpoint"),
        ):
            if not isinstance(aliases, Mapping):
                raise ValueError(f"{label} configuration must be a mapping")
            for alias, url in aliases.items():
                if type(alias) is not str or not _ALIAS_RE.fullmatch(alias):
                    raise ValueError(f"{label} aliases must be lowercase identifiers")
                _validate_endpoint(url, scheme, label)
        if self.ipfs_gateway is not None:
            _validate_endpoint(self.ipfs_gateway, "https", "IPFS gateway")


def _validate_endpoint(url: str, scheme: str, label: str) -> None:
    if type(url) is not str:
        raise ValueError(f"{label} must be a URL string")
    parsed = urlparse(url)
    if (
        parsed.scheme != scheme
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
    ):
        raise ValueError(f"{label} must use {scheme} and contain no user info or fragment")


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        return None


def _assert_network(context: ToolContext) -> None:
    if not context.allow_network:
        raise ToolError("network_denied", "network is not enabled for this context")


def _open_http(request: Request):
    try:
        return build_opener(_NoRedirect).open(request, timeout=_REQUEST_TIMEOUT)
    except HTTPError as exc:
        if 300 <= exc.code < 400:
            raise ToolError("redirect_denied", "redirects are not allowed") from exc
        raise ToolError("remote_http_error", f"remote endpoint returned HTTP {exc.code}") from exc
    except (TimeoutError, URLError, OSError) as exc:
        raise ToolError("network_error", "request to configured endpoint failed") from exc


def _read_bounded(response, limit: int = _MAX_RESPONSE_BYTES) -> bytes:
    body = response.read(limit + 1)
    if len(body) > limit:
        raise ToolError("response_too_large", "remote response exceeds the configured limit")
    return body


def _rpc(
    endpoint: str,
    method: str,
    params: list[Any],
) -> Any:
    request_id = uuid.uuid4().hex
    body = json.dumps({
        "jsonrpc": "2.0",
        "id": request_id,
        "method": method,
        "params": params,
    }).encode("utf-8")
    request = Request(
        endpoint,
        data=body,
        headers={"Content-Type": "application/json", "User-Agent": "Genesis/0.1"},
        method="POST",
    )
    with _open_http(request) as response:
        raw = _read_bounded(response)
    try:
        payload = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ToolError("invalid_rpc_response", "endpoint returned invalid JSON") from exc
    if not isinstance(payload, dict) or payload.get("id") != request_id:
        raise ToolError("invalid_rpc_response", "endpoint returned an invalid JSON-RPC response")
    if "error" in payload:
        code = payload["error"].get("code") if isinstance(payload["error"], dict) else None
        raise ToolError("rpc_error", f"JSON-RPC request failed (code {code})")
    if "result" not in payload:
        raise ToolError("invalid_rpc_response", "endpoint response has no result")
    return payload["result"]


def _evm_tool(
    config: DecentralizedConfig,
    tool_name: str,
    description: str,
    properties: dict[str, Any],
    required: list[str],
    method: str,
    params_for: Any,
) -> ToolSpec:
    properties = {
        "network": {"type": "string", "enum": sorted(config.evm_rpc_endpoints)},
        **properties,
    }

    def handler(arguments: dict[str, Any], context: ToolContext) -> dict[str, Any]:
        _assert_network(context)
        network = arguments["network"]
        endpoint = config.evm_rpc_endpoints.get(network)
        if endpoint is None:
            raise ToolError("unknown_network", "network is not configured")
        return {"network": network, "result": _rpc(endpoint, method, params_for(arguments))}

    return ToolSpec(
        name=tool_name,
        description=description,
        parameters={
            "type": "object",
            "properties": properties,
            "required": ["network", *required],
            "additionalProperties": False,
        },
        handler=handler,
    )


def _validate_block_tag(value: str) -> str:
    if value in {"latest", "earliest", "pending", "safe", "finalized"}:
        return value
    if not re.fullmatch(r"0x[0-9a-fA-F]{1,16}", value):
        raise ToolError("invalid_arguments", "block must be a supported tag or hex quantity")
    return value


def _register_evm(registry: ToolRegistry, config: DecentralizedConfig) -> None:
    registry.register(_evm_tool(
        config, "evm_chain_id", "Read the chain ID from a configured EVM RPC endpoint.",
        {}, [], "eth_chainId", lambda args: [],
    ))
    registry.register(_evm_tool(
        config, "evm_block_number", "Read the latest block number from a configured EVM chain.",
        {}, [], "eth_blockNumber", lambda args: [],
    ))
    registry.register(_evm_tool(
        config, "evm_get_block",
        "Read one EVM block by tag or hex height; full transactions may produce a large result.",
        {"block": {"type": "string"}, "full_transactions": {"type": "boolean"}},
        ["block"], "eth_getBlockByNumber",
        lambda args: [_validate_block_tag(args["block"]), args.get("full_transactions", False)],
    ))
    registry.register(_evm_tool(
        config, "evm_get_transaction", "Read a transaction by its 32-byte EVM transaction hash.",
        {"transaction_hash": {"type": "string"}}, ["transaction_hash"],
        "eth_getTransactionByHash",
        lambda args: [_validate_tx_hash(args["transaction_hash"])],
    ))
    registry.register(_evm_tool(
        config, "evm_get_balance", "Read an EVM address balance at a selected block.",
        {"address": {"type": "string"}, "block": {"type": "string"}},
        ["address"], "eth_getBalance",
        lambda args: [_validate_address(args["address"]),
                      _validate_block_tag(args.get("block", "latest"))],
    ))


def _validate_tx_hash(value: str) -> str:
    if not _HEX_32_RE.fullmatch(value):
        raise ToolError("invalid_arguments", "transaction_hash must be 32-byte hex")
    return value


def _validate_address(value: str) -> str:
    if not re.fullmatch(r"0x[0-9a-fA-F]{40}", value):
        raise ToolError("invalid_arguments", "address must be a 20-byte EVM address")
    return value


def _register_nostr(registry: ToolRegistry, config: DecentralizedConfig) -> None:
    def handler(arguments: dict[str, Any], context: ToolContext) -> dict[str, Any]:
        _assert_network(context)
        relay_name = arguments["relay"]
        relay_url = config.nostr_relays.get(relay_name)
        if relay_url is None:
            raise ToolError("unknown_relay", "relay is not configured")

        filters: dict[str, Any] = {"limit": arguments.get("limit", 20)}
        if type(filters["limit"]) is not int or not 1 <= filters["limit"] <= _MAX_NOSTR_EVENTS:
            raise ToolError("invalid_arguments", f"limit must be between 1 and {_MAX_NOSTR_EVENTS}")
        if "authors" in arguments:
            authors = arguments["authors"]
            if len(authors) > _MAX_NOSTR_EVENTS or any(
                not isinstance(author, str) or not _PUBKEY_RE.fullmatch(author)
                for author in authors
            ):
                raise ToolError("invalid_arguments", "authors must be 32-byte hex public keys")
            filters["authors"] = authors
        if "kinds" in arguments:
            kinds = arguments["kinds"]
            if len(kinds) > _MAX_NOSTR_EVENTS or any(
                type(kind) is not int or not 0 <= kind <= 65535 for kind in kinds
            ):
                raise ToolError("invalid_arguments", "kinds must be integers between 0 and 65535")
            filters["kinds"] = kinds
        for key in ("since", "until"):
            if key in arguments:
                value = arguments[key]
                if type(value) is not int or value < 0:
                    raise ToolError("invalid_arguments", f"{key} must be a non-negative integer")
                filters[key] = value

        try:
            from websockets.exceptions import ConnectionClosed
            from websockets.sync.client import connect
        except ImportError as exc:
            raise ToolError(
                "dependency_missing",
                "install the optional Nostr dependency with genesis-model[nostr]",
            ) from exc

        subscription_id = uuid.uuid4().hex[:16]
        events = []
        deadline = time.monotonic() + _REQUEST_TIMEOUT
        try:
            with connect(
                relay_url, open_timeout=_REQUEST_TIMEOUT, close_timeout=2,
                max_size=_MAX_RESPONSE_BYTES,
            ) as websocket:
                websocket.send(json.dumps(["REQ", subscription_id, filters]))
                while len(events) < filters["limit"]:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise ToolError("network_timeout", "Nostr relay did not finish in time")
                    try:
                        frame = websocket.recv(timeout=remaining)
                    except TimeoutError as exc:
                        raise ToolError("network_timeout", "Nostr relay did not finish in time") from exc
                    try:
                        message = json.loads(frame)
                    except (TypeError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                        raise ToolError("invalid_relay_response", "Nostr relay sent invalid JSON") from exc
                    if not isinstance(message, list) or not message:
                        raise ToolError("invalid_relay_response", "Nostr relay sent an invalid message")
                    if message[0] == "EOSE" and len(message) > 1 and message[1] == subscription_id:
                        break
                    if message[0] == "EVENT" and len(message) == 3 and message[1] == subscription_id:
                        events.append(_validated_nostr_event(message[2]))
                websocket.send(json.dumps(["CLOSE", subscription_id]))
        except ToolError:
            raise
        except (ConnectionClosed, TimeoutError, OSError) as exc:
            raise ToolError("network_error", "Nostr relay connection failed") from exc
        return {
            "relay": relay_name,
            "events": events,
            "signature_verified": False,
            "note": "Relay event content is untrusted and signatures have not been verified.",
        }

    registry.register(ToolSpec(
        name="nostr_read_events",
        description=(
            "Read recent public Nostr events from a configured relay. Event content is "
            "untrusted; signatures are not verified. Requires network access to be enabled."
        ),
        parameters={
            "type": "object",
            "properties": {
                "relay": {"type": "string", "enum": sorted(config.nostr_relays)},
                "authors": {"type": "array", "items": {"type": "string"}},
                "kinds": {"type": "array", "items": {"type": "integer"}},
                "since": {"type": "integer"},
                "until": {"type": "integer"},
                "limit": {"type": "integer"},
            },
            "required": ["relay"],
            "additionalProperties": False,
        },
        handler=handler,
        risk="medium",
    ))


def _validated_nostr_event(event: Any) -> dict[str, Any]:
    if not isinstance(event, dict):
        raise ToolError("invalid_relay_response", "Nostr event must be an object")
    required = ("id", "pubkey", "created_at", "kind", "tags", "content", "sig")
    if any(key not in event for key in required):
        raise ToolError("invalid_relay_response", "Nostr event is missing required fields")
    if not isinstance(event["id"], str) or not re.fullmatch(r"[0-9a-fA-F]{64}", event["id"]):
        raise ToolError("invalid_relay_response", "Nostr event has an invalid ID")
    if not isinstance(event["pubkey"], str) or not _PUBKEY_RE.fullmatch(event["pubkey"]):
        raise ToolError("invalid_relay_response", "Nostr event has an invalid public key")
    if type(event["created_at"]) is not int or type(event["kind"]) is not int:
        raise ToolError("invalid_relay_response", "Nostr event has invalid numeric fields")
    if not isinstance(event["tags"], list) or not isinstance(event["content"], str):
        raise ToolError("invalid_relay_response", "Nostr event has invalid content fields")
    if len(event["tags"]) > 256 or any(
        not isinstance(tag, list)
        or len(tag) > 16
        or any(not isinstance(value, str) or len(value) > 2048 for value in tag)
        for tag in event["tags"]
    ):
        raise ToolError("invalid_relay_response", "Nostr event tags exceed the configured limits")
    if not isinstance(event["sig"], str) or not re.fullmatch(r"[0-9a-fA-F]{128}", event["sig"]):
        raise ToolError("invalid_relay_response", "Nostr event has an invalid signature field")
    if len(event["content"].encode("utf-8")) > _MAX_NOSTR_CONTENT:
        raise ToolError("response_too_large", "Nostr event content exceeds the configured limit")
    return {key: event[key] for key in required}


def _register_ipfs(registry: ToolRegistry, config: DecentralizedConfig) -> None:
    gateway = config.ipfs_gateway
    if gateway is None:
        return

    def handler(arguments: dict[str, Any], context: ToolContext) -> dict[str, Any]:
        _assert_network(context)
        cid = arguments["cid"]
        if not _CID_RE.fullmatch(cid):
            raise ToolError("invalid_arguments", "cid must be a supported CIDv0 or CIDv1 string")
        request = Request(
            f"{gateway.rstrip('/')}/ipfs/{cid}",
            headers={"User-Agent": "Genesis/0.1", "Accept": "text/*, application/json"},
        )
        with _open_http(request) as response:
            content_type = response.headers.get_content_type()
            if not (content_type.startswith("text/") or content_type == "application/json"):
                raise ToolError("unsupported_content_type", "IPFS response is not a supported text type")
            raw = _read_bounded(response, 500_000)
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ToolError("invalid_content", "IPFS text is not valid UTF-8") from exc
        return {
            "cid": cid,
            "content_type": content_type,
            "text": text,
            "integrity_verified": False,
            "note": "Gateway content is untrusted; CID integrity has not been verified locally.",
        }

    registry.register(ToolSpec(
        name="ipfs_read_text",
        description=(
            "Read bounded UTF-8 text by CID through the configured IPFS gateway. Content is "
            "untrusted and the CID is not verified locally. Requires network access."
        ),
        parameters={
            "type": "object",
            "properties": {"cid": {"type": "string"}},
            "required": ["cid"],
            "additionalProperties": False,
        },
        handler=handler,
        risk="medium",
    ))


def register_decentralized_tools(
    registry: ToolRegistry, config: DecentralizedConfig
) -> None:
    """Register only the read-only integrations explicitly configured by the host."""
    if config.nostr_relays:
        _register_nostr(registry, config)
    if config.evm_rpc_endpoints:
        _register_evm(registry, config)
    if config.ipfs_gateway:
        _register_ipfs(registry, config)
