#!/usr/bin/env bash
# Smoke-test a built app image: start it like compose does, check health/info/Host allow-list,
# run one preview job end to end, and check that the message and hash never appear in the logs.
# Usage: infra/scripts/smoke_image.sh [IMAGE]   (default thousand-words:local). Needs docker, curl, python3.
set -euo pipefail

IMAGE="${1:-thousand-words:local}"
NAME="tw-smoke-$$"
PORT="${TW_SMOKE_PORT:-17860}"
BASE="http://127.0.0.1:${PORT}"
HOST_HDR="Host: localhost:${PORT}"
OUT="$(mktemp -d)"
chmod 0777 "$OUT"  # container runs as UID 1000

cleanup() {
  docker logs "$NAME" >"$OUT/container.log" 2>&1 || true
  docker rm -f "$NAME" >/dev/null 2>&1 || true
}
trap cleanup EXIT

docker run -d --name "$NAME" --init -p "127.0.0.1:${PORT}:7860" -e TW_MODE=local \
  -v "$OUT:/output" --cap-drop ALL --security-opt no-new-privileges:true "$IMAGE" >/dev/null

for _ in $(seq 1 60); do
  curl -fs -H "$HOST_HDR" "$BASE/api/v0/health" >/dev/null 2>&1 && break
  sleep 1
done
curl -fs -H "$HOST_HDR" "$BASE/api/v0/health" | grep -q '"ok"'

code=$(curl -s -o /dev/null -w '%{http_code}' -H 'Host: attacker.example' "$BASE/api/v0/health")
[ "$code" = "421" ] || { echo "expected 421 for foreign Host, got $code"; exit 1; }

# wait for the worker
for _ in $(seq 1 120); do
  state=$(curl -fs -H "$HOST_HDR" "$BASE/api/v0/info" | python3 -c 'import sys,json;print(json.load(sys.stdin)["worker"]["state"])')
  [ "$state" = "ready" ] && break
  sleep 1
done
[ "$state" = "ready" ] || { echo "worker not ready: $state"; exit 1; }

INFO=$(curl -fs -H "$HOST_HDR" "$BASE/api/v0/info")
ENGINE=$(echo "$INFO" | python3 -c 'import sys,json;print(json.load(sys.stdin)["engine_version"])')
STYLE=$(echo "$INFO" | python3 -c 'import sys,json;print(json.load(sys.stdin)["styles"][0]["id"])')

SENTINEL="smoke-sentinel-$$-do-not-leak"
HASH=$(printf '%s' "$SENTINEL" | docker exec -i "$NAME" tw hash)

# a body with a "message" field must be rejected
code=$(curl -s -o /dev/null -w '%{http_code}' -H "$HOST_HDR" -H 'Content-Type: application/json' \
  -d "{\"kind\":\"preview\",\"message_hash\":\"$HASH\",\"style_id\":\"$STYLE\",\"engine_version\":\"$ENGINE\",\"message\":\"x\"}" \
  "$BASE/api/v0/jobs")
[ "$code" = "400" ] || { echo "expected 400 for message field, got $code"; exit 1; }

JOB=$(curl -fs -H "$HOST_HDR" -H 'Content-Type: application/json' \
  -d "{\"kind\":\"preview\",\"message_hash\":\"$HASH\",\"style_id\":\"$STYLE\",\"engine_version\":\"$ENGINE\"}" \
  "$BASE/api/v0/jobs")
ID=$(echo "$JOB" | python3 -c 'import sys,json;print(json.load(sys.stdin)["id"])')
for _ in $(seq 1 300); do
  J=$(curl -fs -H "$HOST_HDR" "$BASE/api/v0/jobs/$ID")
  st=$(echo "$J" | python3 -c 'import sys,json;print(json.load(sys.stdin)["state"])')
  case "$st" in succeeded|failed|cancelled) break ;; esac
  sleep 1
done
[ "$st" = "succeeded" ] || { echo "job ended as $st: $J"; exit 1; }
URL=$(echo "$J" | python3 -c 'import sys,json;print(json.load(sys.stdin)["files"][0]["url"])')
WANT=$(echo "$J" | python3 -c 'import sys,json;print(json.load(sys.stdin)["files"][0]["sha256"])')
GOT=$(curl -fs -H "$HOST_HDR" "$BASE$URL" | python3 -c 'import sys,hashlib;print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest())')
[ "$WANT" = "$GOT" ] || { echo "sha256 mismatch"; exit 1; }

docker logs "$NAME" >"$OUT/container.log" 2>&1
if grep -q -- "$SENTINEL" "$OUT/container.log" || grep -q -- "$HASH" "$OUT/container.log"; then
  echo "PRIVACY FAIL: message or hash in container logs"; exit 1
fi
if grep -rq --exclude=container.log -- "$SENTINEL" "$OUT"; then
  echo "PRIVACY FAIL: message in output files"; exit 1
fi
echo "smoke ok: engine=$ENGINE style=$STYLE base sha256=${GOT:0:16}…"
