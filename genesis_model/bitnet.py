"""Experimental BitNet-style ternary linear layers.

This keeps master weights in floating point and applies ternary weight and
int8-range activation quantisation with a straight-through estimator. It is
quantization-aware training, not a packed low-bit inference runtime.
"""
from __future__ import annotations

import torch
from torch import nn
from torch.nn import functional as F


class BitLinear(nn.Linear):
    """Linear layer with ternary absmean weights and per-token int8 activations."""

    def quantized_weight(self) -> torch.Tensor:
        weight = self.weight.float()
        scale = weight.abs().mean().clamp_min(torch.finfo(weight.dtype).eps)
        quantized = torch.round(weight / scale).clamp(-1, 1) * scale
        return weight + (quantized - weight).detach()

    def forward(self, inputs: torch.Tensor) -> torch.Tensor:
        values = inputs.float()
        max_abs = values.abs().amax(dim=-1, keepdim=True)
        scale = max_abs.clamp_min(torch.finfo(values.dtype).eps) / 127
        quantized = torch.round(values / scale).clamp(-127, 127) * scale
        quantized_inputs = values + (quantized - values).detach()

        dtype = torch.promote_types(inputs.dtype, self.weight.dtype)
        bias = self.bias.to(dtype) if self.bias is not None else None
        return F.linear(
            quantized_inputs.to(dtype),
            self.quantized_weight().to(dtype),
            bias,
        )
