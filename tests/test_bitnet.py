import torch

from genesis_model.bitnet import BitLinear
from genesis_model.cli import build_parser
from genesis_model.config import ModelConfig
from genesis_model.model import GenesisModel


def test_bitlinear_uses_ternary_weights_and_backpropagates():
    layer = BitLinear(4, 2, bias=False)
    with torch.no_grad():
        layer.weight.copy_(torch.tensor([
            [0.1, 0.2, 0.4, -0.8],
            [-0.3, 0.7, 0.0, -0.2],
        ]))

    scale = layer.weight.detach().abs().mean()
    quantized = layer.quantized_weight().detach() / scale
    assert set(quantized.round().flatten().tolist()) <= {-1.0, 0.0, 1.0}

    inputs = torch.randn(2, 3, 4, requires_grad=True)
    output = layer(inputs)
    assert output.shape == (2, 3, 2)
    output.square().mean().backward()
    assert inputs.grad is not None
    assert layer.weight.grad is not None
    assert torch.isfinite(layer.weight.grad).all()


def test_bitnet_quantization_is_used_by_decoder_and_checkpoint_config():
    config = ModelConfig(
        vocab_size=300,
        d_model=32,
        n_layers=1,
        n_heads=4,
        n_kv_heads=1,
        d_ff=96,
        max_seq_len=32,
        quantization="bitnet_1_58",
        vision=None,
    )
    model = GenesisModel(config)
    assert isinstance(model.blocks[0].attn.q_proj, BitLinear)
    assert isinstance(model.blocks[0].mlp.gate, BitLinear)
    restored = ModelConfig.from_dict(config.to_dict())
    assert restored.quantization == "bitnet_1_58"


def test_training_cli_exposes_experimental_bitnet_mode():
    args = build_parser().parse_args([
        "train", "--quantization", "bitnet_1_58",
    ])
    assert args.quantization == "bitnet_1_58"
