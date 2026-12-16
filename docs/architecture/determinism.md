# Determinism plan (owner: ml-engineer + architect)

Diffusion on CPU can be made byte-reproducible **on a fixed environment**. It is not reproducible across
different hardware/library stacks by default. Therefore we define one canonical environment per engine version.

## Canonical environment = ENGINE_VERSION
Because users render on their own machines (ADR-0007), the canonical environment is the **official published
container image** on a stated CPU architecture. CI (GitHub Actions) is the reference renderer.
- Container image pinned by digest; Python + all deps pinned with hashes.
- CPU architecture: x86_64 canonical; arm64 (Apple Silicon, Graviton) either a second canonical target with its
  own goldens or "non-canonical" — decided by spike S-1. Different CPU generations within one arch must be
  tested (S-1: laptop vs CI runner vs another machine).
- Thread count fixed (`torch.set_num_threads(N)`, `OMP_NUM_THREADS`, `MKL_NUM_THREADS`).
- `torch.use_deterministic_algorithms(True)`; fp32 only (no bf16/fp16 autocast).
- oneDNN/MKL reproducibility: `MKL_CBWR=COMPATIBLE` (x86); evaluate disabling oneDNN dispatch to ISA-specific
  kernels (`ONEDNN_MAX_CPU_ISA`) so newer CPUs don't pick different kernels.
- Seeded `torch.Generator("cpu")` from `seed_diffusion`; latents created explicitly, never from global RNG.
- Scheduler config serialized into the engine manifest.
- Weights verified by SHA-256 at load; abort on mismatch.
- Image encoding: fixed PNG encoder + compression level, no timestamps in metadata; PDF (if used) with fixed
  CreationDate/ID. Fonts for the hash strip vendored with checksum.

## Engine manifest (`engine/versions/<ENGINE_VERSION>.json`)
Records all of the above + golden-image hashes. Immutable after release.

## Verification
- Golden tests: fixed (hash, style) pairs → expected SHA-256 of output bytes. Run in CI inside the canonical
  container on the canonical arch.
- `verify-engine` CLI command: any user can render the goldens and see whether their machine is canonical.
  Outputs from a machine that fails it are labelled non-canonical (in the file metadata, not the strip).
- Fallback if byte-exactness across CPUs proves impossible: define reproducibility as "visually identical"
  (perceptual hash + max pixel error threshold) and document it honestly; or reconsider procedural art (OQ-12).

## Docker on different hosts
- HF Spaces free CPU is x86_64, so the live demo can be a canonical renderer if its goldens pass (check at boot).
- Linux x86_64 and Windows (WSL2) run the x86_64 image natively.
- Docker Desktop on Apple Silicon runs the **arm64** image natively; forcing x86_64 via emulation is slow and
  must be tested for byte-equality before it is called canonical. Hence S-1 decides whether arm64 gets its own goldens.
- Fix the container's thread count in the image (env vars), not from the host CPU count.

## Fast previews
On Apple Silicon, MPS/GPU may be used for **previews only**; final print renders always use the CPU path.
