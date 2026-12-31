# Harpoon

A fast, zero-bloat native GPU diagnostic workstation, CLI, and read-only MCP server for Docker, Compose, and Kubernetes, written in [Blood](https://github.com/anomalyco/blood).

Harpoon shares **one deterministic root-cause and verification engine** between humans (native Metal/Vulkan GPU UI and CLI) and coding agents (read-only stdio MCP): jump straight to unhealthy containers, CrashLooping pods, broken Kubernetes Service selectors, or stalled Deployment rollouts, trace scoped dependencies on a GPU Bezier topology map, inspect Compose manifest source paths, and prove fixes settled with bounded closed-loop `verify`.

![Harpoon Explain Tab](docs/assets/explain-docker.png)

## Measured Performance & Agent Efficiency

All numbers below are measured on the stripped `--release` binary (`Linux x86_64`, Blood `0.0.26`). Local synthetic and live `kind`/Docker Desktop runs use `AMD Ryzen 7 9800X3D` (WSL2 `Ubuntu 24.04`) with exact `tiktoken` (`0.14.0`, `o200k_base`) token accounting; native Linux CI runs use GitHub Actions `ubuntu-24.04`. Full methodology, sample counts, and disclosures: [docs/BENCHMARKS.md](docs/BENCHMARKS.md).

| Metric | Measured |
|---|---|
| **Native footprint & cold start** | **6.24 MiB** stripped executable (`2.92 MiB` `gzip -9`; exact `release.yml` Linux bundle `14.14 MiB` extracted / `5.98 MiB` `.tar.gz` with `$ORIGIN`-patched binary + `libwgpu_native.so` + 5 fonts + licenses; macOS uses system Metal), **1.82 ms** `--version` p50 (`6.92 MiB` RSS, `N=30` warm cache) |
| **Coding agent context reduction (`o200k_base`, local fixtures)** | **-83.2%** returned tokens on synthetic 30-pod K8s triage (`14,909 -> 2,510` tok across `2` calls; `-64.1%` 1-shot incl. `2,835`-tok 15-tool schema), **-91.2%** on Docker Compose cascade (`14,297 -> 1,254` tok in `1` call; `-76.7%` 1-shot incl. `2,084`-tok 10-tool schema), **-75.5%** on tailed 200-line noisy pod (`-97.4%` untailed 2,000-line stress); **46.9% fewer schema tokens** than `mcp-server-kubernetes` `4.2.5` (`2,835` vs `5,340` `o200k` tok) |
| **Seeded canary safety & 32 KiB log cap** | **0** seeded container/pod env secrets exposed over MCP (vs `1-30` in raw inspect/pod JSON); adversarial `622.8 KiB` UTF-8 log dump capped at **`32,753 B`** (`truncated: true`, valid UTF-8, crash line retained, `1.10 ms` p50) |
| **Proportional K8s scaling (`10,000` pods, local HTTP fixtures)** | **57.74 ms** persistent MCP `diagnose`, **109.37 ms** `topology` (`2,000`-edge cap) over `14.08 MiB` combined 7-endpoint pre-encoded JSON (`2,001` Services / `2,000` Deployments / `2,001` EndpointSlices, `120.57 MiB` cumulative HWM) |
| **Direct `kubectl v1.38.0` ABBA (`GET /api/v1/pods`, local HTTP)** | **8.20x faster** at `50` pods (`3.03 ms` vs `24.82 ms`, `5.19x` less RSS), **8.39x faster** at `500` pods (`7.13 ms` vs `59.84 ms`), **6.83x faster** at `2,500` pods (`31.11 ms` vs `212.57 ms`), **4.45x faster** at `5,000` pods (`87.73 ms` vs `390.12 ms`, `-71.5%` bytes; `N=30` for `50..2,500`, `N=20` for `5,000`) |
| **Persistent MCP stability (`3,000` calls, local HTTP)** | **3,000/3,000** sequential calls (`0` errors, `425.2` calls/s, `2.24 ms` p50 / `5.21 ms` p99), post-warmup FDs **5 -> 5** (`0` delta), RSS **11.44 -> 11.67 MiB** (Peak HWM `11.75 MiB`), `60s` idle CPU `0.133%` (`80 ms`, `66.5` vol. ctx switches/s) |
| **Headless UI launch to PNG & exit (Mesa lavapipe)** | **166.7-172.6 ms** (`--demo` Bone/Obsidian), **194.9 ms** List / **223.6 ms** Topology on `500` HTTP pods (`+4.51 MiB` RSS delta, `191` Bezier strokes), **244.1 ms** List / **273.0 ms** Topology on `2,500` HTTP pods (`~2.06 ms` first-frame GPU submit) |
| **Desktop GUI footprint & live WSLg PSS (same Linux host)** | **26.1x-26.2x smaller `.tar.gz`** (`5.98 MiB` vs Podman Desktop `156.04 MiB`, Headlamp `156.84 MiB`), **31.2x-31.7x smaller extracted** (`14.14 MiB` vs `441.09` / `448.41 MiB`); live WSLg tree PSS (`N=1` snapshots): Harpoon Docker **170.11 MiB** (`1` proc, `14` FDs) vs Podman Desktop `897.96 MiB` (**5.28x**); Harpoon K8s + proxy **215.90 MiB** (`2` procs, `24` FDs) vs Headlamp `470.17 MiB` (**2.18x**, `7` procs, `294` FDs) |
| **Live runtime ABBA (real Docker & `kind`)** | Local `kind`: **7.21x faster** warm-proxy list (`4.20 ms` vs `30.29 ms`, `N=30`), **3.42x faster** warm-proxy triage (`21.73 ms` vs `74.41 ms`, `N=30`, `-95.5%` bytes), **3.96x faster** persistent MCP steady `explain` (`18.81 ms`, `N=30`, `59.62 MiB` summed tree incl. proxy), cold 1-shot managed proxy `78.75 ms` vs `72.82 ms` (`N=20`, `-95.5%` bytes). Local Docker Desktop WSL2 `ps -a` (`N=30`): **1.48x faster** (`35.90 ms` vs `52.98 ms`, `3.41x` less RSS); GitHub Actions `ubuntu-24.04` native Docker triage (`N=6`): **6.61x faster** (`4.65 ms` vs `30.72 ms`) |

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

- **Deterministic root-cause engine (`explain` / MCP `explain_failure`)**: Ranks `High`/`Medium`/`Low` findings across OOM kills (`lastState` retained), failing Docker healthcheck outputs, `Unschedulable` / `ImagePullBackOff`, `previous=true` crash traces, IPv4-in-error-log correlation to unhealthy sibling peers, unhealthy topology dependencies, `>= 85%` memory pressure, `localhost` container env misconfigurations (never emitting env values), broken Kubernetes Services (`svc/<ns>/<name>`, backed by `EndpointSlices`), and stalled or degraded Deployments, StatefulSets, DaemonSets, and Jobs (`deploy|sts|ds|job/<ns>/<name>`).
- **Closed-loop fix verification (`verify` / MCP `verify_fix`)**: Bounded `1-60s` settle loop proving a container, pod, Service, Deployment, StatefulSet, DaemonSet, Job, or entire stack/namespace settled healthy (`exit 0` settled, `exit 1` unsettled), tracking restart deltas and newly emitted error logs, failing closed when log reads fail (e.g. RBAC `403` or Docker `logging: none`), and rejecting typo scopes.
- **Zero-config local connectivity & live streams**: Auto-discovers active Docker CLI contexts (`--socket` > `DOCKER_HOST=unix://...` > `DOCKER_CONTEXT` > `$DOCKER_CONFIG/config.json` `currentContext` > OrbStack/Colima/Docker Desktop/Rancher/rootless, failing closed on unresolved contexts) and auto-manages a scoped loopback `kubectl proxy` on Kubernetes with signal-safe process-group cleanup (`SIGINT`/`SIGTERM`/`SIGHUP`/`SIGQUIT`/`SIGPIPE`) and zero `~/.kube/config` mutation. Includes timestamp-merged stack/controller logs (`logs --stack <project> [-f]` and `logs deploy|sts|ds|job/<ns>/<name> [-p|-f]`) with dynamic source re-discovery, live Kubernetes `events -f`, and Docker Compose stack mutations (`start|stop|restart --stack <project>`).
- **Native GPU workstation (`harpoon ui`)**: Elm-style state machine with a non-blocking background I/O worker (`IoWorker.Async`), Obsidian (dark) and Bone (light) themes (`--light` or `m` shortcut), persistent Preferences (`,` -> `~/.config/harpoon/settings.json` for theme, auto-refresh interval, default log order, and startup view), soft disconnected-startup recovery, namespace-scoped mode (`--k8s -n <ns> ui`), live search (`/`), in-pane log grep (`g`), live log `Follow` (`f`), K8s `Previous` crash logs (`b`), non-blocking `Verify` (`v`), clickable expandable Kubernetes `ALERTS` bar, `Explain` tab (`x`), one-key `Copy for AI` (`c`) scrubbed Markdown brief, `Copy Shell Cmd` (`s`), multi-container switching, Kubernetes Events, live context switcher, and `O(N + E log d)` GPU Bezier topology map.

## Architecture

Harpoon is structured as a Blood workspace with strict capability boundaries:

- `pkg/domain` (`caps: []`): Pure, runtime-agnostic domain model (`Workload`, `Stack`, `LogLine`, `TaggedLogLine`, `RuntimeEvent`, `HealthIssue`, `TopologyGraph`, `RootCauseFinding`, `ControllerSummary`, `SourceLocation`), fail-closed ANSI/control-byte sanitization, URL/command/env secret scrubbing, deterministic root-cause correlation, and inverted-index Service/Deployment/network topology inference.
- `pkg/docker`: Pure-Blood Docker Engine API client over `service docker.Transport` (`Transport.UnixSocket` with active Docker CLI context and local socket discovery, `Transport.Unavailable`, and `Transport.Sim`), strict container-reference validation, Compose source-label and one-off container decoding, and 8-byte multiplexed log frame decoding.
- `pkg/kube`: Pure-Blood Kubernetes API client over `service kube.Transport` (`Transport.Http`, `Transport.Managed` backed by a supervised ephemeral loopback `kubectl proxy`, and `Transport.Sim`), credential-free context discovery (`Ctl`), ground-truth `EndpointSlices`, Services, Deployments, StatefulSets, DaemonSets, and Jobs, multi-container pods, `previous=true` crash logs, Events, and UID-preconditioned controller-guarded pod recreation.
- `pkg/workbench`: Native GPU desktop UI on Blood's `pkg/ui` (Metal on macOS, Vulkan via `wgpu-native` on Linux/WSLg), non-blocking `IoWorker.Async`, and portable `service Clipboard` (`Clipboard.Live` / `Clipboard.Memory`).
- `apps/harpoon`: Unified native binary serving the GUI (`ui`), CLI (`ps`, `topology`, `inspect`, `logs [-f|-p|--stack]`, `events [-f]`, `services`, `deployments`, `controllers`, `contexts`, `stats`, `explain`, `verify`, `diagnose`, `start|stop|restart [id|--stack]`), and read-only stdio MCP server (`mcp`).

## Quickstart

### Prebuilt Release Binaries

Download the latest archive for `linux-x86_64` or `macos-arm64` from [GitHub Releases](https://github.com/jackdimarco/harpoon/releases), verify against `SHA256SUMS.txt`, extract, and run `./harpoon`:

- **Linux (`linux-x86_64`)**: Requires glibc `2.38+` (Ubuntu 24.04 or newer) and standard desktop runtime libraries (`libwayland-client0`, `libxkbcommon0`, `libxcb1`, `libharfbuzz0b`, `libfontconfig1`, `libfreetype6`). `libwgpu_native.so` (`v29.0.1.1`) is bundled alongside `harpoon` with `$ORIGIN` rpath.
- **Windows (WSL2 + WSLg)**: Run the `linux-x86_64` binary inside WSL2 (Ubuntu 24.04+), which connects natively to Docker Desktop's WSL2 Unix socket and renders the GPU workstation via WSLg. Native Windows `.exe` builds are deferred until Blood's Windows `pkg/ui` backend and Windows named-pipe transport mature.
- **macOS (`macos-arm64`)**: Single self-contained native binary using system Metal. Binaries are currently unsigned, so macOS Gatekeeper may require `xattr -d com.apple.quarantine ./harpoon` after browser download.

### Build & Verify from Source (Linux / WSL2 / macOS)

Requirements: Blood `0.0.26`, Clang 19+ (on Linux for `pkg/ui`), and `wgpu-native` `v29.0.1.1` (on Linux; macOS uses native Metal).

```sh
./scripts/verify.sh
```

Explore the deterministic simulated Docker and Kubernetes environments with no daemon or cluster required (replace `./harpoon` with `/tmp/harpoon-build/harpoon` if running directly from `./scripts/verify.sh`):

```sh
# Open the native GPU workstation in simulated Docker or Kubernetes mode
./harpoon --demo ui --explain
./harpoon --demo --k8s ui --topology

# CLI root-cause explain, closed-loop verify, controllers, merged logs, topology, and diagnostics
./harpoon --demo explain d4e5f6789012
./harpoon --demo verify a1b2c3d4e5f6 --timeout 5
./harpoon --demo logs --stack shop --errors
./harpoon --demo restart --stack shop
./harpoon --demo --k8s controllers
./harpoon --demo --k8s explain svc/payments/fraud-scoring
./harpoon --demo --k8s explain deploy/production/checkout-api
./harpoon --demo --k8s explain job/payments/ledger-reconcile
./harpoon --demo --k8s verify sts/production/postgres --timeout 5
./harpoon --demo --k8s topology

# Connect to a live Docker daemon or Kubernetes cluster
./harpoon ps
./harpoon --k8s contexts
./harpoon --k8s -n production ui
./harpoon --k8s --context kind-local ui
```

## MCP Setup for Coding Agents

Harpoon exposes strictly read-only MCP tools filtered by runtime binding: 10 Docker-applicable tools in default Docker mode (`list_stacks`, `list_workloads`, `inspect_workload`, `tail_logs`, `tail_stack_logs`, `get_stats`, `explain_failure`, `verify_fix`, `diagnose_unhealthy`, `get_topology`) and all 15 tools in Kubernetes or `--allow-all-providers` mode (adding `list_events`, `list_services`, `list_deployments`, `list_controllers`, `list_contexts`), plus 2 resources (`harpoon://health`, `harpoon://topology`) and the `triage_unhealthy` prompt over stdio. All tools enforce `additionalProperties: false`, strict 32 KiB log/event response caps, and strict provider and namespace scoping (`harpoon --k8s -n <ns> mcp`). Environment values, command arguments, pod labels, and kubeconfig credentials are never exposed in structured responses; log lines and event messages carry an explicit untrusted-runtime-text notice.

```json
{
  "mcpServers": {
    "harpoon-docker": { "command": "/path/to/harpoon", "args": ["mcp"] },
    "harpoon-k8s": { "command": "/path/to/harpoon", "args": ["--k8s", "--context", "kind-local", "-n", "production", "mcp"] }
  }
}
```

## Documentation

- [docs/BENCHMARKS.md](docs/BENCHMARKS.md): Reproducible footprint, cold-start, scaling, and coding-agent token benchmarks.
- [docs/DECISIONS.md](docs/DECISIONS.md): Architecture Decision Records (ADR-001 through ADR-018) explaining every major design choice and tradeoff.
- [docs/BLOOD_NOTES.md](docs/BLOOD_NOTES.md): Running field notes on pre-alpha Blood quirks, stdlib findings, and tracked upstream issues.

## License

MIT
