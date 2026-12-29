# Blood Field Notes

A running log of compiler quirks, standard library gaps, and package ergonomics encountered while building **Harpoon** on Blood.

Items with clean, reproducible minimal cases are candidates for upstream issues on [`anomalyco/blood`](https://github.com/anomalyco/blood/issues) (note: `anomalyco/blood` welcomes issues and bug reports, does not accept external PRs, and routes memory-safety/crypto/compiler-crash bugs to private GitHub Security Advisories).

## Active Findings

| # | Blood Version | Area | Summary | Workaround in Harpoon | Upstream Status |
|---|---|---|---|---|---|
| 1 | `0.0.26` | `std.sys` | No native Windows Named Pipe client (`\\.\pipe\docker_engine`); `std.sys.Unix` returns `ENOSYS` on Windows. | Isolate transport behind `service DockerTransport`; use `std.sys.Unix` on Linux/WSL2/macOS first, add a thin Win32 Named Pipe adapter later. | Tracking |
| 2 | `0.0.26` | `pkg/http` | `http.HttpStream.open_fd` works cleanly over `std.sys.Unix.connect` with `provide { http.TlsNone }`, zero C FFI needed. | Used directly in `docker.Transport.UnixSocket`. | Resolved (works cleanly) |
| 3 | `0.0.26` | `pkg/ui` (Linux) | `linux/shaders_wgsl.h` uses C23 `#embed` (requires Clang 19+, fails on Ubuntu 24.04 default `clang-18`). Also `BLOOD_CC` wrapper must pass `-v` through without `-Wl,-rpath` or Blood disables compiler caches. | Install `clang-19` / `lld-19` and handle `-v` cleanly in `scripts/wgpu-clang`. | Documented (potential upstream docs PR/issue) |
| 4 | `0.0.26` | `pkg/ui` (Linux text clipping) | Single-line runs with odd pixel `line_px` centered in pixel-aligned fixed-height rows snap downward `+0.5px` via `roundf()` onto the run's own half-open `pt.y < y1` clip edge (#5680 regression), dropping `_` completely at `12.0pt` and `14.0pt` in `DejaVuSansMono` at `2x` (`14.0pt` also overhangs `metrics.descender` by 1px). | Use `12.5pt` (`line_px = 30`, even) for monospace log/inspect text in `pkg/workbench/view.blood`. Once fixed in a Blood release, revert `log_txt` / `val_st` to `12.0pt` and remove the workaround comment. | Filed (Open): [anomalyco/blood#12244](https://github.com/anomalyco/blood/issues/12244) |
