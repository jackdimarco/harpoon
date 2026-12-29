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
- **Decision:** Build the UI in a dedicated `pkg/workbench` package on Blood's first-party `pkg/ui` using its Elm-style unidirectional state machine (`State`, `Msg`, `draw`, `update`), scrollable log pane (`v.scroll`), neutral carbon dark + deep oxblood failure + platinum silver selection palette, and 3-pane BloodQL/Linear workstation layout (left stack/namespace rail, central workload table or topology canvas, lower tabbed Logs/Inspect pane). Keep `pkg/domain`, `pkg/docker`, and `pkg/kube` 100% pure Blood with zero FFI.
- **Tradeoff:** Requires `allow_ffi: true` in `pkg/workbench` and Linux graphics headers + `wgpu-native` v29 for GPU builds on Linux/WSL2, in exchange for 120 FPS native rendering on Metal/Vulkan/D3D12, millisecond headless UI tests (`ui.Scene` + `ui.FakeShell`), and shared browser WASM output.

## ADR-006: Kubernetes Provider via Localhost `kubectl proxy` and Shared `pkg/domain`
- **Context:** Real Kubernetes clusters authenticate via mTLS client certificates, OIDC tokens, and cloud-provider exec plugins (`aws eks get-token`, `gcloud`, `az`), and Blood's `pkg/tls` is still pre-alpha and unaudited. Sending production kubeconfig credentials through unaudited TLS would be an unacceptable security risk.
- **Decision:** Define `service kube.Transport` in `pkg/kube` with two swappable layers:
  1. `kube.Transport.Http(base_url)`: Pure-Blood HTTP/1.1 client talking to a local `kubectl proxy` endpoint (default `http://127.0.0.1:8001`) using `http.HttpStream.open`, `http.TlsNone`, and `http.DnsLookup`. This delegates all TLS, certificate rotation, and cloud auth plugins to the audited `kubectl` binary already installed on the user's machine.
  2. `kube.Transport.Sim`: Deterministic in-memory Kubernetes cluster (`production` and `payments` namespaces) reproducing `CrashLoopBackOff`, `OOMKilled`, and `ImagePullBackOff` pods for millisecond tests, `--demo --k8s` CLI/GUI exploration, and the zero-install browser demo.
  Map Kubernetes `Pod` objects into the exact same `pkg/domain` types (`Workload`, `Stack` = Namespace, `WorkloadDetail`, `LogLine`, `HealthIssue`), with pod restart implemented as `DELETE /api/v1/namespaces/{ns}/pods/{name}` so the owning Deployment/StatefulSet controller recreates it cleanly.
- **Tradeoff:** Live Kubernetes mode requires running `kubectl proxy` in a terminal (or auto-spawning it later), in exchange for zero unaudited TLS exposure and instant compatibility with EKS, GKE, AKS, k3s, kind, and minikube.

## ADR-007: Scoped Config-Reference Topology Graph in `pkg/domain` + GPU Bezier Canvas
- **Context:** Neither Docker nor Kubernetes exposes a single built-in service dependency graph API, and naive substring matching or arbitrary fallback links invent misleading edges across unrelated stacks or co-scheduled pods.
- **Decision:** Build a pure, zero-capability `domain.build_topology` graph builder (`pkg/domain/topology.blood`) that classifies workloads into three architectural tiers (`Edge`, `Service`, `Data`), parses explicit hostnames from URLs, `host:port`, and `*_HOST`/`*_URL` environment entries, scopes resolution strictly to matching Docker networks, Compose stacks, or namespace-qualified Kubernetes `.svc` DNS targets, and leaves isolated workloads honestly unconnected (no invented same-node arrows). Compute Kubernetes topology from the single `PodList` payload (zero N+1 calls) and load Docker topology lazily only when the user opens Topology view. Render the graph over Blood's GPU vector canvas (`ui.canvas.Ctx`) using `cubic_bezier` S-curves, vertically spread ports, and honest target-health coloring.
- **Tradeoff:** Workloads that hide service addresses inside external config files appear as isolated nodes rather than guessed links, preserving operator trust over visual completeness.

## ADR-008: Defense-in-Depth Input Validation, Env-Key-Only MCP, and Guarded Pod Deletion
- **Context:** Independent adversarial reviews demonstrated that unvalidated container/pod IDs interpolated into HTTP paths could bypass MCP secret redaction (e.g., `tail_logs` hitting `/containers/<id>/json?`), key-substring redaction leaked URL userinfo and command flags, unknown MCP providers fell open to Docker, and unconditional `DELETE` on Kubernetes pods could permanently destroy unmanaged standalone pods.
- **Decision:**
  1. Enforce strict allowlist validation (`docker.validate_container_ref` and DNS-1123 `kube.parse_pod_ref`) before every HTTP request, and parse the exact URL authority in `kube.Transport.Http` to allow only loopback hosts (`127.0.0.1`, `localhost`, `[::1]`) with valid optional ports.
  2. Scrub URL userinfo and secret query parameters, segment + substring secret keys (`PGPASSWORD`, `MYSQL_PWD`, `AWS_ACCESS_KEY_ID`, `accessToken`, without over-redacting `AUTH_SERVICE_URL`), and sensitive CLI flags in `pkg/domain`; return a dedicated `SafeWorkloadInspect` (`entrypoint` executable name and `env_keys` only, zero shell arguments or env values) in `harpoon mcp`, bind MCP to a single provider by default (fail closed on unknown providers), and prove confidentiality via canary tests.
  3. Decode all `initContainers`, `containers`, and `ownerReferences` (requiring `controller: true` and a recreating controller kind) on Kubernetes pods; refuse deletion on bare or non-controller-owned pods and require explicit two-step confirmation in GUI (`Recreate Pod` -> `Confirm Delete?`) and `--confirm` in CLI.
  4. Keep Docker `restart_count` optional (`Option<u64>`) so `/containers/json` list views render `-` rather than fabricating `0`, and keep exit code `137` flagged unhealthy so OOMKilled containers are never silently dropped.
- **Tradeoff:** Slightly more friction on pod recreation and stricter MCP boundaries in exchange for safe real-world diagnostics.

## ADR-009: Kubernetes Events, DeleteOptions UID Preconditions, Indexed Topology, and Live Search
- **Context:** Failing Kubernetes pods (`ImagePullBackOff`, `Pending`, `OOMKilled`) often have empty or partial container logs while the root cause lives in Kubernetes `Event` objects. Additionally, `DELETE /api/v1/namespaces/{ns}/pods/{name}` without a UID precondition has a TOCTOU window if a pod is replaced between inspect and delete, `build_topology` had an `O(N^2)` inner scan that slowed down at 1,000+ pods, and real container logs contain ANSI color escape codes.
- **Decision:**
  1. Add `domain.RuntimeEvent` (decoding nullable Kubernetes `Time`/`MicroTime` fields via `Option<str>`) and `kube.list_events` / `kube.list_pod_events_with_uid` (scoping `involvedObject.kind=Pod`, `name`, and `uid`) across CLI (`harpoon --k8s events`), MCP (`list_events`, capped at `<= 500` events with `truncated` metadata and strict key validation), and the GUI bottom pane (`Events [3]` tab in Kubernetes mode), plus fail-closed `domain.strip_ansi` / `domain.sanitize_inline_text` across logs and all untrusted event fields.
  2. Decode `metadata.uid` and all `initContainers` + app `containers` on Kubernetes pods, capture the displayed pod UID when arming confirmation, fail closed if `metadata.uid` is missing or changed (`409`), send `DeleteOptions` with `preconditions.uid` on `DELETE`, and expose a bounded multi-container switcher in the GUI Logs tab.
  3. Replace the nested loop in `domain.build_topology` with namespace/stack-keyed and network-keyed host-token indexes (`Map<str, u64>` + `Vec<Vec<u64>>`) and a `Map<str, bool>` edge deduplication set so shared service names across distinct namespaces never scan unrelated pods.
  4. Add live topbar search (`/` focuses `ui.View.field`, `Esc` clears) backed by one shared `visible_workloads` predicate across List and Topology views, oldest-first default logs with a newest-first toggle (`n`), visual lane-order `j`/`k` navigation in Topology view, and generation-guarded opt-in 5-second auto-refresh (`a` via `ui.Cmds.after`, skipped while a delete confirmation is armed) with per-request HTTP timeouts (`2.5s` connect, `5s` headers, `8s` total).
- **Tradeoff:** Runtime I/O in the GUI remains synchronous (per-request timeouts of up to `8s` can stack across sequential refresh/detail fetches) until a dedicated background worker architecture moves network fetches off the UI thread; in exchange, the state machine stays simple, deterministic, and race-free while closing real-world diagnostic, safety, and scaling gaps.
