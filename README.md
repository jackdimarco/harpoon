# Harpoon

A fast, zero-bloat native GPU workstation for Docker, Compose, and Kubernetes, written in [Blood](https://github.com/anomalyco/blood).

Built to replace sluggish multi-gigabyte Electron dashboards (Docker Desktop, Lens Desktop) with sub-100ms startup, 120 FPS virtualized log streaming, live Docker/Kubernetes provider switching, and safe read-only MCP tools for coding agents.

## Architecture

Harpoon is structured as a Blood workspace with strict capability boundaries:

- `pkg/domain` (`caps: []`): Pure, runtime-agnostic domain model (`Workload`, `Stack`, `PortMapping`, `NetworkEndpoint`, `LogLine`, `HealthIssue`) shared across Docker, Compose, and Kubernetes providers.
- `pkg/docker`: Pure-Blood Docker Engine API client built on `service docker.Transport`, with `Transport.UnixSocket` (`/var/run/docker.sock`) and `Transport.Sim` (deterministic simulation and demo mode).
- `pkg/kube`: Pure-Blood Kubernetes API client built on `service kube.Transport`, with `Transport.Http` (via localhost `kubectl proxy` to delegate TLS and cloud auth to `kubectl`) and `Transport.Sim` (reproducing `CrashLoopBackOff`, `OOMKilled`, and `ImagePullBackOff` pods).
- `pkg/workbench`: 120 FPS native GPU desktop UI built on Blood's `pkg/ui` (Metal on macOS, Vulkan via `wgpu-native` on Linux/WSLg) with an Elm-style state machine, virtualized logs, and live Docker/Kubernetes switching.
- `apps/harpoon`: Single unified native binary serving the desktop GPU UI (`harpoon ui`), CLI (`ps`, `inspect`, `logs`, `diagnose`, `start`, `stop`, `restart`), and read-only stdio MCP server (`harpoon mcp`) with automatic secret redaction.

## Quickstart (Linux / WSL2 / macOS)

Requirements: Blood `0.0.26`, Clang 19+ (on Linux for `pkg/ui`), and `wgpu-native` v29.0.1.1 (on Linux; macOS uses native Metal).

```sh
./scripts/verify.sh
```

Try the simulated Docker and Kubernetes environments without a running daemon or cluster:

```sh
# Open the native GPU workstation in simulated Docker or Kubernetes mode
/tmp/harpoon-build/harpoon --demo ui
/tmp/harpoon-build/harpoon --demo --k8s ui

# CLI inspection and diagnostics
/tmp/harpoon-build/harpoon --demo ps
/tmp/harpoon-build/harpoon --demo --k8s diagnose

# Connect to a live Kubernetes cluster (in another terminal: kubectl proxy)
/tmp/harpoon-build/harpoon --k8s ui
```

## Documentation

- [docs/DECISIONS.md](docs/DECISIONS.md): Architecture Decision Records (ADRs) explaining every major design choice and tradeoff.
- [docs/BLOOD_NOTES.md](docs/BLOOD_NOTES.md): Running field notes on pre-alpha Blood quirks, stdlib gaps, and upstream issue candidates.

## License

MIT
