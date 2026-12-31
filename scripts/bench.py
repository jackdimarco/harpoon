#!/usr/bin/env python3
"""Reproducible benchmark suite for Harpoon (binary size, cold start, RSS, scaling, and MCP token savings)."""

import argparse
import gzip
import http.server
import json
import os
import platform
import re
import shutil
import socket
import socketserver
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse


def percentile(vals, p):
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return s[idx]


def est_tokens(text):
    # Standard cl100k/o200k rule-of-thumb for JSON/log payloads (~4 chars/token).
    return max(1, (len(text.encode("utf-8")) + 3) // 4)


def run_timed(cmd, iterations=15):
    times_ms = []
    # Warm OS page cache once before sampling.
    r0 = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if r0.returncode != 0:
        raise RuntimeError(f"command failed ({r0.returncode}): {cmd}\n{r0.stderr.decode(errors='replace')}")
    for _ in range(iterations):
        t0 = time.perf_counter()
        r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        dt = (time.perf_counter() - t0) * 1000.0
        if r.returncode != 0:
            raise RuntimeError(f"command failed ({r.returncode}): {cmd}")
        times_ms.append(dt)
    return {
        "min_ms": round(min(times_ms), 2),
        "p50_ms": round(statistics.median(times_ms), 2),
        "p95_ms": round(percentile(times_ms, 95), 2),
    }


def measure_peak_rss_kb(cmd):
    if os.path.exists("/usr/bin/time"):
        r = subprocess.run(
            ["/usr/bin/time", "-f", "%M", *cmd],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        if r.returncode == 0:
            lines = [ln.strip() for ln in r.stderr.splitlines() if ln.strip().isdigit()]
            if lines:
                return int(lines[-1])
    return None


def read_proc_cpu_ms(pid):
    stat_path = f"/proc/{pid}/stat"
    if not os.path.exists(stat_path):
        return None
    try:
        with open(stat_path) as f:
            raw = f.read()
        # Fields after closing ')' of comm: index 11=utime, 12=stime (clock ticks).
        after = raw[raw.rfind(")") + 2:].split()
        ticks = int(after[11]) + int(after[12])
        hz = os.sysconf(os.sysconf_names["SC_CLK_TCK"])
        return round((ticks / float(hz)) * 1000.0, 2)
    except Exception:
        return None


def read_proc_hwm_mib(pid):
    status_path = f"/proc/{pid}/status"
    if not os.path.exists(status_path):
        return None
    try:
        with open(status_path) as f:
            for ln in f:
                if ln.startswith("VmHWM:"):
                    return round(int(ln.split()[1]) / 1024.0, 2)
    except Exception:
        return None
    return None


def bench_gui_render(cmd_prefix, launches=10):
    tmp_dir = tempfile.mkdtemp(prefix="harpoon-bench-gpu-")
    tmp_png = os.path.join(tmp_dir, "frame.png")
    try:
        # Warm once, then sample `launches` separate headless single-frame runs (p50 of N launches).
        w_cmd = [*cmd_prefix, "--headless-render", tmp_png, "--frames", "1"]
        r0 = subprocess.run(w_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=25)
        if r0.returncode != 0:
            return {"ok": False, "note": f"skipped (exit {r0.returncode})"}
        first_frame_ms = []
        submit_us_samples = []
        quads = None
        text_runs = None
        strokes = None
        for _ in range(launches):
            t0 = time.perf_counter()
            r1 = subprocess.run(w_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=25)
            dt = (time.perf_counter() - t0) * 1000.0
            if r1.returncode != 0:
                return {"ok": False, "note": f"skipped (exit {r1.returncode})"}
            first_frame_ms.append(dt)
            out_txt = r1.stdout + "\n" + r1.stderr
            m_gpu = re.search(r"GPU submit:\s*n=(\d+).*p50=(\d+)\s*us", out_txt)
            if not m_gpu or int(m_gpu.group(1)) < 1:
                return {"ok": False, "note": "missing GPU submit telemetry"}
            submit_us_samples.append(int(m_gpu.group(2)))
            m_frame = re.search(r"last frame:\s*(\d+)\s*quads,\s*(\d+)\s*text runs,\s*(\d+)\s*strokes", out_txt)
            if m_frame:
                quads = int(m_frame.group(1))
                text_runs = int(m_frame.group(2))
                strokes = int(m_frame.group(3))
        rss_kb = measure_peak_rss_kb(w_cmd)
        return {
            "ok": True,
            "launches": launches,
            "first_frame_p50_ms": round(statistics.median(first_frame_ms), 2),
            "peak_rss_mib": round(rss_kb / 1024.0, 2) if rss_kb else None,
            "first_frame_submit_p50_us": int(round(statistics.median(submit_us_samples))),
            "quads": quads,
            "text_runs": text_runs,
            "strokes": strokes,
        }
    except Exception as exc:
        return {"ok": False, "note": f"skipped ({exc})"}
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def bench_binary_and_startup(bin_path, iters):
    raw_bytes = os.path.getsize(bin_path)
    with open(bin_path, "rb") as f:
        gz_bytes = len(gzip.compress(f.read(), compresslevel=6))

    cmds = {
        "help": [bin_path, "help"],
        "demo_ps": [bin_path, "--demo", "ps"],
        "demo_diagnose": [bin_path, "--demo", "diagnose"],
        "demo_explain_docker": [bin_path, "--demo", "explain", "d4e5f6789012"],
        "demo_k8s_topology": [bin_path, "--demo", "--k8s", "topology"],
        "demo_k8s_explain": [bin_path, "--demo", "--k8s", "explain"],
    }
    timings = {name: run_timed(cmd, iterations=iters) for name, cmd in cmds.items()}
    cli_rss_kb = measure_peak_rss_kb([bin_path, "--demo", "--k8s", "explain"])
    gui_demo_explain = bench_gui_render([bin_path, "--demo", "ui", "--explain"], launches=10)
    gui_demo_k8s_list = bench_gui_render([bin_path, "--demo", "--k8s", "ui"], launches=10)
    gui_demo_topo = bench_gui_render([bin_path, "--demo", "--k8s", "ui", "--topology"], launches=10)

    return {
        "binary_bytes": raw_bytes,
        "binary_mib": round(raw_bytes / (1024 * 1024), 2),
        "gzip_bytes": gz_bytes,
        "gzip_mib": round(gz_bytes / (1024 * 1024), 2),
        "cli_peak_rss_mib": round(cli_rss_kb / 1024.0, 2) if cli_rss_kb else None,
        "gui_demo_explain": gui_demo_explain,
        "gui_demo_k8s_list": gui_demo_k8s_list,
        "gui_demo_topo": gui_demo_topo,
        "cold_start": timings,
    }


def bench_persistent_mcp(bin_path):
    proc = subprocess.Popen(
        [bin_path, "--demo", "--k8s", "mcp"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        def rpc(msg):
            t0 = time.perf_counter()
            proc.stdin.write(json.dumps(msg) + "\n")
            proc.stdin.flush()
            resp = json.loads(proc.stdout.readline())
            return resp, (time.perf_counter() - t0) * 1000.0

        _, init_ms = rpc({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "bench", "version": "1"}},
        })
        proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        proc.stdin.flush()

        tools_resp, _ = rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        tools_list_raw = json.dumps(tools_resp["result"], separators=(",", ":"))
        tools_list_bytes = len(tools_list_raw.encode("utf-8"))
        tools_list_tokens = est_tokens(tools_list_raw)

        calls = [
            ("list_stacks", {}),
            ("list_workloads", {}),
            ("diagnose_unhealthy", {}),
            ("explain_failure", {}),
            ("get_topology", {}),
            ("verify_fix", {"id": "production/postgres-0", "timeout_seconds": 2}),
        ]
        latencies = []
        req_id = 3
        for _ in range(10):
            for name, args in calls:
                resp, dt = rpc({"jsonrpc": "2.0", "id": req_id, "method": "tools/call", "params": {"name": name, "arguments": args}})
                req_id += 1
                assert "result" in resp and not resp["result"].get("isError"), resp
                latencies.append(dt)

        rss_kb = None
        status_path = f"/proc/{proc.pid}/status"
        if os.path.exists(status_path):
            with open(status_path) as f:
                for ln in f:
                    if ln.startswith("VmHWM:"):
                        rss_kb = int(ln.split()[1])

        proc.stdin.close()
        proc.wait(timeout=5)
        return {
            "init_ms": round(init_ms, 2),
            "tools_list_bytes": tools_list_bytes,
            "tools_list_tokens_est": tools_list_tokens,
            "calls_executed": len(latencies),
            "call_p50_ms": round(statistics.median(latencies), 2),
            "call_p95_ms": round(percentile(latencies, 95), 2),
            "peak_rss_mib": round(rss_kb / 1024.0, 2) if rss_kb else None,
        }
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=5)


def docker_frame(stream_id, line):
    b = (line + "\n").encode("utf-8")
    hdr = bytes([stream_id, 0, 0, 0]) + len(b).to_bytes(4, "big")
    return hdr + b


def tool_schema(rpc):
    response = rpc({"jsonrpc": "2.0", "id": 10, "method": "tools/list", "params": {}})
    return json.dumps(response["result"], separators=(",", ":"))


def bench_docker_token_savings(bin_path, audit=None):
    tmp = tempfile.mkdtemp(prefix="harpoon-bench-docker-")
    sock_path = os.path.join(tmp, "docker.sock")

    # Realistic full-schema Docker Engine fixtures with secrets and 200-line logs.
    worker_id = "d4e5f678901234567890abcdef1234567890abcdef1234567890abcdef123456"
    api_id = "b2c3d4e5f678901234567890abcdef1234567890abcdef1234567890abcdef12"
    pg_id = "c3d4e5f678901234567890abcdef1234567890abcdef1234567890abcdef1234"
    secret_tokens = ["DOCKER_PG_SUPER_SECRET_42", "STRIPE_LIVE_KEY_999999"]

    containers_list = [
        {
            "Id": api_id,
            "Names": ["/shop-api-1"],
            "Image": "ghcr.io/demo/shop-api:2.4.1",
            "State": "running",
            "Status": "Up 3 hours (unhealthy)",
            "Created": 1735490000,
            "Labels": {
                "com.docker.compose.project": "shop",
                "com.docker.compose.service": "api",
                "com.docker.compose.project.working_dir": "/workspace/shop",
                "com.docker.compose.project.config_files": "/workspace/shop/compose.yaml",
            },
            "Ports": [{"IP": "0.0.0.0", "PrivatePort": 8080, "PublicPort": 8080, "Type": "tcp"}],
            "NetworkSettings": {"Networks": {"shop_default": {"IPAddress": "172.22.0.5", "Aliases": ["api", "shop-api"]}}},
        },
        {
            "Id": worker_id,
            "Names": ["/shop-worker-1"],
            "Image": "ghcr.io/demo/shop-worker:2.4.1",
            "State": "restarting",
            "Status": "Restarting (1) 4 seconds ago",
            "Created": 1735490000,
            "Labels": {
                "com.docker.compose.project": "shop",
                "com.docker.compose.service": "worker",
                "com.docker.compose.project.working_dir": "/workspace/shop",
                "com.docker.compose.project.config_files": "/workspace/shop/compose.yaml",
            },
            "Ports": [],
            "NetworkSettings": {"Networks": {"shop_default": {"IPAddress": "172.22.0.6", "Aliases": ["worker"]}}},
        },
        {
            "Id": pg_id,
            "Names": ["/shop-postgres-1"],
            "Image": "postgres:17-alpine",
            "State": "running",
            "Status": "Up 3 hours (healthy)",
            "Created": 1735490000,
            "Labels": {
                "com.docker.compose.project": "shop",
                "com.docker.compose.service": "postgres",
                "com.docker.compose.project.working_dir": "/workspace/shop",
                "com.docker.compose.project.config_files": "/workspace/shop/compose.yaml",
            },
            "Ports": [{"IP": "127.0.0.1", "PrivatePort": 5432, "PublicPort": 5432, "Type": "tcp"}],
            "NetworkSettings": {"Networks": {"shop_default": {"IPAddress": "172.22.0.2", "Aliases": ["postgres"]}}},
        },
    ]

    def make_inspect(cid, name, img, svc, ip, state_obj, restart_count, env):
        return {
            "Id": cid,
            "Name": f"/{name}",
            "Created": "2026-12-29T15:00:00Z",
            "RestartCount": restart_count,
            "State": state_obj,
            "Config": {
                "Image": img,
                "Entrypoint": ["/usr/local/bin/app"],
                "Cmd": ["serve", "--port=8080"],
                "Env": env,
                "Labels": {
                    "com.docker.compose.project": "shop",
                    "com.docker.compose.service": svc,
                    "com.docker.compose.project.working_dir": "/workspace/shop",
                    "com.docker.compose.project.config_files": "/workspace/shop/compose.yaml",
                },
            },
            "HostConfig": {
                "Memory": 536870912,
                "NanoCpus": 1000000000,
                "RestartPolicy": {"Name": "unless-stopped", "MaximumRetryCount": 0},
                "LogConfig": {"Type": "json-file", "Config": {"max-size": "10m", "max-file": "3"}},
                "CapDrop": ["ALL"],
            },
            "GraphDriver": {"Name": "overlay2", "Data": {"LowerDir": "/var/lib/docker/overlay2/layer1/diff:/var/lib/docker/overlay2/layer2/diff", "MergedDir": "/var/lib/docker/overlay2/abc/merged", "UpperDir": "/var/lib/docker/overlay2/abc/diff", "WorkDir": "/var/lib/docker/overlay2/abc/work"}},
            "Mounts": [{"Type": "bind", "Source": "/workspace/shop/config", "Destination": "/app/config", "RW": False}],
            "NetworkSettings": {"Networks": {"shop_default": {"IPAddress": ip, "Aliases": [svc]}}},
        }

    worker_inspect = make_inspect(
        worker_id, "shop-worker-1", "ghcr.io/demo/shop-worker:2.4.1", "worker", "172.22.0.6",
        {"Status": "restarting", "Running": False, "Restarting": True, "ExitCode": 1, "OOMKilled": False, "Error": "dial tcp 172.22.0.5:8080: connect: connection refused", "StartedAt": "2026-12-29T18:00:00Z", "FinishedAt": "2026-12-29T18:00:05Z"},
        9,
        [f"DATABASE_URL=postgres://shop:{secret_tokens[0]}@postgres:5432/shop", "API_ADDR=172.22.0.5:8080", "LOG_LEVEL=info", "OTEL_SERVICE_NAME=shop-worker"],
    )
    api_inspect = make_inspect(
        api_id, "shop-api-1", "ghcr.io/demo/shop-api:2.4.1", "api", "172.22.0.5",
        {"Status": "running", "Running": True, "ExitCode": 0, "OOMKilled": False, "Error": "", "StartedAt": "2026-12-29T15:00:00Z", "FinishedAt": "",
         "Health": {"Status": "unhealthy", "FailingStreak": 4, "Log": [{"ExitCode": 22, "Output": "curl: (22) The requested URL returned error: 503 Service Unavailable"}]}},
        3,
        [f"DATABASE_URL=postgres://shop:{secret_tokens[0]}@postgres:5432/shop", f"STRIPE_API_KEY={secret_tokens[1]}", "PORT=8080", "OTEL_SERVICE_NAME=shop-api"],
    )

    worker_log_lines = [f"2026-12-29T18:00:{i%60:02d}.001Z INFO polling job queue partition={i%8} pending=12 latency_ms=14" for i in range(198)]
    worker_log_lines.append("2026-12-29T18:00:05.118Z ERROR dial tcp 172.22.0.5:8080: connect: connection refused")
    worker_log_lines.append("2026-12-29T18:00:05.120Z FATAL unrecoverable startup failure (exit code 1)")
    worker_frames = b"".join(docker_frame(2 if "ERROR" in l or "FATAL" in l else 1, l) for l in worker_log_lines)

    api_log_lines = [f"2026-12-29T17:59:{i%60:02d}.100Z INFO GET /api/v1/orders status=200 duration_ms=12 req_id=req-{i:04d}" for i in range(198)]
    api_log_lines.append("2026-12-29T18:00:12.405Z ERROR db pool exhausted: max_conns=10 waited=5000ms")
    api_log_lines.append("2026-12-29T18:00:15.002Z ERROR GET /healthz 503 database ping failed")
    api_frames = b"".join(docker_frame(2 if "ERROR" in l else 1, l) for l in api_log_lines)

    request_count = 0

    class UnixHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def send_raw(self, code, body, ct="application/json"):
            self.send_response(code)
            self.send_header("Content-Type", ct)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def do_GET(self):
            nonlocal request_count
            request_count += 1
            p = self.path.split("?", 1)[0]
            if p == "/containers/json":
                self.send_raw(200, json.dumps(containers_list).encode())
                return
            parts = [seg for seg in p.split("/") if seg]
            if len(parts) == 3 and parts[0] == "containers":
                cid, action = parts[1], parts[2]
                if action == "json":
                    if cid == worker_id or worker_id.startswith(cid):
                        self.send_raw(200, json.dumps(worker_inspect).encode())
                        return
                    if cid == api_id or api_id.startswith(cid):
                        self.send_raw(200, json.dumps(api_inspect).encode())
                        return
                    if cid == pg_id or pg_id.startswith(cid):
                        self.send_raw(200, json.dumps(make_inspect(pg_id, "shop-postgres-1", "postgres:17-alpine", "postgres", "172.22.0.2", {"Status": "running", "Running": True, "ExitCode": 0, "OOMKilled": False}, 0, [])).encode())
                        return
                elif action == "logs":
                    if cid == worker_id or worker_id.startswith(cid):
                        self.send_raw(200, worker_frames, "application/octet-stream")
                        return
                    if cid == api_id or api_id.startswith(cid):
                        self.send_raw(200, api_frames, "application/octet-stream")
                        return
            self.send_raw(404, b'{"message":"not found"}')

    class UnixServer(socketserver.UnixStreamServer):
        pass

    srv = UnixServer(sock_path, UnixHandler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        raw_payload = (
            json.dumps(worker_inspect)
            + "\n".join(worker_log_lines)
            + json.dumps(api_inspect)
            + "\n".join(api_log_lines)
        )
        raw_leaked = sum(1 for s in secret_tokens if s in raw_payload)

        proc = subprocess.Popen(
            [bin_path, "--socket", sock_path, "mcp"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        def rpc(msg):
            proc.stdin.write(json.dumps(msg) + "\n")
            proc.stdin.flush()
            return json.loads(proc.stdout.readline())

        rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "b", "version": "1"}}})
        proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        proc.stdin.flush()
        schema = tool_schema(rpc)
        t0 = time.perf_counter()
        res = rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "explain_failure", "arguments": {"id": worker_id[:12]}}})
        dt_ms = (time.perf_counter() - t0) * 1000.0
        proc.stdin.close()
        proc.wait(timeout=5)

        hp_text = res["result"]["content"][0]["text"]
        assert "IP_TO_UNHEALTHY_PEER" in hp_text and "shop-api-1" in hp_text and "/workspace/shop/compose.yaml" in hp_text, hp_text
        hp_leaked = sum(1 for s in secret_tokens if s in hp_text)
        assert hp_leaked == 0, "Harpoon leaked a secret!"

        if audit:
            return {"requests": request_count, **audit(schema=schema, compose_raw=raw_payload, compose_mcp=hp_text)}
        raw_tok = est_tokens(raw_payload)
        hp_tok = est_tokens(hp_text)
        return {
            "raw_calls": 4,
            "tools_list_tokens_est": est_tokens(schema),
            "harpoon_calls": 1,
            "raw_bytes": len(raw_payload.encode("utf-8")),
            "harpoon_bytes": len(hp_text.encode("utf-8")),
            "raw_tokens_est": raw_tok,
            "harpoon_tokens_est": hp_tok,
            "token_reduction_pct": round((1.0 - hp_tok / raw_tok) * 100.0, 1),
            "raw_secrets_exposed": raw_leaked,
            "harpoon_secrets_exposed": hp_leaked,
            "harpoon_latency_ms": round(dt_ms, 2),
        }
    finally:
        srv.shutdown()
        shutil.rmtree(tmp, ignore_errors=True)


def make_synthetic_k8s_cluster(num_pods):
    pods = []
    services = []
    deployments = []
    num_ns = max(2, num_pods // 25)
    num_groups = max(2, num_pods // 5)
    for i in range(num_pods):
        ns = f"ns-{i % num_ns}"
        grp = f"svc-{i % num_groups}"
        is_bad = i < 5
        pod_ip = f"10.244.{(i // 250) + 1}.{(i % 250) + 1}"
        status = (
            {
                "phase": "Running",
                "podIP": pod_ip,
                "conditions": [{"type": "Ready", "status": "False"}],
                "containerStatuses": [{
                    "name": "app",
                    "ready": False,
                    "restartCount": 7,
                    "state": {"waiting": {"reason": "CrashLoopBackOff", "message": "back-off 5m0s restarting failed container"}},
                    "lastState": {"terminated": {"exitCode": 137, "reason": "OOMKilled"}},
                }],
            }
            if is_bad
            else {
                "phase": "Running",
                "podIP": pod_ip,
                "conditions": [{"type": "Ready", "status": "True"}],
                "containerStatuses": [{"name": "app", "ready": True, "restartCount": 0, "state": {"running": {"startedAt": "2026-12-29T12:00:00Z"}}}],
            }
        )
        pods.append({
            "metadata": {
                "name": f"{grp}-pod-{i}",
                "namespace": ns,
                "uid": f"11111111-1111-4111-8111-{i:012d}",
                "labels": {"app": grp, "tier": "backend"},
                "ownerReferences": [{"kind": "ReplicaSet", "name": f"{grp}-rs", "controller": True}],
                "managedFields": [{"manager": "kube-controller-manager", "operation": "Update", "apiVersion": "v1"}],
            },
            "spec": {
                "nodeName": f"node-{i % 4}",
                "containers": [{
                    "name": "app",
                    "image": f"ghcr.io/acme/{grp}:1.4.2",
                    "env": [
                        {"name": "DB_HOST", "value": f"svc-0.ns-0.svc.cluster.local:5432"},
                        {"name": "API_SECRET", "value": f"K8S_SECRET_VALUE_{i}"},
                    ],
                    "resources": {"limits": {"cpu": "500m", "memory": "256Mi"}},
                }],
            },
            "status": status,
        })
    for g in range(min(num_groups, 100)):
        ns = f"ns-{g % num_ns}"
        grp = f"svc-{g}"
        services.append({
            "metadata": {"name": grp, "namespace": ns},
            "spec": {
                "type": "ClusterIP",
                "clusterIP": f"10.96.{(g // 250) + 1}.{(g % 250) + 1}",
                "selector": {"app": grp},
                "ports": [{"name": "http", "port": 8080, "targetPort": 8080, "protocol": "TCP"}],
            },
        })
        deployments.append({
            "metadata": {"name": grp, "namespace": ns, "generation": 1},
            "spec": {"replicas": 2, "selector": {"matchLabels": {"app": grp}}},
            "status": {"observedGeneration": 1, "readyReplicas": 2, "availableReplicas": 2, "updatedReplicas": 2, "unavailableReplicas": 0},
        })
    # One broken Service selector typo to verify ground-truth detection at scale.
    services.append({
        "metadata": {"name": "broken-checkout", "namespace": "ns-0"},
        "spec": {
            "type": "ClusterIP",
            "clusterIP": "10.96.99.99",
            "selector": {"app": "typo-missing"},
            "ports": [{"name": "http", "port": 8080, "targetPort": 8080, "protocol": "TCP"}],
        },
    })
    return {"items": pods}, {"items": services}, {"items": deployments}


def bench_k8s_tokens_and_scale(bin_path, audit=None):
    # 1. Separate fixtures: (a) 30-pod cluster with normal 50-line pod logs, and (b) 2,000-line noisy pod burst.
    pods_30, svcs_30, deps_30 = make_synthetic_k8s_cluster(30)
    target_pod = pods_30["items"][0]
    normal_logs = "\n".join(
        [f"2026-12-29T18:00:{i%60:02d}.{i%1000:03d}Z INFO request_id=req-{i:04d} method=POST path=/v1/charge status=200 latency_ms=11" for i in range(47)]
        + [
            "2026-12-29T18:01:02.111Z WARN heap usage 249Mi/256Mi (97%)",
            "2026-12-29T18:01:02.450Z ERROR panic: runtime error: out of memory allocating 32Mi buffer",
            "2026-12-29T18:01:02.451Z INFO shutting down worker",
        ]
    )
    noisy_log_lines = (
        [f"2026-12-29T18:00:{i%60:02d}.{i%1000:03d}Z INFO request_id=req-{i:05d} method=POST path=/v1/charge status=200 latency_ms=11 worker=w-{i%4}" for i in range(1997)]
        + [
            "2026-12-29T18:01:02.111Z WARN heap usage 249Mi/256Mi (97%)",
            "2026-12-29T18:01:02.450Z ERROR panic: runtime error: out of memory allocating 32Mi buffer",
            "2026-12-29T18:01:02.451Z INFO shutting down worker",
        ]
    )
    noisy_logs = "\n".join(noisy_log_lines)
    tailed_200_logs = "\n".join(noisy_log_lines[-200:])
    prev_logs = "2026-12-29T17:58:10.001Z ERROR fatal: kernel OOM killer terminated process (exit 137)\n"
    events_30 = {"items": [
        {"type": "Warning", "reason": "OOMKilling", "message": "Memory cgroup out of memory: Killed process 412 (app) limit:256Mi", "count": 7, "lastTimestamp": "2026-12-29T18:01:03Z",
         "source": {"component": "kubelet"}, "involvedObject": {"namespace": "ns-0", "name": "svc-0-pod-0", "uid": target_pod["metadata"]["uid"]}},
    ]}

    state = {
        "pods_b": json.dumps(pods_30).encode(),
        "svcs_b": json.dumps(svcs_30).encode(),
        "deps_b": json.dumps(deps_30).encode(),
        "pod_logs": normal_logs,
    }

    request_count = 0

    class K8sHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def send_body(self, code, body, ct="application/json"):
            self.send_response(code)
            self.send_header("Content-Type", ct)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def do_GET(self):
            nonlocal request_count
            request_count += 1
            p = self.path.split("?", 1)[0]
            if p == "/api/v1/pods" or p.endswith("/pods"):
                self.send_body(200, state["pods_b"])
            elif p == "/api/v1/namespaces/ns-0/pods/svc-0-pod-0":
                self.send_body(200, json.dumps(target_pod).encode())
            elif p == "/api/v1/namespaces/ns-0/pods/svc-0-pod-0/log":
                qs = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                raw_log = prev_logs if qs.get("previous") == ["true"] else state["pod_logs"]
                if "tailLines" in qs:
                    try:
                        n_tail = int(qs["tailLines"][0])
                        if n_tail <= 0:
                            body = ""
                        else:
                            lines = raw_log.splitlines()
                            body = ("\n".join(lines[-n_tail:]) + "\n") if lines else ""
                    except ValueError:
                        body = raw_log
                else:
                    body = raw_log
                self.send_body(200, body.encode(), "text/plain")
            elif p.endswith("/events"):
                self.send_body(200, json.dumps(events_30).encode())
            elif p.endswith("/services"):
                self.send_body(200, state["svcs_b"])
            elif p.endswith("/deployments"):
                self.send_body(200, state["deps_b"])
            elif p.endswith(("/statefulsets", "/daemonsets", "/jobs")):
                self.send_body(200, b'{"items":[]}')
            else:
                self.send_body(404, b'{"message":"not found"}')

    srv = http.server.HTTPServer(("127.0.0.1", 0), K8sHandler)
    port = srv.server_address[1]
    url = f"http://127.0.0.1:{port}"
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        all_canaries = [f"K8S_SECRET_VALUE_{i}" for i in range(30)]
        raw_cluster_payload = (
            json.dumps(pods_30)
            + json.dumps(target_pod)
            + normal_logs
            + prev_logs
            + json.dumps(events_30)
            + json.dumps(svcs_30)
        )
        raw_noisy_payload = json.dumps(target_pod) + noisy_logs + prev_logs
        raw_tailed_payload = json.dumps(target_pod) + tailed_200_logs + prev_logs

        proc = subprocess.Popen(
            [bin_path, "--k8s", "--k8s-url", url, "mcp"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        def rpc(msg):
            proc.stdin.write(json.dumps(msg) + "\n")
            proc.stdin.flush()
            return json.loads(proc.stdout.readline())

        rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "b", "version": "1"}}})
        proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        proc.stdin.flush()

        schema = tool_schema(rpc)
        t0 = time.perf_counter()
        r_diag = rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "diagnose_unhealthy", "arguments": {}}})
        r_exp = rpc({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "explain_failure", "arguments": {"id": "ns-0/svc-0-pod-0"}}})
        dt_ms = (time.perf_counter() - t0) * 1000.0
        cluster_requests = request_count

        # Scenario B: 2,000-line noisy pod burst.
        state["pod_logs"] = noisy_logs
        r_noisy = rpc({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "explain_failure", "arguments": {"id": "ns-0/svc-0-pod-0"}}})

        proc.stdin.close()
        proc.wait(timeout=5)

        diag_txt = r_diag["result"]["content"][0]["text"]
        exp_txt = r_exp["result"]["content"][0]["text"]
        noisy_txt = r_noisy["result"]["content"][0]["text"]
        assert "broken-checkout" in diag_txt, diag_txt
        assert "OOM_KILLED" in exp_txt and "panic: runtime error: out of memory" in exp_txt, exp_txt
        assert "panic: runtime error: out of memory" in noisy_txt, noisy_txt

        hp_cluster_txt = diag_txt + exp_txt
        raw_cluster_leaks = sum(1 for c in all_canaries if c in raw_cluster_payload)
        hp_cluster_leaks = sum(1 for c in all_canaries if c in hp_cluster_txt)
        raw_noisy_leaks = sum(1 for c in all_canaries if c in raw_noisy_payload)
        hp_noisy_leaks = sum(1 for c in all_canaries if c in noisy_txt)
        assert hp_cluster_leaks == 0, f"leaked {hp_cluster_leaks} secrets in cluster triage"
        assert hp_noisy_leaks == 0, f"leaked {hp_noisy_leaks} secrets in noisy pod explain"

        if audit:
            return {
                "cluster_requests": cluster_requests, "noisy_requests": request_count - cluster_requests,
                **audit(schema=schema, cluster_raw=raw_cluster_payload, cluster_mcp=hp_cluster_txt,
                        tailed_raw=raw_tailed_payload, untailed_raw=raw_noisy_payload, noisy_mcp=noisy_txt),
            }

        k8s_tokens = {
            "cluster_triage": {
                "raw_calls": 6,
                "harpoon_calls": 2,
                "raw_bytes": len(raw_cluster_payload.encode("utf-8")),
                "harpoon_bytes": len(hp_cluster_txt.encode("utf-8")),
                "raw_tokens_est": est_tokens(raw_cluster_payload),
                "harpoon_tokens_est": est_tokens(hp_cluster_txt),
                "token_reduction_pct": round((1.0 - est_tokens(hp_cluster_txt) / est_tokens(raw_cluster_payload)) * 100.0, 1),
                "raw_secrets_exposed": raw_cluster_leaks,
                "harpoon_secrets_exposed": hp_cluster_leaks,
                "harpoon_latency_ms": round(dt_ms, 2),
            },
            "noisy_tailed_200_pod": {
                "raw_calls": 3,
                "harpoon_calls": 1,
                "raw_bytes": len(raw_tailed_payload.encode("utf-8")),
                "harpoon_bytes": len(noisy_txt.encode("utf-8")),
                "raw_tokens_est": est_tokens(raw_tailed_payload),
                "harpoon_tokens_est": est_tokens(noisy_txt),
                "token_reduction_pct": round((1.0 - est_tokens(noisy_txt) / est_tokens(raw_tailed_payload)) * 100.0, 1),
                "raw_secrets_exposed": sum(1 for c in all_canaries if c in raw_tailed_payload),
                "harpoon_secrets_exposed": hp_noisy_leaks,
                "crash_line_preserved": "panic: runtime error: out of memory" in noisy_txt,
            },
            "noisy_2000_line_pod": {
                "raw_calls": 3,
                "harpoon_calls": 1,
                "raw_bytes": len(raw_noisy_payload.encode("utf-8")),
                "harpoon_bytes": len(noisy_txt.encode("utf-8")),
                "raw_tokens_est": est_tokens(raw_noisy_payload),
                "harpoon_tokens_est": est_tokens(noisy_txt),
                "token_reduction_pct": round((1.0 - est_tokens(noisy_txt) / est_tokens(raw_noisy_payload)) * 100.0, 1),
                "raw_secrets_exposed": raw_noisy_leaks,
                "harpoon_secrets_exposed": hp_noisy_leaks,
                "crash_line_preserved": "panic: runtime error: out of memory" in noisy_txt,
            },
        }

        # Reset pod logs to normal 50-line fixture before scaling & GUI 500-pod checks.
        state["pod_logs"] = normal_logs

        # 2. Scaling curve: 50, 250, 500, 1000, 2500 pods (pre-encoded JSON) over local HTTP.
        scaling = []
        mcp_scale = subprocess.Popen(
            [bin_path, "--k8s", "--k8s-url", url, "mcp"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        def rpc_s(msg):
            t0 = time.perf_counter()
            mcp_scale.stdin.write(json.dumps(msg) + "\n")
            mcp_scale.stdin.flush()
            resp = json.loads(mcp_scale.stdout.readline())
            return resp, (time.perf_counter() - t0) * 1000.0
        rpc_s({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "s", "version": "1"}}})
        mcp_scale.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        mcp_scale.stdin.flush()
        fd_dir = f"/proc/{mcp_scale.pid}/fd"
        http_fds_before = len(os.listdir(fd_dir)) if os.path.isdir(fd_dir) else None
        http_cpu_before_ms = read_proc_cpu_ms(mcp_scale.pid)
        rid = 2
        http_calls = 0
        http_gets = 0
        gui_500_list = None
        gui_500_topo = None
        try:
            for n in (50, 250, 500, 1000, 2500):
                p_n, s_n, d_n = make_synthetic_k8s_cluster(n)
                state["pods_b"] = json.dumps(p_n).encode()
                state["svcs_b"] = json.dumps(s_n).encode()
                state["deps_b"] = json.dumps(d_n).encode()
                payload_kib = round((len(state["pods_b"]) + len(state["svcs_b"]) + len(state["deps_b"])) / 1024.0, 1)

                # Warm + time persistent MCP diagnose & topology (shows pure parse + index + HTTP latency).
                mcp_diag_ms = []
                mcp_topo_ms = []
                requests_before_mcp = request_count
                for i in range(6):
                    r_d, dt_d = rpc_s({"jsonrpc": "2.0", "id": rid, "method": "tools/call", "params": {"name": "diagnose_unhealthy", "arguments": {}}})
                    rid += 1
                    r_t, dt_t = rpc_s({"jsonrpc": "2.0", "id": rid, "method": "tools/call", "params": {"name": "get_topology", "arguments": {}}})
                    rid += 1
                    http_calls += 2
                    if i == 0:
                        issues = json.loads(r_d["result"]["content"][0]["text"])
                        topo = json.loads(r_t["result"]["content"][0]["text"])
                        issue_ids = {iss["workload_id"] for iss in issues}
                        assert "svc/ns-0/broken-checkout" in issue_ids, f"broken Service missing at {n} pods: {issue_ids}"
                        assert len(issues) >= 6, f"expected >=6 issues at {n} pods"
                        assert len(topo["nodes"]) == n, f"expected {n} nodes, got {len(topo['nodes'])}"
                    else:
                        mcp_diag_ms.append(dt_d)
                        mcp_topo_ms.append(dt_t)

                http_gets += request_count - requests_before_mcp
                if n == 500:
                    gui_500_list = bench_gui_render([bin_path, "--k8s", "--k8s-url", url, "ui"], launches=10)
                    gui_500_topo = bench_gui_render([bin_path, "--k8s", "--k8s-url", url, "ui", "--topology"], launches=10)
                    if gui_500_topo.get("ok") and gui_500_topo.get("strokes") is not None:
                        assert gui_500_topo["strokes"] > 0, f"expected topology strokes rendered at 500 pods, got {gui_500_topo}"

                cli_topo_t = run_timed([bin_path, "--k8s", "--k8s-url", url, "--json", "topology"], iterations=5)
                scaling.append({
                    "pods": n,
                    "payload_kib": payload_kib,
                    "services": len(s_n["items"]),
                    "deployments": len(d_n["items"]),
                    "mcp_diagnose_p50_ms": round(statistics.median(mcp_diag_ms), 2),
                    "mcp_topology_p50_ms": round(statistics.median(mcp_topo_ms), 2),
                    "cli_topology_p50_ms": cli_topo_t["p50_ms"],
                })
            http_fds_after = len(os.listdir(fd_dir)) if os.path.isdir(fd_dir) else None
            http_cpu_after_ms = read_proc_cpu_ms(mcp_scale.pid)
            http_peak_rss_mib = read_proc_hwm_mib(mcp_scale.pid)

            # 3-second idle CPU check on the live HTTP MCP process (proves zero background polling CPU).
            idle_cpu_start = read_proc_cpu_ms(mcp_scale.pid)
            time.sleep(3.0)
            idle_cpu_end = read_proc_cpu_ms(mcp_scale.pid)
            idle_cpu_delta_ms = (
                round(max(0.0, idle_cpu_end - idle_cpu_start), 2)
                if idle_cpu_start is not None and idle_cpu_end is not None
                else None
            )
            active_cpu_delta_ms = (
                round(max(0.0, http_cpu_after_ms - http_cpu_before_ms), 2)
                if http_cpu_before_ms is not None and http_cpu_after_ms is not None
                else None
            )
        finally:
            mcp_scale.stdin.close()
            mcp_scale.wait(timeout=5)

        k8s_tokens["http_runtime_check"] = {
            "mcp_calls_over_http": http_calls,
            "backend_gets": http_gets,
            "open_fds_before": http_fds_before,
            "open_fds_after": http_fds_after,
            "active_cpu_ms": active_cpu_delta_ms,
            "idle_3s_cpu_ms": idle_cpu_delta_ms,
            "peak_rss_through_2500_pods_mib": http_peak_rss_mib,
        }
        k8s_tokens["gui_500_pods"] = {
            "list": gui_500_list,
            "topology": gui_500_topo,
        }
        return k8s_tokens, scaling
    finally:
        srv.shutdown()


def print_markdown(res):
    b = res["binary_and_startup"]
    m = res["persistent_mcp"]
    dt = res["docker_tokens"]
    kt = res["k8s_tokens"]
    print(f"### Environment: `{res['host']}` | Binary: `{b['binary_mib']} MiB` stripped (`{b['gzip_mib']} MiB` gzipped)\n")

    print("#### 1. Footprint, Startup & Persistent MCP Efficiency")
    print("| Metric | Measured |")
    print("|---|---|")
    print(f"| Native binary size (stripped) | **{b['binary_mib']} MiB** ({b['binary_bytes']:,} bytes; `{b['gzip_mib']} MiB` gzipped) |")
    print(f"| Fresh-process CLI start (`harpoon help`, warm cache, p50 / p95) | **{b['cold_start']['help']['p50_ms']} ms** / {b['cold_start']['help']['p95_ms']} ms |")
    print(f"| Docker root-cause `explain` (simulated `--demo`, p50) | **{b['cold_start']['demo_explain_docker']['p50_ms']} ms** |")
    print(f"| K8s `topology` (simulated `--demo`, p50) | **{b['cold_start']['demo_k8s_topology']['p50_ms']} ms** |")
    if b["cli_peak_rss_mib"] is not None:
        print(f"| Single-shot CLI Peak RSS (`--demo --k8s explain`) | **{b['cli_peak_rss_mib']} MiB** |")
    print(f"| Persistent MCP server (simulated `--demo`, `60` calls p50 / p95) | **{m['call_p50_ms']} ms** / {m['call_p95_ms']} ms (init {m['init_ms']} ms) |")
    print(f"| MCP `tools/list` schema overhead (once per session) | **{m['tools_list_bytes']:,} B** (~{m['tools_list_tokens_est']:,} tokens) |")
    if m["peak_rss_mib"] is not None:
        print(f"| Persistent MCP Peak RSS (simulated `--demo`, 60 calls) | **{m['peak_rss_mib']} MiB** |")
    rt = kt.get("http_runtime_check", {})
    if rt.get("open_fds_before") is not None:
        print(f"| Persistent MCP open FDs over real HTTP (`{rt['mcp_calls_over_http']}` calls = `{rt['backend_gets']}` GETs) | **{rt['open_fds_before']} -> {rt['open_fds_after']} FDs** |")
    if rt.get("peak_rss_through_2500_pods_mib") is not None:
        print(f"| Persistent MCP Peak RSS through `2,500`-pod HTTP scaling | **{rt['peak_rss_through_2500_pods_mib']} MiB** |")
    if rt.get("active_cpu_ms") is not None:
        print(f"| Persistent MCP OS CPU time (`{rt['mcp_calls_over_http']}` real-HTTP calls / `3s` idle) | **{rt['active_cpu_ms']} ms** active / **{rt['idle_3s_cpu_ms']} ms** idle |")

    print("\n#### 1b. Native UI Headless Launch, RSS & 500-Pod Stress Rendering (`1280x820@2x`, p50 of 10 launches)")
    print("| UI Workload | Launch-to-First-Frame (p50) | Peak RSS | First-Frame Submit (p50) | Primitives (quads / text / strokes) |")
    print("|---|---|---|---|---|")
    for lbl, g in [
        ("Docker `Explain` (`--demo`, 5 containers)", b["gui_demo_explain"]),
        ("Kubernetes `List` (`--demo`, 5 pods)", b["gui_demo_k8s_list"]),
        ("Kubernetes `Topology` (`--demo`, 5 pods)", b["gui_demo_topo"]),
        ("Kubernetes `List` (500 synthetic pods over local HTTP)", kt.get("gui_500_pods", {}).get("list")),
        ("Kubernetes `Topology` (500 synthetic pods over local HTTP)", kt.get("gui_500_pods", {}).get("topology")),
    ]:
        if g and g.get("ok"):
            rss_s = f"**{g['peak_rss_mib']} MiB**" if g.get("peak_rss_mib") is not None else "n/a"
            gpu_s = f"**{g['first_frame_submit_p50_us'] / 1000.0:.2f} ms** ({g['first_frame_submit_p50_us']} us)" if g.get("first_frame_submit_p50_us") is not None else "n/a"
            prim_s = f"{g['quads']} / {g['text_runs']} / {g['strokes']}" if g.get("quads") is not None else "-"
            print(f"| {lbl} | **{g['first_frame_p50_ms']} ms** | {rss_s} | {gpu_s} | {prim_s} |")
        else:
            note = g.get("note", "skipped") if g else "skipped"
            print(f"| {lbl} | {note} | - | - | - |")

    s_tok = m["tools_list_tokens_est"]
    print("\n#### 2. Coding Agent Token, Tool-Call & Secret-Exposure Reduction (Real Local Unix-Socket / HTTP Fixtures)")
    print("| Scenario (Raw API/JSON Baseline) | Raw Workflow | Harpoon MCP | Per-Diagnosis Savings | 1-Shot w/ `tools/list` | Secrets (Raw -> Harpoon) |")
    print("|---|---|---|---|---|---|")
    dt_1shot = round((1.0 - (dt["harpoon_tokens_est"] + dt["tools_list_tokens_est"]) / dt["raw_tokens_est"]) * 100.0, 1)
    print(f"| Docker Compose cascade (`worker` -> unhealthy `api`, 200-line logs) | {dt['raw_calls']} calls, ~{dt['raw_tokens_est']:,} tok | **{dt['harpoon_calls']} call**, ~{dt['harpoon_tokens_est']:,} tok | **-{dt['token_reduction_pct']}%** | -{dt_1shot}% | {dt['raw_secrets_exposed']} -> **{dt['harpoon_secrets_exposed']}** |")
    ct = kt["cluster_triage"]
    ct_1shot = round((1.0 - (ct["harpoon_tokens_est"] + s_tok) / ct["raw_tokens_est"]) * 100.0, 1)
    print(f"| K8s 30-pod cluster OOM + broken Service (50-line logs) | {ct['raw_calls']} calls, ~{ct['raw_tokens_est']:,} tok | **{ct['harpoon_calls']} calls**, ~{ct['harpoon_tokens_est']:,} tok | **-{ct['token_reduction_pct']}%** | -{ct_1shot}% | {ct['raw_secrets_exposed']} -> **{ct['harpoon_secrets_exposed']}** |")
    tp = kt["noisy_tailed_200_pod"]
    tp_1shot = round((1.0 - (tp["harpoon_tokens_est"] + s_tok) / tp["raw_tokens_est"]) * 100.0, 1)
    print(f"| Noisy pod (tailed `--tail=200`, crash at line 1,999) | {tp['raw_calls']} calls, ~{tp['raw_tokens_est']:,} tok | **{tp['harpoon_calls']} call**, ~{tp['harpoon_tokens_est']:,} tok | **-{tp['token_reduction_pct']}%** | -{tp_1shot}% | {tp['raw_secrets_exposed']} -> **{tp['harpoon_secrets_exposed']}** |")
    np = kt["noisy_2000_line_pod"]
    np_1shot = round((1.0 - (np["harpoon_tokens_est"] + s_tok) / np["raw_tokens_est"]) * 100.0, 1)
    print(f"| Noisy pod (untailed 2,000 log lines, crash at line 1,999) | {np['raw_calls']} calls, ~{np['raw_tokens_est']:,} tok | **{np['harpoon_calls']} call**, ~{np['harpoon_tokens_est']:,} tok | **-{np['token_reduction_pct']}%** | -{np_1shot}% | {np['raw_secrets_exposed']} -> **{np['harpoon_secrets_exposed']}** |")

    print("\n#### 3. Kubernetes Cluster Scaling (End-to-End Over Local HTTP, Pre-Encoded Payloads)")
    print("| Cluster Size | API JSON Payload | Services / Deployments | MCP `diagnose` p50 | MCP `topology` p50 | Cold CLI `topology` p50 |")
    print("|---|---|---|---|---|---|")
    for row in res["k8s_scaling"]:
        print(f"| {row['pods']:,} pods | {row['payload_kib']:,.1f} KiB | {row['services']} / {row['deployments']} | **{row['mcp_diagnose_p50_ms']} ms** | **{row['mcp_topology_p50_ms']} ms** | {row['cli_topology_p50_ms']} ms |")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bin", default="/tmp/harpoon-build/harpoon-release")
    ap.add_argument("--iters", type=int, default=15)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--token-audit", action="store_true", help="Count fixture tokens with tiktoken and exit")
    args = ap.parse_args()

    if not os.path.exists(args.bin):
        sys.exit(f"binary not found: {args.bin}")

    if args.token_audit:
        import tiktoken
        encodings = [tiktoken.get_encoding(name) for name in ("o200k_base", "cl100k_base")]

        def audit(**samples):
            return {name: {"bytes": len(text.encode()), **{enc.name: len(enc.encode(text)) for enc in encodings}}
                    for name, text in samples.items()}

        print(json.dumps({
            "tiktoken": tiktoken.__version__,
            "docker": bench_docker_token_savings(args.bin, audit),
            "kubernetes": bench_k8s_tokens_and_scale(args.bin, audit),
        }, indent=2))
        return

    res = {
        "host": f"{platform.system()} {platform.machine()} ({platform.release()})",
        "binary_and_startup": bench_binary_and_startup(args.bin, args.iters),
        "persistent_mcp": bench_persistent_mcp(args.bin),
        "docker_tokens": bench_docker_token_savings(args.bin),
    }
    k8s_tokens, scaling = bench_k8s_tokens_and_scale(args.bin)
    res["k8s_tokens"] = k8s_tokens
    res["k8s_scaling"] = scaling

    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print_markdown(res)


if __name__ == "__main__":
    main()
