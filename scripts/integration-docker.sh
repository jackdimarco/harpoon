#!/usr/bin/env bash
set -euo pipefail

BIN="${1:-/tmp/harpoon-build/harpoon}"
if [ ! -x "$BIN" ]; then
  echo "error: harpoon binary not found or not executable: $BIN" >&2
  exit 1
fi

TMP_DIR="$(mktemp -d -t harpoon-docker-e2e-XXXXXX)"
PROJECT="harpoone2e$$"

cleanup() {
  API_IP="127.0.0.1" docker compose -p "$PROJECT" -f "$TMP_DIR/compose.yaml" down -v --remove-orphans >/dev/null 2>&1 || true
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

cat > "$TMP_DIR/compose.yaml" << 'EOF'
services:
  good-web:
    image: busybox:1.36
    command: ["sh", "-c", "sleep 300"]
    healthcheck:
      test: ["CMD-SHELL", "exit 0"]
      interval: 1s
      timeout: 1s
      retries: 2
      start_period: 0s

  bad-api:
    image: busybox:1.36
    command: ["sh", "-c", "echo 'ERROR db pool exhausted' >&2; sleep 300"]
    environment:
      API_SECRET: "LIVE_COMPOSE_SECRET_99"
      REDIS_URL: "redis://user:REDIS_LOCAL_SECRET@localhost:6379/0"
    healthcheck:
      test: ["CMD-SHELL", "test -f /tmp/healthy || (echo '503 Service Unavailable: db ping failed' >&2; exit 1)"]
      interval: 1s
      timeout: 1s
      retries: 2
      start_period: 0s

  bad-worker:
    image: busybox:1.36
    restart: always
    environment:
      TARGET_API_IP: "${API_IP}"
    command:
      - sh
      - -c
      - 'echo "ERROR dial tcp $${TARGET_API_IP}:8080: connect: connection refused" >&2; sleep 2; exit 1'
EOF

echo "==> Starting good-web and bad-api in real Docker Compose project ($PROJECT)"
API_IP="127.0.0.1" docker compose -p "$PROJECT" -f "$TMP_DIR/compose.yaml" up -d good-web bad-api

GOOD_ID="$(API_IP="127.0.0.1" docker compose -p "$PROJECT" -f "$TMP_DIR/compose.yaml" ps -q good-web)"
API_ID="$(API_IP="127.0.0.1" docker compose -p "$PROJECT" -f "$TMP_DIR/compose.yaml" ps -q bad-api)"
API_IP="$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$API_ID")"
if [ -z "$API_IP" ]; then
  echo "error: failed to determine bad-api container IP" >&2
  exit 1
fi
echo "==> Starting bad-worker targeting live bad-api IP ($API_IP)"
API_IP="$API_IP" docker compose -p "$PROJECT" -f "$TMP_DIR/compose.yaml" up -d bad-worker
WORKER_ID="$(API_IP="$API_IP" docker compose -p "$PROJECT" -f "$TMP_DIR/compose.yaml" ps -q bad-worker)"

echo "==> Waiting for real Docker healthchecks (good-web=healthy, bad-api=unhealthy)"
for _ in $(seq 1 30); do
  G_ST="$(docker inspect -f '{{.State.Health.Status}}' "$GOOD_ID" 2>/dev/null || echo "")"
  A_ST="$(docker inspect -f '{{.State.Health.Status}}' "$API_ID" 2>/dev/null || echo "")"
  if [ "$G_ST" = "healthy" ] && [ "$A_ST" = "unhealthy" ]; then
    break
  fi
  sleep 1
done

test "$(docker inspect -f '{{.State.Health.Status}}' "$GOOD_ID")" = "healthy"
test "$(docker inspect -f '{{.State.Health.Status}}' "$API_ID")" = "unhealthy"

echo "==> Waiting for bad-worker to emit dial error log for $API_IP"
LOG_READY=0
for _ in $(seq 1 20); do
  if docker logs "$WORKER_ID" 2>&1 | grep -q "dial tcp ${API_IP}:8080"; then
    LOG_READY=1
    break
  fi
  sleep 1
done
test "$LOG_READY" = "1"

echo "==> Testing harpoon ps & diagnose against live Docker daemon"
PS_OUT="$("$BIN" ps)"
echo "$PS_OUT"
echo "$PS_OUT" | grep -q "$PROJECT"
echo "$PS_OUT" | grep -q "good-web"
echo "$PS_OUT" | grep -q "bad-api"

DIAG_OUT="$("$BIN" diagnose)"
echo "$DIAG_OUT"
echo "$DIAG_OUT" | grep -q "bad-api"

echo "==> Testing harpoon explain on failing bad-api (healthcheck + localhost + zero secret leaks)"
API_EXP="$("$BIN" --json explain "$API_ID")"
python3 - "$API_EXP" << 'PY'
import json, sys
raw = sys.argv[1]
assert "LIVE_COMPOSE_SECRET_99" not in raw, "API_SECRET leaked!"
assert "REDIS_LOCAL_SECRET" not in raw, "REDIS_URL secret leaked!"
data = json.loads(raw)
codes = {f["code"] for f in data["findings"]}
assert "DOCKER_HEALTHCHECK_FAILING" in codes, data["findings"]
assert "LOCALHOST_IN_CONTAINER" in codes, data["findings"]
assert data["source_location"] is not None
assert "compose.yaml" in data["source_location"]["config_files"], data["source_location"]
print("ok: bad-api explain verified (codes:", sorted(codes), ")")
PY

echo "==> Testing harpoon explain on bad-worker (live IP-to-unhealthy-peer correlation)"
WRK_EXP="$("$BIN" --json explain "$WORKER_ID")"
python3 - "$WRK_EXP" << 'PY'
import json, sys
raw = sys.argv[1]
assert "LIVE_COMPOSE_SECRET_99" not in raw
data = json.loads(raw)
codes = {f["code"] for f in data["findings"]}
assert "IP_TO_UNHEALTHY_PEER" in codes, data["findings"]
peer_findings = [f for f in data["findings"] if f["code"] == "IP_TO_UNHEALTHY_PEER"]
assert any("bad-api" in f["title"] for f in peer_findings), peer_findings
assert "compose.yaml" in data["source_location"]["config_files"]
print("ok: bad-worker live IP-to-unhealthy-peer correlation verified ->", peer_findings[0]["title"])
PY

echo "==> Testing harpoon mcp stdio confidentiality against live Docker daemon"
python3 - "$BIN" "$API_ID" "$PROJECT" << 'PY'
import json, subprocess, sys
bin_path, api_id, project = sys.argv[1], sys.argv[2], sys.argv[3]
proc = subprocess.Popen([bin_path, "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
def rpc(msg):
    proc.stdin.write(json.dumps(msg) + "\n")
    proc.stdin.flush()
    return json.loads(proc.stdout.readline())
rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "e2e", "version": "1"}}})
proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
proc.stdin.flush()
for idx, (tool, args) in enumerate([
    ("list_workloads", {"stack": project}),
    ("inspect_workload", {"id": api_id}),
    ("explain_failure", {"id": api_id}),
    ("diagnose_unhealthy", {"stack": project}),
], start=2):
    r = rpc({"jsonrpc": "2.0", "id": idx, "method": "tools/call", "params": {"name": tool, "arguments": args}})
    txt = r["result"]["content"][0]["text"]
    assert not r["result"].get("isError"), (tool, txt)
    assert "LIVE_COMPOSE_SECRET_99" not in txt, f"secret leaked in {tool}"
    assert "REDIS_LOCAL_SECRET" not in txt, f"localhost secret leaked in {tool}"
proc.stdin.close()
proc.wait(timeout=5)
print("ok: live Docker MCP confidentiality verified across 4 tools")
PY

expect_unsettled() {
  local output rc=0
  output="$("$BIN" verify "$@" 2>&1)" || rc=$?
  if [ "$rc" -ne 1 ] || ! grep -q '\[UNSETTLED\]' <<< "$output"; then
    echo "error: expected verify $* to stay unsettled, got rc=$rc: $output" >&2
    exit 1
  fi
}

echo "==> Testing healthy and unhealthy containers and recovery"
"$BIN" verify "$GOOD_ID" --timeout 10
expect_unsettled "$API_ID" --timeout 2

"$BIN" verify "$API_ID" --timeout 20 > "$TMP_DIR/verify_live.out" &
V_PID=$!
sleep 1
docker exec "$API_ID" touch /tmp/healthy
wait "$V_PID"
cat "$TMP_DIR/verify_live.out"
grep -q "\[SETTLED\]" "$TMP_DIR/verify_live.out"

echo "==> Checking a stale connection error after its peer recovered"
"$BIN" --json explain "$WORKER_ID" | python3 -c '
import json, sys
findings = json.load(sys.stdin)["findings"]
assert all(f["code"] != "IP_TO_UNHEALTHY_PEER" for f in findings), findings
'

echo "==> Checking the crash loop between restarts, alone and with healthy peers"
expect_unsettled "$WORKER_ID" --timeout 4
expect_unsettled --stack "$PROJECT" --timeout 4

echo "==> Live ABBA head-to-head receipt: harpoon vs official docker CLI"
python3 - "$BIN" "$WORKER_ID" "$API_ID" << 'PY'
import json, os, statistics, subprocess, sys, time

bin_path, worker_id, api_id = sys.argv[1], sys.argv[2], sys.argv[3]

# Enforce identical container-ID coverage between `harpoon ps -a` and `docker ps -a` before timing.
dk_ids = set(subprocess.check_output(["docker", "ps", "-a", "--no-trunc", "-q"], text=True).split())
hp_stacks = json.loads(subprocess.check_output([bin_path, "--json", "ps", "-a"], text=True))
hp_ids = {w["id"] for s in hp_stacks for w in s["workloads"]}
assert hp_ids == dk_ids, f"container ID mismatch: harpoon={len(hp_ids)} docker={len(dk_ids)}"

def run_measured(cmds):
    t0 = time.perf_counter()
    total_cpu_ms = 0.0
    max_rss_kb = 0
    total_bytes = 0
    for cmd in cmds:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        out, _ = p.communicate(timeout=20)
        assert p.returncode == 0, (cmd, out[:200])
        total_bytes += len(out)
    wall_ms = (time.perf_counter() - t0) * 1000.0
    if os.path.exists("/usr/bin/time"):
        for cmd in cmds:
            r = subprocess.run(["/usr/bin/time", "-f", "%U %S %M", *cmd], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, timeout=20)
            if r.returncode == 0:
                parts = r.stderr.strip().splitlines()[-1].split()
                if len(parts) == 3:
                    total_cpu_ms += (float(parts[0]) + float(parts[1])) * 1000.0
                    max_rss_kb = max(max_rss_kb, int(parts[2]))
    return wall_ms, total_cpu_ms, max_rss_kb / 1024.0, total_bytes

def abba(label, cmds_a, cmds_b, rounds=3):
    wa, wb = [], []
    # Warm once
    run_measured(cmds_a)
    run_measured(cmds_b)
    for _ in range(rounds):
        for seq_a in (True, False, False, True):
            res = run_measured(cmds_a if seq_a else cmds_b)
            (wa if seq_a else wb).append(res)
    a_ms = round(statistics.median(x[0] for x in wa), 2)
    b_ms = round(statistics.median(x[0] for x in wb), 2)
    a_cpu = round(statistics.median(x[1] for x in wa), 1)
    b_cpu = round(statistics.median(x[1] for x in wb), 1)
    a_rss = round(statistics.median(x[2] for x in wa), 2)
    b_rss = round(statistics.median(x[2] for x in wb), 2)
    a_b, b_b = wa[-1][3], wb[-1][3]
    print(f"  {label}: harpoon={a_ms}ms wall / {a_cpu}ms cpu ({a_rss} MiB, {a_b} B) vs docker={b_ms}ms wall / {b_cpu}ms cpu ({b_rss} MiB, {b_b} B) | speedup={round(b_ms/max(a_ms,0.01),2)}x, payload={round((1 - a_b/max(b_b,1))*100,1)}%")

abba("list (`ps -a`)", [[bin_path, "ps", "-a"]], [["docker", "ps", "-a"]])
abba(
    "triage (`explain` vs inspect+logs)",
    [[bin_path, "--json", "explain", worker_id]],
    [["docker", "inspect", worker_id, api_id], ["docker", "logs", "--tail", "200", worker_id], ["docker", "logs", "--tail", "200", api_id]],
)
PY
echo "==> Checking stopped services and successful Compose one-off jobs"
docker stop -t 1 "$WORKER_ID" >/dev/null
expect_unsettled --stack "$PROJECT" --timeout 3
docker rm "$WORKER_ID" >/dev/null
API_IP="$API_IP" docker compose -p "$PROJECT" -f "$TMP_DIR/compose.yaml" run --no-deps -T good-web true
"$BIN" verify --stack "$PROJECT" --timeout 5 | tee "$TMP_DIR/verify_stack.out"
grep -q '1 completed one-off' "$TMP_DIR/verify_stack.out"
echo "ok: live Docker Compose integration suite passed"
