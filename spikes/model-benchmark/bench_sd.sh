#!/usr/bin/env bash
# S-1 SD1.5+LCM benchmark + determinism probe. Phases selectable: ./bench_sd.sh perf det xarch quality
set -u
cd "$(dirname "$0")"
J2="nebula:1,marbling:2"
R="render.py --model sd15-lcm"
for phase in "$@"; do case $phase in
perf)  # cold load + warm renders, 11 CPUs and HF-like 2 CPU / 16 GB; fp32 vs fp64-portable
  for cfg in "fp32 torch" "fp64 portable"; do set -- $cfg
    CPUS=11 ./run.sh $R --steps 4 --threads 11 --dtype $1 --noise $2 --jobs $J2 --tag perf11-$1 --save none
    CPUS=11 ./run.sh $R --steps 6 --threads 11 --dtype $1 --noise $2 --jobs $J2 --tag perf11s6-$1 --save none --skip-verify
    CPUS=11 ./run.sh $R --steps 4 --size 768 --threads 11 --dtype $1 --noise $2 --jobs $J2 --tag perf11-768-$1 --save none --skip-verify
    CPUS=2 MEM=16g ./run.sh $R --steps 4 --threads 2 --dtype $1 --noise $2 --jobs nebula:1 --tag perf2-$1 --save none
  done ;;
det)   # arm64: 5 repeats in-process, container restart, thread counts 2/4/11
  for dt in fp32 fp64; do nz=torch; [[ $dt == fp64 ]] && nz=portable
    for t in 11 11 4 2; do ./run.sh $R --steps 4 --threads $t --dtype $dt --noise $nz --jobs nebula:1 --repeat 5 --tag det-$dt-t$t --save first --skip-verify; done
  done ;;
xarch) # arm64 native vs amd64 emulated
  for arch in arm64 amd64; do
    for cfg in "fp32 torch 0" "fp32 portable 0" "fp32 portable 10" "fp64 portable 0"; do set -- $cfg
      IMG=hashprint-s1:$arch PLATFORM=linux/$arch ./run.sh $R --steps 4 --threads 4 --dtype $1 --noise $2 --qbits $3 \
        --jobs $J2 --tag xa-$arch-$1-$2-q$3 --save all --dump --skip-verify
    done
  done ;;
quality)
  JOBS=$(python3 -c "import itertools;print(','.join(f'{s}:{n}' for s in ['color-field','marbling','ink-bloom','geometric','topographic','nebula'] for n in (1,2)))")
  ./run.sh $R --steps 4 --threads 11 --dtype fp64 --noise portable --jobs $JOBS --tag q-s4-fp64 --skip-verify
  ./run.sh $R --steps 6 --threads 11 --dtype fp64 --noise portable --jobs $JOBS --tag q-s6-fp64 --skip-verify
  ./run.sh $R --steps 6 --size 768 --threads 11 --dtype fp64 --noise portable --jobs $JOBS --tag q-768s6-fp64 --skip-verify
  ./run.sh $R --steps 4 --cfg 1.0 --threads 11 --dtype fp64 --noise portable --jobs $JOBS --tag q-s4-cfg1-fp64 --skip-verify ;;
esac; done
