# Harpoon

A fast, zero-bloat native workstation for Docker, Compose, and (next) Kubernetes, written in [Blood](https://github.com/anomalyco/blood).

Built to replace sluggish multi-gigabyte Electron dashboards with sub-100ms startup, 120 FPS log streaming, instant service topology maps, and safe read-first MCP tools for coding agents.

## Architecture

Harpoon is structured as a Blood workspace with strict capability boundaries:

- `pkg/domain` (`caps: []`): Pure, runtime-agnostic domain model (`Workload`, `Stack`, `PortMapping`, `NetworkLink`, `LogLine`) shared across Docker, Compose, and future Kubernetes providers.
- `pkg/docker` (next): Docker Engine API client built on an abstract `service DockerTransport`, with swappable `Live` (pure-Blood Unix socket) and `Sim` (deterministic simulation and browser WASM demo) layers.
- `apps/harpoon`: CLI, read-only MCP server, and (next) 120 FPS GPU desktop and WebAssembly UI.

## Quickstart (Linux / WSL2)

Requirements: Blood `0.0.26` and Clang 16+.

```sh
./scripts/verify.sh
```

## Documentation

- [docs/DECISIONS.md](docs/DECISIONS.md): Architecture Decision Records (ADRs) explaining every major design choice and tradeoff.
- [docs/BLOOD_NOTES.md](docs/BLOOD_NOTES.md): Running field notes on pre-alpha Blood quirks, stdlib gaps, and upstream issue candidates.

## License

MIT
