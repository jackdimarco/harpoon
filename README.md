# Harpoon

A fast, zero-bloat native GPU diagnostic workstation for Docker, Compose, and Kubernetes, written in [Blood](https://github.com/anomalyco/blood).

Designed as a lightweight (~4 MB stripped native binary) companion to your local Docker daemon and `kubectl` clusters: jump straight to unhealthy containers or failing Kubernetes pods, trace scoped service config references on a GPU Bezier topology map, inspect scrubbed config and scrollable logs, and expose the same read-only evidence to coding agents over MCP.

## Architecture

Harpoon is structured as a Blood workspace with strict capability boundaries:

- `pkg/domain` (`caps: []`): Pure, runtime-agnostic domain model (`Workload`, `Stack`, `PortMapping`, `NetworkEndpoint`, `LogLine`, `RuntimeEvent`, `HealthIssue`, `TopologyGraph`, `RootCauseFinding`, `SourceLocation`), fail-closed ANSI/control-byte sanitization, URL/command/env secret scrubbing, deterministic root-cause correlation (OOM, failing healthchecks, IP-to-unhealthy-peer matching, `localhost` container misconfig, Service/Deployment analysis), and namespace/network-indexed config-reference topology inference.
- `pkg/docker`: Pure-Blood Docker Engine API client built on `service docker.Transport` (`Transport.UnixSocket` over `/var/run/docker.sock` and deterministic `Transport.Sim`), with strict container-reference validation and 8-byte multiplexed log frame decoding.
- `pkg/kube`: Pure-Blood Kubernetes API client built on `service kube.Transport` (`Transport.Http` for explicit loopback URLs, `Transport.Managed` backed by an ephemeral loopback `kubectl proxy --address=127.0.0.1 --port=0` supervisor, and `Transport.Sim`), credential-free kubeconfig context discovery (`Ctl`), ground-truth Services & Deployments (`/api/v1/services`, `/apis/apps/v1/deployments`), multi-container pods, `initContainers`, Kubernetes `Event` diagnostics, UID-preconditioned controller-guarded pod recreation, and selector-indexed topology.
- `pkg/workbench`: Native GPU desktop UI built on Blood's `pkg/ui` (Metal on macOS, Vulkan via `wgpu-native` on Linux/WSLg) with an Elm-style state machine, a non-blocking background I/O worker (`IoWorker.Async`) so slow stops/context switches/refreshes never freeze the render thread, live search (`/`), chronological scrollable logs (with in-pane log grep `g`, newest-first toggle, live `Follow` mode `f`, and multi-container switching), `Explain` root-cause tab (`x`/`4`) with one-key `Copy for AI` (`c`) and `Copy Shell Cmd` (`s`), Kubernetes Events tab, live Kubernetes context switcher, GPU Bezier topology map with Deployment rollouts and broken Service alerts, and live Docker/Kubernetes switching.
- `apps/harpoon`: Unified native binary serving the desktop GPU UI (`harpoon ui`), CLI (`ps`, `topology`, `inspect`, `logs [-f|--follow]`, `events`, `services`, `deployments`, `contexts`, `stats`, `explain`, `verify`, `diagnose`, `start`, `stop`, `restart`), and read-only stdio MCP server (`harpoon mcp`) with env-key-only inspection, `explain_failure` root-cause incident bundles, closed-loop `verify_fix`, MCP resources/prompts, and fail-closed provider/context binding.

## Quickstart (Linux / WSL2 / macOS)

Requirements: Blood `0.0.26`, Clang 19+ (on Linux for `pkg/ui`), and `wgpu-native` v29.0.1.1 (on Linux; macOS uses native Metal).

```sh
./scripts/verify.sh
```

Explore the deterministic simulated Docker and Kubernetes environments without a running daemon or cluster:

```sh
# Open the native GPU workstation in simulated Docker or Kubernetes mode (List, Topology, or Explain)
/tmp/harpoon-build/harpoon --demo ui
/tmp/harpoon-build/harpoon --demo ui --explain
/tmp/harpoon-build/harpoon --demo --k8s ui --topology

# CLI inspection, root-cause explain, closed-loop verify, stats, topology, events, and diagnostics
/tmp/harpoon-build/harpoon --demo ps
/tmp/harpoon-build/harpoon --demo explain d4e5f6789012
/tmp/harpoon-build/harpoon --demo verify a1b2c3d4e5f6 --timeout 5
/tmp/harpoon-build/harpoon --demo --k8s explain svc/payments/fraud-scoring
/tmp/harpoon-build/harpoon --demo --k8s explain deploy/production/checkout-api
/tmp/harpoon-build/harpoon --demo --k8s verify production/postgres-0 --timeout 5
/tmp/harpoon-build/harpoon --demo --k8s diagnose
/tmp/harpoon-build/harpoon --demo --k8s events
/tmp/harpoon-build/harpoon --demo --k8s topology

# Connect to a live Kubernetes cluster (auto-manages loopback kubectl proxy when --k8s-url is not set)
/tmp/harpoon-build/harpoon --k8s contexts
/tmp/harpoon-build/harpoon --k8s --context kind-local ui
/tmp/harpoon-build/harpoon --k8s ui
```

## MCP Setup for Coding Agents

Harpoon exposes strictly read-only tools (`list_stacks`, `list_workloads`, `inspect_workload`, `tail_logs`, `list_events`, `list_services`, `list_deployments`, `list_contexts`, `get_stats`, `explain_failure`, `verify_fix`, `diagnose_unhealthy`, `get_topology`), resources (`harpoon://health`, `harpoon://topology`), and the `triage_unhealthy` prompt over stdio. Environment values, command arguments, and kubeconfig credentials are never exposed in structured responses; log lines and event messages are untrusted runtime text that may contain application-emitted secrets. Each Kubernetes MCP server stays bound to a single context (`--context <name>` or your current kubeconfig context) and never mutates `~/.kube/config`.

Replace `/path/to/harpoon` with your built binary path (Harpoon automatically spawns and cleans up a scoped loopback `kubectl proxy` unless `--k8s-url` or `HARPOON_KUBE_URL` is set):

```json
{
  "mcpServers": {
    "harpoon-docker": { "command": "/path/to/harpoon", "args": ["mcp"] },
    "harpoon-k8s": { "command": "/path/to/harpoon", "args": ["--k8s", "--context", "kind-local", "mcp"] }
  }
}
```

## Documentation

- [docs/DECISIONS.md](docs/DECISIONS.md): Architecture Decision Records (ADRs) explaining every major design choice and tradeoff.
- [docs/BLOOD_NOTES.md](docs/BLOOD_NOTES.md): Running field notes on pre-alpha Blood quirks, stdlib gaps, and upstream issue candidates.

## License

MIT
