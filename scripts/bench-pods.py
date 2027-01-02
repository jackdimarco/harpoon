import json
import random
import socket
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import bench

if len(sys.argv) not in (2, 3):
    sys.exit("usage: bench-pods.py HARPOON [CANDIDATE]")

n = 30
pods = bench.make_synthetic_k8s_cluster(500)[0]
pods.update(kind="PodList", apiVersion="v1", metadata={"resourceVersion": "1"})
for p in pods["items"]:
    p.update(kind="Pod", apiVersion="v1")
items = pods["items"]
response = {
    "/api/v1/pods": pods,
    "/api": {
        "kind": "APIVersions",
        "apiVersion": "v1",
        "versions": ["v1"],
        "serverAddressByClientCIDRs": [],
    },
    "/apis": {"kind": "APIGroupList", "apiVersion": "v1", "groups": []},
    "/api/v1": {
        "kind": "APIResourceList",
        "apiVersion": "v1",
        "groupVersion": "v1",
        "resources": [
            {
                "name": "pods",
                "singularName": "pod",
                "namespaced": True,
                "kind": "Pod",
                "verbs": ["list", "get"],
                "shortNames": ["po"],
            }
        ],
    },
}
wire = {p: json.dumps(v).encode() for p, v in response.items()}
paths = []


class FixtureHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_GET(self):
        path = urlsplit(self.path).path
        paths.append(self.path)
        body = wire.get(path, b"{}")
        self.send_response(200 if path in wire else 404)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def setup(self):
        super().setup()
        self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)


srv = ThreadingHTTPServer(("127.0.0.1", 0), FixtureHandler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
uri = f"http://127.0.0.1:{srv.server_port}"


def standard(data):
    return sorted(
        (
            v["metadata"]["namespace"],
            v["metadata"]["name"],
            v["spec"]["containers"][0]["image"],
            v["status"]["containerStatuses"][0]["restartCount"],
        )
        for v in data
    )


truth = standard(items)
assert len(set(truth)) == 500
with tempfile.TemporaryDirectory() as tmp:
    config = Path(tmp) / "kube.json"
    config.write_text(
        json.dumps(
            {
                "apiVersion": "v1",
                "kind": "Config",
                "clusters": [{"cluster": {"server": uri}, "name": "test"}],
                "contexts": [{"context": {"cluster": "test", "user": "lab"}, "name": "test"}],
                "current-context": "test",
                "users": [{"name": "lab", "user": {}}],
            }
        )
    )
    k = ["kubectl", "--kubeconfig", str(config), "--cache-dir", tmp + "/cache", "get"]
    args = {
        s: [p, "--k8s", "--k8s-url", uri, "--json", "ps"]
        for s, p in zip(("harpoon", "candidate"), sys.argv[1:3])
    }
    args["full"] = k + ["pods", "-A", "--chunk-size=0", "-o", "json"]
    args["raw"] = k + ["--raw", "/api/v1/pods"]
    args["columns"] = k + [
        "pods",
        "-A",
        "--chunk-size=0",
        "--no-headers",
        "-o",
        "custom-columns=NS:.metadata.namespace,NAME:.metadata.name,IMAGE:.spec.containers[0].image,RESTARTS:.status.containerStatuses[0].restartCount",
    ]

    def sample(mode, validate):
        paths.clear()
        start = time.perf_counter_ns()
        proc = subprocess.run(args[mode], check=False, capture_output=True, timeout=10)
        cli = time.perf_counter_ns()
        assert not proc.returncode and not proc.stderr, (mode, proc.stderr[:400])
        if mode in ("harpoon", "candidate"):
            values = sorted(
                (s["name"], v["name"], v["image"], v["restart_count"])
                for s in json.loads(proc.stdout)
                for v in s["workloads"]
            )
        elif mode == "columns":
            values = sorted(
                (a, b, c, int(d))
                for a, b, c, d in (row.split() for row in proc.stdout.decode().splitlines())
            )
        else:
            values = standard(json.loads(proc.stdout)["items"])
        end = time.perf_counter_ns()
        assert truth == values, (mode, values[:2])
        if validate:
            assert paths == ["/api/v1/pods"], (mode, paths)
        return {
            "mode": mode,
            "command_ms": round((cli - start) / 1e6, 3),
            "normalized_ms": round((end - start) / 1e6, 3),
            "bytes": len(proc.stdout),
        }

    for key in args:
        sample(key, False)
        sample(key, True)
    rng = random.Random(1735)
    out = []
    for pair in range(n // 2):
        order = list(args)
        rng.shuffle(order)
        for key in order + order[::-1]:
            out.append(sample(key, True))
    summary = {}
    for key in args:
        samples = [v for v in out if v["mode"] == key]
        summary[key] = {
            field: round(statistics.median(v[field] for v in samples), 3)
            for field in ("command_ms", "normalized_ms", "bytes")
        }
    print(
        json.dumps(
            {"server_bytes": len(wire["/api/v1/pods"]), "summary": summary, "runs": out}, indent=2
        )
    )

srv.shutdown()
