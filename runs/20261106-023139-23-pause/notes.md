Second version: every process has a hard timeout. In every cell the processes hung at exit and were killed by the hard timeout (exit 137), for the same reason as 020352 (rmctl deadlock at exit;
even neighbors that received no command hung). The data was fully written before exit and is usable: stop / cont (GPFIFO_SCHEDULE) return success but have no effect;
preempt works (swaps out in about 210 µs); changing the time slice at run time takes effect immediately; all check results correct.
p2-kill-stopped: kill -9 hit the timeout wrapper, so spin was orphaned and left on GPU 3, which made chain8's "machine not clean" check fail and stop the chain;
afterwards we sent kill -9 to that spin by hand (its TSG in the stopped state); it exited within 1 s and its memory was reclaimed. The perm cell never ran.

The raw local artifacts were deleted by mistake during the 12-01 cleanup; only this committed record is left.
