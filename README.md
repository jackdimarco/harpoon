<h1>
  <img src="brand/desktop/png/harpoon-96.png" alt="" width="40" height="40" align="top" />
  Harpoon
</h1>

Native diagnostics for Docker, Compose and Kubernetes. Trace failures and check recovery from a GPU desktop app, the terminal or a coding agent.

[![CI](https://github.com/jackdimarco/harpoon/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/jackdimarco/harpoon/actions/workflows/ci.yml)
[![Latest release](https://img.shields.io/github/v/release/jackdimarco/harpoon?color=7C0F20)](https://github.com/jackdimarco/harpoon/releases/latest)
[![Blood 0.0.30](https://img.shields.io/badge/Blood-0.0.30-5C0816)](https://github.com/anomalyco/blood/releases/tag/v0.0.30)

[Website](https://harpoon.jdimarco.com/) · [Download](https://github.com/jackdimarco/harpoon/releases/latest) · [Getting started](https://harpoon.jdimarco.com/docs/) · [How it works](#architecture-and-tradeoffs) · [Benchmarks](#measurements)

![Harpoon shows a failing Docker health check, the API's HTTP 503 response and the matching log lines](docs/assets/explain-docker.png)

<details>
<summary>Explore the Kubernetes topology and search Docker logs</summary>

**Kubernetes topology** shows which pods a Service selects. A broken selector leaves the Service without a target.

![Kubernetes Service and workload dependencies with a broken selector alert](docs/assets/topology-k8s.png)

**Log search** filters the selected container's output while new lines arrive.

![Docker workload list with filtered log output](docs/assets/logs-grep-docker.png)

</details>

## Quickstart

Install the desktop app, CLI, and MCP server from the [Homebrew tap](https://github.com/jackdimarco/homebrew-tap).

```sh
brew install jackdimarco/tap/harpoon
```

To upgrade, run `brew update` followed by `brew upgrade harpoon`.

For a manual install, download the `.tar.gz` for your platform from [GitHub Releases](https://github.com/jackdimarco/harpoon/releases/latest). Check its SHA-256 against `SHA256SUMS.txt` and keep the extracted files together. From that folder, use `./harpoon` in place of `harpoon` in the examples below.

| Platform | Archive suffix | Requirements |
| --- | --- | --- |
| macOS on Apple silicon | `macos-arm64.tar.gz` | Metal. Builds are unsigned. See [Apple’s instructions for opening apps](https://support.apple.com/en-us/102445). |
| Linux x86_64 | `linux-x86_64.tar.gz` | glibc 2.38+, Wayland, xkbcommon, xcb, HarfBuzz, fontconfig and FreeType. The desktop app uses Vulkan. |
| Windows via WSL2 | `linux-x86_64.tar.gz` | The Linux dependencies above and WSLg for the desktop app. Enable Docker Desktop integration for your distribution. |

Docker mode needs a local engine. Kubernetes mode uses your current `kubectl` context unless you pass `--context`.

```sh
harpoon --version
harpoon                       # Desktop, Docker
harpoon --k8s                 # Desktop, Kubernetes
harpoon ps                    # List containers and Compose projects
harpoon --k8s -n default ps   # List pods in one namespace
harpoon help
```

In the desktop app, select a workload and press `x` to explain, `t` for topology or `v` to verify. Press `,` for preferences.

## Trace a restart

A Compose worker keeps restarting. Its log says `connection refused` and gives an IP address. Run `explain` with the worker name from `harpoon ps`.

```sh
harpoon explain shop-worker-1
```

In this example Harpoon matches `172.22.0.5` to `shop-api-1`, a running container with a failing health check. Use the Compose project name to read both services' errors in timestamp order.

```sh
harpoon logs --stack shop --errors
```

```text
[worker] [ERR] 2026-12-29T18:00:05.118Z ERROR dial tcp 172.22.0.5:8080: connect: connection refused
[worker] [ERR] 2026-12-29T18:00:05.120Z FATAL unrecoverable startup failure (exit code 1)
[api] [ERR] 2026-12-29T18:00:12.405Z ERROR db pool exhausted: max_conns=10 waited=5000ms
[api] [ERR] 2026-12-29T18:00:15.002Z ERROR GET /healthz 503 database ping failed
```

The API reports an exhausted database pool seven seconds after the worker exits. That gives you a lead to investigate. The logs alone cannot prove what caused the earlier refusal.

To replay this example without Docker, add `--demo` before `explain` or `logs`.

After a repair, run `harpoon verify --stack shop --timeout 30`. Exit `0` means the containers Docker reported for the project met the checks below. Exit `1` means they did not settle or Harpoon could not complete the check. Harpoon reads Compose labels, so it cannot detect a missing service or replica. Compare with `docker compose config --services` if you suspect a service was never created.

The stability window is one second when every discovered service container has a passing Docker health check and two seconds when any service lacks one. A restart or replacement resets the timer. Compose one-off jobs must have finished successfully, and at least one service must be running.

### Kubernetes

Run `harpoon --k8s -n production verify` to check a namespace. Active pods need a positive Ready condition and all containers ready. Successfully completed pods count as settled. An empty scope, a terminating pod or a pending rollout keeps the check open. A previous OOM remains diagnostic evidence after recovery.

For an unreachable Service, compare its selector with pod labels. If pods match, check which endpoints are ready. Harpoon can infer candidates from labels during diagnosis, but verification needs EndpointSlice data. For a restarting pod, read the previous container's logs before they disappear.

```sh
harpoon --k8s -n payments topology
harpoon --k8s explain svc/payments/fraud-scoring
harpoon --k8s logs payments/billing-worker-5d2a1b-9v7lp --previous
```

## MCP setup

Register Harpoon as a local stdio server in your coding agent. With Homebrew, run `command -v harpoon` to find the executable path. For clients that support `mcpServers`, replace the paths below and choose the context and namespace the agent may inspect. Keep only the servers you need.

```json
{
  "mcpServers": {
    "harpoon-docker": { "command": "/path/to/harpoon", "args": ["mcp"] },
    "harpoon-k8s": { "command": "/path/to/harpoon", "args": ["--k8s", "--context", "kind-local", "-n", "production", "mcp"] }
  }
}
```

Try asking “Which workload needs attention first, and what evidence points to it?”

**MCP is read-only.** The agent can call `explain_failure`, `tail_stack_logs` and `verify_fix`. Only the desktop app and CLI expose actions such as restarting containers. Treat logs and events as untrusted input even after redaction.

## Architecture and tradeoffs

One [Blood](https://github.com/anomalyco/blood) binary serves three interfaces. The runtime adapters collect evidence. The [domain rules](pkg/domain) rank findings without network access, so the same inputs produce the same diagnosis.

```mermaid
flowchart LR
    Docker["Docker Engine"] --> Socket["Unix socket"]
    K8s["Kubernetes API"] --> Proxy["kubectl proxy"]
    Socket --> Core["Shared diagnostic rules"]
    Proxy --> Core
    Core --> UI["GPU desktop"]
    Core --> CLI["CLI"]
    Core --> MCP["Read-only MCP"]
```

- [Docker](pkg/docker) uses Compose labels to group containers and locate source files. During verification it inspects each running service because a list response alone cannot distinguish a stable process from a restart between polls.
- [Kubernetes](pkg/kube) starts a loopback `kubectl proxy` by default. That reuses your authentication and adds startup time to cold commands. Service checks use EndpointSlices to distinguish a selector mismatch from pods that are still becoming ready.
- [Workbench](pkg/workbench) moves runtime I/O to a background worker. The UI discards late responses when the selected workload or cluster changes.
- [CLI and MCP](apps/harpoon) share diagnostic and verification code. MCP caps log output at 32 KiB and restricts tools to the connected runtime by default.

## Measurements

On 2 January 2027 we tested the [published v0.2.0 Linux build](https://github.com/jackdimarco/harpoon/releases/tag/v0.2.0). These are medians on one WSL2 host.

| Workload | Harpoon | Comparison |
| --- | ---: | ---: |
| Extract the same four fields from 500 local mock pods | 9.17 ms | 23.16 ms with `kubectl get --raw` |
| Triage a crash on kind, warm proxy | 21.65 ms | 71.33 ms with `kubectl` |
| Same triage, starting and stopping the proxy | 78.59 ms | 71.33 ms with `kubectl` |
| Explain a known Compose worker failure | 1,256 output tokens | 14,292 for two inspect responses and two logs |

The MCP call linked a logged IP to an unhealthy peer using six Docker requests. If you already know both containers, selected fields and 20 lines per log took 1,401 tokens. The MCP result plus tool definitions took 3,322. [Reproduction steps and raw results](docs/BENCHMARKS.md)

## Build and verify

Use Blood 0.0.30 and Python 3.10 or later. On Linux, install Clang 19 and wgpu-native v29.0.1.1. The [CI workflow](.github/workflows/ci.yml) lists the system packages.

```sh
bash scripts/verify.sh
```

The script checks, lints, tests and builds Harpoon, exercises both runtimes with fixtures, and verifies the website examples against the binary. Run `python3 site/verify.py` for standalone site checks. Node enables the JavaScript checks.

With Chrome and the Lighthouse CLI on your path, run `python3 site/verify.py --lighthouse http://localhost:4173/` against a running copy of the site. This checks the homepage and guide in mobile and desktop modes and reports any category below 100.

See [architecture decisions](docs/DECISIONS.md) for the design history, [Blood notes](docs/BLOOD_NOTES.md) for compiler and library details, and the [brand kit](brand/) for artwork and fonts.

## License

[MIT](LICENSE)
