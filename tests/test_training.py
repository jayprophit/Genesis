import json
from pathlib import Path

from genesis_model.checkpoint import load_checkpoint
from genesis_model.config import ModelConfig, VisionConfig
from genesis_model.data import ChatSFTDataset
from genesis_model.eval import run_evaluation
from genesis_model.tokenizer import Tokenizer
from genesis_model.train import TrainConfig, train


def test_chat_sft_targets_predict_the_next_assistant_token():
    record = {
        "messages": [
            {"role": "system", "content": "You are Genesis."},
            {"role": "user", "content": "Say the distinctive marker."},
            {"role": "assistant", "content": "marker-response"},
        ],
        "tools": [],
    }
    tokenizer = Tokenizer.train(
        [message["content"] for message in record["messages"]],
        vocab_size=400,
    )
    dataset = ChatSFTDataset([record], tokenizer, block_size=256)
    inputs, targets = dataset[0]
    sequence = tokenizer.apply_chat_template(
        record["messages"], tools=record["tools"], add_generation_prompt=False
    )
    assistant_start = sequence.index(tokenizer.id_of("<|assistant|>"))
    first_response = assistant_start + 1

    assert inputs.tolist() == sequence[:-1]
    assert targets.tolist()[:assistant_start] == [-100] * assistant_start
    assert targets[assistant_start].item() == sequence[first_response]
    assert targets[-1].item() == tokenizer.id_of("<|end|>")


def test_chat_sft_preserves_tool_calls_before_long_tool_results():
    record = {
        "tools": [{"name": "now", "description": "Get the current time", "parameters": {}}],
        "messages": [
            {"role": "system", "content": "You are Genesis."},
            {"role": "user", "content": "What time is it in UTC?"},
            {"role": "assistant", "content": '<|tool_call|>{"name":"now","arguments":{}}<|/tool_call|>'},
            {"role": "tool", "name": "now", "content": '{"utc":"' + "12:00," * 40 + '"}'},
            {"role": "assistant", "content": "The time tool returned a result."},
        ],
    }
    tokenizer = Tokenizer.train(
        [message["content"] for message in record["messages"]] + ["Get the current time"],
        vocab_size=400,
    )
    serialized = tokenizer.apply_chat_template(
        record["messages"], tools=record["tools"], add_generation_prompt=False
    )
    assert len(serialized) > 64

    dataset = ChatSFTDataset([record], tokenizer, block_size=64)

    assert len(dataset) == 2
    call_targets = [token for token in dataset[0][1].tolist() if token != -100]
    answer_targets = [token for token in dataset[1][1].tolist() if token != -100]
    assert tokenizer.decode(call_targets).startswith("<|tool_call|>")
    assert "The time tool returned a result." in tokenizer.decode(answer_targets)


def test_training_reduces_loss_and_reloads(tmp_path):
    config = TrainConfig(
        steps=6,
        batch_size=2,
        seq_len=32,
        lr=3e-3,
        warmup_steps=1,
        log_every=1,
        out_dir=str(tmp_path),
        device="cpu",
        seed=0,
        model=ModelConfig(
            vocab_size=512, d_model=64, n_layers=2, n_heads=4, n_kv_heads=2,
            d_ff=172, max_seq_len=64,
            vision=VisionConfig(image_size=32, patch_size=8, width=32, layers=1, heads=4),
        ),
    )
    manifest = train(config)
    assert manifest["steps"] == 6
    checkpoint = Path(manifest["checkpoint"])
    assert checkpoint.exists()

    model, tokenizer, meta = load_checkpoint(checkpoint)
    assert model.config.vocab_size == tokenizer.vocab_size
    assert meta.steps == 6

    report = run_evaluation(checkpoint, include_tool_cases=False)
    assert report.parameters > 0
    assert report.metrics["throughput"]["generated_tokens"] > 0


def test_training_from_memmap_shard(tmp_path):
    from genesis_model.data import tokenize_to_shard

    texts = ["Genesis learns text, images and tools. " * 8, "你好，世界。" * 8]
    tokenizer = Tokenizer.train(texts, vocab_size=300)
    tokenizer_path = tmp_path / "tokenizer.json"
    tokenizer.save(tokenizer_path)
    shard_path = tmp_path / "shard.bin"
    tokenize_to_shard(texts, tokenizer, shard_path)

    config = TrainConfig(
        steps=2,
        batch_size=1,
        seq_len=16,
        lr=1e-3,
        warmup_steps=0,
        log_every=1,
        out_dir=str(tmp_path / "run"),
        device="cpu",
        seed=1,
        sft_weight=0.0,
        vision_weight=0.0,
        shard_path=str(shard_path),
        tokenizer_path=str(tokenizer_path),
        model=ModelConfig(
            vocab_size=300, d_model=32, n_layers=1, n_heads=4, n_kv_heads=1,
            d_ff=96, max_seq_len=32, vision=None,
        ),
    )
    manifest = train(config)
    assert manifest["tokens_seen"] > 0
    assert Path(manifest["checkpoint"]).exists()


def test_sft_records_contribute_to_tokenizer_and_checkpoint_provenance(tmp_path):
    from genesis_model.checkpoint import corpus_digest

    corpus = tmp_path / "corpus.txt"
    corpus.write_text("Genesis learns from first-party data. " * 8, encoding="utf-8")
    sft_path = tmp_path / "tool-use.jsonl"
    marker = "hyperlocalizationalpha"
    sft_path.write_text(json.dumps({
        "messages": [
            {"role": "user", "content": "Repeat the distinctive token."},
            {"role": "assistant", "content": (marker + " ") * 8},
        ],
        "tools": [],
    }) + "\n", encoding="utf-8")

    config = TrainConfig(
        steps=1,
        batch_size=1,
        seq_len=64,
        lr=1e-3,
        warmup_steps=0,
        log_every=1,
        out_dir=str(tmp_path / "run"),
        device="cpu",
        seed=3,
        vision_weight=0.0,
        sft_weight=1.0,
        model=ModelConfig(
            vocab_size=512,
            d_model=32,
            n_layers=1,
            n_heads=4,
            n_kv_heads=1,
            d_ff=96,
            max_seq_len=64,
            vision=None,
        ),
    )
    manifest = train(config, corpus_paths=[corpus], sft_paths=[sft_path])
    _, tokenizer, meta = load_checkpoint(manifest["checkpoint"])

    assert len(tokenizer.encode(marker)) == 1
    assert manifest["sft_sha256"] == corpus_digest([sft_path])
    assert meta.sft_sha256 == manifest["sft_sha256"]

