"""Local checkpoint rollback coverage using disposable model artifacts."""
import torch

from genesis_model.checkpoint import CheckpointMeta, load_checkpoint, save_checkpoint
from genesis_model.config import ModelConfig
from genesis_model.model import GenesisModel
from genesis_model.tokenizer import Tokenizer


def test_loading_previous_checkpoint_restores_saved_model_state(tmp_path):
    tokenizer = Tokenizer()
    config = ModelConfig(
        vocab_size=tokenizer.vocab_size, d_model=16, n_layers=1, n_heads=4, n_kv_heads=1,
        d_ff=24, max_seq_len=16, vision=None,
    )
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(7)
        model = GenesisModel(config)
    previous_path = tmp_path / "previous.pt"
    current_path = tmp_path / "current.pt"

    save_checkpoint(
        previous_path, model, tokenizer,
        CheckpointMeta(name="rollback-fixture", steps=1),
    )
    previous_state = {
        name: tensor.detach().clone()
        for name, tensor in model.state_dict().items()
    }

    with torch.no_grad():
        for parameter in model.parameters():
            parameter.add_(1)
    save_checkpoint(
        current_path, model, tokenizer,
        CheckpointMeta(name="rollback-fixture", steps=2),
    )

    current_model, _, current_meta = load_checkpoint(current_path)
    restored_model, restored_tokenizer, restored_meta = load_checkpoint(previous_path)

    assert current_meta.steps == 2
    assert restored_meta.steps == 1
    assert restored_tokenizer.to_dict() == tokenizer.to_dict()
    assert any(
        not torch.equal(current_model.state_dict()[name], previous_tensor)
        for name, previous_tensor in previous_state.items()
    )
    for name, previous_tensor in previous_state.items():
        assert torch.equal(restored_model.state_dict()[name], previous_tensor)
