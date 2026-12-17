#!/usr/bin/env bash
# Reduced real-model cross-arch probe: 1 job (nebula:1), 512 px, 4 LCM steps, cfg 1.5, threads 4.
cd "$(dirname "$0")"
run() { IMG=hashprint-s1:$1 PLATFORM=linux/$1 ./run.sh render.py --model sd15-lcm --steps 4 --threads 4 --dtype $2 --noise $3 --qbits $4 \
          --jobs nebula:1 --tag xr-$1-$2-$3-q$4 --save all --dump --skip-verify 2>&1 | grep -E "WALL|Error"; }
for c in "fp64 portable 0" "fp32 portable 10" "fp32 torch 0"; do set -- $c; run arm64 $1 $2 $3; run amd64 $1 $2 $3; done
for cfg in fp64-portable-q0 fp32-portable-q10 fp32-torch-q0; do
  echo "== $cfg"; docker run --rm -v "$PWD:/app:ro" -v "$PWD/outputs:/out" hashprint-s1:arm64 /app/compare.py /out/renders/xr-arm64-$cfg /out/renders/xr-amd64-$cfg
done
