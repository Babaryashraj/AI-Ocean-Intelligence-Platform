"""Strict loader for TsinghuaCorals/bioclip-2.5-reefnet-bleaching-lora.

Implements the exact `CompatibleMultiheadAttention` split from the official
`GobusMax/species_atlas` repository (`src/species_atlas/bioclip/compatible_attention.py`)
so PyTorch's fused `nn.MultiheadAttention.in_proj_weight` is decomposed into
separate `q_proj`, `k_proj`, and `v_proj` Linear layers before wrapping the
vision encoder with PEFT LoRA (`r=32, alpha=64, target_modules=[q_proj, k_proj,
v_proj, out_proj, c_fc, c_proj]`).

All 386 trained tensors (384 LoRA adapter tensors + 2 classifier tensors) are
verified explicitly — missing or unexpected keys raise a RuntimeError rather
than being silently ignored.
"""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

import open_clip
import torch
import torch.nn as nn
import torch.nn.functional as F
from peft import LoraConfig, get_peft_model
from PIL import Image
from safetensors import safe_open
from torchvision import transforms

logger = logging.getLogger("ai_ocean_intelligence.coral_bleaching")

LABELS: List[str] = ["healthy hard coral", "bleached hard coral"]


class CompatibleMultiheadAttention(nn.Module):
    """Unfused MultiheadAttention matching `species_atlas` LoRA targets."""

    def __init__(self, original_mha: nn.MultiheadAttention, num_heads: int):
        super().__init__()
        self.embed_dim = original_mha.embed_dim
        self.num_heads = num_heads
        self.head_dim = self.embed_dim // num_heads
        self.batch_first = original_mha.batch_first

        has_bias = original_mha.in_proj_bias is not None
        self.q_proj = nn.Linear(self.embed_dim, self.embed_dim, bias=has_bias)
        self.k_proj = nn.Linear(self.embed_dim, self.embed_dim, bias=has_bias)
        self.v_proj = nn.Linear(self.embed_dim, self.embed_dim, bias=has_bias)

        with torch.no_grad():
            self.q_proj.weight.copy_(original_mha.in_proj_weight[: self.embed_dim, :])
            self.k_proj.weight.copy_(
                original_mha.in_proj_weight[self.embed_dim : 2 * self.embed_dim, :]
            )
            self.v_proj.weight.copy_(
                original_mha.in_proj_weight[2 * self.embed_dim :, :]
            )
            if has_bias:
                self.q_proj.bias.copy_(original_mha.in_proj_bias[: self.embed_dim])
                self.k_proj.bias.copy_(
                    original_mha.in_proj_bias[self.embed_dim : 2 * self.embed_dim]
                )
                self.v_proj.bias.copy_(original_mha.in_proj_bias[2 * self.embed_dim :])

        out_has_bias = original_mha.out_proj.bias is not None
        self.out_proj = nn.Linear(self.embed_dim, self.embed_dim, bias=out_has_bias)
        with torch.no_grad():
            self.out_proj.weight.copy_(original_mha.out_proj.weight)
            if out_has_bias:
                self.out_proj.bias.copy_(original_mha.out_proj.bias)

    def forward(
        self,
        query: torch.Tensor,
        key: torch.Tensor,
        value: torch.Tensor,
        key_padding_mask=None,
        need_weights: bool = False,
        attn_mask=None,
        average_attn_weights: bool = True,
        is_causal: bool = False,
    ) -> Tuple[torch.Tensor, None]:
        q = self.q_proj(query)
        k = self.k_proj(key)
        v = self.v_proj(value)

        if not self.batch_first:
            q = q.transpose(0, 1)
            k = k.transpose(0, 1)
            v = v.transpose(0, 1)

        batch_size, seq_len, channels = q.shape
        q = q.view(batch_size, seq_len, self.num_heads, self.head_dim).transpose(1, 2)
        k = k.view(batch_size, seq_len, self.num_heads, self.head_dim).transpose(1, 2)
        v = v.view(batch_size, seq_len, self.num_heads, self.head_dim).transpose(1, 2)

        attn_output = F.scaled_dot_product_attention(
            q, k, v, attn_mask=attn_mask, is_causal=is_causal
        )
        attn_output = attn_output.transpose(1, 2).reshape(batch_size, seq_len, channels)

        if not self.batch_first:
            attn_output = attn_output.transpose(0, 1)

        return self.out_proj(attn_output), None


class CompatibleOpenCLIPAttention(nn.Module):
    """Unfused replacement for `open_clip.transformer.Attention` (open_clip >= 3/4).

    Splits fused `in_proj_weight` / `in_proj_bias` into `q_proj`, `k_proj`, and
    `v_proj` `nn.Linear` modules while preserving `open_clip.transformer.Attention`'s
    batch-first `(x, k_x=None, v_x=None, attn_mask=None) -> Tensor` signature.
    """

    def __init__(self, original_attn: nn.Module):
        super().__init__()
        in_w = original_attn.in_proj_weight
        in_b = original_attn.in_proj_bias
        self.embed_dim = int(in_w.shape[1])
        self.num_heads = int(original_attn.num_heads)
        self.head_dim = int(original_attn.head_dim)
        self.scale = getattr(original_attn, "scale", self.head_dim ** -0.5)
        self.attn_drop = getattr(original_attn, "attn_drop", nn.Dropout(0.0))
        self.out_drop = getattr(original_attn, "out_drop", nn.Dropout(0.0))
        self.ln_q = getattr(original_attn, "ln_q", nn.Identity())
        self.ln_k = getattr(original_attn, "ln_k", nn.Identity())
        self.ln_inner = getattr(original_attn, "ln_inner", nn.Identity())

        has_bias = in_b is not None
        self.q_proj = nn.Linear(self.embed_dim, self.embed_dim, bias=has_bias)
        self.k_proj = nn.Linear(self.embed_dim, self.embed_dim, bias=has_bias)
        self.v_proj = nn.Linear(self.embed_dim, self.embed_dim, bias=has_bias)

        if not in_w.is_meta:
            with torch.no_grad():
                w_q, w_k, w_v = in_w.chunk(3, dim=0)
                self.q_proj.weight.copy_(w_q)
                self.k_proj.weight.copy_(w_k)
                self.v_proj.weight.copy_(w_v)
                if has_bias:
                    b_q, b_k, b_v = in_b.chunk(3, dim=0)
                    self.q_proj.bias.copy_(b_q)
                    self.k_proj.bias.copy_(b_k)
                    self.v_proj.bias.copy_(b_v)

        orig_out = original_attn.out_proj
        out_has_bias = orig_out.bias is not None
        self.out_proj = nn.Linear(self.embed_dim, self.embed_dim, bias=out_has_bias)
        if not orig_out.weight.is_meta:
            with torch.no_grad():
                self.out_proj.weight.copy_(orig_out.weight)
                if out_has_bias:
                    self.out_proj.bias.copy_(orig_out.bias)

    def forward(
        self,
        x: torch.Tensor,
        k_x: torch.Tensor | None = None,
        v_x: torch.Tensor | None = None,
        attn_mask: torch.Tensor | None = None,
    ) -> torch.Tensor:
        N, L, C = x.shape
        q = self.q_proj(x)
        k = self.k_proj(x if k_x is None else k_x)
        v = self.v_proj(x if v_x is None else v_x)

        q = q.reshape(N, -1, self.num_heads, self.head_dim).transpose(1, 2)
        k = k.reshape(N, -1, self.num_heads, self.head_dim).transpose(1, 2)
        v = v.reshape(N, -1, self.num_heads, self.head_dim).transpose(1, 2)

        q = self.ln_q(q)
        k = self.ln_k(k)

        if attn_mask is not None and attn_mask.ndim == 3:
            attn_mask = attn_mask.reshape(N, self.num_heads, L, L)

        out = F.scaled_dot_product_attention(
            q,
            k,
            v,
            attn_mask=attn_mask,
            dropout_p=self.attn_drop.p if self.training else 0.0,
            scale=self.scale,
        )
        out = out.transpose(1, 2).reshape(N, -1, C)
        out = self.ln_inner(out)
        out = self.out_proj(out)
        out = self.out_drop(out)
        return out


def replace_mha_with_compatible(module: nn.Module, num_heads: int) -> int:
    """Recursively replace fused attention modules (`nn.MultiheadAttention` or
    `open_clip.transformer.Attention`) with unfused `q_proj/k_proj/v_proj` layers."""
    replaced = 0
    for name, child in module.named_children():
        if isinstance(child, nn.MultiheadAttention):
            setattr(module, name, CompatibleMultiheadAttention(child, num_heads))
            replaced += 1
        elif (
            type(child).__name__ == "Attention"
            and hasattr(child, "in_proj_weight")
            and child.in_proj_weight is not None
            and hasattr(child, "out_proj")
        ):
            setattr(module, name, CompatibleOpenCLIPAttention(child))
            replaced += 1
        else:
            replaced += replace_mha_with_compatible(child, num_heads)
    return replaced


class BioCLIPBleachingClassifier(nn.Module):
    """Frozen BioCLIP 2.5 ViT-H/14 vision encoder + PEFT LoRA + 2-class linear head."""

    def __init__(
        self,
        visual_encoder: nn.Module,
        embed_dim: int = 1024,
        num_classes: int = 2,
        lora_rank: int = 32,
        lora_alpha: int = 64,
        lora_dropout: float = 0.1,
    ):
        super().__init__()
        num_heads = visual_encoder.transformer.resblocks[0].attn.num_heads
        self.replaced_mha_count = replace_mha_with_compatible(visual_encoder, num_heads)

        peft_config = LoraConfig(
            r=lora_rank,
            lora_alpha=lora_alpha,
            lora_dropout=lora_dropout,
            target_modules=[
                "q_proj",
                "k_proj",
                "v_proj",
                "out_proj",
                "c_fc",
                "c_proj",
            ],
            bias="none",
        )
        self.visual = get_peft_model(visual_encoder, peft_config)
        self.classifier = nn.Linear(embed_dim, num_classes)

    def forward(self, images: torch.Tensor) -> torch.Tensor:
        features = self.visual(images)
        return self.classifier(features)


def build_preprocess(preprocess_cfg: Dict[str, Any]) -> transforms.Compose:
    mean = preprocess_cfg.get("mean", [0.48145466, 0.4578275, 0.40821073])
    std = preprocess_cfg.get("std", [0.26862954, 0.26130258, 0.27577711])
    return transforms.Compose(
        [
            transforms.Resize(224, interpolation=transforms.InterpolationMode.BICUBIC),
            transforms.CenterCrop(224),
            transforms.ToTensor(),
            transforms.Normalize(mean=mean, std=std),
        ]
    )


def _strip_prefix(key: str, prefix: str) -> str:
    return key[len(prefix) :] if key.startswith(prefix) else key


def load_coral_bleaching_model(
    lora_checkpoint_path: Path,
    base_model_dir: Path,
    device: str = "cpu",
) -> Tuple[BioCLIPBleachingClassifier, transforms.Compose, Dict[str, Any]]:
    """Load BioCLIP 2.5 ViT-H/14 vision encoder + strictly verified bleaching LoRA."""
    if not lora_checkpoint_path.is_file():
        raise FileNotFoundError(f"Bleaching LoRA checkpoint not found: {lora_checkpoint_path}")

    config_path = base_model_dir / "open_clip_config.json"
    weights_path = base_model_dir / "open_clip_model.safetensors"
    if not config_path.is_file() or not weights_path.is_file():
        raise FileNotFoundError(
            f"Base BioCLIP 2.5 files missing in {base_model_dir}. "
            "Expected open_clip_config.json and open_clip_model.safetensors."
        )

    with open(config_path, "r", encoding="utf-8") as fh:
        clip_cfg = json.load(fh)

    model_cfg = clip_cfg["model_cfg"]
    preprocess_cfg = clip_cfg.get("preprocess_cfg", {})

    # Build OpenCLIP ViT-H/14 vision encoder directly using meta text encoder to avoid
    # wasting RAM on unused text weights.
    with torch.device("meta"):
        tmp_clip = open_clip.CLIP(
            embed_dim=model_cfg["embed_dim"],
            vision_cfg=model_cfg["vision_cfg"],
            text_cfg=model_cfg["text_cfg"],
        )
    visual_encoder = tmp_clip.visual
    del tmp_clip
    visual_encoder = visual_encoder.to_empty(device="cpu")

    # Stream ONLY vision encoder tensors from local open_clip_model.safetensors
    visual_sd: Dict[str, torch.Tensor] = {}
    with safe_open(str(weights_path), framework="pt", device="cpu") as sf:
        for k in sf.keys():
            if k.startswith("visual."):
                visual_sd[_strip_prefix(k, "visual.")] = sf.get_tensor(k)

    base_missing, base_unexpected = visual_encoder.load_state_dict(visual_sd, strict=True)
    if base_missing or base_unexpected:
        raise RuntimeError(
            f"Base vision encoder strict mismatch: missing={len(base_missing)}, unexpected={len(base_unexpected)}"
        )

    # Load portable Lightning checkpoint (384 LoRA + 2 classifier = 386 tensors)
    ckpt = torch.load(lora_checkpoint_path, map_location="cpu", weights_only=False)
    hparams = ckpt.get("hyper_parameters", {})
    ckpt_sd = ckpt["state_dict"] if isinstance(ckpt, dict) and "state_dict" in ckpt else ckpt

    wrapper = BioCLIPBleachingClassifier(
        visual_encoder=visual_encoder,
        embed_dim=int(model_cfg["embed_dim"]),
        num_classes=int(hparams.get("num_classes", 2)),
        lora_rank=int(hparams.get("lora_rank", 32)),
        lora_alpha=int(hparams.get("lora_alpha", 64)),
        lora_dropout=float(hparams.get("lora_dropout", 0.1)),
    )

    # Map checkpoint keys: `model.visual.*` -> `visual.*`, `classifier.*` -> `classifier.*`
    mapped_sd: Dict[str, torch.Tensor] = {}
    for k, v in ckpt_sd.items():
        if k.startswith("model.visual."):
            mapped_sd[k[len("model.") :]] = v
        else:
            mapped_sd[k] = v

    # Strictly verify every single trained tensor matches a real target parameter
    model_params = dict(wrapper.named_parameters())
    expected_lora_and_head = {
        k for k in model_params if ("lora_" in k) or k.startswith("classifier.")
    }
    ckpt_keys = set(mapped_sd.keys())

    missing_keys = sorted(expected_lora_and_head - ckpt_keys)
    unexpected_keys = sorted(ckpt_keys - set(model_params.keys()))

    shape_mismatches = []
    for k in sorted(ckpt_keys & set(model_params.keys())):
        if tuple(mapped_sd[k].shape) != tuple(model_params[k].shape):
            shape_mismatches.append(
                f"{k}: ckpt={tuple(mapped_sd[k].shape)} vs model={tuple(model_params[k].shape)}"
            )

    if missing_keys or unexpected_keys or shape_mismatches:
        raise RuntimeError(
            "Strict BioCLIP LoRA verification failed: "
            f"missing={len(missing_keys)} ({missing_keys[:5]}), "
            f"unexpected={len(unexpected_keys)} ({unexpected_keys[:5]}), "
            f"shape_mismatches={len(shape_mismatches)} ({shape_mismatches[:5]})"
        )

    # Assign every tensor explicitly without masking missing keys
    with torch.no_grad():
        for k, tensor in mapped_sd.items():
            model_params[k].copy_(tensor)

    wrapper.to(device).eval()

    meta = {
        "labels": LABELS,
        "checkpoint_tensors_total": len(ckpt_sd),
        "lora_tensors_loaded": sum(1 for k in ckpt_keys if "lora_" in k),
        "classifier_tensors_loaded": sum(1 for k in ckpt_keys if k.startswith("classifier.")),
        "missing_trained_keys": 0,
        "unexpected_keys": 0,
        "shape_mismatches": 0,
        "replaced_mha_layers": wrapper.replaced_mha_count,
        "base_visual_tensors_loaded": len(visual_sd),
        "hyperparameters": {
            "lora_rank": int(hparams.get("lora_rank", 32)),
            "lora_alpha": int(hparams.get("lora_alpha", 64)),
            "lora_dropout": float(hparams.get("lora_dropout", 0.1)),
            "num_classes": int(hparams.get("num_classes", 2)),
        },
    }
    logger.info(
        "Coral bleaching BioCLIP LoRA loaded strictly: %d/%d trained tensors, %d MHA layers replaced.",
        len(ckpt_keys),
        len(expected_lora_and_head),
        wrapper.replaced_mha_count,
    )
    return wrapper, build_preprocess(preprocess_cfg), meta


def predict_bleaching(
    model: BioCLIPBleachingClassifier,
    preprocess: transforms.Compose,
    image: Image.Image,
    device: str = "cpu",
) -> Dict[str, Any]:
    preprocess_started = time.perf_counter()
    tensor = preprocess(image).unsqueeze(0).to(device)
    preprocess_ms = (time.perf_counter() - preprocess_started) * 1000
    feature_started = time.perf_counter()
    with torch.no_grad():
        features = model.visual(tensor)
        logits = model.classifier(features)
        probs = torch.softmax(logits, dim=1)[0].cpu().numpy()
    feature_ms = (time.perf_counter() - feature_started) * 1000

    post_started = time.perf_counter()
    healthy_prob = float(probs[0])
    bleached_prob = float(probs[1])
    pred_idx = int(probs.argmax())
    result = {
        "model": "BioCLIP 2.5 ViT-H/14 ReefNet Bleaching LoRA",
        "prediction": LABELS[pred_idx],
        "confidence": round(float(probs[pred_idx]), 5),
        "probabilities": {
            "healthy_hard_coral": round(healthy_prob, 5),
            "bleached_hard_coral": round(bleached_prob, 5),
        },
        "labels": LABELS,
        "warning": (
            "Binary classification (healthy hard coral vs bleached hard coral) requires field "
            "validation and is not a coral disease diagnosis."
        ),
    }
    result["timing_ms"] = {
        "preprocessing": round(preprocess_ms, 1),
        "feature_extraction_and_classifier": round(feature_ms, 1),
        "postprocessing": round((time.perf_counter() - post_started) * 1000, 1),
    }
    return result
