import collections
import json
import os
import statistics
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import bench

if len(sys.argv) != 2:
    sys.exit("usage: bench-session.py HARPOON")

pods, svcs, deps = bench.make_synthetic_k8s_cluster(50)
slices = []
for s in svcs["items"]:
    ns, name = s["metadata"]["namespace"], s["metadata"]["name"]
    matches = [
        p
        for p in pods["items"]
        if p["metadata"]["namespace"] == ns
        and p["metadata"]["labels"]["app"] == s["spec"]["selector"]["app"]
    ]
    slices.append(
        {
            "metadata": {
                "namespace": ns,
                "name": name + "-1",
                "labels": {"kubernetes.io/service-name": name},
            },
            "addressType": "IPv4",
            "endpoints": [
                {
                    "addresses": [p["status"]["podIP"]],
                    "conditions": {"ready": p["status"]["containerStatuses"][0]["ready"]},
                }
                for p in matches
            ],
        }
    )
model = dict(
    pods=pods,
    services=svcs,
    deployments=deps,
    endpointslices={"items": slices},
    **{k: {"items": []} for k in ["jobs", "events", "statefulsets", "daemonsets"]},
)
target = pods["items"][0]
model[target["metadata"]["name"]] = target
wire = {k: json.dumps(v).encode() for k, v in model.items()}
wire["log"] = b"2026-12-29T12:01:05Z ERROR failed request\n"
counter = collections.Counter()


class FixtureHandler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        path = self.path.split("?")[0]
        field = path.rsplit("/", 1)[1]
        data = wire.get(field, b"{}")
        counter[field] += 1
        self.send_response(200 if field in wire else 404)
        self.send_header("Content-Type", "text/plain" if field == "log" else "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


srv = HTTPServer(("127.0.0.1", 0), FixtureHandler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
cmd = [sys.argv[1], "--k8s", "--k8s-url", f"http://127.0.0.1:{srv.server_port}", "mcp"]
proc = subprocess.Popen(cmd, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
root = Path("/proc") / str(proc.pid)


def stats():
    st = dict(x.split(":", 1) for x in (root / "status").read_text().splitlines() if ":" in x)
    return {
        "fds": len(list((root / "fd").iterdir())),
        "rss_kib": int(st["VmRSS"].split()[0]),
        "hwm_kib": int(st["VmHWM"].split()[0]),
    }


def cpu():
    return sum(map(int, (root / "stat").read_text().split()[13:15])) / os.sysconf("SC_CLK_TCK")


def send(msg):
    proc.stdin.write(json.dumps({"jsonrpc": "2.0", **msg}) + "\n")
    proc.stdin.flush()


def run():
    send(
        {
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "audit", "version": "1"},
            },
        }
    )
    assert "result" in json.loads(proc.stdout.readline())
    send({"method": "notifications/initialized"})
    names = [
        "list_stacks",
        "list_workloads",
        "list_services",
        "diagnose_unhealthy",
        "get_topology",
        "explain_failure",
    ]
    samples = []
    for i in range(-30, 3000):
        name = names[i % 6]
        args = {"id": "ns-0/svc-0-pod-0"} if name == "explain_failure" else {}
        if i == 0:
            counter.clear()
            initial = stats()
        start = time.perf_counter_ns()
        send({"id": i + 32, "method": "tools/call", "params": {"name": name, "arguments": args}})
        r = json.loads(proc.stdout.readline())
        dt = (time.perf_counter_ns() - start) / 1e6
        assert r["id"] == i + 32 and "result" in r and not r["result"].get("isError"), (
            name,
            str(r)[:250],
        )
        payload = r["result"]["content"][0]["text"]
        if name == "diagnose_unhealthy":
            assert "broken-checkout" in payload
        if name == "explain_failure":
            assert "OOM" in payload
        assert not set(counter) - set(wire), counter
        if i >= 0:
            samples.append(dt)
    print(
        json.dumps(
            {
                "calls": len(samples),
                "errors": 0,
                "requests": dict(counter),
                "before": initial,
                "after": stats(),
                "p50_ms": round(statistics.median(samples), 3),
                "p95_ms": round(statistics.quantiles(samples, n=100)[94], 3),
            }
        ),
        flush=True,
    )
    t = time.monotonic()
    before = cpu()
    time.sleep(60)
    delta = cpu() - before
    print(
        json.dumps(
            {
                "seconds": time.monotonic() - t,
                "cpu_ms": round(1000 * delta),
                "one_core_pct": round(100 * delta / 60, 3),
            }
        ),
        flush=True,
    )


try:
    run()
finally:
    proc.stdin.close()
    proc.wait(timeout=5)
    srv.shutdown()
