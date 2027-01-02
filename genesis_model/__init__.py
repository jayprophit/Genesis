"""Genesis: an independently trained multimodal agent model.

Heavy torch modules are loaded lazily so stdlib-only runtime/integration modules
remain importable on workers without torch installed.
"""
from __future__ import annotations

from importlib import import_module

__version__ = "0.1.0"

_LAZY = {
    "PRESETS": "config", "ModelConfig": "config", "VisionConfig": "config",
    "GenesisModel": "model", "KVCache": "model",
    "Tokenizer": "tokenizer",
    "load_checkpoint": "checkpoint", "save_checkpoint": "checkpoint",
    "GenesisAgent": "agent", "GenesisModelBackend": "agent", "ScriptedBackend": "agent",
    "OpenAICompatibleBackend": "openai_compatible_backend",
    "ToolRegistry": "tools", "ToolSpec": "tools", "ToolContext": "tools",
    "default_registry": "tools", "parse_tool_calls": "tools",
    "TrainConfig": "train", "train": "train",
    "GenesisRuntime": "runtime", "Ghost": "ghost",
}

__all__ = [
    "PRESETS", "ModelConfig", "VisionConfig",
    "GenesisModel", "KVCache", "Tokenizer",
    "load_checkpoint", "save_checkpoint",
    "GenesisAgent", "GenesisModelBackend", "ScriptedBackend",
    "OpenAICompatibleBackend",
    "ToolRegistry", "ToolSpec", "ToolContext", "default_registry", "parse_tool_calls",
    "TrainConfig", "train", "GenesisRuntime", "Ghost",
]


def __getattr__(name):
    if name in _LAZY:
        module = import_module("." + _LAZY[name], __name__)
        value = getattr(module, name)
        globals()[name] = value
        return value
    raise AttributeError("module %r has no attribute %r" % (__name__, name))
