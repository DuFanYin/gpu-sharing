Never got to two engines. The daemon panicked right after start: `daemon.rs:142: all branches are disabled and there is no else branch`. Engine A's shim reported `Failed to connect to Nixie daemon: Connection refused`, and A exited.

`/tmp/nixie.sock` was left over from the 112634 run (modified at 11:25). In the code, `handle_processes` binds with `UnixListenerGuard::new(/tmp/nixie.sock)?` and returns Err on failure, and nobody receives that task's result. The channel it holds closes with it, both branches of the `select!` that maintains the process table become disabled, and so it panics.
