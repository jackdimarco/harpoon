# Architecture Decision Records (ADRs)

This document logs every major architectural and product decision in **Harpoon**, including the problem being solved, the options considered, the tradeoffs, and why we chose our direction.

---

## ADR-001: Start with Docker and Compose, Keep a Clean Seam for Kubernetes
- **Context:** Harpoon targets both local Docker/Compose development and Kubernetes cluster inspection. Building both providers simultaneously would double initial complexity before the tool is usable.
- **Decision:** Build the Docker Engine and Compose workflow first so Harpoon can be dogfooded daily right away, while isolating all runtime-neutral concepts (`Workload`, `Stack`, `PortMapping`, `NetworkEndpoint`, `LogLine`, `HealthIssue`) inside a zero-capability `pkg/domain` (`caps: []`) package.
- **Tradeoff:** Adds a small translation layer between raw Docker JSON and `pkg/domain` types, in exchange for letting a future `pkg/kube` provider plug into the exact same UI, log engine, topology view, and MCP server without rewriting them.

## ADR-002: Linux/macOS + WSL2 First, Native Windows `.exe` Later
- **Context:** Blood's Linux x86_64 and macOS arm64 toolchains are first-class, while Windows native support is still experimental. On Linux/macOS/WSL2, Blood's standard library includes `std.sys.Unix` to connect directly to `/var/run/docker.sock` with zero C FFI. On Windows, talking to `\\.\pipe\docker_engine` requires a small Win32 C shim.
- **Decision:** Develop and verify Harpoon on Linux (via WSL2 Ubuntu on Windows 11) and macOS (via GitHub Actions CI) first, keeping all OS socket code behind `service docker.Transport`.
- **Tradeoff:** Windows users initially run via WSL2 until a dedicated native Windows packaging pass adds the Win32 Named Pipe adapter and `harpoon.exe` build script.

## ADR-003: Abstract `service docker.Transport` with `UnixSocket` and `Sim` Layers
- **Context:** Directly calling OS sockets inside client logic makes tests depend on a live Docker daemon and prevents running the UI in a browser WebAssembly demo.
- **Decision:** Define `service docker.Transport` in `pkg/docker` with two swappable layers wired via Blood's `provide`:
  1. `docker.Transport.UnixSocket`: Pure-Blood HTTP/1.1 client over `/var/run/docker.sock` using `std.sys.Unix` and `http.HttpStream.open_fd` (with `http.TlsNone`).
  2. `docker.Transport.Sim`: Deterministic in-memory Docker Engine serving realistic multi-stack Compose workloads and 8-byte multiplexed log frames for millisecond tests, `--demo` CLI exploration, and the future zero-install browser WASM demo.
- **Tradeoff:** Minimal abstraction overhead in exchange for fast, deterministic tests and a live browser demo from the exact same codebase.

## ADR-004: Read-Only MCP Tools with Automatic Secret Redaction
- **Context:** AI coding agents benefit heavily from inspecting container health, config, and error logs, but giving an agent unrestricted write/delete access or raw environment secrets (`DATABASE_PASSWORD`, `STRIPE_API_KEY`) is dangerous.
- **Decision:** Harpoon's `mcp` server exposes strictly read-only tools (`list_stacks`, `list_workloads`, `inspect_workload`, `tail_logs`, `diagnose_unhealthy`), sets `readOnlyHint: true` / `destructiveHint: false` on every MCP tool annotation, and automatically redacts secret-looking environment variables via `domain.redact_env_entry`.
- **Tradeoff:** Agents cannot automatically restart or destroy containers via MCP without an explicit human approval layer to be designed later.

## ADR-005: Native GPU Workstation Built on Blood's `pkg/ui` (BloodQL / Linear Layout)
- **Context:** Replacing Docker Desktop and Lens Desktop requires a true native GPU desktop UI (zero Electron, zero webview) that also compiles to WebAssembly for a zero-install browser demo and supports fast headless unit tests.
- **Decision:** Build the UI in a dedicated `pkg/workbench` package on Blood's first-party `pkg/ui` using its Elm-style unidirectional state machine (`State`, `Msg`, `draw`, `update`), `ui.VList` virtualized log list, obsidian dark + crimson accent palette, and 3-pane BloodQL/Linear workstation layout (left stack rail, central container table, lower tabbed Logs/Inspect pane). Keep `pkg/domain` and `pkg/docker` 100% pure Blood with zero FFI.
- **Tradeoff:** Requires `allow_ffi: true` in `pkg/workbench` and Linux graphics headers + `wgpu-native` v29 for GPU builds on Linux/WSL2, in exchange for 120 FPS native rendering on Metal/Vulkan/D3D12, millisecond headless UI tests (`ui.Scene` + `ui.FakeShell`), and shared browser WASM output.
