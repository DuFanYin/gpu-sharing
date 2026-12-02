"""Drive CUDA process checkpoint from outside the target process.

Usage: cudackpt.py <lock|checkpoint|restore|unlock|state|suspend|resume> <pid>
`suspend` is lock + checkpoint, `resume` is restore + unlock. Prints the elapsed
seconds of the action, or the state name.
"""
import ctypes
import sys
import time

cuda = ctypes.CDLL("libcuda.so.1")
STATES = {0: "running", 1: "locked", 2: "checkpointed", 3: "failed"}


def check(name: str, res: int) -> None:
    if res != 0:
        msg = ctypes.c_char_p()
        cuda.cuGetErrorString(res, ctypes.byref(msg))
        sys.exit(f"{name} failed: {res} {msg.value.decode() if msg.value else ''}")


def call(name: str, pid: int) -> None:
    check(name, getattr(cuda, name)(ctypes.c_int(pid), None))


ACTIONS = {
    "lock": ["cuCheckpointProcessLock"],
    "checkpoint": ["cuCheckpointProcessCheckpoint"],
    "restore": ["cuCheckpointProcessRestore"],
    "unlock": ["cuCheckpointProcessUnlock"],
    "suspend": ["cuCheckpointProcessLock", "cuCheckpointProcessCheckpoint"],
    "resume": ["cuCheckpointProcessRestore", "cuCheckpointProcessUnlock"],
}

action, pid = sys.argv[1], int(sys.argv[2])
check("cuInit", cuda.cuInit(0))
if action == "state":
    state = ctypes.c_int()
    check("cuCheckpointProcessGetState", cuda.cuCheckpointProcessGetState(ctypes.c_int(pid), ctypes.byref(state)))
    print(STATES.get(state.value, state.value))
else:
    t0 = time.perf_counter()
    for name in ACTIONS[action]:
        call(name, pid)
    print(f"{time.perf_counter() - t0:.3f}")
