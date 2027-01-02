"""Genesis native tool protocol.

This is the built-in tool layer. It does not require Agent-Bridge. Agent-Bridge
remains the external adapter for devices, browsers, IDEs and third-party
services; Genesis must still be able to reason and act with its own tools when
no bridge is present.

Invariants:
  * the model emits a PROPOSAL, never an authorisation;
  * the registry validates arguments before a handler runs;
  * path tools are confined to an explicit workspace;
  * risky tools require an approval decision;
  * every call returns a structured result and an audit record.
"""
from __future__ import annotations

import ast
import copy
import hashlib
import json
import math
import operator
import os
import stat
import re
import threading
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Callable, Iterable, Sequence
from .identity import canonical, IdentityError

TOOL_CALL_RE = re.compile(r"<\|tool_call\|>(.*?)<\|/tool_call\|>", re.DOTALL)
FENCED_JSON_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


class ToolError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class ToolCall:
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    call_id: str = ""


@dataclass
class ToolResult:
    name: str
    ok: bool
    output: Any = None
    error: str = ""
    error_code: str = ""
    duration_ms: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "ok": self.ok,
            "output": self.output,
            "error": self.error,
            "error_code": self.error_code,
            "duration_ms": self.duration_ms,
        }


@dataclass
class ToolContext:
    workspace: Path
    allow_network: bool = False
    max_bytes: int = 2_000_000
    approver: Callable[[ToolCall, "ToolSpec"], bool] | None = None

    def __post_init__(self) -> None:
        path = Path(self.workspace).absolute()
        try:
            info = path.lstat()
        except OSError as exc:
            raise ToolError("workspace_unavailable", "existing workspace directory required") from exc
        if not stat.S_ISDIR(info.st_mode):
            raise ToolError("workspace_unavailable", "workspace must be a real directory")
        self.workspace = path.resolve()
        self._workspace_identity = (info.st_dev, info.st_ino)
        self.assert_workspace()

    def assert_workspace(self) -> None:
        try:
            info = self.workspace.lstat()
        except OSError as exc:
            raise ToolError("workspace_changed", "workspace directory changed") from exc
        if not stat.S_ISDIR(info.st_mode) or (info.st_dev, info.st_ino) != self._workspace_identity:
            raise ToolError("workspace_changed", "workspace directory changed")

    def resolve(self, relative: str) -> Path:
        self.assert_workspace()
        # Normalize lexically first; never follow a caller-supplied link to
        # obtain a different workspace-relative path.
        candidate = Path(os.path.abspath(self.workspace / relative))
        try:
            parts = candidate.relative_to(self.workspace).parts
        except ValueError as exc:
            raise ToolError("path_outside_workspace", f"{relative!r} escapes the workspace") from exc
        current = self.workspace
        for i, part in enumerate(parts):
            current = current / part
            try:
                info = current.lstat()
            except FileNotFoundError:
                continue
            if stat.S_ISLNK(info.st_mode) or (stat.S_ISREG(info.st_mode) and info.st_nlink != 1):
                raise ToolError("path_linked", "workspace path contains a link")
            if not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
                raise ToolError("path_special", "workspace path is not a regular file or directory")
            if i < len(parts)-1 and not stat.S_ISDIR(info.st_mode):
                raise ToolError("not_a_directory", "workspace parent is not a directory")
        return candidate


Handler = Callable[[dict[str, Any], ToolContext], Any]


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]
    handler: Handler
    risk: str = "low"  # low | medium | high
    requires_approval: bool = False
    enabled: bool = True

    def schema(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "parameters": copy.deepcopy(self.parameters),
            "requires_approval": self.requires_approval or self.risk == "high",
            "risk": self.risk,
        }


class ToolRegistry:
    def __init__(self, tools: Iterable[ToolSpec] | None = None) -> None:
        self._tools: dict[str, ToolSpec] = {}
        self._audit_lock = threading.RLock()
        self._audit: list[dict[str, Any]] = []
        for tool in tools or []:
            self.register(tool)

    @property
    def audit(self) -> list[dict[str, Any]]:
        with self._audit_lock:
            return copy.deepcopy(self._audit)

    def verify_audit(self) -> bool:
        with self._audit_lock:
            previous = "GENESIS"
            for entry in self._audit:
                if entry.get("prev") != previous:
                    return False
                body = {key: value for key, value in entry.items() if key != "hash"}
                try:
                    digest = hashlib.sha256(canonical(body).encode("utf-8")).hexdigest()
                except IdentityError:
                    return False
                if digest != entry.get("hash"):
                    return False
                previous = entry["hash"]
            return True

    def _record_audit(self, name: Any, result: ToolResult) -> None:
        safe_name = name if type(name) is str else type(name).__name__
        with self._audit_lock:
            entry = {
                "sequence": len(self._audit) + 1,
                "timestamp_ns": time.time_ns(),
                "tool": safe_name,
                "ok": result.ok,
                "error_code": result.error_code,
                "duration_ms": result.duration_ms,
                "prev": self._audit[-1]["hash"] if self._audit else "GENESIS",
            }
            entry["hash"] = hashlib.sha256(canonical(entry).encode("utf-8")).hexdigest()
            self._audit.append(entry)

    @staticmethod
    def _view(tool: ToolSpec) -> ToolSpec:
        # The callable is trusted registration input; copy the declarative
        # policy/metadata, not the callable or its private implementation state.
        return replace(tool, parameters=copy.deepcopy(tool.parameters))

    def register(self, tool: ToolSpec) -> None:
        if (not isinstance(tool, ToolSpec) or type(tool.name) is not str or not tool.name.strip()
                or tool.name != tool.name.strip() or type(tool.description) is not str
                or type(tool.parameters) is not dict or not callable(tool.handler)
                or tool.risk not in ("low", "medium", "high")
                or type(tool.requires_approval) is not bool or type(tool.enabled) is not bool):
            raise ValueError("invalid tool specification or policy")
        try:
            canonical(tool.parameters)
        except IdentityError as exc:
            raise ValueError("tool schema must be bounded typed JSON") from exc
        if tool.name in self._tools:
            raise ValueError(f"tool already registered: {tool.name}")
        self._tools[tool.name] = self._view(tool)

    def get(self, name: str) -> ToolSpec:
        try:
            return self._view(self._tools[name])
        except KeyError as exc:
            raise ToolError("unknown_tool", f"no such tool: {name}") from exc

    def names(self) -> list[str]:
        return sorted(name for name, tool in self._tools.items() if tool.enabled)

    def schemas(self) -> list[dict[str, Any]]:
        return [tool.schema() for tool in self._tools.values() if tool.enabled]

    def call(self, name: str, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        started = time.perf_counter()
        try:
            context.assert_workspace()
            tool = self.get(name)
            if not tool.enabled:
                raise ToolError("tool_disabled", f"tool is disabled: {name}")
            _validate_arguments(tool.parameters, arguments)
            authorized_arguments = copy.deepcopy(arguments)
            call = ToolCall(name=name, arguments=copy.deepcopy(authorized_arguments))
            if tool.requires_approval or tool.risk == "high":
                view = replace(tool, parameters=copy.deepcopy(tool.parameters))
                if context.approver is None or context.approver(call, view) is not True:
                    raise ToolError("approval_required", f"approval refused for {name}")
                try:
                    unchanged = (call.name == name and canonical(call.arguments) == canonical(authorized_arguments)
                                 and canonical(view.schema()) == canonical(tool.schema())
                                 and view.enabled is tool.enabled and view.requires_approval is tool.requires_approval
                                 and view.handler is tool.handler)
                except IdentityError:
                    unchanged = False
                if not unchanged:
                    raise ToolError("approval_scope_changed", "approval modified the proposed tool or arguments")
            context.assert_workspace()
            output = tool.handler(authorized_arguments, context)
            result = ToolResult(
                name=name, ok=True, output=output,
                duration_ms=int((time.perf_counter() - started) * 1000),
            )
        except ToolError as exc:
            result = ToolResult(
                name=name, ok=False, error=exc.message, error_code=exc.code,
                duration_ms=int((time.perf_counter() - started) * 1000),
            )
        except Exception as exc:  # handler bug or unexpected value
            result = ToolResult(
                name=name, ok=False, error=f"{type(exc).__name__}: {exc}",
                error_code="tool_failed",
                duration_ms=int((time.perf_counter() - started) * 1000),
            )
        self._record_audit(name, result)
        return result


# -- schema validation -------------------------------------------------------

_JSON_TYPES = {
    "string": str,
    "integer": int,
    "number": (int, float),
    "boolean": bool,
    "array": list,
    "object": dict,
}


def _validate_arguments(schema: dict[str, Any], arguments: dict[str, Any]) -> None:
    if not isinstance(arguments, dict):
        raise ToolError("invalid_arguments", "arguments must be a JSON object")
    try:
        canonical(arguments)
    except IdentityError as exc:
        raise ToolError("invalid_arguments", "arguments must be bounded typed JSON") from exc
    properties = schema.get("properties", {})
    required = set(schema.get("required", []))
    missing = required - set(arguments)
    if missing:
        raise ToolError("invalid_arguments", f"missing required: {sorted(missing)}")
    if schema.get("additionalProperties") is False:
        extra = set(arguments) - set(properties)
        if extra:
            raise ToolError("invalid_arguments", f"unexpected: {sorted(extra)}")
    for key, value in arguments.items():
        spec = properties.get(key)
        if not spec:
            continue
        expected = spec.get("type")
        if expected in _JSON_TYPES and not isinstance(value, _JSON_TYPES[expected]):
            raise ToolError("invalid_arguments", f"{key} must be {expected}")
        if expected == "integer" and isinstance(value, bool):
            raise ToolError("invalid_arguments", f"{key} must be integer, not boolean")
        if "enum" in spec and value not in spec["enum"]:
            raise ToolError("invalid_arguments", f"{key} must be one of {spec['enum']}")
        if expected == "array" and "items" in spec:
            item_type = spec["items"].get("type")
            if item_type in _JSON_TYPES:
                for item in value:
                    if not isinstance(item, _JSON_TYPES[item_type]):
                        raise ToolError("invalid_arguments", f"{key} items must be {item_type}")


# -- built-in handlers -------------------------------------------------------

_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY_OPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}


def _safe_eval(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _safe_eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
        left = _safe_eval(node.left)
        right = _safe_eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 12:
            raise ToolError("unsafe_expression", "exponent too large")
        return _BIN_OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return _UNARY_OPS[type(node.op)](_safe_eval(node.operand))
    raise ToolError("unsafe_expression", f"unsupported expression: {type(node).__name__}")


def calculator(arguments: dict[str, Any], context: ToolContext) -> dict[str, Any]:
    expression = str(arguments["expression"])
    if len(expression) > 200:
        raise ToolError("unsafe_expression", "expression too long")
    value = _safe_eval(ast.parse(expression, mode="eval"))
    if isinstance(value, float) and not math.isfinite(value):
        raise ToolError("invalid_result", "non-finite result")
    return {"value": value}


def _visible_entry(path: Path):
    try:
        info = path.lstat()
    except OSError:
        return None
    if stat.S_ISDIR(info.st_mode) or (stat.S_ISREG(info.st_mode) and info.st_nlink == 1):
        return info
    return None


def list_dir(arguments: dict[str, Any], context: ToolContext) -> dict[str, Any]:
    path = context.resolve(str(arguments.get("path", ".")))
    if not path.is_dir():
        raise ToolError("not_a_directory", f"not a directory: {path.name}")
    visible = [(child, info) for child in path.iterdir() if (info := _visible_entry(child)) is not None]
    entries = []
    for child, info in sorted(visible, key=lambda pair: (stat.S_ISREG(pair[1].st_mode), pair[0].name.lower()))[:200]:
        regular = stat.S_ISREG(info.st_mode)
        entries.append({"name": child.name, "type": "file" if regular else "directory",
                        "size": info.st_size if regular else None})
    return {"path": str(path.relative_to(context.workspace)), "entries": entries}


def _open_regular(path, flags):
    fd = os.open(path, flags | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0), 0o600)
    try:
        actual = os.fstat(fd)
        if not stat.S_ISREG(actual.st_mode) or actual.st_nlink != 1:
            raise ToolError("path_linked", "workspace file must be an unlinked regular file")
        observed = path.lstat()
        if (observed.st_dev, observed.st_ino) != (actual.st_dev, actual.st_ino) or not stat.S_ISREG(observed.st_mode):
            raise ToolError("path_changed", "workspace file changed")
        return fd, actual
    except BaseException:
        os.close(fd)
        raise


def read_file(arguments: dict[str, Any], context: ToolContext) -> dict[str, Any]:
    path = context.resolve(str(arguments["path"]))
    if not path.is_file():
        raise ToolError("not_a_file", f"not a file: {path.name}")
    fd, info = _open_regular(path, os.O_RDONLY)
    with os.fdopen(fd, "rb") as file:
        if info.st_size > context.max_bytes:
            raise ToolError("file_too_large", f"file exceeds {context.max_bytes} bytes")
        raw = file.read(context.max_bytes+1)
    if len(raw) > context.max_bytes:
        raise ToolError("file_too_large", f"file exceeds {context.max_bytes} bytes")
    return {"path": str(path.relative_to(context.workspace)),
            "content": raw.decode("utf-8", errors="replace")}


def write_file(arguments: dict[str, Any], context: ToolContext) -> dict[str, Any]:
    path = context.resolve(str(arguments["path"]))
    content = str(arguments["content"]).encode("utf-8")
    if len(content) > context.max_bytes:
        raise ToolError("file_too_large", "content exceeds limit")
    path.parent.mkdir(parents=True, exist_ok=True)
    # Check newly created parent paths again before opening the leaf.
    path = context.resolve(str(arguments["path"]))
    fd, _ = _open_regular(path, os.O_WRONLY | os.O_CREAT)
    with os.fdopen(fd, "wb") as file:
        os.ftruncate(file.fileno(), 0)
        file.write(content)
    return {"path": str(path.relative_to(context.workspace)), "bytes": len(content)}


def search_files(arguments: dict[str, Any], context: ToolContext) -> dict[str, Any]:
    import fnmatch

    pattern = str(arguments.get("pattern", "*"))
    root = context.resolve(str(arguments.get("path", ".")))
    limit = int(arguments.get("limit", 50))
    matches = []
    for directory, dirs, files in os.walk(root, followlinks=False):
        parent = Path(directory)
        dirs[:] = sorted(name for name in dirs
                         if (info := _visible_entry(parent / name)) is not None and stat.S_ISDIR(info.st_mode))
        for name in sorted(files):
            path = parent / name
            info = _visible_entry(path)
            if info is not None and stat.S_ISREG(info.st_mode) and fnmatch.fnmatch(name, pattern):
                matches.append(str(path.relative_to(context.workspace)))
                if len(matches) >= limit:
                    return {"matches": matches}
    return {"matches": matches}


def now(arguments: dict[str, Any], context: ToolContext) -> dict[str, Any]:
    return {"unix": time.time(), "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}


def http_get(arguments: dict[str, Any], context: ToolContext) -> dict[str, Any]:
    if not context.allow_network:
        raise ToolError("network_denied", "network is not enabled for this context")
    import urllib.request

    url = str(arguments["url"])
    if not url.startswith(("https://", "http://")):
        raise ToolError("invalid_url", "url must be http(s)")
    request = urllib.request.Request(url, headers={"User-Agent": "Genesis/0.1"})
    with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
        body = response.read(min(context.max_bytes, 500_000))
    return {"status": response.status, "body": body.decode("utf-8", errors="replace")[:500_000]}


def _register_workspace_read_tools(registry: ToolRegistry) -> None:
    registry.register(ToolSpec(
        name="list_dir",
        description="List files and directories inside the workspace.",
        parameters={
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "additionalProperties": False,
        },
        handler=list_dir,
    ))
    registry.register(ToolSpec(
        name="read_file",
        description="Read a UTF-8 text file inside the workspace.",
        parameters={
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
            "additionalProperties": False,
        },
        handler=read_file,
    ))
    registry.register(ToolSpec(
        name="search_files",
        description="Find files by glob pattern inside the workspace.",
        parameters={
            "type": "object",
            "properties": {"pattern": {"type": "string"}, "path": {"type": "string"}},
            "required": ["pattern"],
            "additionalProperties": False,
        },
        handler=search_files,
    ))


def read_only_registry() -> ToolRegistry:
    """Workspace retrieval tools only; no write, network, or unrelated tools."""
    registry = ToolRegistry()
    _register_workspace_read_tools(registry)
    return registry


def default_registry() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(ToolSpec(
        name="calculator",
        description="Evaluate a basic arithmetic expression. Use instead of mental arithmetic.",
        parameters={
            "type": "object",
            "properties": {"expression": {"type": "string", "description": "Arithmetic expression"}},
            "required": ["expression"],
            "additionalProperties": False,
        },
        handler=calculator,
    ))
    _register_workspace_read_tools(registry)
    registry.register(ToolSpec(
        name="write_file",
        description="Write a UTF-8 text file inside the workspace. Requires approval.",
        parameters={
            "type": "object",
            "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
            "required": ["path", "content"],
            "additionalProperties": False,
        },
        handler=write_file,
        risk="high",
        requires_approval=True,
    ))
    registry.register(ToolSpec(
        name="now",
        description="Return the current UTC time.",
        parameters={"type": "object", "properties": {}, "additionalProperties": False},
        handler=now,
    ))
    registry.register(ToolSpec(
        name="http_get",
        description="Fetch a URL. Disabled unless the context explicitly enables network.",
        parameters={
            "type": "object",
            "properties": {"url": {"type": "string"}},
            "required": ["url"],
            "additionalProperties": False,
        },
        handler=http_get,
        risk="high",
        requires_approval=True,
    ))
    return registry


# -- model output parsing ----------------------------------------------------

def parse_tool_calls(text: str) -> list[ToolCall]:
    """Extract tool proposals from model output.

    Accepts the native control-token form and a fenced JSON fallback (useful for
    small models still learning the exact format). Malformed blocks are ignored
    and surfaced by the caller as a format error.
    """
    calls: list[ToolCall] = []
    for match in TOOL_CALL_RE.finditer(text):
        call = _parse_call_json(match.group(1))
        if call:
            calls.append(call)
    if not calls:
        for match in FENCED_JSON_RE.finditer(text):
            call = _parse_call_json(match.group(1))
            if call:
                calls.append(call)
    return calls


def _parse_call_json(raw: str) -> ToolCall | None:
    raw = raw.strip()
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    name = data.get("name") or data.get("tool")
    arguments = data.get("arguments", data.get("args", {}))
    if not isinstance(name, str) or not isinstance(arguments, dict):
        return None
    return ToolCall(name=name, arguments=arguments)


def render_tool_result(result: ToolResult) -> str:
    return "<|tool_result|>" + json.dumps(result.to_dict(), ensure_ascii=False) + "<|/tool_result|>"
