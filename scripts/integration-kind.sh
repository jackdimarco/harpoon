#!/usr/bin/env bash
set -euo pipefail

BIN="${1:-/tmp/harpoon-build/harpoon}"
if [ ! -x "$BIN" ]; then
  echo "error: harpoon binary not found or not executable: $BIN" >&2
  exit 1
fi

NS="harpoon-e2e-$$"

cleanup() {
  kubectl delete namespace "$NS" --ignore-not-found --wait=false >/dev/null 2>&1 || true
}
trap cleanup EXIT

echo "==> Deploying real Kubernetes fixtures in namespace $NS"
kubectl create namespace "$NS" --dry-run=client -o yaml | kubectl apply -f -
for _ in $(seq 1 20); do
  if kubectl get serviceaccount default -n "$NS" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

echo "==> Checking pod and namespace verification before and after a readiness gate opens"
kubectl apply -n "$NS" -f - << 'EOF'
apiVersion: v1
kind: Pod
metadata:
  name: gated
spec:
  readinessGates:
    - conditionType: example.com/approved
  containers:
    - name: app
      image: busybox:1.36
      command: ["sleep", "300"]
EOF
kubectl wait -n "$NS" --for=condition=ContainersReady pod/gated --timeout=90s
kubectl wait -n "$NS" --for=condition=Ready=false pod/gated --timeout=30s
python3 -B scripts/verify-kube.py "$BIN" "$NS" blocked
kubectl patch -n "$NS" pod gated --subresource=status --type=strategic \
  -p '{"status":{"conditions":[{"type":"example.com/approved","status":"True"}]}}'
kubectl wait -n "$NS" --for=condition=Ready pod/gated --timeout=60s
python3 -B scripts/verify-kube.py "$BIN" "$NS" ready
kubectl delete -n "$NS" pod gated --grace-period=1

kubectl apply -n "$NS" -f - << 'EOF'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: good-app
spec:
  replicas: 1
  selector:
    matchLabels:
      app: good-app
  template:
    metadata:
      labels:
        app: good-app
    spec:
      containers:
        - name: app
          image: busybox:1.36
          command: ["sh", "-c", "touch /tmp/ready; sleep 3600"]
          readinessProbe:
            exec:
              command: ["test", "-f", "/tmp/ready"]
            initialDelaySeconds: 1
            periodSeconds: 2
          resources:
            limits:
              cpu: "200m"
              memory: "64Mi"
---
apiVersion: v1
kind: Service
metadata:
  name: good-app
spec:
  selector:
    app: good-app
  ports:
    - name: http
      port: 8080
      targetPort: 8080
---
apiVersion: v1
kind: Service
metadata:
  name: broken-svc
spec:
  selector:
    app: typo-does-not-exist
  ports:
    - name: http
      port: 8080
      targetPort: 8080
---
apiVersion: v1
kind: Pod
metadata:
  name: crash-pod
  labels:
    app: crash-pod
spec:
  restartPolicy: Always
  volumes:
    - name: attempts
      emptyDir: {}
  containers:
    - name: crasher
      image: busybox:1.36
      volumeMounts:
        - name: attempts
          mountPath: /attempts
      command:
        - sh
        - -c
        - |
          if [ -f /attempts/failed ]; then exec sleep 300; fi
          touch /attempts/failed
          echo 'ERROR fatal startup crash: missing config' >&2
          exit 1
      env:
        - name: DB_PASSWORD
          value: "LIVE_K8S_SECRET_99"
        - name: MYSQL_URL
          value: "root:K8S_MYSQL_SECRET@localhost:3306/app"
      resources:
        limits:
          cpu: "100m"
          memory: "32Mi"
EOF

echo "==> Waiting for good-app ready and crash-pod to fail with previous logs available"
kubectl rollout status deployment/good-app -n "$NS" --timeout=90s
CRASH_READY=0
for _ in $(seq 1 45); do
  RESTARTS="$(kubectl get pod crash-pod -n "$NS" -o jsonpath='{.status.containerStatuses[0].restartCount}' 2>/dev/null || echo 0)"
  if [ "${RESTARTS:-0}" -ge 1 ] && kubectl logs crash-pod -n "$NS" --previous 2>/dev/null | grep -q "fatal startup crash"; then
    CRASH_READY=1
    break
  fi
  sleep 2
done
if [ "$CRASH_READY" != "1" ]; then
  echo "error: crash-pod did not reach restartCount >= 1 with previous crash logs in time" >&2
  kubectl describe pod crash-pod -n "$NS" >&2 || true
  exit 1
fi

echo "==> Testing harpoon --k8s contexts, services, deployments, diagnose (auto-managed kubectl proxy)"
CTX_OUT="$("$BIN" --k8s contexts)"
echo "$CTX_OUT"
echo "$CTX_OUT" | grep -q "\*"

SVC_OUT="$("$BIN" --k8s -n "$NS" services)"
echo "$SVC_OUT"
echo "$SVC_OUT" | grep -q "$NS/broken-svc"
echo "$SVC_OUT" | grep -q "BROKEN"
echo "$SVC_OUT" | grep -q "$NS/good-app"

DEP_OUT="$("$BIN" --k8s -n "$NS" deployments)"
echo "$DEP_OUT"
echo "$DEP_OUT" | grep -q "$NS/good-app"

CTRL_OUT="$("$BIN" --k8s -n "$NS" controllers)"
echo "$CTRL_OUT"
echo "$CTRL_OUT" | grep -q "deploy/$NS/good-app"

echo "==> Testing harpoon --k8s explain on broken Service and restarted Pod"
SVC_EXP="$("$BIN" --k8s -n "$NS" --json explain "svc/$NS/broken-svc")"
python3 - "$SVC_EXP" << 'PY'
import json, sys
data = json.loads(sys.argv[1])
codes = {f["code"] for f in data["findings"]}
assert "BROKEN_SERVICE_SELECTOR" in codes, data["findings"]
print("ok: live K8s broken Service explain verified ->", data["findings"][0]["title"])
PY

POD_EXP="$("$BIN" --k8s -n "$NS" --json explain "$NS/crash-pod")"
python3 - "$POD_EXP" << 'PY'
import json, sys
raw = sys.argv[1]
assert "LIVE_K8S_SECRET_99" not in raw, "DB_PASSWORD leaked!"
assert "K8S_MYSQL_SECRET" not in raw, "MYSQL_URL secret leaked!"
data = json.loads(raw)
codes = {f["code"] for f in data["findings"]}
assert "LOCALHOST_IN_CONTAINER" in codes, data["findings"]
assert "KUBE_PREVIOUS_CRASH" in codes, data["findings"]
assert "fatal startup crash" in raw, "crash log missing from explain"
print("ok: live K8s crash-pod explain verified (codes:", sorted(codes), ")")
PY

echo "==> Testing harpoon --k8s verify (healthy Deployment settles, broken Service fails)"
"$BIN" --k8s -n "$NS" verify "deploy/$NS/good-app" --timeout 30
set +e
BAD_SVC_OUT="$("$BIN" --k8s -n "$NS" verify "svc/$NS/broken-svc" --timeout 2 2>&1)"
BAD_SVC_RC=$?
set -e
if [ "$BAD_SVC_RC" -ne 1 ] || ! printf '%s' "$BAD_SVC_OUT" | grep -q "\[UNSETTLED\]"; then
  echo "error: expected broken-svc verify to exit 1 with [UNSETTLED], got rc=$BAD_SVC_RC: $BAD_SVC_OUT" >&2
  exit 1
fi

echo "==> Testing live K8s MCP stdio + zero orphaned kubectl proxy cleanup"
python3 - "$BIN" "$NS" << 'PY'
import json, subprocess, sys, time
bin_path, ns = sys.argv[1], sys.argv[2]
proc = subprocess.Popen([bin_path, "--k8s", "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
def rpc(msg):
    proc.stdin.write(json.dumps(msg) + "\n")
    proc.stdin.flush()
    return json.loads(proc.stdout.readline())
rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "k8s-e2e", "version": "1"}}})
proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
proc.stdin.flush()
for idx, (tool, args) in enumerate([
    ("list_contexts", {}),
    ("list_services", {"namespace": ns}),
    ("explain_failure", {"id": f"{ns}/crash-pod", "namespace": ns}),
    ("verify_fix", {"id": f"deploy/{ns}/good-app", "namespace": ns, "timeout_seconds": 15}),
], start=2):
    r = rpc({"jsonrpc": "2.0", "id": idx, "method": "tools/call", "params": {"name": tool, "arguments": args}})
    txt = r["result"]["content"][0]["text"]
    assert not r["result"].get("isError"), (tool, txt)
    assert "LIVE_K8S_SECRET_99" not in txt
    assert "K8S_MYSQL_SECRET" not in txt
proc.stdin.close()
proc.wait(timeout=5)
time.sleep(0.3)
leftover = subprocess.run(["pgrep", "-f", "kubectl proxy --address=127.0.0.1 --port=0"], capture_output=True, text=True)
assert leftover.returncode == 1, f"unexpected pgrep result ({leftover.returncode}): {leftover.stdout} {leftover.stderr}"
print("ok: live K8s MCP verified with zero orphaned kubectl proxy processes")
PY

echo "==> Live ABBA head-to-head receipt: harpoon vs official kubectl CLI (real kind cluster)"
python3 - "${HARPOON_BENCH_BIN:-$BIN}" "$NS" << 'PY'
import json, os, statistics, subprocess, sys, time

bin_path, ns = sys.argv[1], sys.argv[2]

def run_measured(cmds):
    t0 = time.perf_counter()
    total_bytes = 0
    max_rss_kb = 0
    for cmd in cmds:
        out = b""
        rc = 1
        for attempt in range(3):
            p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            out, _ = p.communicate(timeout=30)
            rc = p.returncode
            if rc == 0:
                break
            time.sleep(0.5)
        assert rc == 0, (cmd, out[:200])
        total_bytes += len(out)
    wall_ms = (time.perf_counter() - t0) * 1000.0
    if os.path.exists("/usr/bin/time"):
        for cmd in cmds:
            r = subprocess.run(["/usr/bin/time", "-f", "%M", *cmd], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, timeout=30)
            if r.returncode == 0:
                lines = [ln.strip() for ln in r.stderr.splitlines() if ln.strip().isdigit()]
                if lines:
                    max_rss_kb = max(max_rss_kb, int(lines[-1]))
    return wall_ms, max_rss_kb / 1024.0, total_bytes

# Pre-started kubectl proxy compares warm-proxy Harpoon client latency against cold kubectl CLI (excludes proxy startup/RSS).
proxy = subprocess.Popen(["kubectl", "proxy", "--address=127.0.0.1", "--port=0"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
try:
    line = proxy.stdout.readline().strip()
    if "on " not in line:
        err = proxy.stderr.read()
        raise RuntimeError(f"kubectl proxy failed to announce listen address: stdout={line!r} stderr={err!r}")
    url = "http://" + line.split("on ", 1)[1]
    hp_cmds = [[bin_path, "--k8s", "--k8s-url", url, "-n", ns, "--json", "explain", f"{ns}/crash-pod"]]
    kb_cmds = [
        ["kubectl", "get", "pods,svc,deploy,events", "-n", ns, "-o", "json"],
        ["kubectl", "logs", "-n", ns, "crash-pod", "--previous"],
    ]
    if "HARPOON_BENCH_OUTPUT" in os.environ:
        cmds = {
            "cold": [[bin_path, "--k8s", "-n", ns, "--json", "explain", f"{ns}/crash-pod"]],
            "warm": hp_cmds,
            "kubectl": kb_cmds,
        }
        def measure(name):
            start = time.perf_counter_ns()
            data = [subprocess.check_output(cmd, timeout=30) for cmd in cmds[name]]
            elapsed = (time.perf_counter_ns() - start) / 1e6
            assert all(data) and b"crash-pod" in data[0]
            return round(elapsed, 3)

        for name in cmds:
            measure(name)
        samples = {name: [] for name in cmds}
        for _ in range(10):
            for name in [*cmds, *reversed(cmds)]:
                samples[name].append(measure(name))
        with open(os.environ["HARPOON_BENCH_OUTPUT"], "w") as result:
            json.dump(samples, result, indent=2)
    run_measured(hp_cmds)
    run_measured(kb_cmds)
    wa, wb = [], []
    for _ in range(3):
        for seq_a in (True, False, False, True):
            res = run_measured(hp_cmds if seq_a else kb_cmds)
            (wa if seq_a else wb).append(res)
    a_ms = round(statistics.median(x[0] for x in wa), 2)
    b_ms = round(statistics.median(x[0] for x in wb), 2)
    a_rss = round(statistics.median(x[1] for x in wa), 2)
    b_rss = round(statistics.median(x[1] for x in wb), 2)
    a_b, b_b = wa[-1][2], wb[-1][2]
    print(f"  live kind triage (pre-started proxy, excludes proxy startup/RSS): harpoon={a_ms}ms ({a_rss} MiB, {a_b} B) vs kubectl={b_ms}ms ({b_rss} MiB, {b_b} B) | speedup={round(b_ms/max(a_ms,0.01),2)}x, payload={round((1 - a_b/max(b_b,1))*100,1)}%")
finally:
    proxy.terminate()
    proxy.wait(timeout=5)
PY
echo "ok: live kind Kubernetes integration suite passed"
