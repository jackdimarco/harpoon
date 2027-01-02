import json
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit


def request(binary, scope, target, via_mcp):
    cmd = [binary, "--k8s", *scope]
    kw = {}
    if via_mcp:
        messages = [
            {
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "audit", "version": "1"},
                },
            },
            {"method": "notifications/initialized"},
            {
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "verify_fix",
                    "arguments": {"timeout_seconds": 1, **({"id": target} if target else {})},
                },
            },
        ]
        kw["input"] = "".join(json.dumps({"jsonrpc": "2.0", **m}) + "\n" for m in messages)
        cmd.append("mcp")
    else:
        cmd += ["--json", "verify", *([target] if target else []), "--timeout", "1"]
    proc = subprocess.run(cmd, timeout=25, check=False, capture_output=True, text=True, **kw)
    try:
        reply = json.loads(proc.stdout.splitlines()[-1])
        if via_mcp:
            assert reply["id"] == 2 and not reply["result"].get("isError"), reply
            reply = json.loads(reply["result"]["content"][0]["text"])
        assert isinstance(reply["settled"], bool)
        assert proc.returncode == (0 if via_mcp or reply["settled"] else 1)
        return reply
    except Exception as exc:
        raise RuntimeError((cmd, proc.stdout[:350], proc.stderr[:350])) from exc


def fixtures(key):
    meta = {
        "name": "api",
        "namespace": "lab",
        "labels": {"app": "api"},
        "uid": "11111111-1111-4111-8111-111111111111",
    }
    status = {
        "name": "app",
        "ready": True,
        "restartCount": 0,
        "state": {"running": {"startedAt": "2026-12-01T00:00:00Z"}},
    }
    pod = {
        "metadata": dict(meta),
        "spec": {"containers": [{"name": "app", "image": "busybox:1.36"}]},
        "status": {
            "phase": "Running",
            "conditions": [{"type": "Ready", "status": "True"}],
            "containerStatuses": [status],
        },
    }
    dep = {
        "metadata": dict(meta, generation=3),
        "spec": {"replicas": 1, "selector": {"matchLabels": {"app": "api"}}},
        "status": {
            "observedGeneration": 3,
            "replicas": 1,
            "updatedReplicas": 1,
            "readyReplicas": 1,
            "availableReplicas": 1,
        },
    }
    svc = {
        "metadata": dict(meta),
        "spec": {
            "type": "ClusterIP",
            "clusterIP": "10.0.0.1",
            "selector": {"app": "api"},
            "ports": [{"port": 80}],
        },
    }
    sl = {
        "metadata": {
            "name": "api-abc",
            "namespace": "lab",
            "labels": {"kubernetes.io/service-name": "api"},
        },
        "addressType": "IPv4",
        "ports": [{"port": 80}],
        "endpoints": [{"addresses": ["10.0.0.2"], "conditions": {"ready": True}}],
    }
    job = {"metadata": dict(meta), "spec": {"completions": 1}, "status": {"active": 1}}
    pods = [pod]
    if key == "readiness_gate":
        pod["spec"]["readinessGates"] = [{"conditionType": "example.com/drained"}]
        pod["status"]["conditions"] = [
            {"type": "Ready", "status": "False", "reason": "ReadinessGatesNotReady"},
            {"type": "ContainersReady", "status": "True"},
            {"type": "example.com/drained", "status": "False"},
        ]
    if key == "deleting":
        pod["metadata"]["deletionTimestamp"] = "2027-01-02T00:00:00Z"
    if key == "no_status":
        pod["status"] = {"phase": "Running"}
    if key == "missing_ready":
        del pod["status"]["conditions"]
    if key == "completed_pod":
        pod["status"] = {"phase": "Succeeded"}
    if key == "mixed":
        pods = [pod, {**pod, "metadata": dict(meta, name="other"), "status": {"phase": "Running"}}]
    if key == "benign_restart":
        status.update(restartCount=1, lastState={"terminated": {"reason": "Completed", "exitCode": 0}})
    if key == "ready_unknown":
        pod["status"]["conditions"][0]["status"] = "Unknown"
    if key == "not_ready":
        status["ready"] = False
        pod["status"]["conditions"][0]["status"] = "False"
    if key == "old_oom":
        status.update(
            restartCount=1,
            lastState={
                "terminated": {
                    "reason": "OOMKilled",
                    "exitCode": 137,
                    "finishedAt": "2026-11-30T00:00:00Z",
                }
            },
        )
    if key == "crash_loop":
        status.update(
            ready=False, restartCount=8, state={"waiting": {"reason": "CrashLoopBackOff"}}
        )
        pod["status"]["conditions"][0]["status"] = "False"
    if key == "empty":
        pods = []
    if key == "no_observation":
        dep["status"] = {}
        dep["spec"]["replicas"] = 0
    if key == "zero_draining":
        dep["spec"]["replicas"] = 0
    if key == "old_unavailable":
        dep["status"]["replicas"] = 2
    if key == "paused":
        dep["spec"]["paused"] = True
    if key == "old_replicas":
        dep["status"].update(replicas=2, readyReplicas=2, availableReplicas=2)
    if key == "stale_generation":
        dep["status"]["observedGeneration"] = 2
    if key == "scaling_down":
        dep["spec"]["replicas"] = 0
        dep["status"]["observedGeneration"] = 2
    if key == "zero_complete":
        dep["spec"]["replicas"] = 0
        dep["status"] = {"observedGeneration": 3}
        pods = []
    if key == "degraded":
        dep["status"].update(readyReplicas=0, availableReplicas=0, unavailableReplicas=1)
    if key == "complete_job":
        job["status"] = {"succeeded": 1, "conditions": [{"type": "Complete", "status": "True"}]}
    if key == "failed_job":
        job["status"] = {"failed": 1, "conditions": [{"type": "Failed", "status": "True"}]}
    if key == "no_selector_match":
        svc["spec"]["selector"] = {"app": "missing"}
    if key == "unready_endpoint":
        sl["endpoints"][0]["conditions"]["ready"] = False
    objects = {
        "pods": pods,
        "services": [svc]
        if key.startswith("service_") or key in ("unready_endpoint", "no_selector_match")
        else [],
        "deployments": [dep]
        if key
        in (
            "old_replicas", "old_unavailable", "paused", "zero_draining",
            "stale_generation",
            "scaling_down",
            "no_observation",
            "zero_complete",
            "degraded",
            "complete_rollout",
        )
        else [],
        "jobs": [job] if key.endswith("_job") else [],
        "endpointslices": [sl] if key in ("service_ok", "unready_endpoint") else [],
        "statefulsets": [],
        "daemonsets": [],
        "events": [],
    }
    return objects


def run(cfg):
    binary, spec = cfg
    key, target, expected = spec
    objects = fixtures(key)
    paths = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            path = urlsplit(self.path).path
            paths.append(path)
            resource = path.rsplit("/", 1)[1]
            code = 200
            if resource == "log":
                val = "2027-01-02T10:00:00Z INFO started\n"
            elif path.endswith("/pods/api"):
                val = json.dumps(objects["pods"][0])
            elif resource == "endpointslices" and key == "service_bad_json":
                val = '{"items":'
            elif resource == "endpointslices" and key in ("service_403", "service_404", "service_500"):
                code = int(key[-3:])
                val = '{"message":"EndpointSlices unavailable"}'
            elif resource in objects:
                val = json.dumps({"items": objects[resource]})
            else:
                code = 404
                val = '{"message":"unexpected"}'
            self.send_response(code)
            self.send_header(
                "Content-Type", "application/json" if resource != "log" else "text/plain"
            )
            self.end_headers()
            self.wfile.write(val.encode())

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
    ).start()
    url = f"http://127.0.0.1:{server.server_port}"
    try:
        for via_mcp in (False, True):
            paths.clear()
            result = request(binary, ["--k8s-url", url, "-n", "lab"], target, via_mcp)
            assert result["settled"] is expected, (spec, via_mcp, result)
            if not target:
                assert paths.count("/api/v1/namespaces/lab/pods") == result["polls"], (spec, paths)
            if key in ("service_403", "service_404", "service_500"):
                assert key[-3:] in json.dumps(result), (spec, result)
            if key == "service_bad_json" and target:
                assert "decode" in result["summary"], (spec, result)
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    if len(sys.argv) == 4:
        binary, ns, state = sys.argv[1:]
        for target in ("", f"{ns}/gated"):
            for via_mcp in (False, True):
                result = request(binary, ["-n", ns], target, via_mcp)
                assert result["settled"] == (state == "ready"), (state, target, via_mcp, result)
        sys.exit(0)

    cases = []
    for name, expected in [
        ("ready", True),
        ("readiness_gate", False),
        ("deleting", False),
        ("ready_unknown", False),
        ("no_status", False),
        ("not_ready", False),
        ("crash_loop", False),
        ("old_oom", True),
        ("benign_restart", True),
        ("missing_ready", False),
        ("completed_pod", True),
    ]:
        cases.extend([(name, "lab/api", expected), (name, "", expected)])
    cases.extend([("empty", "", False), ("mixed", "", False)])
    for name, expected in [
        ("old_replicas", False),
        ("old_unavailable", False),
        ("paused", False),
        ("zero_draining", False),
        ("stale_generation", False),
        ("scaling_down", False),
        ("no_observation", False),
        ("zero_complete", True),
        ("degraded", False),
        ("complete_rollout", True),
    ]:
        cases.append((name, "deploy/lab/api", expected))
        if name != "zero_complete":
            cases.append((name, "", expected))
    for name, expected in [
        ("service_ok", True),
        ("no_selector_match", False),
        ("service_empty", False),
        ("unready_endpoint", False),
        ("service_403", False),
        ("service_404", False),
        ("service_500", False),
        ("service_bad_json", False),
    ]:
        cases.append((name, "svc/lab/api", expected))
        cases.append((name, "", expected))
    for name, expected in [("running_job", False), ("complete_job", True), ("failed_job", False)]:
        cases.append((name, "job/lab/api", expected))
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(run, [(sys.argv[1], c) for c in cases]))
    print(f"ok: {len(cases)} Kubernetes verification cases passed through both CLI and MCP")
