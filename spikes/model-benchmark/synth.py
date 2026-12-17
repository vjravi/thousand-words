"""SD1.5 architecture with fixed synthetic weights from portable_randn (no download needed).
Determinism depends on kernels/op order, not weight values, so this is a valid cross-arch probe while the
real UNet download is pending. Uses real VAE weights if present. Images are meaningless noise-art."""
import math, os
import torch
import portable

SRC = "/src/stable-diffusion-v1-5/stable-diffusion-v1-5"


def _init(model, seed):
    portable.reset(seed)
    with torch.no_grad():
        for name, p in sorted(model.named_parameters()):
            if p.ndim == 1:
                p.copy_(torch.ones_like(p) if ("norm" in name and name.endswith("weight")) else torch.zeros_like(p))
            else:
                fan_in = math.prod(p.shape[1:]) if p.ndim > 1 else p.shape[0]
                std = 0.02 if "embed" in name else 1.0 / math.sqrt(fan_in)
                p.copy_(portable.portable_randn(p.shape, dtype=torch.float64).to(p.dtype) * std)
    return model


def build(dtype):
    from diffusers import AutoencoderKL, LCMScheduler, StableDiffusionPipeline, UNet2DConditionModel
    from transformers import CLIPTextConfig, CLIPTextModel, CLIPTokenizer
    tok = CLIPTokenizer.from_pretrained(os.path.join(SRC, "tokenizer"))
    te = _init(CLIPTextModel(CLIPTextConfig.from_pretrained(os.path.join(SRC, "text_encoder"))), 11)
    unet = _init(UNet2DConditionModel.from_config(UNet2DConditionModel.load_config(os.path.join(SRC, "unet"))), 12)
    vae_w = os.path.join(SRC, "vae", "diffusion_pytorch_model.safetensors")
    if os.path.exists(vae_w) and os.path.getsize(vae_w) == 334643276:
        vae = AutoencoderKL.from_pretrained(os.path.join(SRC, "vae"))
        vae_kind = "real"
    else:
        vae = _init(AutoencoderKL.from_config(AutoencoderKL.load_config(os.path.join(SRC, "vae"))), 13)
        vae_kind = "synthetic"
    sched = LCMScheduler.from_config(LCMScheduler.load_config(os.path.join(SRC, "scheduler")))
    pipe = StableDiffusionPipeline(vae=vae, text_encoder=te, tokenizer=tok, unet=unet, scheduler=sched,
                                   safety_checker=None, feature_extractor=None, requires_safety_checker=False)
    return pipe.to("cpu", dtype), vae_kind
