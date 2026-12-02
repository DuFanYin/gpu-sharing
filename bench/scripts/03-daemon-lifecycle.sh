#!/usr/bin/env bash
# Lifecycle of the daemon and nixie run: stale sockets, double start, cleanup after SIGTERM, whether signals reach the application.
# No vLLM; only tiny buffers.
set -uo pipefail
source "$(dirname "$0")/lib/common.sh"
socks() { ls /tmp/nixie.sock /tmp/nixie-ctl.sock 2>&1 | sed 's/^/  /'; }
up() { for _ in $(seq 20); do [ -S /tmp/nixie.sock ] && [ -S /tmp/nixie-ctl.sock ] && return 0; sleep 0.5; done; return 1; }

if pgrep -x nixie >/dev/null; then echo "a nixie daemon is already running"; exit 1; fi
rm -f /tmp/nixie.sock /tmp/nixie-ctl.sock

echo "== 1. Stale socket: create a /tmp/nixie.sock with no listener, then start the daemon"
python3 -I -c 'import socket; s=socket.socket(socket.AF_UNIX); s.bind("/tmp/nixie.sock")'
socks
# Run setsid directly in the background so $! is the daemon itself (inside a shell function there would be an extra subshell).
setsid "$nixie" daemon --shmem 256m --hostmem 256m --device-limit g:1g > "$OUT/daemon-1.log" 2>&1 & p1=$!; groups+=($p1)
up && echo "  daemon ready" || echo "  daemon not ready"
kill -0 $p1 2>/dev/null && echo "  daemon alive" || echo "  daemon has exited"

echo "== 2. Double start: start a second one while the first is still running"
timeout 10 "$nixie" daemon --shmem 256m --hostmem 256m --device-limit g:1g > "$OUT/daemon-2.log" 2>&1
echo "  second one exit code $?"
kill -0 $p1 2>/dev/null && echo "  first one still alive" || echo "  first one has exited"

echo "== 3. Does nixie run exec: the application pid should equal the nixie run pid"
setsid "$nixie" run sleep 300 > "$OUT/run.log" 2>&1 & pr=$!; groups+=($pr)
sleep 1
echo "  program of pid $pr: $(ps -o comm= -p $pr)"
kill -TERM $pr; sleep 1
kill -0 $pr 2>/dev/null && echo "  still running after SIGTERM" || echo "  exited after SIGTERM"
pgrep -x sleep -a | grep -w 300 | sed 's/^/  leftover: /' || true

echo "== 4. Are the sockets removed after SIGTERM to the daemon"
echo "  program of daemon pid $p1: $(ps -o comm= -p $p1)"
kill -TERM $p1; sleep 2
kill -0 $p1 2>/dev/null && echo "  daemon still running" || echo "  daemon has exited"
socks
