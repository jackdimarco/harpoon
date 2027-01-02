#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

source scripts/blood-env.sh
mkdir -p "$BLOOD_CACHE_DIR"

if [ "$(uname -s)" = "Linux" ] && [ -f /usr/local/include/webgpu/wgpu.h ] && [ -z "${BLOOD_CC:-}" ]; then
  chmod +x "$ROOT/scripts/wgpu-clang"
  export BLOOD_CC="$ROOT/scripts/wgpu-clang"
fi

echo "==> blood check"
blood check

echo "==> blood lint"
blood lint

echo "==> blood test"
blood test

echo "==> blood build"
mkdir -p /tmp/harpoon-build
blood build harpoon.main -o /tmp/harpoon-build/harpoon

echo "==> Kubernetes verification contracts"
python3 -B scripts/verify-kube.py /tmp/harpoon-build/harpoon

echo "==> smoke run (demo Docker mode)"
/tmp/harpoon-build/harpoon --demo ps
/tmp/harpoon-build/harpoon --demo diagnose
/tmp/harpoon-build/harpoon --demo topology
/tmp/harpoon-build/harpoon --demo stats b2c3d4e5f678
/tmp/harpoon-build/harpoon --demo explain b2c3d4e5f678
/tmp/harpoon-build/harpoon --demo explain d4e5f6789012
/tmp/harpoon-build/harpoon --demo verify a1b2c3d4e5f6 --timeout 2
/tmp/harpoon-build/harpoon --demo restart --stack shop
/tmp/harpoon-build/harpoon --demo logs b2c3d4e5f678 --errors

echo "==> smoke run (demo Kubernetes mode)"
/tmp/harpoon-build/harpoon --demo --k8s contexts
/tmp/harpoon-build/harpoon --demo --k8s services
/tmp/harpoon-build/harpoon --demo --k8s deployments
/tmp/harpoon-build/harpoon --demo --k8s controllers
/tmp/harpoon-build/harpoon --demo --k8s ps
/tmp/harpoon-build/harpoon --demo --k8s diagnose
/tmp/harpoon-build/harpoon --demo --k8s topology
/tmp/harpoon-build/harpoon --demo --k8s events payments/fraud-scorer-8b3e1a-p4k8n
/tmp/harpoon-build/harpoon --demo --k8s stats
/tmp/harpoon-build/harpoon --demo --k8s explain
/tmp/harpoon-build/harpoon --demo --k8s explain svc/payments/fraud-scoring
/tmp/harpoon-build/harpoon --demo --k8s explain deploy/production/checkout-api
/tmp/harpoon-build/harpoon --demo --k8s explain job/payments/ledger-reconcile
/tmp/harpoon-build/harpoon --demo --k8s verify production/postgres-0 --timeout 2
/tmp/harpoon-build/harpoon --demo --k8s verify sts/production/postgres --timeout 2
/tmp/harpoon-build/harpoon --demo --k8s logs production/checkout-api-7f9b8c-xk2p9 --errors

if command -v python3 >/dev/null 2>&1; then
  echo "==> site assets, budgets and CLI/MCP examples"
  python3 site/verify.py --bin /tmp/harpoon-build/harpoon

  echo "==> managed proxy signal cleanup & context pinning check"
  python3 - << 'PY'
import json, os, shutil, signal, stat, subprocess, tempfile, time

tmp = tempfile.mkdtemp(prefix="harpoon-verify-proxy-")
try:
    bin_dir = os.path.join(tmp, "bin")
    os.makedirs(bin_dir)
    ctx_file = os.path.join(tmp, "current.txt")
    pid_file = os.path.join(tmp, "proxy.pid")
    open(ctx_file, "w").write("stage")
    kubectl = os.path.join(bin_dir, "kubectl")
    with open(kubectl, "w") as f:
        f.write(f"""#!/usr/bin/env python3
import http.server, json, os, sys, time
ctx_file = {ctx_file!r}
pid_file = {pid_file!r}
if sys.argv[1:3] == ["config", "view"]:
    cur = open(ctx_file).read().strip()
    print(json.dumps({{
        "current-context": cur,
        "contexts": [
            {{"name": "stage", "context": {{"cluster": "c-stage", "namespace": "default"}}}},
            {{"name": "prod", "context": {{"cluster": "c-prod", "namespace": "default"}}}},
        ],
    }}))
    sys.exit(0)
if sys.argv[1:2] == ["proxy"]:
    open(pid_file, "w").write(str(os.getpid()))
    ctx = "unknown"
    for a in sys.argv[2:]:
        if a.startswith("--context="):
            ctx = a.split("=", 1)[1]
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_GET(self):
            body = json.dumps({{"items": [{{
                "metadata": {{"name": f"pod-{{ctx}}", "namespace": "default", "uid": "11111111-1111-4111-8111-111111111111"}},
                "spec": {{"containers": [{{"name": "app", "image": "alpine"}}]}},
                "status": {{"phase": "Running", "conditions": [{{"type": "Ready", "status": "True"}}], "containerStatuses": [{{"name": "app", "ready": True, "restartCount": 0, "state": {{"running": {{}}}}}}]}}
            }}]}}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    port = str(srv.server_address[1])
    # Split port across two writes to prove newline-terminated parsing.
    sys.stdout.write("Starting to serve on 127.0.0.1:" + port[:-1])
    sys.stdout.flush()
    time.sleep(0.05)
    sys.stdout.write(port[-1] + "\\n")
    sys.stdout.flush()
    srv.serve_forever()
sys.exit(2)
""")
    os.chmod(kubectl, os.stat(kubectl).st_mode | stat.S_IXUSR)
    env = os.environ.copy()
    env["PATH"] = bin_dir + ":" + env.get("PATH", "")

    proc = subprocess.Popen(
        ["/tmp/harpoon-build/harpoon", "--k8s", "mcp"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env,
    )
    def rpc(msg):
        proc.stdin.write(json.dumps(msg) + "\n")
        proc.stdin.flush()
        return json.loads(proc.stdout.readline())

    rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}})
    proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
    proc.stdin.flush()
    r1 = rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "list_workloads", "arguments": {}}})
    assert "pod-stage" in r1["result"]["content"][0]["text"], r1
    pid1 = int(open(pid_file).read().strip())

    # Change kubeconfig to prod and crash the proxy: MCP must stay pinned to stage!
    open(ctx_file, "w").write("prod")
    os.kill(pid1, signal.SIGKILL)
    time.sleep(0.4)
    r2 = rpc({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "list_contexts", "arguments": {}}})
    assert '"active_context":"stage"' in r2["result"]["content"][0]["text"], r2
    r3 = rpc({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "list_workloads", "arguments": {}}})
    assert "pod-stage" in r3["result"]["content"][0]["text"], r3
    uri = "harpoon://topology"
    reply = rpc({"jsonrpc": "2.0", "id": 5, "method": "resources/read", "params": {"uri": uri}})
    resource, = reply["result"]["contents"]
    assert resource["uri"] == uri and resource["mimeType"] == "application/json", reply
    assert "pod-stage" in resource["text"] and "pod-prod" not in resource["text"], reply
    pid2 = int(open(pid_file).read().strip())

    # SIGTERM to harpoon must cleanly terminate the managed kubectl proxy!
    proc.send_signal(signal.SIGTERM)
    proc.wait(timeout=5)
    time.sleep(0.2)
    try:
        os.kill(pid2, 0)
        raise AssertionError(f"managed proxy pid {pid2} survived SIGTERM")
    except ProcessLookupError:
        pass

    # SIGPIPE (`harpoon --k8s ps | true`) must also clean up the managed proxy cleanly!
    open(ctx_file, "w").write("stage")
    if os.path.exists(pid_file):
        os.unlink(pid_file)
    r_pipe = subprocess.run(
        "/tmp/harpoon-build/harpoon --k8s ps | true",
        shell=True, env=env, capture_output=True, text=True, timeout=10,
    )
    time.sleep(0.2)
    assert os.path.exists(pid_file), "SIGPIPE check expected managed proxy to start"
    pid3 = int(open(pid_file).read().strip())
    try:
        os.kill(pid3, 0)
        raise AssertionError(f"managed proxy pid {pid3} survived SIGPIPE")
    except ProcessLookupError:
        pass

    # Stalled `kubectl config view` in `contexts` (both managed and external --k8s-url) must be aborted on SIGTERM!
    stall_pid_file = os.path.join(tmp, "stall.pid")
    stall_kubectl = os.path.join(bin_dir, "kubectl")
    with open(stall_kubectl, "w") as f:
        f.write(f"""#!/usr/bin/env python3
import os, time
open({stall_pid_file!r}, "w").write(str(os.getpid()))
time.sleep(30)
""")
    os.chmod(stall_kubectl, os.stat(stall_kubectl).st_mode | stat.S_IXUSR)
    for argv in [
        ["/tmp/harpoon-build/harpoon", "--k8s", "contexts"],
        ["/tmp/harpoon-build/harpoon", "--k8s", "--k8s-url", "http://127.0.0.1:8001", "contexts"],
    ]:
        if os.path.exists(stall_pid_file):
            os.unlink(stall_pid_file)
        p_ctx = subprocess.Popen(argv, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        for _ in range(50):
            if os.path.exists(stall_pid_file):
                break
            time.sleep(0.05)
        assert os.path.exists(stall_pid_file), f"stalled kubectl did not start for {argv}"
        kpid = int(open(stall_pid_file).read().strip())
        p_ctx.send_signal(signal.SIGTERM)
        p_ctx.wait(timeout=3)
        time.sleep(0.2)
        try:
            os.kill(kpid, 0)
            raise AssertionError(f"stalled kubectl pid {kpid} survived SIGTERM for {argv}")
        except ProcessLookupError:
            pass
    print("ok: managed proxy & contexts signal/SIGPIPE cleanup, split-write port, and context pinning")
finally:
    shutil.rmtree(tmp, ignore_errors=True)
PY
fi
