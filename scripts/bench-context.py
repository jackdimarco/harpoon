import json
import sys

import tiktoken

import bench

if len(sys.argv) != 2:
    sys.exit("usage: bench-context.py HARPOON")

enc = tiktoken.get_encoding("o200k_base")


def count(s):
    return len(enc.encode(s))


def audit(schema, compose_raw, compose_mcp):
    reader = json.JSONDecoder()
    worker, start = reader.raw_decode(compose_raw)
    end = compose_raw.index('{"Id":', start)
    api, last = reader.raw_decode(compose_raw, end)
    wlog = compose_raw[start:end].splitlines()
    alog = compose_raw[last:].splitlines()
    assert len(wlog) == len(alog) == 200

    def select(d):
        return {
            "name": d["Name"],
            "ip": [v["IPAddress"] for v in d["NetworkSettings"]["Networks"].values()],
            "state": d["State"]["Status"],
            "restarts": d["RestartCount"],
            "exit": d["State"]["ExitCode"],
            "health": d["State"].get("Health", {}).get("Status"),
            "compose": d["Config"]["Labels"]["com.docker.compose.project.config_files"],
        }

    fields = [json.dumps(select(x), separators=(",", ":")) for x in [worker, api]]
    results = {}
    evidence = [
        "172.22.0.5",
        "shop-api-1",
        "connection refused",
        "compose.yaml",
        "unhealthy",
        "db pool exhausted",
        "503",
    ]
    for key, logs in [(f"tail-{n}", wlog[-n:] + alog[-n:]) for n in [200, 50, 20, 5]] + [
        ("errors", [s for s in wlog + alog if " ERROR " in s or " FATAL " in s])
    ]:
        payload = "\n".join(fields + logs)
        assert all(t in payload.lower() for t in evidence)
        results[key] = count(payload)
    return {
        "raw": count(compose_raw),
        "mcp": count(compose_mcp),
        "tools": count(schema),
        "filtered": results,
        "mcp_evidence": {x: x in compose_mcp.lower() for x in evidence},
    }


print(json.dumps(bench.bench_docker_token_savings(sys.argv[1], audit), indent=2))
