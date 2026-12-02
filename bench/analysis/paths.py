"""Path conventions for this project (shared by the analysis scripts).

- The repo root is found with git, not by counting directory levels;
- raw run output lives in local/runs/<run ID>/ (written by tools/record, not committed); other local data (nsys-cache/) lives in local/;
- a run directory can be given as a path or as just a run ID.
"""
import subprocess
from pathlib import Path

_here = Path(__file__).resolve().parent
ROOT = Path(subprocess.check_output(["git", "-C", str(_here), "rev-parse", "--show-toplevel"], text=True).strip())
LOCAL = ROOT / "local"
RUNS = LOCAL / "runs"


def run_dir(arg):
    """Use the path if one is given; otherwise treat it as a run ID and look under local/runs/."""
    p = Path(arg)
    return p if p.exists() else RUNS / arg
