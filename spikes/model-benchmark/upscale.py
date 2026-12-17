"""Final-print stage benchmark: base PNG -> 4x (ESRGAN, tiled) or Lanczos -> Lanczos resize to 3000 / 2400 px.
python upscale.py --method realesrgan-x4plus --threads 4 --tile 256 --inputs a.png,b.png --tag x"""
import argparse, json, os
import numpy as np
from PIL import Image
from common import CACHE, OUT, Timer, emit, peak_rss_mb, png_bytes, setup_determinism, sha

TARGETS = (3000, 2400)  # 10" and 8" @ 300 dpi


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--method", required=True, choices=["realesrgan-x4plus", "realesr-general-x4v3", "lanczos"])
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--tile", type=int, default=256)
    ap.add_argument("--inputs", required=True)
    ap.add_argument("--tag", default="up")
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--save", action="store_true")
    ap.add_argument("--dtype", default="fp32", choices=["fp32", "fp64"])
    a = ap.parse_args()
    env = setup_determinism(a.threads)
    import torch
    log = os.path.join(OUT, "results.jsonl")
    base = dict(method=a.method, tile=a.tile, tag=a.tag, dtype=a.dtype, **env)
    dt = torch.float64 if a.dtype == "fp64" else torch.float32
    net = None
    if a.method != "lanczos":
        from esrgan_arch import load_esrgan, tiled_upscale
        from render import verify_weights
        man = json.load(open(os.path.join(CACHE, "weights_manifest.json")))
        with Timer() as t:
            verify_weights(man[a.method])
            net = load_esrgan(a.method, man[a.method]["path"]).to(dt)
        emit(dict(base, stage="up_load", load_s=round(t.s, 2), rss_mb=round(peak_rss_mb())), log)
    for r in range(a.repeat):
        for p in a.inputs.split(","):
            img = Image.open(p).convert("RGB")
            with Timer() as t1:
                if net is None:
                    up = img.resize((img.width * 4, img.height * 4), Image.LANCZOS)
                else:
                    x = torch.from_numpy(np.asarray(img, dtype=np.float64) / 255.0).to(dt).permute(2, 0, 1).unsqueeze(0).contiguous()
                    y = tiled_upscale(net, x, tile=a.tile).clamp(0, 1)
                    arr = (y[0].permute(1, 2, 0).to(torch.float64).numpy() * 255.0).round().astype(np.uint8)
                    up = Image.fromarray(arr, "RGB")
            outs = {}
            with Timer() as t2:
                for s in TARGETS:
                    outs[s] = up.resize((s, s), Image.LANCZOS)
            with Timer() as t3:
                pb = {s: png_bytes(im) for s, im in outs.items()}
                pb4 = png_bytes(up)
            stem = os.path.splitext(os.path.basename(p))[0]
            if a.save and r == 0:
                d = os.path.join(OUT, "upscaled", a.tag); os.makedirs(d, exist_ok=True)
                open(os.path.join(d, f"{stem}_{a.method}_x4.png"), "wb").write(pb4)
                for s in TARGETS:
                    open(os.path.join(d, f"{stem}_{a.method}_{s}.png"), "wb").write(pb[s])
            emit(dict(base, stage="upscale", input=stem, rep=r, in_px=img.width, up_px=up.width,
                      upscale_s=round(t1.s, 2), resize_s=round(t2.s, 2), encode_s=round(t3.s, 2),
                      rss_mb=round(peak_rss_mb()), x4_png_sha256=sha(pb4),
                      png3000_sha256=sha(pb[3000]), png2400_sha256=sha(pb[2400])), log)


if __name__ == "__main__":
    main()
