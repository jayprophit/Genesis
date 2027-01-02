"""Loopback-only adapter from Ollama's chat API to Genesis' backend contract.

The adapter sends inference requests to a locally running Ollama instance. It
does not start a server, fetch models, or execute tool calls itself.
"""
from __future__ import annotations

import ipaddress
import json
import math
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Sequence

from .tools import parse_tool_calls


_MAX_REQUEST_BYTES = 5_000_000
_MAX_RESPONSE_BYTES = 2_000_000
_TOOL_BLOCK_RE = re.compile(r"<\|tool_call\|>.*?<\|/tool_call\|>", re.DOTALL)


def _is_loopback(hostname: str) -> bool:
    if hostname.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(hostname).is_loopback
    except ValueError:
        return False


class OllamaBackend:
    """Genesis ``Backend`` implementation for an already-installed local model."""

    def __init__(
        self,
        model: str,
        *,
        host: str = "http://127.0.0.1:11434",
        timeout: float = 120.0,
        temperature: float = 0.3,
    ) -> None:
        if not isinstance(model, str) or not model.strip():
            raise ValueError("an installed local Ollama model name is required")
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be a positive finite number")
        if not math.isfinite(temperature) or not 0 <= temperature <= 2:
            raise ValueError("temperature must be finite and between 0 and 2")

        parsed = urllib.parse.urlsplit(host)
        try:
            port = parsed.port
        except ValueError as exc:
            raise ValueError("invalid local Ollama port") from exc
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or not _is_loopback(parsed.hostname)
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
            or (port is not None and not 1 <= port <= 65535)
        ):
            raise ValueError("Ollama host must be an HTTP(S) loopback origin")

        self.model = model.strip()
        self.endpoint = urllib.parse.urlunsplit(
            (parsed.scheme, parsed.netloc, "/api/chat", "", "")
        )
        self.timeout = timeout
        self.temperature = temperature
        # Do not let ambient HTTP(S)_PROXY settings route repository context
        # away from the explicitly local inference process.
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    @staticmethod
    def _ollama_tools(tools: Sequence[dict]) -> list[dict]:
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
    def _ollama_messages(messages: Sequence[dict]) -> list[dict]:
        converted = []
        for original in messages:
            message = dict(original)
            content = message.get("content")
            if message.get("role") == "assistant" and isinstance(content, str):
                calls = parse_tool_calls(content)
                if calls:
                    message["content"] = _TOOL_BLOCK_RE.sub("", content).strip()
                    message["tool_calls"] = [
                        {
                            "function": {
                                "name": call.name,
                                "arguments": call.arguments,
                            }
                        }
                        for call in calls
                    ]
            converted.append(message)
        return converted

    @staticmethod
    def _render_tool_call(call: dict) -> str:
        if not isinstance(call, dict):
            raise ValueError("Ollama returned a malformed tool call")
        function = call.get("function")
        if not isinstance(function, dict):
            raise ValueError("Ollama returned a malformed tool call")
        name = function.get("name")
        arguments = function.get("arguments", {})
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments)
            except json.JSONDecodeError as exc:
                raise ValueError("Ollama returned invalid tool-call JSON") from exc
        if not isinstance(name, str) or not name or not isinstance(arguments, dict):
            raise ValueError("Ollama returned a malformed tool call")
        payload = json.dumps(
            {"name": name, "arguments": arguments},
            ensure_ascii=False,
            separators=(",", ":"),
        )
        return f"<|tool_call|>{payload}<|/tool_call|>"

    def generate(self, messages: Sequence[dict], tools: Sequence[dict]) -> str:
        payload = {
            "model": self.model,
            "messages": self._ollama_messages(messages),
            "tools": self._ollama_tools(tools) if tools else [],
            "stream": False,
            "options": {"temperature": self.temperature},
        }
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        if len(body) > _MAX_REQUEST_BYTES:
            raise ValueError("local inference request exceeds the configured size limit")
        request = urllib.request.Request(
            self.endpoint,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                raw = response.read(_MAX_RESPONSE_BYTES + 1)
        except urllib.error.URLError as exc:
            raise RuntimeError(f"local Ollama request failed: {exc.reason}") from exc
        if len(raw) > _MAX_RESPONSE_BYTES:
            raise ValueError("local inference response exceeds the configured size limit")
        try:
            result = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Ollama returned invalid JSON") from exc

        message = result.get("message") if isinstance(result, dict) else None
        if not isinstance(message, dict):
            raise ValueError("Ollama response is missing its message")
        content = message.get("content", "")
        calls = message.get("tool_calls", [])
        if not isinstance(content, str) or not isinstance(calls, list):
            raise ValueError("Ollama response has invalid message fields")
        rendered = [self._render_tool_call(call) for call in calls]
        return "\n".join(part for part in [content, *rendered] if part)
