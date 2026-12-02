The first lifecycle test after three fixes on the `ours` branch (see nixie.diff). The test itself was wrong: `--shmem 64m` is not a multiple of `MAX_ALLOCATION_SIZE` (128 MiB), so both daemons panic at the assert in `shm_buffer.rs:99`, and items 1, 2 and 4 mean nothing. The CLI docs say a multiple of 2 MiB, which does not match the code.

Item 3 is valid: the pid of `nixie run sleep 300` is sleep itself; it exits on SIGTERM and leaves nothing behind.
