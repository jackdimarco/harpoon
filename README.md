# Harpoon

A fast, zero-bloat native GPU diagnostic workstation for Docker, Compose, and Kubernetes, written in [Blood](https://github.com/anomalyco/blood).

Designed as a lightweight (~2.5 MB) native companion to your local Docker daemon and `kubectl` clusters: jump straight to unhealthy containers or failing Kubernetes pods, trace scoped service config references on a GPU Bezier topology map, inspect scrubbed config and scrollable logs, and expose the same read-only evidence to coding agents over MCP.

## Architecture

Harpoon is structured as a Blood workspace with strict capability boundaries:

- `pkg/domain` (`caps: []`): Pure, runtime-agnostic domain model (`Workload`, `Stack`, `PortMapping`, `NetworkEndpoint`, `LogLine`, `RuntimeEvent`, `HealthIssue`, `TopologyGraph`), fail-closed ANSI/control-byte sanitization, URL/command/env secret scrubbing, and namespace/network-indexed config-reference topology inference.
- `pkg/docker`: Pure-Blood Docker Engine API client built on `service docker.Transport` (`Transport.UnixSocket` over `/var/run/docker.sock` and deterministic `Transport.Sim`), with strict container-reference validation and 8-byte multiplexed log frame decoding.
- `pkg/kube`: Pure-Blood Kubernetes API client built on `service kube.Transport` (`Transport.Http` restricted to loopback `kubectl proxy` so `kubectl` handles all TLS and cloud auth, plus `Transport.Sim`), supporting multi-container pods, `initContainers`, Kubernetes `Event` diagnostics, UID-preconditioned controller-guarded pod recreation, and single-request `PodList` topology.
- `pkg/workbench`: Native GPU desktop UI built on Blood's `pkg/ui` (Metal on macOS, Vulkan via `wgpu-native` on Linux/WSLg) with an Elm-style state machine, live search (`/`), chronological scrollable logs (with newest-first toggle and multi-container switching), Kubernetes Events tab, GPU Bezier topology map, and live Docker/Kubernetes switching.
- `apps/harpoon`: Unified native binary serving the desktop GPU UI (`harpoon ui`), CLI (`ps`, `topology`, `inspect`, `logs`, `events`, `stats`, `explain`, `diagnose`, `start`, `stop`, `restart`), and read-only stdio MCP server (`harpoon mcp`) with env-key-only inspection, `explain_failure` incident bundles, MCP resources/prompts, and fail-closed provider binding.

## Quickstart (Linux / WSL2 / macOS)

Requirements: Blood `0.0.26`, Clang 19+ (on Linux for `pkg/ui`), and `wgpu-native` v29.0.1.1 (on Linux; macOS uses native Metal).

```sh
./scripts/verify.sh
```

Explore the deterministic simulated Docker and Kubernetes environments without a running daemon or cluster:

```sh
# Open the native GPU workstation in simulated Docker or Kubernetes mode (List or Topology)
/tmp/harpoon-build/harpoon --demo ui
/tmp/harpoon-build/harpoon --demo ui --topology
/tmp/harpoon-build/harpoon --demo --k8s ui --topology

# CLI inspection, stats, triage bundles, topology, events, and diagnostics
/tmp/harpoon-build/harpoon --demo ps
/tmp/harpoon-build/harpoon --demo stats b2c3d4e5f678
/tmp/harpoon-build/harpoon --demo --k8s stats
/tmp/harpoon-build/harpoon --demo --k8s explain
/tmp/harpoon-build/harpoon --demo --k8s diagnose
/tmp/harpoon-build/harpoon --demo --k8s events
/tmp/harpoon-build/harpoon --demo --k8s topology

# Connect to a live Kubernetes cluster (in another terminal: kubectl proxy)
/tmp/harpoon-build/harpoon --k8s ui
```

## MCP Setup for Coding Agents

Harpoon exposes strictly read-only tools (`list_stacks`, `list_workloads`, `inspect_workload`, `tail_logs`, `list_events`, `get_stats`, `explain_failure`, `diagnose_unhealthy`, `get_topology`), resources (`harpoon://health`, `harpoon://topology`), and the `triage_unhealthy` prompt over stdio. Environment values and command arguments are never exposed in structured config responses; log lines and event messages are untrusted runtime text that may contain application-emitted secrets.

Replace `/path/to/harpoon` with your built binary path (for Kubernetes mode, run `kubectl proxy` in a separate terminal):

```json
{
  "mcpServers": {
    "harpoon-docker": { "command": "/path/to/harpoon", "args": ["mcp"] },
    "harpoon-k8s": { "command": "/path/to/harpoon", "args": ["--k8s", "mcp"] }
  }
}
```

## Documentation

- [docs/DECISIONS.md](docs/DECISIONS.md): Architecture Decision Records (ADRs) explaining every major design choice and tradeoff.
- [docs/BLOOD_NOTES.md](docs/BLOOD_NOTES.md): Running field notes on pre-alpha Blood quirks, stdlib gaps, and upstream issue candidates.

## License

MIT
