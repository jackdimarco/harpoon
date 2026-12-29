# Blood Field Notes

A running log of compiler quirks, standard library gaps, and package ergonomics encountered while building **Harpoon** on Blood.

Items with clean, reproducible minimal cases are candidates for upstream issues on [`anomalyco/blood`](https://github.com/anomalyco/blood/issues) (note: `anomalyco/blood` welcomes issues and bug reports, does not accept external PRs, and routes memory-safety/crypto/compiler-crash bugs to private GitHub Security Advisories).

## Active Findings

| # | Blood Version | Area | Summary | Workaround in Harpoon | Upstream Status |
|---|---|---|---|---|---|
| 1 | `0.0.26` | `std.sys` | No native Windows Named Pipe client (`\\.\pipe\docker_engine`); `std.sys.Unix` returns `ENOSYS` on Windows. | Isolate transport behind `service DockerTransport`; use `std.sys.Unix` on Linux/WSL2/macOS first, add a thin Win32 Named Pipe adapter later. | Tracking |
| 2 | `0.0.26` | `pkg/http` | `http.HttpStream.open_fd` works cleanly over `std.sys.Unix.connect` with `provide { http.TlsNone }`, zero C FFI needed. | Used directly in `docker.Transport.UnixSocket`. | Resolved (works cleanly) |
| 3 | `0.0.26` | `pkg/ui` (Linux) | `linux/shaders_wgsl.h` uses C23 `#embed` (requires Clang 19+, fails on Ubuntu 24.04 default `clang-18`). Also `BLOOD_CC` wrapper must pass `-v` through without `-Wl,-rpath` or Blood disables compiler caches. | Install `clang-19` / `lld-19` and handle `-v` cleanly in `scripts/wgpu-clang`. | Documented (potential upstream docs PR/issue) |
| 4 | `0.0.26` | `pkg/ui` (FreeType R8 atlas) | At `12.0pt` `ui.FACE_MONO` on Linux/Vulkan (`1280x820@2x`), underscore glyphs (`_`) clip out visually (`max_conns` renders as `max conns`, `memory_limit` renders as `memory limit`), while `11.0pt` and `12.5pt` render underscores cleanly. | Use `12.5pt` for monospace log/inspect text in `pkg/workbench/view.blood`. | Candidate upstream issue |
