#!/usr/bin/env bash
# Resumable download of pinned HF files (huggingface_hub restarts large files from zero on a flaky link).
# Writes to ~/.cache/hashprint-s1/<repo>/<file> (outside the repo). Usage: ./fetch_resumable.sh
set -u
DEST="${DEST:-$HOME/.cache/hashprint-s1}"
get() { # repo rev path
  local out="$DEST/$1/$3"; mkdir -p "$(dirname "$out")"
  for i in $(seq 1 40); do
    curl -sSL --fail -C - --retry 5 --retry-delay 3 --connect-timeout 20 -o "$out" \
      "https://huggingface.co/$1/resolve/$2/$3" && { echo "ok $1/$3"; return 0; }
    sleep 3
  done
  echo "FAILED $1/$3"; return 1
}
R=stable-diffusion-v1-5/stable-diffusion-v1-5; V=451f4fe16113bff5a5d2269ed5ad43b0592e9a14
for f in model_index.json scheduler/scheduler_config.json tokenizer/merges.txt tokenizer/special_tokens_map.json \
  tokenizer/tokenizer_config.json tokenizer/vocab.json text_encoder/config.json unet/config.json vae/config.json \
  vae/diffusion_pytorch_model.safetensors text_encoder/model.safetensors unet/diffusion_pytorch_model.safetensors; do
  get $R $V $f; done
L=latent-consistency/lcm-lora-sdv1-5; LV=cf2fced511dbe7e26c8d1d397e728fbab875db4b
get $L $LV pytorch_lora_weights.safetensors; get $L $LV README.md
