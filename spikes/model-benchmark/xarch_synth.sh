#!/usr/bin/env bash
# Cross-arch probe with SD1.5 architecture + synthetic portable weights. arm64 native vs amd64 emulated.
cd "$(dirname "$0")"
for arch in arm64 amd64; do
  for cfg in "fp32 torch 0" "fp32 portable 0" "fp32 portable 10" "fp64 portable 0"; do set -- $cfg
    IMG=hashprint-s1:$arch PLATFORM=linux/$arch ./run.sh render.py --model sd15-synth --steps 4 --size 512 --threads 4 \
      --dtype $1 --noise $2 --qbits $3 --jobs nebula:1,marbling:2 --tag xs-$arch-$1-$2-q$3 --save all --dump 2>&1 | grep -E "WALL|Error"
  done
done
for cfg in fp32-torch-q0 fp32-portable-q0 fp32-portable-q10 fp64-portable-q0; do
  echo "== $cfg"; docker run --rm -v "$PWD:/app:ro" -v "$PWD/outputs:/out" hashprint-s1:arm64 /app/compare.py /out/renders/xs-arm64-$cfg /out/renders/xs-amd64-$cfg
done
