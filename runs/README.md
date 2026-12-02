# Run records

Every experiment in this repository was run through `tools/record`, and every run left a record here, in a directory named by its run ID: the date and time it started, the script, and an optional label, for example `20261105-133032-20-colocation-light-split-r1`. The report cites runs by the first part of that name (`20261105-133032`), or by a range of IDs (`20261105-133032` … `20261105-161300`) when a number comes from a whole matrix. Runs started in parallel at the same second share an ID and differ by their label.

[`INDEX.md`](INDEX.md) lists every run with its script, its label, the chapters of the report that cite it (directly or through a range), and the first line of its notes. It is generated: `python3 tools/runs-index.py` rebuilds it, and `python3 tools/runs-index.py --check` fails if the report cites a run that is not here. Runs that no chapter cites are mostly smoke tests, debugging runs and runs that a later run superseded; their notes say which.

## What a record contains

`tools/record` writes two copies of every run: the raw output, which stayed on the machines, and the small record kept here.

| File | What it is |
|---|---|
| `meta.txt` | the command, the environment variables that shape the run, the start and end time, the vLLM and torch versions, each GPU's name, driver and memory in use at the start, and the exit status. Its `repo:` line is a commit of the private lab repository the run was made from, not of this repository |
| `notes.md` | what the run was for and what it showed, written right after it. Matrix cells usually have no notes of their own; the matrix's summary describes them |
| other files | the small results that [`KEEP`](KEEP) names: per-burst tables (`burst-req.txt`, `bursts.txt`), benchmark output (`bench-e0.json`, `bench-e1.json`), summaries and event logs |

[`_summaries/`](_summaries/) holds the two summaries of the co-location matrix that chapter 2 cites.

The raw output of each run (console logs, GPU samples, nsys timelines, per-request logs, about 1.5 GB in all) is not published. A record's notes and result files carry its headline numbers; numbers read from traces, such as nsys timelines and GPM or `nvidia-smi` samples, are summarized in the notes, but the traces themselves are not here.

## What changed from the records as written

The records were kept in a private lab repository while the experiments ran. Before publishing them we made the following changes, and no others:

- **Notes were translated into English**, keeping every number, run ID and configuration value as written.
- **Private paths and host names were replaced.** Paths inside this repository became repository-relative paths; other paths became `<lab>`, `<src>` or `<work>`; host names became `<ssh-host>`.
- **Each run's console output (`output.txt`) was left out.** Its results are summarized in the run's notes and result files; the rest of it was engine startup logs and progress lines.
- **Empty notes were removed** (180 matrix cells had empty `notes.md` files).
- **Copies of code saved with runs were removed where the code is in the repository anyway.** Elastic-memory runs saved a copy of the controller with each run; each run's notes name the strategy version it used (v1–v10), and the final version is [`bench/scripts/lib/elastic_omni/`](../bench/scripts/lib/elastic_omni/). Runs in chapter 1 saved the Nixie fork's uncommitted changes as `src.diff`; those changes are now part of [`third_party/nixie/`](../third_party/nixie/).
