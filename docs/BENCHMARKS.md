# Harpoon benchmarks

## Published Linux build, 2 January 2027

The [measurement data](benchmarks/linux-v0.2.0.json) covers [Harpoon v0.2.0](https://github.com/jackdimarco/harpoon/releases/tag/v0.2.0) on Ubuntu 24.04 x86_64, WSL2, Ryzen 7 9800X3D. It includes archive digests, the fixture hash, timing samples, issue IDs, token counts and memory readings. The website uses this snapshot. A new version needs its own measurements.

### Pod summaries and live triage

The pod test gave each command one request to the same 461,812-byte mock response. Each of 30 shuffled, reverse-paired runs had to produce the exact same 500 sorted tuples of namespace, name, image and restart count. Command time includes process startup. The next column adds Python extraction and sorting. Custom columns produced the smallest output.

| Command | Median command | With extraction | Output bytes |
| --- | ---: | ---: | ---: |
| Harpoon JSON summaries | 7.87 ms | 9.17 ms | 346,836 |
| kubectl raw API | 21.25 ms | 23.16 ms | 461,812 |
| kubectl custom columns | 54.92 ms | 55.08 ms | 27,500 |
| kubectl full JSON | 60.32 ms | 63.27 ms | 1,131,867 |

On kind (Kubernetes 1.37.0), 20 runs per path compared `explain` for a crash-looping pod with `kubectl get pods,svc,deploy,events -o json` and `kubectl logs --previous`. Harpoon returned a diagnosis, kubectl returned the underlying objects and logs. Medians were **21.65 ms** with a warm proxy, **78.59 ms** with proxy startup and shutdown and **71.33 ms** with kubectl 1.38.0. The local pod test excludes proxy startup and cluster authentication.

### Agent context

| Scenario | MCP output | Raw responses |
| --- | ---: | ---: |
| Known Compose worker | 1,256 | 14,292 |
| 30-pod cluster | 2,476 | 12,592 |
| Noisy pod with 200 log lines | 2,170 | 8,917 |

One `explain_failure` call made six Docker requests and linked a refused connection to the unhealthy API. Its output used 91.2% fewer tokens than two raw inspections and two 200-line logs. It omitted the database pool and HTTP 503 messages from the API log.

With both containers known, selected inspection fields plus 20 lines per log took **1,401** tokens, or **213** with only error and fatal lines. The MCP result plus 2,066 tokens of tool definitions took **3,322**. Counts use `o200k_base` with tiktoken 0.14.0. They exclude prompts and model replies. This comparison does not measure task completion or total agent cost.

### Scaling and footprint

| Pods | Services | Response bytes | Median diagnosis |
| ---: | ---: | ---: | ---: |
| 500 | 101 | 602,976 | 4.09 ms |
| 2,500 | 501 | 3,033,048 | 12.53 ms |
| 5,000 | 1,001 | 6,083,388 | 24.04 ms |
| 10,000 | 2,001 | 12,215,068 | 49.67 ms |

All 11 measured calls per size fetched seven local collections once each and returned the expected 11 issue IDs. The smaller payloads differ from the launch fixtures. These timings exclude TLS, etcd and API server work.

A 50-pod session completed 3,000 sequential MCP calls with zero errors, 1.62 ms median latency and 11.63 MiB peak RSS. Five file descriptors were open at both endpoints. Idle CPU usage was 0.133% of one core over 60 seconds. This short run does not establish long-term or concurrent behavior.

Summing regular files in the extracted archives gave **14.14 MiB** for Harpoon, **441.09 MiB** for Headlamp 0.47.0 and **448.41 MiB** for Podman Desktop 1.31.0. This excludes system dependencies. The website retains one December 2026 WSLg process-tree PSS snapshot per app from the launch comparison below. Those memory readings were not rerun in January.

### Reproduce the website measurements

Run from this checkout with Python 3.12, kubectl 1.38.0 and the Linux runtime dependencies. The token scripts require `tiktoken==0.14.0`. Use Python with assertions enabled. The matching fixture generator is [scripts/bench.py](../scripts/bench.py) at SHA-256 `b25678308fb7ddf9b2058e3e679e06aad1fe656a5108ef888600e182ce4e0e53`.

```bash
set -euo pipefail
out=$(mktemp -d)
archive=harpoon-v0.2.0-linux-x86_64.tar.gz
curl -fsSL "https://github.com/jackdimarco/harpoon/releases/download/v0.2.0/$archive" -o "$out/$archive"
echo "3d46315383993dda9eddeac2b639ff755adc418dd8f84f8ceb9cdb3cafacfe98  $out/$archive" | sha256sum -c -
tar -xzf "$out/$archive" -C "$out"
bin="$out/harpoon-v0.2.0-linux-x86_64/harpoon"
find "$(dirname "$bin")" -type f -printf '%s\n' | awk '{sum += $1} END {print sum}'
python3 -B scripts/bench-pods.py "$bin" > "$out/list.json"
python3 -B scripts/bench.py --bin "$bin" --token-audit > "$out/tokens.json"
python3 -B scripts/bench-context.py "$bin" > "$out/context.json"
python3 -B scripts/bench-scale.py "$bin" > "$out/scale.jsonl"
python3 -B scripts/bench-session.py "$bin" > "$out/session.jsonl"
```

For live triage, use a disposable kind cluster with BusyBox 1.36 available and a checkout built with `bash scripts/verify.sh`. The current binary runs the readiness tests. Only the timing block uses the benchmark archive. The script creates and removes its own namespace.

```bash
HARPOON_BENCH_BIN="$bin" HARPOON_BENCH_OUTPUT="$out/kind.json" bash scripts/integration-kind.sh /tmp/harpoon-build/harpoon
```

---

## Launch archive, December 2026

These historical measurements used a local release build and earlier payloads. The table above supersedes them for current comparisons. Preserve the original workloads when comparing snapshots.

## Reproduce Locally

[scripts/bench.py](../scripts/bench.py) measures footprint, cold start, persistent MCP, token estimates, headless UI up to 500 pods and scaling up to 2,500 pods. The separate token audit below uses the same fixtures. Larger sweeps, desktop comparisons, direct CLI timings and the 3,000-call run are snapshots from a separate measurement session. The two integration scripts run live checks against Docker Compose and a disposable Kubernetes cluster.

```sh
mkdir -p /tmp/harpoon-build
chmod +x scripts/wgpu-clang
export BLOOD_CC="$PWD/scripts/wgpu-clang"
# Copy bundled fonts onto native Linux storage (avoid WSL /mnt/c 9P overhead):
mkdir -p /tmp/harpoon-build/fonts
cp assets/fonts/*.ttf assets/fonts/*.txt /tmp/harpoon-build/fonts/
export HARPOON_FONT_DIR=/tmp/harpoon-build/fonts
blood build harpoon.main --release -o /tmp/harpoon-build/harpoon-release
strip /tmp/harpoon-build/harpoon-release
python3 scripts/bench.py --bin /tmp/harpoon-build/harpoon-release --iters 15
```

Pass `--json` for machine-readable output. The default run estimates token counts using bytes divided by four. To reproduce the exact tool output counts in section 2, install `tiktoken` in a Python environment and run the audit separately.

```sh
python3 -m pip install tiktoken==0.14.0
python3 scripts/bench.py --bin /tmp/harpoon-build/harpoon-release --token-audit
```

## Reference Measurement Environment & Fine Print

- **Host CPU & Memory:** `AMD Ryzen 7 9800X3D` (8 cores / 16 threads), `15 GiB` WSL2 memory allocation
- **OS & Kernel:** `Ubuntu 24.04` on `Linux x86_64` (`6.18.58.1-microsoft-standard-WSL2`)
- **Compiler & Linker:** Blood `0.0.26` (`--release`), `clang-19` / `lld-19`
- **Headless Vulkan Driver (UI tables):** `wgpu-native` `v29.0.1.1` on Mesa `lavapipe` (CPU software Vulkan), rendering to `1280x820@2x` with `FreeType` R8 glyph atlas and bundled Space Grotesk (4 weights) + JetBrains Mono Regular on native Linux ext4 storage
- **Competitor Versions Verified Locally:** `docker` CLI `29.10.2` (Docker Desktop WSL2), `kubectl` `v1.38.0`, `lazydocker` `0.25.2`, `k9s` `v0.60.0`, `kind` `v0.33.0` (`kindest/node:v1.37.0`), `mcp-server-kubernetes` `4.2.5`
- **Tokenizer (Agent Context tables):** `tiktoken` `0.14.0`, reporting exact `o200k_base` and `cl100k_base` token counts alongside exact UTF-8 byte counts
- **Startup Protocol:** Fresh process per iteration after 1 warm-up run (warm OS page cache). Paired comparisons use ABBA interleaving (`A, B, B, A`) and report exact sample count `N`, medians (`p50`), tail percentiles (`p95`/`p99`), ratio of medians (`median(B) / median(A)`), and empirical paired ratio quantiles.
- **Memory Accounting Distinctions:** Local CLI and UI Peak RSS values come from a separate single execution under GNU `/usr/bin/time -f %M` (`ru_maxrss` of that single process), whereas CI integration jobs report median Peak RSS across repeated runs. Persistent MCP memory reads `/proc/<pid>/status` `VmRSS` and `VmHWM` (high-water mark). Summed multi-process snapshots (e.g. `harpoon` + managed `kubectl proxy`) are explicitly labeled as summed RSS snapshots because shared pages can overlap.

---

## 1. Footprint, Release Distribution & Cold Start

Harpoon ships as a native executable dynamically linked against system libraries and (on Linux) bundled `libwgpu_native.so` (`v29.0.1.1`) plus bundled fonts (`assets/fonts/`). On macOS, Harpoon uses system Metal with no bundled `libwgpu_native.so`.

| Artifact / Tool (`Linux x86_64`) | On-Disk Size | Compressed / Notes |
|---|---:|---|
| `harpoon` stripped executable (pre-`patchelf`) | **6.26 MiB** (`6,565,688 B`) | **2.93 MiB** (`gzip -9`); `6.28 MiB` (`6,584,921 B`) after `patchelf --set-rpath '$ORIGIN:/usr/local/lib'` |
| `harpoon` complete Linux release bundle (`release.yml` layout, `14` files) | **14.15 MiB** extracted (`14,833,073 B`) | **5.98 MiB** `.tar.gz` (`6,275,289 B`, `gzip -9`); includes `$ORIGIN`-patched `harpoon` + stripped `libwgpu_native.so` (`7.32 MiB`) + 5 fonts (`0.52 MiB`) + `README.md` + `LICENSE` + `THIRD_PARTY_NOTICES.txt` + `wgpu-native` MIT/Apache licenses |
| `lazydocker` `0.25.2` binary | `12.26 MiB` (`12,853,432 B`) | Docker-only TUI binary |
| `docker` CLI `29.10.2` binary | `33.04 MiB` (`34,649,073 B`) | Official Docker CLI client |
| `kubectl` `v1.38.0` binary | `58.01 MiB` (`60,825,760 B`) | Official Kubernetes CLI client |
| `k9s` `v0.60.0` binary | `132.93 MiB` (`139,391,136 B`) | Kubernetes-only TUI binary |
| `mcp-server-kubernetes` `4.2.5` (`node_modules`) | `145.99 MiB` (`153,084,637 B`) | Excludes the Node.js runtime |

### Fresh-Process Cold Start & Peak RSS (`N = 30`, warm OS page cache)

| Command | p50 | p95 | Peak RSS | Notes |
|---|---:|---:|---:|---|
| `harpoon --version` | **1.82 ms** | `2.03 ms` | **6.92 MiB** | Native binary startup floor |
| `harpoon help` | **1.74 ms** | `2.35 ms` | **7.27 MiB** | Full CLI usage text (`2,713 B`) |
| `harpoon --demo ps` | **1.81 ms** | `2.32 ms` | **9.39 MiB** | Simulated Docker stack list |
| `harpoon --demo explain d4e5f6789012` | **1.96 ms** | `2.06 ms` | **9.80 MiB** | Simulated Docker root-cause diagnosis |
| `harpoon --demo --k8s topology` | **1.97 ms** | `2.29 ms` | **9.95 MiB** | Simulated K8s dependency graph |
| `harpoon --demo --k8s explain` | **2.09 ms** | `2.50 ms` | **10.50 MiB** | Simulated K8s OOM/CrashLoop diagnosis |
| `lazydocker --version` | `16.00 ms` | `17.20 ms` | `10.94 MiB` | `8.8x` slower version startup vs `harpoon --version` |
| `kubectl version --client` | `19.72 ms` | `24.51 ms` | `42.59 MiB` | `10.9x` slower, `6.2x` higher RSS vs `harpoon --version` |
| `k9s version -s` | `32.57 ms` | `43.15 ms` | `85.09 MiB` | `17.9x` slower, `12.3x` higher RSS vs `harpoon --version` |

---

## 2. Coding Agent Context Efficiency, Schema Overhead & Seeded Canary Safety

The audit counts the text returned by MCP on local Docker and Kubernetes fixtures. The baseline concatenates the corresponding fixture JSON and log text. Neither side includes a prompt or a model reply. The last percentage includes the runtime’s tool definitions once. The Kubernetes fixture exercises selector fallback when EndpointSlices are unavailable.

### MCP `tools/list` Schema Overhead (Sent Once Per Session)

| MCP Server | Tools Advertised | Compact JSON Bytes | `o200k_base` Tokens | `cl100k_base` Tokens |
|---|---:|---:|---:|---:|
| **Harpoon Docker mode** (`harpoon mcp`) | `10` | **9,469 B** (`9,503 B` wire) | **2,066** | **2,036** |
| **Harpoon Kubernetes mode** (`harpoon --k8s mcp`) | `15` | **12,959 B** (`12,993 B` wire) | **2,817** | **2,768** |
| `mcp-server-kubernetes` `4.2.5` (npm) | `23` | `24,151 B` (`24,185 B` wire) | `5,340` (`-47.2%` w/ Harpoon K8s) | `5,145` (`-46.2%` w/ Harpoon K8s) |

### Returned Tool Output & 1-Shot Schema-Inclusive Context (`tiktoken` `0.14.0`, `o200k_base`)

| Scenario (Local Fixture) | Raw / Baseline Workflow | Harpoon MCP Workflow | Backend HTTP Reqs | Output Token Savings (`o200k` / `cl100k`) | 1-Shot w/ `tools/list` (`o200k`) | Seeded Canaries Exposed |
|---|---|---|---:|---:|---:|---|
| **Docker Compose cascade (known target)** `worker` -> unhealthy `api`, 200 log lines per container | `4` calls, `14,292` tok (`38,514 B`) | **`1` call** (`explain_failure`), **`1,256` tok** (`4,195 B`) | `6` | **-91.2%** / `-91.3%` | **-76.8%** | `2` -> **0** |
| **K8s 30-pod cluster triage** (OOM pod, broken Service, events, 50 log lines) | `6` calls, `12,592` tok (`35,073 B`) | **`2` calls** (`diagnose` + `explain`), **`2,476` tok** (`7,109 B`) | `17` | **-80.3%** / `-80.4%` | **-58.0%** | `30` -> **0** |
| **K8s noisy pod (tailed `--tail=200`)** crash at line `1,999` | `3` calls, `8,917` tok (`23,938 B`) | **`1` call** (`explain_failure`), **`2,170` tok** (`6,119 B`) | `10` | **-75.7%** / `-75.9%` | **-44.1%** | `1` -> **0** |
| **K8s noisy pod stress (untailed `2,000` lines)** crash at line `1,999` | `3` calls, `86,317` tok (`230,938 B`) | **`1` call** (`explain_failure`), **`2,170` tok** (`6,119 B`) | `10` | **-97.5%** / `-97.5%` | **-94.2%** | `1` -> **0** |

The Compose test starts with the worker ID. Its baseline includes two inspect responses and two logs. Harpoon reads the engine six times to correlate the failure. A separate earlier comparison used formatted CLI fields and 50-line tails with no peer mapping. That baseline took 3,530 tokens versus 3,338 for the earlier MCP result including definitions, a 5.4% saving. Starting without a target also requires discovery. In that earlier run, listing and inspecting the workloads took 14,886 output tokens versus 1,358 for two MCP calls. These two historical comparisons are outside `--token-audit`.

*Fine print:* "Backend HTTP Reqs" shows the internal loopback API requests Harpoon executes on the agent's behalf so the agent does not ingest raw JSON; fewer MCP tool calls does not mean fewer backend API calls. Seeded canary counts (`0` exposed) verify that seeded container/pod environment secret values were withheld from structured responses; logs and events remain untrusted runtime text and carry an explicit untrusted-text notice.

### Adversarial 32 KiB `tail_logs` Content Cap Verification

When an upstream server ignores `tailLines` or emits oversized multibyte UTF-8 / JSON-escaped lines, Harpoon's MCP `tail_logs` enforces a UTF-8-safe 32 KiB content budget while keeping the trailing crash lines intact:

- **Input:** `637,741 B` (`622.8 KiB`, `500` oversized lines with escaped quotes, CJK, and emoji, crash line at end)
- **Output:** **`32,753 B`** inner MCP content (`34,190 B` outer JSON-RPC frame), parsed `truncated == true`, `58` trailing lines returned, valid UTF-8, crash line preserved, **`1.10 ms` p50** (`N = 10`, Peak RSS `14.0 MiB`).
- **Unbounded 10,000-line dump (`849,945 B` / `830.0 KiB`):** **`32,708 B`** inner MCP content, valid UTF-8, crash line preserved, **`3.41 ms` p50** (`N = 10`).

---

## 3. Kubernetes Scaling Through 10,000 Pods & Direct `kubectl` ABBA (Local HTTP)

### Proportional Cluster Scaling (Zero 404 Shortcuts, Full API Surface)

Measured against local pre-encoded Kubernetes JSON serving all 7 resource endpoints (`PodList`, `ServiceList`, `DeploymentList`, `EndpointSliceList`, `StatefulSetList`, `DaemonSetList`, `JobList`), scaling Services, Deployments, and EndpointSlices proportionally (`1` per `5` pods) and asserting exact detection of `svc/ns-0/broken-checkout` plus all `5` failing pods at every scale. (`N = 15` MCP / `10` CLI through `2,500` pods; `N = 7` MCP / `5` CLI at `5,000` and `10,000` pods. Persistent MCP process reused across ascending sizes; `VmHWM` is cumulative.)

| Cluster Size | Services / Deploys / Slices | Combined 7-Endpoint JSON | MCP `diagnose` p50 | MCP `topology` p50 | Fresh CLI `diagnose` p50 (RSS) | Fresh CLI `topology` p50 (RSS) | Persistent MCP HWM |
|---:|---|---:|---:|---:|---:|---:|---:|
| `500` pods | `101` / `100` / `101` | `729.9 KiB` | **5.40 ms** | **8.05 ms** | `8.49 ms` (`13.85 MiB`) | `9.63 ms` (`14.12 MiB`) | `16.55 MiB` |
| `1,000` pods | `201` / `200` / `201` | `1,463.2 KiB` | **7.73 ms** | **12.70 ms** | `12.53 ms` (`17.62 MiB`) | `15.10 ms` (`19.13 MiB`) | `21.76 MiB` |
| `2,500` pods | `501` / `500` / `501` | `3,622.1 KiB` | **15.33 ms** | **26.63 ms** | `24.20 ms` (`29.23 MiB`) | `31.75 ms` (`32.52 MiB`) | `39.70 MiB` |
| `5,000` pods | `1,001` / `1,000` / `1,001` | `7,208.8 KiB` | **28.96 ms** | **50.95 ms** | `44.55 ms` (`48.93 MiB`) | `62.91 ms` (`55.39 MiB`) | `66.95 MiB` |
| `10,000` pods | `2,001` / `2,000` / `2,001` | `14,417.4 KiB` (`14.08 MiB`) | **57.74 ms** | **109.37 ms** | `88.08 ms` (`88.11 MiB`) | `135.57 ms` (`101.22 MiB`) | **120.57 MiB** |

*Fine print:* `diagnose` fetches all 7 collections; `topology` fetches 4 collections (`pods`, `services`, `deployments`, `endpointslices`) and caps recorded graph edges at `2,000` (`pkg/domain/topology.blood`) to bound UI/MCP output size (all rows above hit the `2,000`-edge cap). Pre-encoded loopback fixtures isolate Harpoon's HTTP, JSON decode, correlation, and graph speed and exclude real `kube-apiserver` etcd/serialization/TLS/pagination latency.

### Direct ABBA Head-to-Head: `harpoon --k8s --json ps` vs `kubectl v1.38.0 get pods -A -o json`

Run against the **exact same local HTTP/1.1 `TCP_NODELAY` server** with complete API discovery (`/api`, `/api/v1`, `/apis`, `/apis/apps/v1`, `/apis/batch/v1`, `/apis/discovery.k8s.io/v1`), warmed `kubectl` discovery cache, `--chunk-size=0` so **both tools issue the exact same single `GET /api/v1/pods` request** (request paths and identical pod counts verified during warmed probes; clean `stderr == ""` asserted on every timed run; speedup is the ratio of medians `median(kubectl) / median(harpoon)`, with `N = 30` paired each at `50..2,500`, `N = 20` at `5,000`).

| Cluster Size | Harpoon CLI p50 | `kubectl v1.38.0` p50 | Ratio of Medians (paired `p05` to `p95`) | Peak RSS (Harpoon vs `kubectl`) | Output JSON Size |
|---:|---:|---:|---:|---:|---:|
| `50` pods | **3.03 ms** | `24.82 ms` | **8.20x** (`6.55x` to `8.99x`) | **8.99 MiB** vs `46.65 MiB` (**5.19x less**) | `-72.3%` (`33.4 KiB` vs `120.9 KiB`) |
| `500` pods | **7.13 ms** | `59.84 ms` | **8.39x** (`6.25x` to `9.11x`) | **12.15 MiB** vs `58.37 MiB` (**4.80x less**) | `-71.7%` (`338.7 KiB` vs `1.17 MiB`) |
| `2,500` pods | **31.11 ms** | `212.57 ms` | **6.83x** (`6.27x` to `7.03x`) | **29.21 MiB** vs `110.77 MiB` (**3.79x less**) | `-71.5%` (`1.67 MiB` vs `5.86 MiB`) |
| `5,000` pods | **87.73 ms** | `390.12 ms` | **4.45x** (`4.36x` to `4.57x`) | **47.57 MiB** vs `174.00 MiB` (**3.66x less**) | `-71.5%` (`3.34 MiB` vs `11.72 MiB`) |

---

## 4. Persistent MCP Short Stress Marathon & 60-Second Idle Audit

Sequential 3,000-call stress test (`500` calls each across `list_stacks`, `list_workloads`, `list_services`, `diagnose_unhealthy`, `get_topology`, `explain_failure`) against the 50-pod local HTTP fixture after a 30-call warmup, followed by a 60-second idle observation window:

| Metric | Measured |
|---|---|
| Calls executed / RPC or tool errors | **3,000 / 0** in `7.05 s` (`425.2` sequential calls/s) |
| All-calls latency (`p50` / `p95` / `p99` / `max`) | **2.24 ms** / `4.86 ms` / **5.21 ms** / `5.98 ms` |
| Per-tool `p50` / `p99` (`N = 500` each) | `list_workloads` `0.78 / 1.16 ms`, `list_stacks` `0.92 / 1.40 ms`, `list_services` `1.95 / 2.50 ms`, `get_topology` `2.34 / 3.05 ms`, `diagnose` `3.10 / 3.92 ms`, `explain` `4.72 / 5.60 ms` |
| Post-warmup open FDs (`0` -> `3,000` calls) | **5 -> 5 FDs** (`0` delta) |
| Post-warmup RSS (`0` -> `3,000` calls, Peak HWM) | **11.44 -> 11.67 MiB** (Peak HWM **11.75 MiB**, slope `+0.056 MiB / 1k calls`) |
| 60-second idle OS CPU / voluntary context switches | **80.0 ms** over `60.0 s` (**0.133%** of one core), `3,990` vol. ctx switches (`66.5/s` from 15 ms POSIX signal watcher) |

---

## 5. Native GPU UI Headless Cold-Launch-to-PNG Stress (`1280x820@2x`, Mesa lavapipe)

Measures fresh process launch through Vulkan initialization, 5-font atlas load (ext4), HTTP cluster fetch (where applicable), layout, single-frame GPU submission, PNG encode/write, and process exit (`N = 10` through `1,000` pods; `N = 5` at `2,500` pods; clean 50-line `tailLines` fixture).

| UI Workload | Cold Launch to PNG & Exit (`p50`) | Peak RSS (Mesa lavapipe) | First-Frame GPU Submit (`p50`) | Rendered Primitives (quads / text / strokes) |
|---|---:|---:|---:|---:|
| Docker `Explain` (`--demo`, Obsidian) | **170.61 ms** | `235.88 MiB` | `2.06 ms` (`2,064 us`) | `73 / 114 / 0` |
| Docker `Explain` (`--demo`, Bone light) | **166.73 ms** | `235.69 MiB` | `2.03 ms` (`2,031 us`) | `73 / 114 / 0` |
| Kubernetes `List` (`--demo`, 5 pods) | **171.86 ms** | `236.73 MiB` | `2.00 ms` (`2,002 us`) | `83 / 128 / 0` |
| Kubernetes `Topology` (`--demo`, 5 pods) | **172.56 ms** | `236.46 MiB` | `2.04 ms` (`2,036 us`) | `83 / 122 / 20` |
| Kubernetes `List` (`500` pods, local HTTP) | **194.94 ms** | `241.33 MiB` (`+4.60 MiB` vs demo) | `2.07 ms` (`2,069 us`) | `93 / 180 / 0` |
| Kubernetes `Topology` (`500` pods, local HTTP) | **223.62 ms** | `240.97 MiB` (`+4.51 MiB` vs demo) | `2.06 ms` (`2,060 us`) | `87 / 155 / 191` |
| Kubernetes `List` (`1,000` pods, local HTTP) | **211.91 ms** | `247.32 MiB` (`+10.59 MiB` vs demo) | `2.01 ms` (`2,014 us`) | `93 / 180 / 0` |
| Kubernetes `Topology` (`1,000` pods, local HTTP) | **224.99 ms** | `245.39 MiB` (`+8.93 MiB` vs demo) | `2.08 ms` (`2,080 us`) | `87 / 155 / 104` |
| Kubernetes `List` (`2,500` pods, local HTTP) | **244.07 ms** | `268.09 MiB` (`+31.36 MiB` vs demo) | `2.06 ms` (`2,059 us`) | `93 / 180 / 0` |
| Kubernetes `Topology` (`2,500` pods, local HTTP) | **273.00 ms** | `275.05 MiB` (`+38.59 MiB` vs demo) | `2.08 ms` (`2,081 us`) | `87 / 155 / 56` |

*Fine print:* Headless WSL2 runs under Mesa `lavapipe` CPU software Vulkan with a baseline process RSS of ~`236 MiB`; scaling from `5` demo pods to `500`, `1,000`, and `2,500` HTTP pods adds `+4.51 MiB`, `+8.93 MiB`, and `+38.59 MiB` in Topology view. First-frame GPU submit (~`2.0 ms`) measures the GPU command-buffer submission stage only, not interactive frame rate or sustained FPS. At high cluster scales, the viewport renders a visible scoped subset (topology strokes change from `191` to `56` depending on viewport layout and selected scope).

### Same-Host Linux Desktop GUI & Verified Live PTY TUI Comparison (`Ubuntu 24.04` WSLg)

Measured on the exact same `Ubuntu 24.04` WSL2 + WSLg host (`DISPLAY=:0`, `WAYLAND_DISPLAY=wayland-0`) with a live Docker Compose stack and a live `kind v1.37.0` cluster running. Desktop GUI memory uses Linux kernel `/proc/<pid>/smaps_rollup` **PSS (Proportional Set Size)** summed across the full process tree so shared Electron mappings are not double-counted.

| Desktop GUI Workstation (`Linux x86_64`) | `.tar.gz` Download | Extracted Files | Live Processes | Live Tree PSS | Summed RSS | Open FDs | 10s Idle CPU |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Harpoon `v0.2.0` (Docker UI)** | **5.98 MiB** (`1.00x`) | **14.15 MiB** (`1.00x`) | **1** | **170.11 MiB** | `181.15 MiB` | **14** | `0.30%` (`30 ms`) |
| **Harpoon `v0.2.0` (K8s UI + managed proxy)** | **5.98 MiB** (`1.00x`) | **14.15 MiB** (`1.00x`) | **2** (`harpoon` + `kubectl`) | **215.90 MiB** (`168.50` + `47.39`) | `226.51 MiB` | **24** | `0.30%` (`30 ms`) |
| **CNCF Headlamp `v0.47.0`** (K8s Electron GUI) | `156.84 MiB` (**26.21x**) | `441.09 MiB` (**31.18x**) | `7` | `470.17 MiB` (**2.18x** vs Harpoon K8s) | `764.47 MiB` | `294` | `0.50%` (`50 ms`) |
| **Podman Desktop `v1.31.0`** (Container + K8s Electron GUI) | `156.04 MiB` (**26.07x**) | `448.41 MiB` (**31.70x**) | `6` | `897.96 MiB` (**5.28x** vs Harpoon Docker) | `1,193.93 MiB` | `236` | `0.90%` (`90 ms`) |

*Live GUI fine print:* Extracted sizes are summed file bytes excluding external system libraries and runtime data. Live WSLg memory rows are single-run (`N = 1`) process-tree snapshots taken after settling (`5 s` Harpoon Docker, `6 s` Harpoon K8s, `12 s` Electron apps) followed by `10 s` of inactivity; process survival was verified rather than automated active-screen inspection. Harpoon rendered via Mesa `lavapipe` software Vulkan on WSLg; Headlamp and Podman Desktop launched with `--no-sandbox`, fresh `--user-data-dir`, and three stock-missing Electron shared libraries (`libnspr4`, `libnss3`, `libasound2t64`) unpacked in `/tmp`. Idle CPU percentages are of one logical core and small (`30-90 ms`) differences are descriptive only.

#### Verified Live PTY TUI Reference (`N = 3` runs each, controlling TTY)

| Terminal UI (`Linux x86_64`) | Binary Size | Launch to First Workload Name (`p50`) | Settled PSS (`p50`) | 10s Idle CPU (`p50`) |
|---|---:|---:|---:|---:|
| **`lazydocker` `0.25.2`** (live Docker Compose, `3/3` matched `bad-api`) | `12.26 MiB` | `149.61 ms` | `21.60 MiB` | `0.88%` (`90 ms` / `10.2 s`) |
| **`k9s` `v0.60.0`** (`--readonly --splashless`, live `kind`, `3/3` matched `crash-pod`) | `132.93 MiB` | `562.16 ms` | `108.07 MiB` | `0.10%` (`10 ms` / `10.1 s`) |

*Fine print:* PTY populated latency measures process spawn to first occurrence of the expected workload name in ANSI-stripped PTY output (not full terminal framebuffer reconstruction) and is reported as a separate TUI workload category rather than a direct speedup against Harpoon's headless PNG render.

---

## 6. Live Runtime ABBA Receipts (Real Docker Engine & Real `kind` Kubernetes)

### Local Live `kind` (`v1.37.0`) Cluster ABBA (`Ryzen 7 9800X3D`, WSL2)

Comparing three Harpoon Kubernetes operating modes against official `kubectl v1.38.0` on a live namespace containing a 2-replica Deployment, healthy Service, broken Service selector, and CrashLooping pod with previous crash logs and 2 seeded env secrets:

| Live `kind` Workload | Harpoon | `kubectl v1.38.0` | Comparison & Disclosure |
|---|---:|---:|---|
| **Matched pod list (warm proxy, `N=30`)** `--json ps` vs `get pods -o json` | **4.20 ms**, `8.39 MiB`, `2,353 B` | `30.29 ms`, `47.13 MiB`, `33,021 B` | **7.21x faster**, `-92.9%` bytes (excludes pre-started proxy `45.06 MiB` idle snapshot) |
| **Triage (warm proxy, `N=30`)** `explain` vs `get pods,svc,deploy,events -o json` + `logs --previous` | **21.73 ms**, `9.20 MiB`, `3,010 B` | `74.41 ms`, `48.00 MiB`, `66,979 B` | **3.42x faster** (`34.9%` faster than pre-optimization `main` at `33.36 ms`), **-95.5% bytes**, `0` seeded secrets exposed |
| **Triage (cold auto-managed proxy, `N=20`)** boots + tears down `kubectl proxy` per shot | **78.75 ms**, `3,010 B` | `72.82 ms`, `66,979 B` | `8.1%` slower wall time on single cold shot due to proxy spawn; **-95.5% bytes** and structured root-cause bundle (`0` seeded secrets) |
| **Persistent MCP (auto-managed proxy, `N=30` steady)** | **18.81 ms** `explain`, **11.30 ms** `diagnose` (`67.10 ms` 1st call incl. proxy boot) | `74.41 ms` (`2`-call CLI triage) | **3.96x faster** steady-state `explain`; full process-tree summed RSS snapshot: `59.62 MiB` (`10.36 MiB` Harpoon + `49.26 MiB` managed `kubectl proxy`) |

### Local Live Docker Desktop WSL2 & GitHub Actions Native Linux Docker Receipts

- **Local Docker Desktop WSL2 (`29.10.2`, `N = 30` paired, matched `-a` flags with verified identical container IDs across 5 containers):** `harpoon ps -a` **`35.90 ms`** (`8.55 MiB` RSS, `605 B`) vs `docker ps -a` `52.98 ms` (`29.15 MiB` RSS, `956 B`) -> **1.48x faster** (paired `p2.5-p97.5` `1.29x-1.70x`), **3.41x less RAM**, `-36.7%` bytes. (Docker Desktop WSL2 runs through a Windows-to-WSL2 socket proxy and exhibits higher per-call baseline latency than native Linux `dockerd`.)
- **GitHub Actions Native Linux Docker (`ubuntu-24.04`, `main @ 8babff1`, `scripts/integration-docker.sh`, `N = 6` per side):** Docker triage (`harpoon --json explain` vs `docker inspect` + `logs`): **`4.65 ms`** (`9.01 MiB` RSS, `2,940 B`) vs `30.72 ms` (`26.31 MiB` RSS, `19,612 B`) -> **6.61x faster**, `2.92x` less RAM, `-85.0%` payload (`0` seeded secrets exposed).
- **GitHub Actions Native Linux `kind` (`ubuntu-24.04`, `main @ 8babff1`, `scripts/integration-kind.sh`, pre-started proxy, `N = 6` per side):** `33.78 ms` (`9.52 MiB` RSS, `2,562 B`) vs `kubectl` `121.01 ms` (`45.79 MiB` RSS, `48,069 B`) -> **3.58x faster**, `-94.7%` payload (`0` seeded secrets exposed).
