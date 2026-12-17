# T-01 / T-02 hand-off — Spike S-1 model benchmark + determinism probe (ml-engineer)

Status: ready for review (backlog T-01, T-02 → `review`). Full evidence: `spikes/model-benchmark/REPORT.md`.

## Result in one paragraph
**Cross-architecture byte equality (linux/arm64 == linux/amd64) is achievable with diffusion**, but not with
the stock fp32 recipe. SD 1.5 + LCM-LoRA, 4 steps, 512 px, run in **fp64** with (1) integer-derived
"portable" noise instead of `torch.randn`, (2) LoRA fused in fp64, (3) fp64 timestep embedding via scalar libm,
(4) scalar-computed scheduler `alphas_cumprod`, and (5) a tiled VAE decode, gave byte-identical PNGs on
Apple Silicon (native arm64) and emulated amd64. The same holds for threads 2/4/11, 5 repeats and container
restarts. The Real-ESRGAN upscalers are byte-identical across arches in fp64 and differ in fp32. The cost:
about 90 s per 512 px preview on an M3 Pro (vs about 25 s in fp32) and about 10.7 GB peak RAM.

## What the architect needs for ADR-0005 (T-03)
- Generator: SD 1.5 (or 1.4, see Q1) + LCM-LoRA, 512 px, 4 steps, CFG 1.5, fp64 compute, recipe "G" in REPORT §5.
- Upscaler: realesr-general-x4v3 (BSD-3), fp64, tile 256/pad 16 → 2048 px → Lanczos 3000/2400. About 6 s
  in fp64 and byte-identical across arches. x4plus also works but takes about 2 min and 7.5 GB in fp64.
- Engine manifest must include: noise generator definition (portable.py), the three fp32-island fixes,
  VAE tile size, upscaler tile/pad, Pillow PNG settings, and the fused-LoRA weights hash (fuse offline once).
- determinism.md needs updating (architect's file): thread pinning is no longer needed for correctness, and
  `MKL_CBWR`/`ONEDNN_MAX_CPU_ISA` do not give cross-arch equality. fp64 + no fp32 islands does.
- Not yet proven: real x86 hardware (only Rosetta-emulated AVX2 was tested; AVX-512 CI runners are
  untested) and a large golden set (only a few prompts compared cross-arch). Make a GitHub Actions x86 run of
  the goldens the first CI task.

## Files
- `spikes/model-benchmark/` — Dockerfile, requirements.txt (+ requirements.lock.txt, identical on both arches),
  render.py, upscale.py, portable.py, esrgan_arch.py, synth.py, compare.py, contact_sheet.py, mem_probe.py,
  run.sh, bench/queue scripts, REPORT.md.
- Outputs (git-ignored): `spikes/model-benchmark/outputs/` — results.jsonl (every measurement), renders/,
  upscaled/, contact sheets.
- Weights (not in repo): Docker volume `hashprint-s1-cache`, host `~/.cache/hashprint-s1/`.

## Questions for the owner
See REPORT.md §10.
