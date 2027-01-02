import hashlib
import json
from pathlib import Path

import pytest

from genesis_model import eval as eval_module


def test_tool_format_eval_uses_training_chat_and_tool_context(monkeypatch):
    observed = {}

    def fake_generate_text(model, tokenizer, prompt, **kwargs):
        observed.update(prompt=prompt, **kwargs)
        return '<|tool_call|>{"name":"calculator","arguments":{"expression":"12 * 9"}}<|/tool_call|>'

    monkeypatch.setattr(eval_module, "generate_text", fake_generate_text)
    case = eval_module.TOOL_CASES[0]

    report = eval_module.tool_format_accuracy(
        object(), object(), [case], max_cases=1
    )

    assert observed["prompt"] == case["prompt"]
    assert observed["system"] == "You are Genesis."
    assert observed["tools"] == case["tools"]
    assert report["format_valid"] == 1
    assert report["correct_tool"] == 1


def test_heldout_tool_evaluation_loads_hashed_jsonl(tmp_path):
    case = {
        "id": "read-one",
        "prompt": "Read a file.",
        "expected_tool": "read_file",
        "tools": [{
            "name": "read_file",
            "description": "Read a file.",
            "parameters": {"type": "object"},
        }],
    }
    path = tmp_path / "cases.jsonl"
    path.write_text(json.dumps(case) + "\n", encoding="utf-8")

    cases, digest = eval_module.load_tool_cases(path)

    assert cases == [case]
    assert digest == hashlib.sha256(path.read_bytes()).hexdigest()


def test_heldout_tool_evaluation_rejects_duplicate_case_ids(tmp_path):
    case = {
        "id": "duplicate",
        "prompt": "Read a file.",
        "expected_tool": "read_file",
        "tools": [{
            "name": "read_file",
            "description": "Read a file.",
            "parameters": {"type": "object"},
        }],
    }
    path = tmp_path / "cases.jsonl"
    path.write_text("\n".join(json.dumps(case) for _ in range(2)), encoding="utf-8")

    with pytest.raises(ValueError, match="invalid or duplicate case fields"):
        eval_module.load_tool_cases(path)


def test_tool_format_eval_scores_every_case_and_requires_exact_native_envelope(monkeypatch):
    cases = [{
        "id": str(index),
        "prompt": f"Prompt {index}",
        "expected_tool": "calculator",
        "tools": [{"name": "calculator"}],
    } for index in range(10)]
    outputs = iter(
        ['<|tool_call|>{"name":"calculator","arguments":{}}<|/tool_call|>'] * 8
        + [
            '```json\n{"name":"calculator","arguments":{}}\n```',
            '<|tool_call|>{"name":"other","name":"calculator","arguments":{}}<|/tool_call|>',
        ]
    )
    monkeypatch.setattr(eval_module, "generate_text", lambda *args, **kwargs: next(outputs))

    report = eval_module.tool_format_accuracy(object(), object(), cases)

    assert report["cases"] == 10
    assert report["format_valid"] == 8
    assert report["correct_tool"] == 8
    assert all(not detail["format_valid"] for detail in report["details"][-2:])


def test_repository_heldout_tool_set_is_well_formed_and_not_truncated():
    cases, digest = eval_module.load_tool_cases("data/evaluation/tool_use_heldout.jsonl")
    assert len(cases) == 12
    assert len(digest) == 64
    assert len({case["id"] for case in cases}) == len(cases)


def test_run_evaluation_records_heldout_dataset_hash_and_scores_all_cases(monkeypatch):
    class Model:
        def to(self, device):
            return self

        def num_parameters(self):
            return 1

    class Tokenizer:
        vocab_size = 8

    class Metadata:
        steps = 3
        tokens_seen = 9
        corpus_sha256 = "corpus-hash"
        sft_sha256 = "sft-hash"

    monkeypatch.setattr(
        eval_module, "load_checkpoint",
        lambda *args, **kwargs: (Model(), Tokenizer(), Metadata()),
    )
    monkeypatch.setattr(
        eval_module, "generate_text",
        lambda model, tokenizer, prompt, **kwargs:
            f'<|tool_call|>{{"name":"{kwargs["tools"][0]["name"]}","arguments":{{}}}}<|/tool_call|>',
    )
    monkeypatch.setattr(
        eval_module, "decode_throughput", lambda *args, **kwargs: {"tokens_per_second": 1}
    )

    report = eval_module.run_evaluation(
        "unused.pt", tool_cases_path="data/evaluation/tool_use_heldout.jsonl"
    )
    metrics = report.metrics

    assert metrics["tool_format_dataset"]["cases"] == 12
    assert metrics["tool_format_dataset"]["sha256"] == hashlib.sha256(
        Path("data/evaluation/tool_use_heldout.jsonl").read_bytes()
    ).hexdigest()
    assert metrics["tool_format"]["cases"] == 12
    assert metrics["tool_format"]["format_valid"] == 12
    assert metrics["tool_format"]["correct_tool"] == 12
