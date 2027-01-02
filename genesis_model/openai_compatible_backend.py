"""Opt-in adapter for HTTPS OpenAI-compatible chat-completions providers.

Remote requests contain the agent conversation and any tool results included in
that conversation. The caller must explicitly select this backend and provide
its API key; no request is made at import time.
"""
from __future__ import annotations

import json
import math
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Sequence

from .tools import FENCED_JSON_RE, parse_tool_calls

_MAX_REQUEST_BYTES = 5_000_000
_MAX_RESPONSE_BYTES = 2_000_000
_TOOL_BLOCK_RE = re.compile(r"<\|tool_call\|>.*?<\|/tool_call\|>", re.DOTALL)
_FENCED_BLOCK_RE = re.compile(r"```(?:json)?\s*\{.*?\}\s*```", re.DOTALL)


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class OpenAICompatibleBackend:
    """Genesis ``Backend`` adapter for explicitly configured remote providers."""

    def __init__(
        self,
        model: str,
        *,
        base_url: str,
        api_key: str,
        timeout: float = 120.0,
        temperature: float = 0.3,
    ) -> None:
        if not isinstance(model, str) or not model.strip():
            raise ValueError("a remote provider model name is required")
        if not isinstance(api_key, str) or not api_key.strip():
            raise ValueError("a non-empty API key is required")
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be a positive finite number")
        if not math.isfinite(temperature) or not 0 <= temperature <= 2:
            raise ValueError("temperature must be finite and between 0 and 2")

        parsed = urllib.parse.urlsplit(base_url)
        try:
            port = parsed.port
        except ValueError as exc:
            raise ValueError("invalid remote provider port") from exc
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path.rstrip("/") not in {"", "/v1"}
            or parsed.query
            or parsed.fragment
            or (port is not None and not 1 <= port <= 65535)
        ):
            raise ValueError("provider base URL must be an HTTPS origin or /v1 endpoint")

        prefix = parsed.path.rstrip("/")
        self.model = model.strip()
        self.endpoint = urllib.parse.urlunsplit(
            (parsed.scheme, parsed.netloc, prefix + "/chat/completions", "", "")
        )
        self.api_key = api_key.strip()
        self.timeout = timeout
        self.temperature = temperature
        self._opener = urllib.request.build_opener(
            urllib.request.ProxyHandler(),
            _NoRedirectHandler(),
        )

    @staticmethod
    def _provider_tools(tools: Sequence[dict]) -> list[dict]:
        return [
            {
                "type": "function",
                "function": {
                    "name": tool["name"],
                    "description": tool["description"],
                    "parameters": tool["parameters"],
                },
            }
            for tool in tools
        ]

    @staticmethod
    def _provider_messages(messages: Sequence[dict]) -> list[dict]:
        converted = []
        pending_call_ids: list[str] = []
        for message_index, original in enumerate(messages):
            message = dict(original)
            content = message.get("content")
            if message.get("role") == "assistant" and isinstance(content, str):
                calls = parse_tool_calls(content)
                if calls:
                    content = _TOOL_BLOCK_RE.sub("", content)
                    if FENCED_JSON_RE.search(content):
                        content = _FENCED_BLOCK_RE.sub("", content)
                    message["content"] = content.strip() or None
                    message["tool_calls"] = []
                    for call_index, call in enumerate(calls):
                        call_id = f"genesis-{message_index}-{call_index}"
                        pending_call_ids.append(call_id)
                        message["tool_calls"].append({
                            "id": call_id,
                            "type": "function",
                            "function": {
                                "name": call.name,
                                "arguments": json.dumps(
                                    call.arguments, ensure_ascii=False, separators=(",", ":")
                                ),
                            },
                        })
            elif message.get("role") == "tool":
                if not pending_call_ids:
                    raise ValueError("tool result has no preceding tool-call proposal")
                message["tool_call_id"] = pending_call_ids.pop(0)
            converted.append(message)
        if pending_call_ids:
            raise ValueError("tool-call proposal is missing a tool result")
        return converted

    @staticmethod
    def _render_tool_call(call: dict) -> str:
        if not isinstance(call, dict):
            raise ValueError("provider returned a malformed tool call")
        function = call.get("function")
        if not isinstance(function, dict):
            raise ValueError("provider returned a malformed tool call")
        name = function.get("name")
        arguments = function.get("arguments", {})
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments)
            except json.JSONDecodeError as exc:
                raise ValueError("provider returned invalid tool-call JSON") from exc
        if not isinstance(name, str) or not name or not isinstance(arguments, dict):
            raise ValueError("provider returned a malformed tool call")
        payload = json.dumps(
            {"name": name, "arguments": arguments},
            ensure_ascii=False,
            separators=(",", ":"),
        )
        return f"<|tool_call|>{payload}<|/tool_call|>"

    def generate(self, messages: Sequence[dict], tools: Sequence[dict]) -> str:
        payload = {
            "model": self.model,
            "messages": self._provider_messages(messages),
            "stream": False,
            "temperature": self.temperature,
        }
        if tools:
            payload["tools"] = self._provider_tools(tools)
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        if len(body) > _MAX_REQUEST_BYTES:
            raise ValueError("remote inference request exceeds the configured size limit")
        request = urllib.request.Request(
            self.endpoint,
            data=body,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                raw = response.read(_MAX_RESPONSE_BYTES + 1)
        except urllib.error.HTTPError as exc:
            raise RuntimeError(
                f"remote inference request failed with HTTP {exc.code}"
            ) from None
        except urllib.error.URLError as exc:
            raise RuntimeError("remote inference request failed") from exc
        if len(raw) > _MAX_RESPONSE_BYTES:
            raise ValueError("remote inference response exceeds the configured size limit")
        try:
            result = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("provider returned invalid JSON") from exc
        choices = result.get("choices") if isinstance(result, dict) else None
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise ValueError("provider response is missing its first choice")
        message = choices[0].get("message")
        if not isinstance(message, dict):
            raise ValueError("provider response is missing its assistant message")
        content = message.get("content")
        calls = message.get("tool_calls", [])
        if content is None:
            content = ""
        if not isinstance(content, str) or not isinstance(calls, list):
            raise ValueError("provider response has invalid assistant message fields")
        rendered = [self._render_tool_call(call) for call in calls]
        return "\n".join(part for part in [content, *rendered] if part)


def backend_from_environment(model: str, *, base_url: str) -> OpenAICompatibleBackend:
    """Construct the opt-in backend using ``GENESIS_API_KEY``."""
    api_key = os.environ.get("GENESIS_API_KEY")
    if not api_key:
        raise ValueError("set GENESIS_API_KEY to use the remote provider backend")
    return OpenAICompatibleBackend(model, base_url=base_url, api_key=api_key)
