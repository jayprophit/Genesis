"""Evaluation: honest measurements, no invented scores.

Metrics implemented here:
  * bits-per-byte / perplexity on held-out text;
  * tool-call format validity and tool-name accuracy;
  * decode throughput on the actual device.

A high score on the synthetic shape set is NOT evidence of real visual
understanding; the report labels every metric with its dataset.
"""
from __future__ import annotations

import hashlib
import json
import math
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import torch

from .checkpoint import load_checkpoint
from .generate import generate_text
from .model import GenesisModel
from .tokenizer import EOS, Tokenizer
from .tools import TOOL_CALL_RE


def _unique_json_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key")
        result[key] = value
    return result


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"invalid JSON constant: {value}")


@dataclass
class EvalReport:
    checkpoint: str
    parameters: int
    vocab_size: int
    metrics: dict
    notes: list[str]

    def to_dict(self) -> dict:
        return {
            "checkpoint": self.checkpoint,
            "parameters": self.parameters,
            "vocab_size": self.vocab_size,
            "metrics": self.metrics,
            "notes": self.notes,
        }


@torch.inference_mode()
def perplexity(
    model: GenesisModel,
    tokenizer: Tokenizer,
    text: str,
    *,
    block_size: int = 256,
    max_blocks: int = 16,
) -> dict:
    ids = tokenizer.encode(text)
    if len(ids) < 3:
        return {"tokens": len(ids), "loss": None, "perplexity": None, "bits_per_byte": None}
    device = next(model.parameters()).device
    losses = []
    total_nats = 0.0
    total_tokens = 0
    bytes_count = 0
    for start in range(0, min(len(ids) - 1, block_size * max_blocks), block_size):
        chunk = ids[start: start + block_size + 1]
        if len(chunk) < 2:
            continue
        x = torch.tensor([chunk[:-1]], dtype=torch.long, device=device)
        y = torch.tensor([chunk[1:]], dtype=torch.long, device=device)
        _, loss = model(x, targets=y)
        value = float(loss)
        losses.append(value)
        total_nats += value * y.numel()
        total_tokens += y.numel()
        bytes_count += len(tokenizer.decode(chunk))
    mean_loss = total_nats / total_tokens if total_tokens else None
    return {
        "tokens": len(ids),
        "blocks": len(losses),
        "scored_tokens": total_tokens,
        "bytes": bytes_count,
        "loss": round(mean_loss, 6) if mean_loss is not None else None,
        "perplexity": round(math.exp(mean_loss), 4) if mean_loss is not None else None,
        # Cross-entropy is nats per token. Bits per byte needs the byte count of
        # the same text, otherwise the number is not comparable across tokenizers.
        "bits_per_byte": (
            round(total_nats / math.log(2) / bytes_count, 6)
            if mean_loss is not None and bytes_count
            else None
        ),
    }


@torch.inference_mode()
def tool_format_accuracy(
    model: GenesisModel,
    tokenizer: Tokenizer,
    cases: Sequence[dict],
    *,
    max_cases: int | None = None,
    max_new_tokens: int = 96,
) -> dict:
    valid = 0
    named = 0
    attempted = 0
    details = []
    selected_cases = cases if max_cases is None else cases[:max_cases]
    for case in selected_cases:
        prompt = case["prompt"]
        expected = case["expected_tool"]
        output = generate_text(
            model, tokenizer, prompt, max_new_tokens=max_new_tokens,
            system="You are Genesis.",
            tools=case["tools"],
            temperature=0.0, top_k=None,
        )
        matches = list(TOOL_CALL_RE.finditer(output))
        call = None
        if (len(matches) == 1
                and not output[:matches[0].start()].strip()
                and not output[matches[0].end():].strip()):
            try:
                payload = json.loads(
                    matches[0].group(1),
                    object_pairs_hook=_unique_json_object,
                    parse_constant=_reject_json_constant,
                )
            except (json.JSONDecodeError, ValueError):
                payload = None
            available_names = {tool["name"] for tool in case["tools"]}
            if (isinstance(payload, dict)
                    and set(payload) == {"name", "arguments"}
                    and isinstance(payload["name"], str)
                    and isinstance(payload["arguments"], dict)
                    and payload["name"] in available_names):
                call = payload
        attempted += 1
        if call is not None:
            valid += 1
            if call["name"] == expected:
                named += 1
        details.append({
            "id": case.get("id"),
            "prompt": prompt,
            "expected": expected,
            "output": output,
            "format_valid": call is not None,
            "parsed": call["name"] if call is not None else None,
        })
    return {
        "cases": attempted,
        "format_valid": valid,
        "correct_tool": named,
        "format_rate": round(valid / attempted, 4) if attempted else None,
        "tool_accuracy": round(named / attempted, 4) if attempted else None,
        "details": details,
    }


def load_tool_cases(path: str | Path) -> tuple[list[dict], str]:
    """Load and validate a JSONL tool-evaluation set, returning its SHA-256."""
    data = Path(path).read_bytes()
    cases = []
    seen_ids = set()
    for line_number, raw_line in enumerate(data.splitlines(), start=1):
        if not raw_line.strip():
            continue
        try:
            case = json.loads(raw_line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}:{line_number}: invalid JSON") from exc
        if not isinstance(case, dict):
            raise ValueError(f"{path}:{line_number}: case must be an object")
        case_id = case.get("id")
        prompt = case.get("prompt")
        expected = case.get("expected_tool")
        tools = case.get("tools")
        if (not isinstance(case_id, str) or not case_id.strip()
                or case_id in seen_ids
                or not isinstance(prompt, str) or not prompt.strip()
                or not isinstance(expected, str) or not expected.strip()
                or not isinstance(tools, list) or not tools):
            raise ValueError(f"{path}:{line_number}: invalid or duplicate case fields")
        names = []
        for tool in tools:
            if (not isinstance(tool, dict)
                    or not isinstance(tool.get("name"), str)
                    or not tool["name"].strip()
                    or not isinstance(tool.get("description"), str)
                    or not isinstance(tool.get("parameters"), dict)):
                raise ValueError(f"{path}:{line_number}: invalid tool schema")
            names.append(tool["name"])
        if len(names) != len(set(names)) or expected not in names:
            raise ValueError(f"{path}:{line_number}: expected tool must appear exactly once")
        seen_ids.add(case_id)
        cases.append(case)
    if not cases:
        raise ValueError(f"{path}: evaluation set is empty")
    return cases, hashlib.sha256(data).hexdigest()


@torch.inference_mode()
def decode_throughput(
    model: GenesisModel, tokenizer: Tokenizer, *, new_tokens: int = 32
) -> dict:
    prompt = "Genesis is"
    ids = tokenizer.encode(prompt)
    start = time.perf_counter()
    output = model.generate_ids(ids, max_new_tokens=new_tokens, temperature=0.0, top_k=None)
    elapsed = time.perf_counter() - start
    return {
        "generated_tokens": len(output),
        "seconds": round(elapsed, 4),
        "tokens_per_second": round(len(output) / elapsed, 2) if elapsed else None,
        "device": str(next(model.parameters()).device),
    }


TOOL_CASES = [
    {
        "prompt": "What is 12 * 9?",
        "expected_tool": "calculator",
        "tools": [{"name": "calculator", "description": "Evaluate arithmetic."}],
    },
    {
        "prompt": "List the files in the current folder.",
        "expected_tool": "list_dir",
        "tools": [{"name": "list_dir", "description": "List a directory inside the workspace."}],
    },
    {
        "prompt": "Read README.md.",
        "expected_tool": "read_file",
        "tools": [{"name": "read_file", "description": "Read a file inside the workspace."}],
    },
    {
        "prompt": "What time is it in UTC?",
        "expected_tool": "now",
        "tools": [{"name": "now", "description": "Return the current UTC time."}],
    },
]


def run_evaluation(
    checkpoint: str | Path,
    *,
    corpus: str | None = None,
    device: str = "cpu",
    include_tool_cases: bool = True,
    tool_cases_path: str | Path | None = None,
) -> EvalReport:
    model, tokenizer, meta = load_checkpoint(checkpoint, map_location=device)
    model.to(device)
    metrics: dict = {}
    notes = [
        "Perplexity is only comparable on the same tokenizer and held-out corpus.",
        "Tool-format validity requires one exact native call envelope with valid JSON, fields, and an offered tool name; it does not validate argument schemas or execute tools.",
        "Expected-tool accuracy measures tool selection, not task success.",
        "Synthetic-shape caption scores do not establish real-world visual understanding.",
    ]
    if corpus:
        metrics["text"] = perplexity(model, tokenizer, Path(corpus).read_text(encoding="utf-8"))
    if include_tool_cases:
        cases = TOOL_CASES
        if tool_cases_path is not None:
            cases, dataset_sha256 = load_tool_cases(tool_cases_path)
            metrics["tool_format_dataset"] = {
                "path": str(tool_cases_path),
                "sha256": dataset_sha256,
                "cases": len(cases),
            }
        metrics["tool_format"] = tool_format_accuracy(
            model, tokenizer, cases, max_cases=len(cases)
        )
    metrics["throughput"] = decode_throughput(model, tokenizer)
    metrics["training"] = {
        "steps": meta.steps,
        "tokens_seen": meta.tokens_seen,
        "corpus_sha256": meta.corpus_sha256,
        "sft_sha256": meta.sft_sha256,
    }
    return EvalReport(
        checkpoint=str(checkpoint),
        parameters=model.num_parameters(),
        vocab_size=tokenizer.vocab_size,
        metrics=metrics,
        notes=notes,
    )
