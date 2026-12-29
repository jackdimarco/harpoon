# Blood Field Notes

A running log of compiler quirks, standard library gaps, and package ergonomics encountered while building **Harpoon** on Blood.

Items with clean, reproducible minimal cases are candidates for upstream issues on [`anomalyco/blood`](https://github.com/anomalyco/blood/issues) (note: `anomalyco/blood` welcomes issues and bug reports, does not accept external PRs, and routes memory-safety/crypto/compiler-crash bugs to private GitHub Security Advisories).

## Active Findings

| # | Blood Version | Area | Summary | Workaround in Harpoon | Upstream Status |
|---|---|---|---|---|---|
| 1 | `0.0.26` | `std.sys` | No native Windows Named Pipe client (`\\.\pipe\docker_engine`); `std.sys.Unix` returns `ENOSYS` on Windows. | Isolate transport behind `service DockerTransport`; use `std.sys.Unix` on Linux/WSL2/macOS first, add a thin Win32 Named Pipe adapter later. | Tracking |
| 2 | `0.0.26` | `pkg/http` | Verify ergonomic high-level HTTP/1.1 client over a raw Unix domain socket `std.os.Fd` (vs. `HttpStream.open_fd_with_cancel`). | Evaluate in `pkg/docker` and log exact API friction if any. | Investigating |
