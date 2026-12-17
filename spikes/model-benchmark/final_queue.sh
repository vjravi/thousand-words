#!/usr/bin/env bash
# Remaining S-1 runs for the recommended config: SD1.5+LCM, fp64, portable noise, fp64 islands fixed.
cd "$(dirname "$0")"
F="render.py --model sd15-lcm --dtype fp64 --noise portable --fix-islands --vae-tile 256 --skip-verify"
echo "### det: 5 repeats in-process (t=11), restart (t=11), t=4, t=2 — arm64"
CPUS=11 ./run.sh $F --steps 4 --threads 11 --jobs nebula:1 --repeat 5 --tag det-a --save none 2>&1 | grep -E "WALL|Error"
CPUS=11 ./run.sh $F --steps 4 --threads 11 --jobs nebula:1 --tag det-b --save none 2>&1 | grep -E "WALL|Error"
./run.sh $F --steps 4 --threads 4 --jobs nebula:1 --tag det-t4 --save none 2>&1 | grep -E "WALL|Error"
echo "### perf: 2 CPU / 16 GB (HF-free mimic, informational)"
CPUS=2 MEM=16g ./run.sh $F --steps 4 --threads 2 --jobs nebula:1 --tag det-t2-cpus2 --save none 2>&1 | grep -E "WALL|Error"
echo "### perf: 768 px, 11 threads"
CPUS=11 ./run.sh $F --steps 4 --size 768 --threads 11 --jobs nebula:1 --tag perf-768 --save first 2>&1 | grep -E "WALL|Error"
echo "### quality: 6 styles x 2 demos @512 s4 fp64"
JOBS=$(python3 -c "print(','.join(f'{s}:{n}' for s in ['color-field','marbling','ink-bloom','geometric','topographic','nebula'] for n in (1,2)))")
CPUS=11 ./run.sh $F --steps 4 --threads 11 --jobs $JOBS --tag q-512s4 2>&1 | grep -E "WALL|Error"
echo "### quality: fp32 torch-noise baseline (same prompts) for comparison"
CPUS=11 ./run.sh render.py --model sd15-lcm --skip-verify --steps 4 --threads 11 --jobs $JOBS --tag q-512s4-fp32 2>&1 | grep -E "WALL|Error"
echo "### upscale real renders (fp64 general-x4v3, fp64 x4plus, lanczos)"
IN=/out/renders/q-512s4/sd15-lcm_512_s4_marbling_d1.png,/out/renders/q-512s4/sd15-lcm_512_s4_nebula_d2.png
CPUS=11 ./run.sh upscale.py --method realesr-general-x4v3 --dtype fp64 --threads 11 --save --inputs $IN --tag up-real 2>&1 | grep -E "WALL|Error"
CPUS=11 ./run.sh upscale.py --method realesrgan-x4plus --dtype fp64 --threads 11 --save --inputs $IN --tag up-real 2>&1 | grep -E "WALL|Error"
CPUS=11 ./run.sh upscale.py --method lanczos --threads 11 --save --inputs $IN --tag up-real 2>&1 | grep -E "WALL|Error"
CPUS=2 MEM=16g ./run.sh upscale.py --method realesr-general-x4v3 --dtype fp64 --threads 2 --inputs $IN --tag up-real-cpus2 2>&1 | grep -E "WALL|Error"
echo "### quality: 768 s4, 6 styles x demo 1"
JOBS7=$(python3 -c "print(','.join(f'{s}:1' for s in ['color-field','marbling','ink-bloom','geometric','topographic','nebula']))")
CPUS=11 ./run.sh $F --steps 4 --size 768 --threads 11 --jobs $JOBS7 --tag q-768s4 2>&1 | grep -E "WALL|Error"
echo DONE
