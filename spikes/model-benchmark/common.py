"""Spike S-1 shared helpers: determinism setup, hp1 seed derivation, style prompt spaces, timing/RSS.
Throwaway code. Never imported by product code."""
import hashlib, io, json, os, resource, struct, time

ENGINE_VERSION = "spike-s1"
CACHE = os.environ.get("CACHE_DIR", "/cache")
OUT = os.environ.get("OUT_DIR", "/out")


# ---------------- determinism ----------------
def setup_determinism(threads: int, mkldnn: bool = True):
    """Must be called before any heavy torch work. Returns the effective settings."""
    os.environ["OMP_NUM_THREADS"] = str(threads)
    os.environ["MKL_NUM_THREADS"] = str(threads)
    import torch
    torch.set_num_threads(threads)
    try:
        torch.set_num_interop_threads(1)
    except RuntimeError:
        pass
    torch.use_deterministic_algorithms(True)
    torch.backends.mkldnn.enabled = mkldnn
    torch.set_grad_enabled(False)
    torch.set_default_dtype(torch.float32)
    return {
        "torch": torch.__version__, "threads": torch.get_num_threads(),
        "interop": torch.get_num_interop_threads(), "deterministic": torch.are_deterministic_algorithms_enabled(),
        "mkldnn": torch.backends.mkldnn.enabled, "arch": os.uname().machine,
        "MKL_CBWR": os.environ.get("MKL_CBWR"),
    }


# ---------------- hashing-spec hp1 §2–3 ----------------
def demo_message_hash(n: int) -> bytes:
    # canonicalization of an ASCII literal without surrounding whitespace is the identity
    return hashlib.sha256(f"hashprint demo {n}".encode("utf-8")).digest()


def render_key(message_hash: bytes, style_id: str, engine_version: str = ENGINE_VERSION) -> bytes:
    return hashlib.sha256(b"hashprint/hp1/render" + b"\x00" + message_hash + b"\x00"
                          + style_id.encode() + b"\x00" + engine_version.encode()).digest()


def seed_diffusion(rk: bytes) -> int:
    return struct.unpack(">Q", hashlib.sha256(b"seed/diffusion" + b"\x00" + rk).digest()[:8])[0]


def seed_params(rk: bytes) -> bytes:
    return hashlib.sha256(b"seed/params" + b"\x00" + rk).digest()


# ---------------- style prompt spaces (spike draft, fixed vocabulary) ----------------
PALETTES = [
    "deep indigo, teal and warm gold", "coral, cream and slate blue", "emerald, jade and pale mint",
    "crimson, burnt orange and charcoal", "lavender, dusty rose and pearl", "cobalt, cyan and white",
    "ochre, terracotta and sand", "magenta, violet and midnight blue",
]
STYLES = {
    "color-field": ("abstract color field painting, large soft-edged rectangles of color, {p}, {a}, "
                    "subtle canvas texture, calm, minimal", ["two stacked blocks", "three horizontal bands", "one large block on a field", "four overlapping blocks"]),
    "marbling": ("abstract paper marbling, swirling ink patterns floating on water, {p}, {a}, "
                 "intricate fluid veins, high detail", ["large slow swirls", "fine tight combed swirls", "feathered chevron swirls", "concentric stone rings"]),
    "ink-bloom": ("abstract ink diffusing in water, organic plumes and billowing clouds of ink, {p}, {a}, "
                  "soft gradients, white background", ["a single large bloom", "several small blooms", "rising plumes", "two colliding blooms"]),
    "geometric": ("abstract geometric composition, bold flat shapes, {p}, {a}, clean edges, "
                  "flat vector style, balanced layout", ["circles and arcs", "triangles and diagonals", "a grid of squares", "half circles and stripes"]),
    "topographic": ("abstract topographic contour lines, terrain map pattern without labels, {p}, {a}, "
                    "fine continuous lines, flat background", ["wide line spacing", "dense fine lines", "nested peaks", "flowing valleys"]),
    "nebula": ("abstract cosmic dust clouds, glowing nebula gas, {p}, {a}, soft volumetric glow, "
               "smooth gradients", ["faint glow", "bright core glow", "wispy filaments", "layered clouds"]),
}
NEGATIVE = ("people, person, face, faces, body, hands, portrait, figure, text, letters, words, numbers, "
            "typography, logo, watermark, signature, animal, bird, fish, flower, tree, building, car, "
            "object, frame, border, photo, realistic photograph, nsfw")


def build_prompt(style_id: str, sp: bytes) -> str:
    tpl, arrangement = STYLES[style_id]
    return tpl.format(p=PALETTES[sp[0] % len(PALETTES)], a=arrangement[sp[1] % len(arrangement)])


# ---------------- io / metrics ----------------
def png_bytes(img) -> bytes:
    """Deterministic PNG: RGB, fixed compression, no metadata (PIL adds no timestamp without pnginfo)."""
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG", compress_level=6, optimize=False)
    return buf.getvalue()


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def peak_rss_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0  # Linux: KiB


class Timer:
    def __enter__(self):
        self.t = time.perf_counter(); return self

    def __exit__(self, *a):
        self.s = time.perf_counter() - self.t


def emit(rec: dict, path: str = None):
    line = json.dumps(rec, sort_keys=True)
    print("RESULT " + line, flush=True)
    if path:
        with open(path, "a") as f:
            f.write(line + "\n")
