# Spike S-1 — CPU generator + upscaler benchmark and determinism probe (T-01, T-02)

Owner: ml-engineer · Date: 2026-12-16 · Status: for review · Throwaway code — never import from here.

## 0. TL;DR
<!-- filled in at the end, see §9 -->

## 1. Scope changes during the spike (owner decisions 2026-12-16)
- **Cross-architecture byte equality (linux/arm64 == linux/amd64) became a hard requirement.**
  "Non-canonical on Mac" is rejected. Most of the determinism work below targets that requirement.
- **Stability AI Community License models are excluded** (SD-Turbo, SDXL-Turbo). No numbers were
  measured for them: the SD-Turbo download was stopped when the exclusion came in.
- **No Hugging Face Space for v1.** The `--cpus=2` numbers are informational only. Main targets are a
  typical 16 GB laptop and GitHub Actions runners.
- **SD 2.x official repos were removed from HF** (`stabilityai/stable-diffusion-2-1[-base]` → HTTP 401).
  No mirror was used.
- Docker Desktop memory was raised from 8 GB to ~23 GiB part-way through the spike.

## 2. Environment
| Item | Value |
|---|---|
| Host | Apple M3 Pro, 11 cores, 36 GB RAM, macOS; Docker Desktop 29.3.1, VM 11 CPUs / ~23 GiB |
| arm64 runs | native linux/arm64 container |
| amd64 runs | linux/amd64 container under Docker Desktop emulation (Rosetta). torch reports `cpu_capability=AVX2`, BLAS = MKL |
| Base image | `public.ecr.aws/docker/library/python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64` (multi-arch index digest; the official Docker Hub image via the AWS ECR mirror, because Docker Hub auth was unreachable from this network) |
| Python deps (top-level pins) | torch 2.15.0+cpu, diffusers 0.43.0, transformers 5.27.1, peft 0.22.0, accelerate 1.16.0, safetensors 0.8.0, pillow 13.0.0, numpy 2.5.5, psutil 7.2.2 (full resolved list: `pip freeze` at `/app/requirements.lock.txt` inside each image) |
| Image size (no weights) | arm64 1.77 GB; amd64 see §4.4 |
| torch CPU stack | arm64: OpenBLAS + oneDNN 3.13.3 (NEON/SVE paths, ACL not used); amd64: MKL + oneDNN 3.13.3 (AVX2 under Rosetta; AVX-512 on many real x86 CI hosts) |
| Weights location | Docker volume `hashprint-s1-cache` + host `~/.cache/hashprint-s1` (outside the repo). Nothing committed. |
| Network | very slow and flaky during the spike (hotspot-class link, 0.05–5 MB/s, DNS drops). This drove several choices, see §8. |

Determinism settings used in every run (`common.setup_determinism`): `torch.set_num_threads(N)`,
`set_num_interop_threads(1)`, `OMP_NUM_THREADS=MKL_NUM_THREADS=N`, `MKL_CBWR=COMPATIBLE`,
`torch.use_deterministic_algorithms(True)`, `torch.set_grad_enabled(False)`, fp32 default dtype, explicit
latents and an explicit `torch.Generator("cpu")`. PNG output is RGB with `compress_level=6`, no metadata.

Seeds follow hashing-spec §3 with `engine_version="spike-s1"`: `message_hash = sha256("hashprint demo N")`,
`render_key`, `seed_diffusion = u64be(sha256("seed/diffusion"‖0x00‖render_key)[0:8])`, and `seed_params`
bytes select palette and arrangement slots from a fixed per-style vocabulary (`common.py`). The message text
is never used in a prompt.

| demo | message_hash |
|---|---|
| 1 | `5396c1087473aacc66dd24c6a4cd547eeb164ab5935166c7f184c45a97268bf0` |
| 2 | `abe9888e0a9df466202db83d2a205547b1b18d02c5b25f7ab05894260318555d` |
| 3 | `10777a50fda52f5638099653f65bd181815ff23067325e66c8235fff290e9073` |
| 4 | `6000864e4cfcc553616afd8b6f888631c1601409209f121082ec748633624af0` |

## 3. Candidates and licenses
| Model | Source (pinned revision) | License | Status | Notes |
|---|---|---|---|---|
| SD 1.5 | https://huggingface.co/stable-diffusion-v1-5/stable-diffusion-v1-5 @ `451f4fe16113bff5a5d2269ed5ad43b0592e9a14` | CreativeML OpenRAIL-M (commercial use of outputs allowed; use-based restrictions must be passed on to users) | **measured — provenance issue** | The card says: *"This repository is a mirror of the now deprecated runwayml/stable-diffusion-v1-5 … not affiliated in any way with RunwayML."* It is an unofficial mirror (see Q1) |
| SD 1.4 | https://huggingface.co/CompVis/stable-diffusion-v1-4 | CreativeML OpenRAIL-M | not downloaded (bandwidth) | Official, ungated, same architecture as 1.5, so the determinism results apply unchanged. The clean-provenance fallback |
| LCM-LoRA SD1.5 | https://huggingface.co/latent-consistency/lcm-lora-sdv1-5 @ `cf2fced511dbe7e26c8d1d397e728fbab875db4b` | OpenRAIL++-M | measured | Official authors' repo |
| SD-Turbo | https://huggingface.co/stabilityai/sd-turbo @ `b261bac6…` | Stability AI Community License (LICENSE.md, July 2024): commercial use needs registration; void above US$1M revenue; "Powered by Stability AI" attribution; click/use-through acceptance | **excluded by owner** | Not gated on HF, but the license binds the user on use |
| SDXL-Turbo | https://huggingface.co/stabilityai/sdxl-turbo @ `71153311…` | LICENSE.md = Stability AI Community License; **card metadata still says `sai-nc-community` (non-commercial)** — inconsistent | **excluded by owner** | Not downloaded |
| SD 2.1 / 2.1-base | `stabilityai/stable-diffusion-2-1[-base]` | — | **unavailable** (removed from HF, HTTP 401) | Mirrors not used per owner |
| Real-ESRGAN x4plus | https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/RealESRGAN_x4plus.pth | BSD-3-Clause | measured | Architecture re-implemented in `esrgan_arch.py` (BasicSR, BSD-3); loaded with `torch.load(weights_only=True)` |
| realesr-general-x4v3 | https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-general-x4v3.pth | BSD-3-Clause | measured | Compact SRVGG net, about 12× faster than x4plus |
| Lanczos | Pillow 13.0.0 `Image.LANCZOS` | MIT-CMU (Pillow) | measured | Baseline |

### Weights SHA-256 (verified against the HF LFS oid or recorded at download)
| File | Bytes | SHA-256 |
|---|---|---|
| sd15 `unet/diffusion_pytorch_model.safetensors` (fp32, not downloaded) | 3,438,167,540 | `19da7aaa4b880e59d56843f1fcb4dd9b599c28a1d9d9af7c1143057c8ffae9f1` (HF oid) |
| sd15 `unet/diffusion_pytorch_model.fp16.safetensors` (used, upcast to fp32/fp64 at load) | 1,719,125,304 | `c83908253f9a64d08c25fc90874c9c8aef9a329ce1ca5fb909d73b0c83d1ea21` |
| sd15 `text_encoder/model.fp16.safetensors` (used, upcast) | 246,144,864 | `77795e2023adcf39bc29a884661950380bd093cf0750a966d473d1718dc9ef4e` |
| sd15 `vae/diffusion_pytorch_model.safetensors` (fp32) | 334,643,276 | `a2b5134f4dbc140d9c11f11cba3233099e00af40f262f136c691fb7d38d2194c` |
| lcm-lora-sdv1-5 `pytorch_lora_weights.safetensors` | 134,621,556 | `8f90d840e075ff588a58e22c6586e2ae9a6f7922996ee6649a7f01072333afe4` |
| RealESRGAN_x4plus.pth | 67,040,989 | `4fa0d38905f75ac06eb49a7951b426670021be3018265fd191d2125df9d682f1` |
| realesr-general-x4v3.pth | 4,885,111 | `8dc7edb9ac80ccdc30c3a5dca6616509367f05fbc184ad95b731f05bece96292` |

fp16 → fp32 upcasting is exact, so the fp16 files give the same fp32 model as the published fp32 files
would after rounding the weights to fp16. That changes pixels compared with the fp32 files (a different
engine), but not quality in any visible way, and it halves the download (1.7 GB vs 3.4 GB UNet). It was used
here because of the network. For the product it is a sensible default anyway.

## 4. Measurements

### 4.1 Final-print stage: upscalers (input 512 px → ×4 = 2048 px → Lanczos 3000 / 2400 px)
Input: a fixed synthetic 512 px image (`outputs/synthetic512.png`). Tile 256 px, pad 16 px (fixed grid).
"up" = network/Lanczos ×4 only; the resize to 3000+2400 takes 0.14 s; PNG encoding of the ×4, 3000 and 2400
files takes 5–7 s (Pillow, level 6) and could be lowered with `compress_level=1` (still deterministic).

| Upscaler | dtype | arch | threads | up (s) | peak RSS (MB) |
|---|---|---|---|---|---|
| Lanczos | — | arm64 | — | 0.03 | 431 |
| realesr-general-x4v3 | fp32 | arm64 | 11 / 4 / 2 / 1 | 2.1 / 2.3 / 4.1 / 7.4 | 650–790 |
| realesr-general-x4v3 | fp64 | arm64 | 4 | 5.9 | 1,120 |
| realesr-general-x4v3 | fp32 / fp64 | amd64 (emulated) | 4 | 5.2 / 13.3 | 760 / 1,050 |
| RealESRGAN x4plus | fp32 | arm64 | 11 / 4 | 27–30 / 33 | 2,990 |
| RealESRGAN x4plus | fp64 | arm64 | 11 | 121 | 7,570 |
| RealESRGAN x4plus | fp32 / fp64 | amd64 (emulated) | 11 | 58 / 160 | 1,730 / 7,350 |

For a 768 px base (→ 3072 px), multiply the times by about 2.25. With fp64, x4plus at tile 256 needs about 7.5 GB.
A smaller tile (128) would cut that, but the tile size changes pixels and so is part of ENGINE_VERSION.

### 4.2 Upscaler determinism
| Test | Result |
|---|---|
| general-x4v3 fp32, arm64: 2 repeats × threads 11/4/2/1 | **byte-identical** (all 8 outputs: ×4, 3000, 2400) |
| x4plus fp32, arm64: threads 11 vs 4 | **byte-identical** |
| general-x4v3 **fp32**, arm64 vs amd64 | **not equal**: 866 of 12.6 M channel values differ by ±1 in the ×4 output; 2,769 at 3000 px |
| general-x4v3 **fp64**, arm64 vs amd64 | **byte-identical** (×4, 3000, 2400 PNGs) |
| x4plus **fp32**, arm64 vs amd64 | **not equal**: 3,483 values ±1 (×4); 12,297 at 3000 px |
| x4plus **fp64**, arm64 vs amd64 | **byte-identical** (×4, 3000, 2400 PNGs) |

### 4.3 Random number generation across architectures
`torch.randn(shape, generator=torch.Generator().manual_seed(s))` with the same seed gives **different numbers
on arm64 and amd64** whenever the tensor has ≥ 16 elements (the vectorized Box-Muller path uses different
log/cos code for AVX2 and NEON). For 7 elements (scalar path) the outputs match. So **the standard diffusers
recipe (seeded torch.Generator) cannot be cross-arch reproducible, even before any network math.**

Fix used here (`portable.py`): noise = Irwin-Hall sum of 12 uniforms built from 24-bit integers out of a
NumPy PCG64 stream seeded with `SeedSequence([seed_diffusion, call_index])`. All the arithmetic is exact in
float64, so the result is bit-identical on every IEEE-754 CPU (verified: same hashes on both arches for every
shape tested). Its std is 1.00 and its tails are clipped at ±6σ, which does not matter for diffusion. The
LCM scheduler's per-step noise is routed through the same function.

### 4.4 Why fp32 differs across architectures, and why fp64 + 8-bit rounding works
- Within one architecture and image, torch 2.15 CPU kernels are run-to-run and thread-count invariant for
  these networks (measured: upscalers at 1/2/4/11 threads; diffusion see §5). Thread count changes the
  partitioning but not the reduction order inside each output element.
- Across architectures, the kernels themselves differ: arm64 uses OpenBLAS + NEON oneDNN kernels, amd64 uses
  MKL + AVX2/AVX-512 kernels. They use different vector widths, accumulation orders and FMA usage, and
  vectorized exp/log/tanh/erf approximations (SLEEF vs MKL VML). In fp32 that gives relative differences of
  about 1e-6 per op, growing to about 2e-4 absolute in the final latents after 4 LCM steps (measured, §5.2).
  That is enough to flip some 8-bit pixels (values near x.5 when scaled by 255).
- In **fp64** the same kernel differences are about 1e-15 relative. They are still not zero, but the
  output passes through a final rounding to 8 bits (and the PNG is encoded from those integers). A pixel
  flips only if its exact value lies within ≈δ of a rounding boundary. Expected flips per image ≈
  N_values × 2 × δ × 255. For a 512² RGB image (786k values) with δ ≈ 1e-11 that is about 4e-3 per image,
  and much less in practice. This is **probabilistic, not a proof**, so golden tests and `verify-engine`
  remain the gate (G2).
- Making MKL/OpenBLAS agree in fp32 is not possible with environment flags: `MKL_CBWR` only pins MKL
  across *x86* CPU generations, and `ONEDNN_MAX_CPU_ISA` only limits x86 ISA. Nothing makes an AVX kernel
  sum in the same order as a NEON kernel.
- Rounding latents/embeddings to a coarse grid each step (fp32 + `--qbits 10`) is tested in §5.2. Small
  errors that straddle a grid boundary still propagate, so it reduces differences but cannot guarantee
  equality.
- Not tested in this spike (reasoned): ONNX Runtime CPU uses its own MLAS kernels, which also differ per ISA
  (same problem in fp32, and fp64 op coverage is poor). Integer-only/fixed-point inference of a UNet would be
  exact (integer sums are associative), but no maintained int-only SD runtime exists for CPU. That would be
  a research project, not a spike.

## 5. Diffusion: SD 1.5 + LCM-LoRA determinism

All runs below: 512×512 unless stated, 4 LCM steps, CFG 1.5 with the negative prompt active, threads 4,
prompt from the hash-selected slots. arm64 = native, amd64 = emulated (Rosetta, AVX2, MKL). Compared:
final latents (`.npy`, fp64) and the PNG bytes.

### 5.1 Cross-architecture (arm64 vs amd64)
| # | Configuration | Latent max \|Δ\| | PNG values differing (of 786,432) | Byte-identical? |
|---|---|---|---|---|
| A | fp32, torch.randn noise (stock diffusers recipe) | 1.2e-4 | 311 (±1) | **no** |
| A′ | same, **synthetic-weight** SD1.5 architecture, 2 prompts | 2.2e-4 | 152–161 (±1) | **no** |
| B | fp32, portable noise | 2.1e-4 (synthetic) | 164 (±1) | **no** |
| C | fp32, portable noise, latents + prompt embeds rounded to 2⁻¹⁰ each step | 2.0e-3 | 13,440 (±2) | **no — worse** (grid-boundary flips amplify) |
| D | fp64, portable noise (LoRA fused in fp32, stock timestep embedding) | 2.2e-6 | 11 (±1) | **no** |
| E | D + fp64 LoRA fusion + fp64 timestep embedding (scalar libm) + scalar-Python `alphas_cumprod` (`--fix-islands`), 256 px / 2 steps | 2.6e-14 | 0 | **YES** |
| F | E at 512 px / 4 steps, untiled VAE | — | — | arm64 OK; amd64 killed by OOM in the 16 GB VM (needs ~15.7 GB) |
| **G** | **E + tiled VAE decode (256 px tiles), 512 px / 4 steps** | **4.0e-14** | **0** | **YES** (nebula/demo 1; second prompt see §5.1b) |

What D → E fixed: three "fp32 islands" that remain inside an fp64 model and are each computed by
ISA-specific vectorized code:
1. `fuse_lora()` computed `W + B·A` with fp32 GEMM because the pipeline was still fp32 at that point. Fix:
   cast to fp64 first. In the product: fuse once offline and ship the fused weights with their SHA-256.
2. `diffusers.models.embeddings.get_timestep_embedding` always builds the sinusoid with fp32
   `torch.exp/sin/cos` (vectorized SLEEF/MKL). Fix: compute it in Python float64 with scalar libm
   (glibc, same version in both images).
3. The scheduler's `betas`/`alphas_cumprod` come from an fp32 `torch.linspace`. Fix: recompute with scalar
   Python floats.
After the fixes, the remaining cross-arch noise is ~4e-14 in the latents (true fp64 level), which the final
8-bit rounding absorbs.

Attention slicing (`--attn-slice max`) gave the **same bytes** as unsliced on arm64 and did not reduce peak
RAM. Tiled VAE decode changes pixels (a different engine) but stays cross-arch identical.

### 5.1b Within-architecture determinism (recommended config G, arm64, nebula/demo 1, 512 px)
| Run | PNG SHA-256 (prefix) |
|---|---|
| 5 repeats in one process, 11 threads | `baa29de354725244` ×5 |
| new container (restart), 11 threads | `baa29de354725244` |
| 4 threads | `baa29de354725244` |
| 2 threads, `--cpus=2 --memory=16g` | `baa29de354725244` |
| **amd64 emulated, 4 threads** | **`baa29de354725244`** |

So the thread count does not matter for this config (no need to pin it for correctness; pin it for
predictable speed). The amd64 side of the second prompt (marbling/demo 2) was killed by memory pressure from
another agent's container in the shared 16 GB VM and is re-run at the end of the queue (§5.1c).

## 6. Performance (SD 1.5 + LCM-LoRA, 4 steps, CFG 1.5)
Caveat: from 2026-12-17 ~09:00, another agent's container (`tw-engine-test`) was using 1–4 cores on the
same machine, and Docker was restarted with 16 GB. Times are therefore upper bounds; repeats agreed within ±2%.

| Config | CPUs / threads | Load (s) | Render warm (s) | Peak RSS (GB) | Notes |
|---|---|---|---|---|---|
| fp32, stock (not cross-arch reproducible) | 11 / 11 | 4.6 (+1.2 SHA verify) | 24.8 | 6.0 | |
| fp64 + fixes, untiled VAE | 4 / 4 | 2.7 | 75 | **15.7** | OOM in a 16 GB VM |
| **fp64 + fixes + tiled VAE (G)** | 11 / 11 | 3.8 | **89** | **10.7** | recommended config |
| G | 4 / 4 | 3.6 | 88 | 10.7 | |
| G, HF-free mimic | `--cpus=2 --memory=16g` / 2 | 5.7 | 126 | 10.7 | informational |
| G, 768 px | 11 / 11 | 4.2 | 211 | 11.0 | |
| G, amd64 emulated | 4 / 4 | — | 235 | 10.7 | Rosetta; real x86 will be faster |

Where the fp64 cost comes from: oneDNN has no fp64 kernels, so every convolution falls back to PyTorch's
im2col `slow_conv2d`. It is about 3.5× slower than fp32 and barely scales past 4 threads. The peak-RAM
breakdown (`mem_probe.py`): after loading fp64 weights 9.8 GB (UNet 6.9 + CLIP 1.0 + VAE 0.7 + runtime),
UNet loop +0.03 GB, VAE decode +5.5 GB untiled (im2col buffer for the 512² layers) or +0.9 GB with
256 px tiles.

Ways to cut RAM further (not done in this spike): (a) free CLIP and UNet before the VAE decode
(sequential stages, peak ≈ 8 GB); (b) keep weights stored in fp32/fp16 and upcast each layer's weight to fp64
at forward time (peak ≈ 5 GB). (b) needs care because diffusers casts activations to the module dtype in a
few places (e.g. the VAE decoder casts to `up_blocks` dtype).
