# nixie: transparent GPU swapping layer (Nixie fork)

A fork of [XOR-op/Nixie](https://github.com/XOR-op/Nixie) (OSDI '26, Apache 2.0) at `eebf583` on its `main`. Since 2026-11-04 it no longer tracks upstream and has no `upstream` remote; to see newer upstream changes, compare XOR-op/Nixie against the commits after `eebf583`. The binary is still called `nixie`.

It is used by [report/1-taking-turns.md](../../report/1-taking-turns.md) and the `00`–`19` bench scripts in `bench/scripts/`.

## Files

- `Cargo.toml`, `Cargo.lock`: the workspace.
- `src/common/`: protocol and shared-memory buffers used by both the daemon and the sidecar (crate `nixie_common`).
- `src/daemon/`: the daemon and the `nixie` command line (crate `nixie`).
- `src/sidecar/`: the shim injected into applications through `LD_PRELOAD` (crate `nixiesidecar`, builds `libnixiesidecar.so`; `build.rs` finds CUDA based on the selected feature).
- `docs/upstream-README.md`: the original upstream README; `docs/cli.md`: CLI notes.
- `assets/nixie.svg`: the upstream logo.

## Changes from upstream

None of these has been sent upstream.

- **`nixie run` starts the application with `exec`**, so signals reach the application directly. Upstream used spawn + wait: when `nixie run` was killed, the child became an orphan and kept holding GPU memory (`src/daemon/src/main.rs`).
- **Daemon lifecycle**: SIGTERM is handled the same as SIGINT (the socket is removed); the application socket is bound before the accept task starts, and a bind failure ends the daemon right away instead of showing up later as "all branches are disabled"; a stale socket nobody listens on is removed, and the daemon refuses to start if a live daemon exists; the exit code is 1 on error (`src/daemon/src/runtime/daemon.rs`).
- **Global memory pool `--pool`**: all managed processes together use at most this much on each GPU; the rest is left for others. At startup, "free − pool" is recorded as memory to keep free; each process's limit is set to the pool; free memory in the migration plan has this amount subtracted; and the sidecar treats "would exceed the pool" as OOM, so the daemon swaps out others first. Protocol change: `HandshakeResponse.keep_free_sizes`. The changes are in the daemon's `config.rs`, `main.rs`, `runtime/mod.rs`, `migration_plan.rs`, `daemon_server.rs`; in `common/src/lib.rs`; and in the sidecar's `init.rs`, `comm/controller.rs`, `memory/mod.rs`.
- **When a migration is impossible, the requester is resumed anyway**: when `realtime_migrate_task` returns `None` for a memory request, the process is still scheduled back, and its allocation retry succeeds or fails on its own (or succeeds without the anti-fragmentation headroom). It no longer hangs forever (`src/daemon/src/runtime/schedule/scheduler.rs`).

Two places where upstream docs and code disagree (not changed): `--shmem` / `--hostmem` must be a multiple of `MAX_ALLOCATION_SIZE` (128 MiB), not 2 MiB as the docs say, and this is an assert that panics if not met; the default feature `cuda-system` calls `nvcc --version` at build time. Also, the sidecar does not intercept the driver-level `cuLaunchKernel` (which Triton kernels use).

## Build

From this directory. The command below does not need nvcc (on our machine CUDA 13.0 is installed in `/usr/local/cuda`, which is not on the default PATH; to use the default features, first add `/usr/local/cuda/bin` to PATH):

```bash
cargo build --release --workspace --no-default-features \
  --features nixie/cuda-13,nixiesidecar/cuda-13,nixie_common/cuda-13
```

The output goes to `target/release/` (not committed).

## Status (2026-12-01)

Paused; used only for the first two phases of this research (sleep / wake and transparent swapping). `target/` has been deleted; rebuild with the command above when needed.
