#!/usr/bin/env bash
# Thin wrapper: run a spike script in the benchmark container with the weights volume and outputs bind mount.
# Usage: CPUS=11 MEM=16g IMG=hashprint-s1:arm64 ./run.sh render.py --model sd-turbo ...
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
IMG="${IMG:-hashprint-s1:arm64}"
ARGS=(--rm -v hashprint-s1-cache:/cache -v "$HERE/outputs:/out" -v "$HERE:/app:ro" -v "$HOME/.cache/hashprint-s1:/src:ro")
[[ -n "${CPUS:-}" ]] && ARGS+=(--cpus "$CPUS")
[[ -n "${MEM:-}" ]] && ARGS+=(--memory "$MEM" --memory-swap "$MEM")
[[ -n "${PLATFORM:-}" ]] && ARGS+=(--platform "$PLATFORM")
[[ -n "${EXTRA:-}" ]] && ARGS+=($EXTRA)
NAME="s1-$$-$RANDOM"
# peak container memory (cgroup, includes page cache) sampled by docker stats in the background
( while sleep 2; do docker stats --no-stream --format '{{.MemUsage}}' "$NAME" 2>/dev/null >> "$HERE/outputs/.mem_$NAME" || true; done ) &
SAMPLER=$!
trap 'kill $SAMPLER 2>/dev/null || true; rm -f "$HERE/outputs/.mem_$NAME"' EXIT
START=$(date +%s)
RC=0; docker run --name "$NAME" "${ARGS[@]}" "$IMG" "$@" || RC=$?
END=$(date +%s)
kill $SAMPLER 2>/dev/null || true
echo "CONTAINER_WALL_S $((END-START)) PEAK_DOCKER_MEM $(sort -h "$HERE/outputs/.mem_$NAME" 2>/dev/null | awk '{print $1}' | sort -h | tail -1)"
rm -f "$HERE/outputs/.mem_$NAME"
exit $RC
