# Harpoon

A fast, zero-bloat native GPU diagnostic workstation, CLI, and read-only MCP server for Docker, Compose, and Kubernetes, written in [Blood](https://github.com/anomalyco/blood).

Harpoon shares **one deterministic root-cause and verification engine** between humans (native Metal/Vulkan GPU UI and CLI) and coding agents (read-only stdio MCP): jump straight to unhealthy containers, CrashLooping pods, broken Kubernetes Service selectors, or stalled Deployment rollouts, trace scoped dependencies on a GPU Bezier topology map, inspect Compose manifest source paths, and prove fixes settled with bounded closed-loop `verify`.

![Harpoon Explain Tab](docs/assets/explain-docker.png)

## Measured Performance & Agent Efficiency

All numbers below are measured on the stripped `--release` binary (`Linux x86_64`) via `python3 scripts/bench.py` (with `--demo` simulations vs. local Unix-socket / HTTP fixture servers labeled explicitly) and via the live CI integration suites (`scripts/integration-docker.sh` and `scripts/integration-kind.sh`):

| Metric | Measured |
|---|---|
| **Native footprint & startup** | **4.36 MiB** stripped binary (`13.3 MiB` Linux bundle with `libwgpu_native.so`; macOS uses native Metal), **8.45 MiB** CLI Peak RSS (`--demo`), **1.85 ms** fresh-process `help` start (p50, warm cache) |
| **Persistent MCP efficiency** | **0.16 ms** p50 (`--demo`), **1.00 ms** p50 over local HTTP (`50` pods), **32.74 MiB** Peak RSS through `2,500`-pod scaling, **0.0 ms** OS CPU over `3s` idle, **4 -> 5** open FDs across `180` HTTP GETs |
| **Agent token & call reduction (vs. raw API/JSON)** | **-74.6% to -97.4%** per diagnosis across Docker cascade (`5 -> 1` call), 30-pod K8s cluster (`6 -> 2` calls), tailed `--tail=200` noisy pod (`3 -> 1` call), and untailed 2,000-line burst (`-27.5%` to `-92.5%` including one-time `tools/list` schema overhead of ~`2,819` tokens) |
| **Secret safety** | **0** env values or command args exposed over MCP (vs. `1-30` secret canaries in raw inspect/pod JSON dumps) |
| **Large-cluster speed (`2,500` synthetic pods, local HTTP)** | **9.29 ms** `diagnose`, **21.18 ms** `topology` (persistent MCP p50 over `2.18 MiB` K8s JSON) |
| **Headless UI launch & 500-pod stress (`1280x820@2x`, Mesa lavapipe CPU software Vulkan)** | **164.2 ms** launch-to-first-frame (`--demo` K8s List), **255.7 ms** (`+7.91 MiB` RSS delta) on `500` synthetic pods over local HTTP (`2.07 ms` List / `2.15 ms` Topology first-frame submit, p50 of 10 launches) |
| **Live CI head-to-head vs. official CLIs (real Docker & `kind`, ABBA on `ubuntu-24.04`)** | Docker `ps`: **3.56x faster** (`2.65 ms` vs. `9.44 ms`, `3.1x` less RAM); Docker triage: **6.92x faster** (`4.22 ms` vs. `29.19 ms`, `3.0x` less RAM, `-85.1%` payload); `kind` K8s triage (pre-started proxy): **3.90x faster** (`34.99 ms` vs. `136.37 ms`, `5.2x` less RAM, `-93.8%` payload) |

Full methodology, exact fixtures, and reproduction commands: [docs/BENCHMARKS.md](docs/BENCHMARKS.md).

## Visual Tour

<details>
<summary>Kubernetes GPU Bezier Topology Map (Services, Deployments, Broken Selector Alerts)</summary>

![Harpoon Kubernetes Topology](docs/assets/topology-k8s.png)

</details>

<details>
<summary>Docker List + Scrollable Logs (Follow & In-Pane Grep Controls)</summary>

![Harpoon Logs and Grep](docs/assets/logs-grep-docker.png)

</details>

## Core Capabilities

- **Deterministic root-cause engine (`explain` / MCP `explain_failure`)**: Ranks `High`/`Medium`/`Low` findings across OOM kills (`lastState` retained), failing Docker healthcheck outputs, `Unschedulable` / `ImagePullBackOff`, `previous=true` crash traces, IPv4-in-error-log correlation to unhealthy sibling peers, unhealthy topology dependencies, `>= 85%` memory pressure, `localhost` container env misconfigurations (never emitting env values), broken Kubernetes Services (`svc/<ns>/<name>`), and stalled Deployments (`deploy/<ns>/<name>`).
- **Closed-loop fix verification (`verify` / MCP `verify_fix`)**: Bounded `1-60s` settle loop proving a container, pod, Service, Deployment, or entire stack/namespace settled healthy (`exit 0` settled, `exit 1` unsettled), tracking restart deltas and newly emitted error logs while rejecting typo scopes.
- **Zero-config local connectivity**: Auto-discovers Docker sockets (`--socket` > `DOCKER_HOST=unix://...` > OrbStack/Colima/Docker Desktop/Rancher/rootless) and auto-manages a scoped loopback `kubectl proxy` on Kubernetes with signal-safe process-group cleanup (`SIGINT`/`SIGTERM`/`SIGHUP`/`SIGQUIT`/`SIGPIPE`) and zero `~/.kube/config` mutation.
- **Native GPU workstation (`harpoon ui`)**: Elm-style state machine with a non-blocking background I/O worker (`IoWorker.Async`), live search (`/`), in-pane log grep (`g`), live log `Follow` (`f`), `Explain` tab (`x`), one-key `Copy for AI` (`c`) scrubbed Markdown brief, `Copy Shell Cmd` (`s`), multi-container switching, Kubernetes Events, live context switcher, and GPU Bezier topology map.

## Architecture

Harpoon is structured as a Blood workspace with strict capability boundaries:

- `pkg/domain` (`caps: []`): Pure, runtime-agnostic domain model (`Workload`, `Stack`, `LogLine`, `RuntimeEvent`, `HealthIssue`, `TopologyGraph`, `RootCauseFinding`, `SourceLocation`), fail-closed ANSI/control-byte sanitization, URL/command/env secret scrubbing, deterministic root-cause correlation, and inverted-index Service/Deployment/network topology inference.
- `pkg/docker`: Pure-Blood Docker Engine API client over `service docker.Transport` (`Transport.UnixSocket` with local socket auto-discovery and `Transport.Sim`), strict container-reference validation, Compose source-label extraction, and 8-byte multiplexed log frame decoding.
- `pkg/kube`: Pure-Blood Kubernetes API client over `service kube.Transport` (`Transport.Http`, `Transport.Managed` backed by a supervised ephemeral loopback `kubectl proxy`, and `Transport.Sim`), credential-free context discovery (`Ctl`), ground-truth Services & Deployments, multi-container pods, `previous=true` crash logs, Events, and UID-preconditioned controller-guarded pod recreation.
- `pkg/workbench`: Native GPU desktop UI on Blood's `pkg/ui` (Metal on macOS, Vulkan via `wgpu-native` on Linux/WSLg), non-blocking `IoWorker.Async`, and portable `service Clipboard` (`Clipboard.Live` / `Clipboard.Memory`).
- `apps/harpoon`: Unified native binary serving the GUI (`ui`), CLI (`ps`, `topology`, `inspect`, `logs [-f|-p]`, `events`, `services`, `deployments`, `contexts`, `stats`, `explain`, `verify`, `diagnose`, `start`, `stop`, `restart`), and read-only stdio MCP server (`mcp`).

## Quickstart

### Prebuilt Release Binaries

Download the latest archive for `linux-x86_64` or `macos-arm64` from [GitHub Releases](https://github.com/jackdimarco/harpoon/releases), verify against `SHA256SUMS.txt`, extract, and run `./harpoon`:

- **Linux (`linux-x86_64`)**: Requires glibc `2.38+` (Ubuntu 24.04 or newer) and standard desktop runtime libraries (`libwayland-client0`, `libxkbcommon0`, `libxcb1`, `libharfbuzz0b`, `libfontconfig1`, `libfreetype6`). `libwgpu_native.so` (`v29.0.1.1`) is bundled alongside `harpoon` with `$ORIGIN` rpath.
- **macOS (`macos-arm64`)**: Single self-contained native binary using system Metal. Binaries are currently unsigned, so macOS Gatekeeper may require `xattr -d com.apple.quarantine ./harpoon` after browser download.

### Build & Verify from Source (Linux / WSL2 / macOS)

Requirements: Blood `0.0.26`, Clang 19+ (on Linux for `pkg/ui`), and `wgpu-native` `v29.0.1.1` (on Linux; macOS uses native Metal).

```sh
./scripts/verify.sh
```

Explore the deterministic simulated Docker and Kubernetes environments with no daemon or cluster required:

```sh
# Open the native GPU workstation in simulated Docker or Kubernetes mode
/tmp/harpoon-build/harpoon --demo ui --explain
/tmp/harpoon-build/harpoon --demo --k8s ui --topology

# CLI root-cause explain, closed-loop verify, topology, events, and diagnostics
/tmp/harpoon-build/harpoon --demo explain d4e5f6789012
/tmp/harpoon-build/harpoon --demo verify a1b2c3d4e5f6 --timeout 5
/tmp/harpoon-build/harpoon --demo --k8s explain svc/payments/fraud-scoring
/tmp/harpoon-build/harpoon --demo --k8s explain deploy/production/checkout-api
/tmp/harpoon-build/harpoon --demo --k8s verify production/postgres-0 --timeout 5
/tmp/harpoon-build/harpoon --demo --k8s topology

# Connect to a live Docker daemon or Kubernetes cluster
/tmp/harpoon-build/harpoon ps
/tmp/harpoon-build/harpoon --k8s contexts
/tmp/harpoon-build/harpoon --k8s --context kind-local ui
```

## MCP Setup for Coding Agents

Harpoon exposes 13 strictly read-only MCP tools (`list_stacks`, `list_workloads`, `inspect_workload`, `tail_logs`, `list_events`, `list_services`, `list_deployments`, `list_contexts`, `get_stats`, `explain_failure`, `verify_fix`, `diagnose_unhealthy`, `get_topology`), 2 resources (`harpoon://health`, `harpoon://topology`), and the `triage_unhealthy` prompt over stdio. All tools enforce `additionalProperties: false` and strict provider/namespace scoping. Environment values, command arguments, pod labels, and kubeconfig credentials are never exposed in structured responses; log lines and event messages carry an explicit untrusted-runtime-text notice.

```json
{
  "mcpServers": {
    "harpoon-docker": { "command": "/path/to/harpoon", "args": ["mcp"] },
    "harpoon-k8s": { "command": "/path/to/harpoon", "args": ["--k8s", "--context", "kind-local", "mcp"] }
  }
}
```

## Documentation

- [docs/BENCHMARKS.md](docs/BENCHMARKS.md): Reproducible footprint, cold-start, scaling, and coding-agent token benchmarks.
- [docs/DECISIONS.md](docs/DECISIONS.md): Architecture Decision Records (ADR-001 through ADR-015) explaining every major design choice and tradeoff.
- [docs/BLOOD_NOTES.md](docs/BLOOD_NOTES.md): Running field notes on pre-alpha Blood quirks, stdlib findings, and tracked upstream issues.

## License

MIT
