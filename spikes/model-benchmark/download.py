"""Fetch pinned weights into /cache (Docker volume) and record SHA-256. Usage: python download.py <model> [...]"""
import hashlib, json, os, sys, urllib.request
from common import CACHE

DIFFUSERS_COMMON = ["model_index.json", "scheduler/*", "tokenizer/*", "tokenizer_2/*",
                    "text_encoder/config.json", "text_encoder/model.safetensors",
                    "text_encoder_2/config.json", "text_encoder_2/model.safetensors",
                    "unet/config.json", "unet/diffusion_pytorch_model.safetensors",
                    "vae/config.json", "vae/diffusion_pytorch_model.safetensors"]
HF = {
    "sd15": ("stable-diffusion-v1-5/stable-diffusion-v1-5", "451f4fe16113bff5a5d2269ed5ad43b0592e9a14", DIFFUSERS_COMMON),
    "lcm-lora-sd15": ("latent-consistency/lcm-lora-sdv1-5", "cf2fced511dbe7e26c8d1d397e728fbab875db4b", ["pytorch_lora_weights.safetensors", "README.md"]),
    "sd-turbo": ("stabilityai/sd-turbo", "b261bac6fd2cf515557d5d0707481eafa0485ec2", DIFFUSERS_COMMON + ["LICENSE.md"]),
    "sdxl-turbo": ("stabilityai/sdxl-turbo", "71153311d3dbb46851df1931d3ca6e939de83304", DIFFUSERS_COMMON + ["LICENSE.md"]),
}
URL = {
    "realesrgan-x4plus": "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/RealESRGAN_x4plus.pth",
    "realesr-general-x4v3": "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-general-x4v3.pth",
}


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def main(names):
    from huggingface_hub import snapshot_download
    manifest_path = os.path.join(CACHE, "weights_manifest.json")
    man = json.load(open(manifest_path)) if os.path.exists(manifest_path) else {}
    for n in names:
        files = {}
        if n in HF:
            repo, rev, pats = HF[n]
            d = snapshot_download(repo, revision=rev, allow_patterns=pats)
            for root, _, fs in os.walk(d):
                for f in fs:
                    if f.endswith((".safetensors", ".pth", ".bin")):
                        p = os.path.join(root, f)
                        files[os.path.relpath(p, d)] = {"sha256": sha256_file(p), "bytes": os.path.getsize(p)}
            man[n] = {"source": f"https://huggingface.co/{repo}", "revision": rev, "path": d, "files": files}
        else:
            d = os.path.join(CACHE, "esrgan"); os.makedirs(d, exist_ok=True)
            p = os.path.join(d, os.path.basename(URL[n]))
            if not os.path.exists(p):
                urllib.request.urlretrieve(URL[n], p + ".part"); os.rename(p + ".part", p)
            files[os.path.basename(p)] = {"sha256": sha256_file(p), "bytes": os.path.getsize(p)}
            man[n] = {"source": URL[n], "path": p, "files": files}
        print(n, json.dumps(man[n]["files"], indent=1), flush=True)
        json.dump(man, open(manifest_path, "w"), indent=1, sort_keys=True)


if __name__ == "__main__":
    main(sys.argv[1:])
