# Model selection (owner: architect · status: OPEN — spike required)

## Constraints
- CPU only, in Docker. Must run on a 16 GB RAM laptop and on the Hugging Face free CPU Space
  (historically 2 vCPU / 16 GB RAM — verify). Container image ideally < 10 GB incl. weights cache.
- Free-tier EC2 (t2/t3.micro, 1 GB RAM) **cannot** run any diffusion model — ruled out.
- Local: any machine with ≥ 16 GB RAM via the same Docker image (canonical only if same arch — see determinism.md).
- Must be bit-reproducible on the canonical environment.
- Commercial-use license for weights and outputs.
- Output: square art, upscaled to ≥ 3000 px (10" @ 300 dpi).

## Candidate generators (verify current licenses during spike — do not rely on this table)
| Model | Size (fp32) | Native res | Steps | License (to verify) | Notes |
|---|---|---|---|---|---|
| SD 1.5 + LCM-LoRA | ~4 GB | 512 | 4–8 | CreativeML OpenRAIL-M | Most mature tooling; weaker at 768 |
| SD 2.1 (768-v) + LCM/Turbo-style distillation | ~5 GB | 768 | 4–8 | OpenRAIL++-M | Native 768 → 4× = 3072 px, exactly what we need |
| SD-Turbo | ~5 GB | 512 | 1–4 | Stability AI Community License | Fastest; check revenue threshold terms |
| SDXL-Turbo | ~7 GB | 512 (1024 w/ SDXL base) | 1–4 | Stability AI Community License | Heavier on 16 GB / 2 vCPU; best quality |
| FLUX.1-schnell | ~24 GB+ | 1024 | 1–4 | Apache-2.0 | Too large for 16 GB CPU — rejected |

## Candidate upscalers
| Model | License (verify) | Notes |
|---|---|---|
| Real-ESRGAN x4plus | BSD-3-Clause | Deterministic on CPU; tiled for memory; good on abstract textures |
| SD x4 upscaler (diffusion) | OpenRAIL++ | Slow on CPU, adds a second stochastic stage — avoid |
| Lanczos only | n/a | Fallback; soft at 4×, but abstract art tolerates it |

## Working recommendation (to be confirmed by spike)
Generator at **768×768** → **Real-ESRGAN 4×** → 3072 px → Lanczos down to 3000 (10") and 2400 (8").
Primary candidates: SD 2.1-768 with a few-step distillation, or SD-Turbo at 512 → 6× (if quality holds).
Abstract styles are forgiving, which is why small CPU models are acceptable here.

## Notes from T-04 / ADR-0006 (checked 2026-12-16)
- `huggingface.co/stabilityai/stable-diffusion-2-1` returns 401, and HF forum users report the SD 2.x (and
  earlier SD 1.5) official repos were removed
  (https://discuss.huggingface.co/t/error-404-https-huggingface-co-stabilityai-stable-diffusion-2/170425).
  ADR-0005 must name weight sources that exist today, plus at least one mirror. Identity is the SHA-256 in the
  manifest, not the URL.
- Stability AI Community License (SD-Turbo, SDXL-Turbo) passes a US$1M revenue cap, commercial registration
  and a "Powered by Stability AI" notice on to every user (https://stability.ai/community-license-agreement).
  Prefer OpenRAIL-family or permissive weights unless the owner signs off (ADR-0006 D8, OQ-13).
- HF free CPU Basic is confirmed as 2 vCPU / 16 GB / 50 GB ephemeral disk, but Docker Spaces now need a paid
  plan (ADR-0006 D7). The 2-vCPU measurement is still useful for slow laptops.

## Spike S-1 deliverables (spikes/model-benchmark/)
For each candidate in Docker (x86_64 and arm64, and with `--cpus=2 --memory=16g` to mimic the HF free Space):
- wall time per stage (cold + warm), peak RSS, image size of container
- determinism: 10 runs × 5 seeds, byte-identical? across cold starts? across instance types?
- quality: grid of all 8–12 styles × 4 demo hashes for owner review
- license summary with links
Output: ADR-0005 "Generator and upscaler choice".
