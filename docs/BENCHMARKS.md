# Harpoon Benchmarks

All benchmarks below are reproducible from source via [`scripts/bench.py`](../scripts/bench.py). Table 1 isolates binary footprint, startup, and RSS using `--demo` in-memory fixtures alongside local-HTTP MCP CPU, FD, and Peak RSS measurements; Table 1b measures headless UI rendering on `--demo` and on a **500-pod** synthetic Kubernetes cluster served over local HTTP; Tables 2 and 3 measure coding-agent token savings and `50..2,500`-pod scaling against local Unix-socket Docker and HTTP Kubernetes fixture servers. (Live runs against real Docker Engine and `kind` Kubernetes clusters are verified separately in CI via `scripts/integration-docker.sh` and `scripts/integration-kind.sh`.)

## Reproduce Locally

```sh
mkdir -p /tmp/harpoon-build
# On Linux (for pkg/ui + wgpu-native):
chmod +x scripts/wgpu-clang
export BLOOD_CC="$PWD/scripts/wgpu-clang"
blood build harpoon.main --release -o /tmp/harpoon-build/harpoon-release
strip /tmp/harpoon-build/harpoon-release
python3 scripts/bench.py --bin /tmp/harpoon-build/harpoon-release --iters 15
```

Pass `--json` for machine-readable output.

## Reference Measurement Environment

- **Host:** `Linux x86_64` (`6.18.58.1-microsoft-standard-WSL2`, Ubuntu 24.04)
- **Headless Vulkan driver (Table 1b):** `wgpu-native` `v29.0.1.1` on Mesa `lavapipe` (**CPU software Vulkan**; `/dev/dri/*` is not exposed in this headless WSL2 shell)
- **Compiler:** Blood `0.0.26` (`--release`), `clang-19` / `lld-19`
- **Startup methodology:** fresh process per iteration after a single warm-up run (warm OS page cache)
- **Token estimation:** standard `UTF-8 bytes / 4` approximation for JSON/log payloads (typical for `cl100k` / `o200k` tokenizers)

## 1. Footprint, Startup Latency & Persistent MCP Efficiency

| Metric | Mode | Measured |
|---|---|---|
| Stripped native `harpoon` executable (`Linux x86_64`) | Binary | **4.36 MiB** (`4,568,856` bytes; `2.09 MiB` gzipped) |
| Linux GPU runtime bundle (`harpoon` + `libwgpu_native.so`) | Bundle | **13.3 MiB** uncompressed (~`5.3 MiB` `.tar.gz`; macOS uses system Metal) |
| Fresh-process CLI start (`harpoon help`, warm cache, p50 / p95) | CLI | **1.85 ms** / `1.92 ms` |
| Fresh-process Docker root-cause `explain` (`d4e5f6789012`, p50) | Simulated (`--demo`) | **2.04 ms** |
| Fresh-process Kubernetes `topology` (`5` pods, p50) | Simulated (`--demo`) | **2.03 ms** |
| Single-shot CLI Peak RSS (`harpoon --demo --k8s explain`) | Simulated (`--demo`) | **8.45 MiB** |
| Persistent MCP server (`60` calls, p50 / p95, handshake) | Simulated (`--demo`) | **0.16 ms** / `0.28 ms` (init `1.87 ms`) |
| Persistent MCP Peak RSS (`60` calls) | Simulated (`--demo`) | **8.71 MiB** |
| MCP `tools/list` schema overhead (sent once per MCP session) | MCP stdio | **11,276 B** (~`2,819` tokens) |
| Persistent MCP open FDs (`60` tool calls = `180` HTTP GETs) | Local HTTP fixture | **4 -> 5 FDs** (stable; zero socket leaks) |
| Persistent MCP Peak RSS through `2,500`-pod scaling (`2.18 MiB` JSON) | Local HTTP fixture | **32.74 MiB** |
| Persistent MCP OS CPU time (`60` local-HTTP calls / `3s` idle) | Local HTTP fixture | **320.0 ms** active / **0.0 ms** idle |

## 1b. Native UI Headless Launch, RSS & 500-Pod Stress Rendering (`1280x820@2x`, Mesa lavapipe CPU Software Vulkan)

Measured by launching the unmodified `harpoon` binary across `10` separate single-frame headless runs (`--headless-render ... --frames 1`, reporting `p50` of 10 launches for both total launch-to-first-frame wall time and first-frame Vulkan submit time; rendered primitive counts verified to include visible Bezier topology strokes):

| UI Workload | Launch-to-First-Frame (p50 of 10) | Peak RSS (Mesa lavapipe) | First-Frame Submit (p50 of 10) | Primitives (quads / text / strokes) |
|---|---|---|---|---|
| Docker `Explain` (`--demo`, 5 containers) | **165.52 ms** | **232.66 MiB** | **2.06 ms** (`2,060 us`) | `68` / `106` / `0` |
| Kubernetes `List` (`--demo`, 5 pods) | **164.21 ms** | **232.50 MiB** | **2.08 ms** (`2,082 us`) | `71` / `114` / `0` |
| Kubernetes `Topology` (`--demo`, 5 pods) | **170.91 ms** | **233.12 MiB** | **2.12 ms** (`2,124 us`) | `73` / `110` / `23` |
| Kubernetes `List` (500 synthetic pods over local HTTP) | **255.65 ms** | **240.41 MiB** (`+7.91 MiB` vs `--demo` K8s List) | **2.07 ms** (`2,069 us`) | `90` / `188` / `0` |
| Kubernetes `Topology` (500 synthetic pods over local HTTP) | **496.55 ms** | **241.78 MiB** (`+8.66 MiB` vs `--demo` K8s Topology) | **2.15 ms** (`2,149 us`) | `81` / `154` / `83` |

*Note on Mesa lavapipe RSS:* Headless rendering under WSL2 Linux runs on Mesa `lavapipe` (CPU software Vulkan), whose software rasterizer buffers account for ~`232 MiB` of baseline RSS. Scaling from 5 simulated Kubernetes pods to **500 synthetic pods fetched over local HTTP** adds only **`+7.91 MiB`** in List view and **`+8.66 MiB`** in Topology view (with `83` Bezier strokes rendered visibly), while keeping first-frame Vulkan submit at `2.07 ms` (List) and `2.15 ms` (Topology).

## 2. Coding Agent Token, Tool-Call & Secret-Exposure Reduction (Local Unix-Socket / HTTP Fixture Servers)

Raw baselines below represent the **full API/JSON payloads** returned when coding agents run structured commands (`docker ps -a --format json`, `docker inspect`, `docker logs`, `kubectl get pods,svc,events -o json`, `kubectl logs`), not compact human tables. Each scenario uses an independent payload fixture and checks every generated secret canary against both raw and Harpoon outputs.

Because an MCP client fetches `tools/list` once per session (`11,276 B`, ~`2,819` tokens), the table reports **both** steady-state per-diagnosis savings (amortized across a multi-step session) **and** worst-case single-diagnosis savings including the full `tools/list` schema cost.

| Scenario (Raw API/JSON Baseline) | Raw Workflow | Harpoon MCP | Per-Diagnosis Savings | 1-Shot w/ `tools/list` | Secrets (Raw -> Harpoon) |
|---|---|---|---|---|---|
| **Docker Compose cascade** (`worker` -> unhealthy `api`, 200-line logs) | `5` calls, ~`10,093` tok (`40,370 B`) | **`1` call**, ~`1,045` tok (`4,177 B`) | **-89.6%** | `-61.7%` | `2` -> **0** |
| **K8s 30-pod cluster** (OOM pod + broken Service + events + 50-line logs) | `6` calls, ~`8,769` tok (`35,073 B`) | **`2` calls**, ~`1,771` tok (`7,082 B`) | **-79.8%** | `-47.7%` | `30` -> **0** |
| **Noisy pod, tailed** (`--tail=200`, `panic:` at line `1,999`) | `3` calls, ~`5,985` tok (`23,940 B`) | **`1` call**, ~`1,523` tok (`6,092 B`) | **-74.6%** | `-27.5%` | `1` -> **0** |
| **Noisy pod, untailed** (`2,000` log lines, `panic:` at line `1,999`) | `3` calls, ~`57,735` tok (`230,938 B`) | **`1` call**, ~`1,523` tok (`6,092 B`) | **-97.4%** | `-92.5%` | `1` -> **0** |

## 3. Large-Cluster Kubernetes Scaling (Local HTTP Fixture Server)

Measured end-to-end against pre-encoded full-schema Kubernetes JSON (`PodList`, `ServiceList`, `DeploymentList` with `managedFields`, container env vars, and a broken zero-endpoint Service `svc/ns-0/broken-checkout` asserted by exact ID at every scale):

| Cluster Size | Combined API JSON | Services / Deployments | Persistent MCP `diagnose` (p50) | Persistent MCP `topology` (p50) | Fresh CLI `topology` (p50) |
|---|---|---|---|---|---|
| `50` pods | `48.7 KiB` | `11` / `10` | **1.00 ms** | **1.48 ms** | `17.96 ms` |
| `250` pods | `241.5 KiB` | `51` / `50` | **1.82 ms** | **4.02 ms** | `17.96 ms` |
| `500` pods | `483.0 KiB` | `101` / `100` | **2.59 ms** | **6.31 ms** | `17.97 ms` |
| `1,000` pods | `918.8 KiB` | `101` / `100` | **4.36 ms** | **10.17 ms** | `18.01 ms` |
| `2,500` pods | `2,229.5 KiB` (`2.18 MiB`) | `101` / `100` | **9.29 ms** | **21.18 ms** | `34.26 ms` |

*Note on fresh CLI floor:* `harpoon --k8s` CLI invocations install a POSIX signal watcher thread (to guarantee managed `kubectl proxy` cleanup on `SIGINT`/`SIGTERM`/`SIGHUP`/`SIGQUIT`) that joins on exit, adding a ~`16 ms` constant floor to short-lived `--k8s` CLI processes. Persistent MCP amortizes this once at startup, processing `2,500` synthetic pods + `101` Services + `100` Deployments (`2.18 MiB` JSON) in `21.18 ms` end-to-end (~`118,000` pods/sec) within `32.74 MiB` Peak RSS.

## 4. Live Runtime CI Verification & ABBA Head-to-Head Receipts

In addition to local fixture benchmarks, GitHub Actions CI (`.github/workflows/ci.yml`, `ubuntu-24.04` runners) runs the compiled binary against a real Docker Engine + Compose stack and a real `kind` Kubernetes cluster, printing ABBA-interleaved (`harpoon`, incumbent, incumbent, `harpoon`) head-to-head wall-clock, Peak RSS, and payload receipts on every PR:

| Live CI Workload (`ubuntu-24.04`, ABBA p50) | Harpoon | Official CLI | Difference |
|---|---|---|---|
| **Docker list** (`harpoon ps` vs. `docker ps -a`, live Compose stack) | **2.65 ms**, `8.35 MiB` RSS, `312 B` | `9.44 ms`, `26.08 MiB` RSS, `525 B` | **3.56x faster**, **3.1x less RAM**, `-40.6%` payload |
| **Docker triage** (`harpoon --json explain` vs. `docker inspect` + `logs`) | **4.22 ms**, `8.76 MiB` RSS, `2,921 B` | `29.19 ms`, `26.29 MiB` RSS, `19,609 B` | **6.92x faster**, **3.0x less RAM**, **-85.1% payload** (`0` secrets leaked) |
| **`kind` K8s triage** (`harpoon --k8s --json explain` vs. `kubectl get pods,svc,deploy,events -o json` + `logs --previous`, pre-started proxy) | **34.99 ms**, `8.71 MiB` RSS, `2,969 B` | `136.37 ms`, `45.64 MiB` RSS, `47,835 B` | **3.90x faster**, **5.2x less RAM**, **-93.8% payload** (`0` secrets leaked) |

*Disclosure:* Measured on GitHub Actions `ubuntu-24.04` (PR #14 CI run, `19c33cb`). The `kind` triage row runs `harpoon --k8s` against a pre-started local `kubectl proxy` to isolate warm-proxy client latency and excludes `kubectl proxy` startup time and RSS. Live auto-managed proxy startup and zero-orphan cleanup are verified separately in the same job.

What each live CI suite asserts end-to-end:

- **Real Docker Engine + Compose (`scripts/integration-docker.sh`)**: verifies socket auto-discovery, failing Docker healthcheck diagnosis, live `IP_TO_UNHEALTHY_PEER` correlation across real container IPs, Compose manifest source mapping, MCP secret confidentiality across 4 tools, live unhealthy-to-`SETTLED` `verify` transitions, and the ABBA head-to-head comparison above.
- **Real `kind` Kubernetes cluster (`scripts/integration-kind.sh`)**: verifies auto-managed loopback `kubectl proxy` lifecycle (with zero orphaned processes on exit), broken Service selector detection, CrashLoop pod diagnostics (`KUBE_PREVIOUS_CRASH`, `LOCALHOST_IN_CONTAINER`) with zero secret leaks, Deployment `verify`, and the ABBA head-to-head comparison above.
