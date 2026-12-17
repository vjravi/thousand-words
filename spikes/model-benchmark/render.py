"""Base render benchmark. One process = load pipeline once, then render a list of (style, demo#) jobs.
python render.py --model sd-turbo --steps 4 --size 512 --threads 4 --jobs nebula:1,marbling:2 --repeat 1 --tag x"""
import argparse, hashlib, json, os, sys, time
from common import (CACHE, OUT, Timer, build_prompt, demo_message_hash, emit, NEGATIVE, peak_rss_mb,
                    png_bytes, render_key, seed_diffusion, seed_params, setup_determinism, sha)

MODELS = {  # name -> (weights manifest key, default cfg, uses lora)
    "sd15-lcm": ("sd15", 1.5, "lcm-lora-sd15"),  # cfg 1.5 so the negative prompt is active (2x UNet batch)
    "sd-turbo": ("sd-turbo", 0.0, None),
    "sdxl-turbo": ("sdxl-turbo", 0.0, None),
    "sd15-synth": (None, 1.5, None),  # SD1.5 architecture, synthetic portable weights (cross-arch probe)
}


def verify_weights(man_entry):
    """SHA-256 check of every weights file vs the manifest recorded at download (G2)."""
    from download import sha256_file
    root = man_entry["path"]
    for rel, meta in man_entry["files"].items():
        got = sha256_file(os.path.join(root, rel) if os.path.isdir(root) else root)
        if got != meta["sha256"]:
            sys.exit(f"WEIGHTS SHA MISMATCH {rel}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, choices=MODELS)
    ap.add_argument("--steps", type=int, required=True)
    ap.add_argument("--size", type=int, default=512)
    ap.add_argument("--cfg", type=float, default=None)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--no-mkldnn", action="store_true")
    ap.add_argument("--jobs", required=True, help="style:demo,... ")
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--tag", default="run")
    ap.add_argument("--save", default="first", choices=["none", "first", "all"])
    ap.add_argument("--skip-verify", action="store_true")
    ap.add_argument("--dtype", default="fp32", choices=["fp32", "fp64"])
    ap.add_argument("--noise", default="torch", choices=["torch", "portable"])
    ap.add_argument("--qbits", type=int, default=0, help="quantize prompt embeds + latents each step to 2^-q (0=off)")
    ap.add_argument("--attn-slice", default="", help="'' (off), 'max' or an int slice size (lower RAM)")
    ap.add_argument("--vae-tile", type=int, default=0, help="tiled VAE decode with this tile size in px (0=off)")
    ap.add_argument("--fix-islands", action="store_true", help="fp64 timestep embedding + scalar alphas_cumprod")
    ap.add_argument("--dump", action="store_true", help="save final latents as .npy for diff analysis")
    a = ap.parse_args()

    env = setup_determinism(a.threads, mkldnn=not a.no_mkldnn)
    import torch
    from diffusers import DiffusionPipeline, LCMScheduler
    key, cfg_default, lora = MODELS[a.model]
    cfg = cfg_default if a.cfg is None else a.cfg
    man = json.load(open(os.path.join(CACHE, "weights_manifest.json"))) if key else {}
    base = dict(model=a.model, steps=a.steps, size=a.size, cfg=cfg, tag=a.tag, dtype=a.dtype, noise=a.noise, qbits=a.qbits, fix_islands=a.fix_islands, attn_slice=a.attn_slice, vae_tile=a.vae_tile, **env)
    dt = torch.float64 if a.dtype == "fp64" else torch.float32
    import portable, numpy as np
    if a.noise == "portable":
        portable.patch_scheduler_noise()
    log = os.path.join(OUT, "results.jsonl")

    t_verify = 0.0
    if key and not a.skip_verify:
        with Timer() as t:
            verify_weights(man[key])
            if lora: verify_weights(man[lora])
        t_verify = t.s
    with Timer() as t:
      if key is None:
        import synth
        pipe, vae_kind = synth.build(dt)
        base["vae"] = vae_kind
        pipe.set_progress_bar_config(disable=True)
      else:
        pipe = DiffusionPipeline.from_pretrained(man[key]["path"], torch_dtype=dt, local_files_only=True,
                                                 safety_checker=None, feature_extractor=None, requires_safety_checker=False) \
            if key == "sd15" else DiffusionPipeline.from_pretrained(man[key]["path"], torch_dtype=torch.float32, local_files_only=True)
        if dt == torch.float64:
            pipe.to("cpu", dt)  # cast BEFORE fusing so W + B@A is computed in fp64, not arch-specific fp32 GEMM
        if lora:
            pipe.scheduler = LCMScheduler.from_config(pipe.scheduler.config)
            pipe.load_lora_weights(man[lora]["path"], weight_name="pytorch_lora_weights.safetensors")
            pipe.fuse_lora()
            pipe.unload_lora_weights()  # keep fused weights, drop adapter modules
        if a.fix_islands:
            portable.patch_fp64_islands(pipe.scheduler)
        pipe.to("cpu", dt)
        if a.vae_tile:
            pipe.vae.enable_tiling()
            pipe.vae.tile_sample_min_size = a.vae_tile
            pipe.vae.tile_latent_min_size = a.vae_tile // 8
        if a.attn_slice:
            pipe.enable_attention_slicing(a.attn_slice if a.attn_slice == "max" else int(a.attn_slice))
        pipe.set_progress_bar_config(disable=True)
    emit(dict(base, stage="load", verify_s=round(t_verify, 2), load_s=round(t.s, 2), rss_mb=round(peak_rss_mb()),
              scheduler=type(pipe.scheduler).__name__, scheduler_config=dict(pipe.scheduler.config)), log)

    for r in range(a.repeat):
        for job in a.jobs.split(","):
            style, n = job.split(":")
            rk = render_key(demo_message_hash(int(n)), style)
            seed, sp = seed_diffusion(rk), seed_params(rk)
            prompt = build_prompt(style, sp)
            g = torch.Generator("cpu").manual_seed(seed)
            lat_shape = (1, pipe.unet.config.in_channels, a.size // 8, a.size // 8)
            if a.noise == "portable":
                portable.reset(seed)
                latents = portable.portable_randn(lat_shape, dtype=dt)
            else:
                latents = torch.randn(lat_shape, generator=g, dtype=torch.float32).to(dt)
            captured = {}

            def cb(p, i, t, kws):
                if a.qbits:
                    kws["latents"] = portable.quantize(kws["latents"], a.qbits)
                captured["lat"] = kws["latents"]
                return kws
            kw = dict(num_inference_steps=a.steps, guidance_scale=cfg, height=a.size, width=a.size,
                      latents=latents, generator=g, output_type="pil", callback_on_step_end=cb,
                      callback_on_step_end_tensor_inputs=["latents"])
            if a.model == "sdxl-turbo":
                kw["prompt"] = prompt
            else:
                pe, ne = pipe.encode_prompt(prompt, "cpu", 1, cfg > 1.0, NEGATIVE if cfg > 1.0 else None)
                if a.qbits:
                    pe = portable.quantize(pe, a.qbits); ne = portable.quantize(ne, a.qbits) if ne is not None else None
                kw["prompt_embeds"] = pe
                if ne is not None:
                    kw["negative_prompt_embeds"] = ne
            with Timer() as t:
                img = pipe(**kw).images[0]
            pb = png_bytes(img)
            if a.dump:
                os.makedirs(os.path.join(OUT, "renders", a.tag), exist_ok=True)
                np.save(os.path.join(OUT, "renders", a.tag, f"{a.model}_{a.size}_s{a.steps}_{style}_d{n}.npy"),
                        captured["lat"].to(torch.float64).numpy())
            name = f"{a.model}_{a.size}_s{a.steps}_{style}_d{n}.png"
            if a.save == "all" or (a.save == "first" and r == 0):
                os.makedirs(os.path.join(OUT, "renders", a.tag), exist_ok=True)
                open(os.path.join(OUT, "renders", a.tag, name), "wb").write(pb)
            emit(dict(base, stage="render", style=style, demo=int(n), rep=r, seed=str(seed), prompt=prompt,
                      render_s=round(t.s, 2), rss_mb=round(peak_rss_mb()), png_sha256=sha(pb),
                      pixel_sha256=sha(img.convert("RGB").tobytes()),
                      latent_sha256=sha(captured["lat"].contiguous().numpy().tobytes()), file=name), log)


if __name__ == "__main__":
    main()
