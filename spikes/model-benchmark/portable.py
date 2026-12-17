"""Cross-architecture helpers for the determinism probe.
portable_randn: N(0,1)-like noise from integer ops only (PCG64 raw uint64 stream -> 12 x 24-bit uniforms ->
Irwin-Hall sum - 6). Every step is exact in IEEE-754 float64 (dyadic rationals, < 53 bits), then a single
round-to-nearest cast to the target dtype, so it is bit-identical on any IEEE CPU. Avoids torch.randn, whose
vectorized Box-Muller (log/cos) differs between AVX2 and NEON code paths."""
import numpy as np
import torch

_counter = {"n": 0}
_seed = {"s": 0}


def reset(seed: int):
    _seed["s"] = seed
    _counter["n"] = 0


def portable_randn(shape, generator=None, device=None, dtype=None, layout=None, **_):
    shape = tuple(shape)
    n = int(np.prod(shape))
    # independent stream per call: seed + call index via SeedSequence (integer-only)
    ss = np.random.SeedSequence([_seed["s"] & 0xFFFFFFFFFFFFFFFF, _counter["n"]])
    _counter["n"] += 1
    raw = np.random.PCG64(ss).random_raw(n * 12 // 2 + 1)  # 2 x 24-bit uniforms per uint64
    lo = (raw & 0xFFFFFF).astype(np.float64)
    hi = ((raw >> 32) & 0xFFFFFF).astype(np.float64)
    u = np.empty(raw.size * 2, dtype=np.float64)
    u[0::2], u[1::2] = lo, hi
    z = u[: n * 12].reshape(n, 12).sum(axis=1) / float(1 << 24) - 6.0  # exact: integers < 2^29, /2^24 exact
    t = torch.from_numpy(z.reshape(shape))
    return t.to(dtype or torch.float32)


def quantize(t: torch.Tensor, bits: int) -> torch.Tensor:
    """Round to a fixed dyadic grid 2^-bits (absorbs last-ulp float noise unless a value sits on a boundary)."""
    s = float(1 << bits)
    return torch.round(t * s) / s


def patch_scheduler_noise():
    import diffusers.schedulers.scheduling_lcm as lcm
    lcm.randn_tensor = portable_randn


def patch_fp64_islands(scheduler):
    """Remove fp32 'islands' that remain even when the model runs in fp64:
    1) diffusers get_timestep_embedding computes exp/sin/cos in vectorized fp32 (ISA-specific results);
       replaced by scalar libm math in Python float64.
    2) scheduler betas/alphas_cumprod come from an fp32 torch.linspace; recomputed with scalar Python floats."""
    import math
    import diffusers.models.embeddings as emb

    def get_timestep_embedding(timesteps, embedding_dim, flip_sin_to_cos=False, downscale_freq_shift=1,
                               scale=1, max_period=10000):
        half = embedding_dim // 2
        freqs = [math.exp(-math.log(max_period) * i / (half - downscale_freq_shift)) for i in range(half)]
        rows = []
        for t in timesteps.to(torch.float64).tolist():
            a = [scale * t * f for f in freqs]
            s, c = [math.sin(x) for x in a], [math.cos(x) for x in a]
            r = c + s if flip_sin_to_cos else s + c
            if embedding_dim % 2 == 1:
                r.append(0.0)
            rows.append(r)
        return torch.tensor(rows, dtype=torch.float64, device=timesteps.device)

    emb.get_timestep_embedding = get_timestep_embedding
    cfg = scheduler.config
    assert cfg.beta_schedule == "scaled_linear", cfg.beta_schedule
    n, b0, b1 = cfg.num_train_timesteps, cfg.beta_start ** 0.5, cfg.beta_end ** 0.5
    betas = [(b0 + (b1 - b0) * i / (n - 1)) ** 2 for i in range(n)]
    ac, acc = [], 1.0
    for b in betas:
        acc *= (1.0 - b)
        ac.append(acc)
    scheduler.betas = torch.tensor(betas, dtype=torch.float64)
    scheduler.alphas = 1.0 - scheduler.betas
    scheduler.alphas_cumprod = torch.tensor(ac, dtype=torch.float64)
    scheduler.final_alpha_cumprod = torch.tensor(1.0, dtype=torch.float64) if cfg.set_alpha_to_one else scheduler.alphas_cumprod[0]
