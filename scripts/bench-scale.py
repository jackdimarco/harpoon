import collections
import json
import statistics
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import bench

if len(sys.argv) < 2:
    sys.exit("usage: bench-scale.py HARPOON [CANDIDATE]")

wire = {}
seen = collections.Counter()


class FixtureHandler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        kind = self.path.split("?")[0].split("/")[-1]
        seen[kind] += 1
        payload = wire.get(kind, b"{}")
        self.send_response(200 if kind in wire else 404)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


srv = HTTPServer(("127.0.0.1", 0), FixtureHandler)
threading.Thread(target=srv.serve_forever, daemon=True).start()


def run(n, binary):
    pods, svcs, _deps = bench.make_synthetic_k8s_cluster(n)
    groups = collections.defaultdict(list)
    for p in pods["items"]:
        groups[p["metadata"]["namespace"], p["metadata"]["labels"]["app"]].append(p)
    svc = []
    dep = []
    sl = []
    for (ns, name), matches in groups.items():
        meta = {"namespace": ns, "name": name}
        sel = {"app": name}
        ready = sum(p["status"]["containerStatuses"][0]["ready"] for p in matches)
        svc.append(
            {
                "metadata": meta,
                "spec": {
                    "type": "ClusterIP",
                    "selector": sel,
                    "ports": [{"name": "http", "port": 8080, "targetPort": 8080}],
                },
            }
        )
        dep.append(
            {
                "metadata": dict(meta, generation=1),
                "spec": {"replicas": 5, "selector": {"matchLabels": sel}},
                "status": {
                    "observedGeneration": 1,
                    "replicas": 5,
                    "updatedReplicas": 5,
                    "readyReplicas": ready,
                    "availableReplicas": ready,
                    "unavailableReplicas": 5 - ready,
                },
            }
        )
        endpoints = [
            {
                "addresses": [p["status"]["podIP"]],
                "targetRef": {
                    "kind": "Pod",
                    "namespace": ns,
                    "name": p["metadata"]["name"],
                    "uid": p["metadata"]["uid"],
                },
                "conditions": {"ready": p["status"]["containerStatuses"][0]["ready"]},
            }
            for p in matches
        ]
        sl.append(
            {
                "metadata": {
                    "namespace": ns,
                    "name": name + "-1",
                    "labels": {"kubernetes.io/service-name": name},
                },
                "addressType": "IPv4",
                "ports": [{"port": 8080}],
                "endpoints": endpoints,
            }
        )
    svc.append(svcs["items"][-1])
    sl.append(
        {
            "metadata": {
                "namespace": "ns-0",
                "name": "broken-1",
                "labels": {"kubernetes.io/service-name": "broken-checkout"},
            },
            "addressType": "IPv4",
            "endpoints": [],
        }
    )
    assert len(svc) == n // 5 + 1 and len(dep) == n // 5 and len(sl) == len(svc)
    for key, items in {
        "pods": pods["items"],
        "services": svc,
        "deployments": dep,
        "endpointslices": sl,
        "jobs": [],
        "statefulsets": [],
        "daemonsets": [],
    }.items():
        wire[key] = json.dumps({"items": items}).encode()
    proc = subprocess.Popen(
        [binary, "--k8s", "--k8s-url", f"http://127.0.0.1:{srv.server_port}", "mcp"],
        text=True,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )

    def send(msg):
        proc.stdin.write(json.dumps({"jsonrpc": "2.0", **msg}) + "\n")
        proc.stdin.flush()

    samples = []
    try:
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
        for i in range(13):
            seen.clear()
            t = time.perf_counter_ns()
            send(
                {
                    "id": i + 2,
                    "method": "tools/call",
                    "params": {"name": "diagnose_unhealthy", "arguments": {}},
                }
            )
            line = proc.stdout.readline()
            ms = (time.perf_counter_ns() - t) / 1e6
            r = json.loads(line)
            assert r["id"] == i + 2 and not r["result"].get("isError")
            payload = r["result"]["content"][0]["text"]
            found = json.loads(payload)
            ids = {v["workload_id"] for v in found}
            expected = {
                p["metadata"]["namespace"] + "/" + p["metadata"]["name"] for p in pods["items"][:5]
            }
            expected |= {
                "deploy/" + d["metadata"]["namespace"] + "/" + d["metadata"]["name"]
                for d in dep[:5]
            }
            expected.add("svc/ns-0/broken-checkout")
            assert ids == expected and len(found) == 11, (ids, expected)
            assert seen == {k: 1 for k in wire}, seen
            if i >= 2:
                samples.append(round(ms, 3))
        print(
            json.dumps(
                {
                    "binary": Path(binary).parent.name,
                    "pods": n,
                    "services": len(svc),
                    "wire_bytes": sum(map(len, wire.values())),
                    "issue_ids": sorted(ids),
                    "p50_ms": statistics.median(samples),
                    "samples_ms": samples,
                }
            ),
            flush=True,
        )
    finally:
        proc.stdin.close()
        proc.wait(timeout=5)


for n in (500, 2500, 5000, 10000):
    for binary in sys.argv[1:]:
        run(n, binary)
srv.shutdown()
