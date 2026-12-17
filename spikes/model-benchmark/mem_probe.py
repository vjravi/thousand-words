"""Where is peak RSS in fp64? Prints ru_maxrss after load, after UNet loop (latent output), after VAE decode."""
import json, os, sys, torch
from common import setup_determinism, peak_rss_mb, CACHE
setup_determinism(4)
import portable
from diffusers import DiffusionPipeline, LCMScheduler
dt = torch.float64
man = json.load(open(os.path.join(CACHE, "weights_manifest.json")))
pipe = DiffusionPipeline.from_pretrained(man["sd15"]["path"], torch_dtype=dt, local_files_only=True, safety_checker=None,
                                         feature_extractor=None, requires_safety_checker=False)
print("after from_pretrained", round(peak_rss_mb()), flush=True)
pipe.scheduler = LCMScheduler.from_config(pipe.scheduler.config)
pipe.load_lora_weights(man["lcm-lora-sd15"]["path"], weight_name="pytorch_lora_weights.safetensors")
pipe.fuse_lora(); pipe.unload_lora_weights()
import gc; gc.collect()
print("after lora fuse", round(peak_rss_mb()), flush=True)
portable.patch_scheduler_noise(); portable.patch_fp64_islands(pipe.scheduler); portable.reset(1)
pipe.set_progress_bar_config(disable=True)
lat = portable.portable_randn((1, 4, 64, 64), dtype=dt)
out = pipe(prompt="abstract nebula", negative_prompt="text", num_inference_steps=4, guidance_scale=1.5, latents=lat, output_type="latent").images
print("after unet loop", round(peak_rss_mb()), flush=True)
with torch.no_grad():
    img = pipe.vae.decode(out / pipe.vae.config.scaling_factor).sample
print("after vae decode", round(peak_rss_mb()), flush=True)
