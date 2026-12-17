"""Print hashes of torch.randn and portable_randn for a few seeds/shapes (cross-arch RNG check)."""
import hashlib, torch, portable
from common import setup_determinism
setup_determinism(4)
for seed in (4356364473498943432, 1):
    for shape in ((1, 4, 64, 64), (1, 4, 96, 96), (7,)):
        g = torch.Generator("cpu").manual_seed(seed)
        a = torch.randn(shape, generator=g, dtype=torch.float32)
        portable.reset(seed); b = portable.portable_randn(shape)
        print(seed, shape, "torch.randn", hashlib.sha256(a.numpy().tobytes()).hexdigest()[:16],
              "portable", hashlib.sha256(b.numpy().tobytes()).hexdigest()[:16], f"std={b.std():.4f}")
