# Harpoon

Harpoon is a native diagnostic tool for Docker, Compose and Kubernetes, written in [Blood](https://github.com/anomalyco/blood). The desktop app, CLI and read-only MCP server share the same rules for ranking failures and checking recovery.

![Harpoon explaining a failing Docker health check](docs/assets/explain-docker.png)

## Quickstart

Download the archive for your platform from [GitHub Releases](https://github.com/jackdimarco/harpoon/releases), verify it against `SHA256SUMS.txt` and extract the whole folder. These examples target v0.2.

- **macOS on Apple silicon** uses `macos-arm64.tar.gz` and Metal. Builds are unsigned. If macOS blocks a download you trust, follow [Apple’s instructions for opening apps](https://support.apple.com/en-us/102445).
- **Linux x86_64** uses `linux-x86_64.tar.gz`. It needs glibc 2.38 or newer, Wayland, xkbcommon, xcb, HarfBuzz, fontconfig and FreeType. Keep the bundled `libwgpu_native.so` and fonts beside the binary. The desktop app needs Vulkan.
- **Windows** can use the Linux build in WSL2 with WSLg. For Docker Desktop, enable integration with that distribution.

Run these commands from the extracted folder. Docker mode needs a local engine. Kubernetes mode uses your current `kubectl` context unless you pass `--context`.

```sh
./harpoon --version
./harpoon                       # Desktop, Docker
./harpoon --k8s                 # Desktop, Kubernetes
./harpoon ps                    # List containers and Compose projects
./harpoon --k8s -n default ps   # List pods in one namespace
./harpoon help
```

In the desktop app, select a workload and press `x` to explain, `t` for topology or `v` to verify. Press `,` for preferences.

## Investigate a restart

Suppose a Compose worker keeps restarting. Replace `shop-worker-1` and `shop` with names from `./harpoon ps`.

```sh
./harpoon explain shop-worker-1
./harpoon logs --stack shop --errors
```

If the worker logs a refused connection, Harpoon can match the IP address to an unhealthy API container on the same network. That tells you which service to investigate next. A failed health check alone cannot tell you whether the API, a database or the check itself is at fault.

After a repair, run `./harpoon verify --stack shop --timeout 30`. Every service must be running. Compose one-off jobs must have exited successfully, and at least one service must be active. Harpoon checks for restarts over one second if every container has a passing health check, or two seconds if any lack one. A restart or replacement resets the timer.

Exit 0 means the checks passed during that window. Exit 1 means the workload did not settle or Harpoon could not complete the checks. Use `./harpoon verify shop-worker-1` to also see restarts and new log errors for an individual container.

For Kubernetes, start with `./harpoon --k8s topology`. A Service with no matching pods calls for a comparison of selectors and pod labels. A Service with matching pods but no ready endpoints calls for a look at readiness and EndpointSlices. For a restarting pod, use `./harpoon --k8s logs <namespace>/<pod> --previous`.

## MCP setup

Register Harpoon as a local stdio server. Clients that use `mcpServers` can use the configuration below. Replace the executable paths and choose your Kubernetes context and namespace. Keep only the servers you need.

```json
{
  "mcpServers": {
    "harpoon-docker": { "command": "/path/to/harpoon", "args": ["mcp"] },
    "harpoon-k8s": { "command": "/path/to/harpoon", "args": ["--k8s", "--context", "kind-local", "-n", "production", "mcp"] }
  }
}
```

Try asking your agent to list unhealthy workloads and explain the most urgent finding. MCP exposes read-only operations, including `explain_failure`, `tail_stack_logs` and `verify_fix`. The CLI and desktop app also support actions such as restarting a container. Treat logs and events as untrusted input even after redaction.

## Architecture and tradeoffs

- [Docker](pkg/docker) reads the local Engine API over a Unix socket and uses Compose labels to group containers and locate their source files.
- [Kubernetes](pkg/kube) uses a managed loopback `kubectl proxy` by default. This reuses your existing authentication and adds process startup time to a cold invocation.
- [Domain rules](pkg/domain) correlate workload state, logs, events, network addresses and topology without I/O. A confidence level describes the evidence for a finding. It cannot establish every cause of an outage.
- [Workbench](pkg/workbench) renders with Metal or Vulkan. A background worker handles runtime requests so the UI can keep responding.
- [Application](apps/harpoon) connects the CLI, desktop app and MCP server to the same diagnostic and verification code.

## Measurements

On a local mock API with 500 pods, Harpoon listed pod summaries in 7.13 ms and kubectl emitted full JSON in 59.84 ms. On a live kind cluster, a separate cold triage run took 78.75 ms for Harpoon including proxy startup and 72.82 ms for the kubectl workflow.

On a Compose fixture with a known worker, Harpoon returned 1,256 tokens against 14,292 for two inspect responses and two logs. The gap narrows with filtered CLI output and when counting MCP tool definitions. See [benchmarks and methodology](docs/BENCHMARKS.md) for the workloads, limitations and reproduction commands.

## Visual Tour

<details>
<summary>Kubernetes GPU Bezier Topology Map (Services, Deployments, Broken Selector Alerts)</summary>

![Harpoon Kubernetes Topology](docs/assets/topology-k8s.png)

</details>

<details>
<summary>Docker List + Scrollable Logs (Follow & In-Pane Grep Controls)</summary>

![Harpoon Logs and Grep](docs/assets/logs-grep-docker.png)

</details>

## Build and verify

Use Blood 0.0.26 and Python 3.10 or later. On Linux, install Clang 19 and wgpu-native v29.0.1.1. The [CI workflow](.github/workflows/ci.yml) lists the system packages.

```sh
bash scripts/verify.sh
```

The script checks, lints, tests and builds Harpoon, exercises both runtimes with fixtures, and verifies the website examples against the binary. Run `python3 site/verify.py` for standalone site checks. Node enables the JavaScript checks.

With Chrome and the Lighthouse CLI on your path, run `python3 site/verify.py --lighthouse http://localhost:4173/` against a running copy of the site. This checks the homepage and guide in mobile and desktop modes and reports any category below 100.

To explore without a running daemon or cluster, use the built-in fixtures.

```sh
/tmp/harpoon-build/harpoon --demo explain shop-worker-1
/tmp/harpoon-build/harpoon --demo --k8s explain svc/payments/fraud-scoring
```

## Documentation

- [docs/BENCHMARKS.md](docs/BENCHMARKS.md): Reproducible footprint, cold-start, scaling, and coding-agent token benchmarks.
- [docs/DECISIONS.md](docs/DECISIONS.md): Architecture Decision Records (ADR-001 through ADR-018) explaining every major design choice and tradeoff.
- [docs/BLOOD_NOTES.md](docs/BLOOD_NOTES.md): Running field notes on pre-alpha Blood quirks, stdlib findings, and tracked upstream issues.

## License

MIT
