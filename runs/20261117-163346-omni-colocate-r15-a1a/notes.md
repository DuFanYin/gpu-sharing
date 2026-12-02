## Record

Experiment A for the second-round review (a stronger static baseline), first attempt: S3 (0.70/0.20/0.05) + final admission + `ELASTIC_GRAPH_RECAPTURE_AT_START=1` (Code2Wav drops its graphs after startup and captures once more) + `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` for the whole container. vLLM-Omni `d64649c41`.

**Startup failed**: Code2Wav hit a whole-card OOM while warming up 25 CUDA graphs in `load_model` (`expandable_segments: memory mapping failed with OOM ... free: 2490368`); the Orchestrator failed to initialize and no requests were sent. In memtrace, Code2Wav had 10.06 GiB reserved before the failure (without expandable_segments, at most about 5.6 GiB over a whole run): under expandable_segments each graph private pool maps its own segments and takes more. The Thinker / Talker KV sizes were as usual (2.69 / 10.63 GiB).

Finding: expandable_segments is not a stronger static config for this pipeline; from r15-a1b on, experiment A uses only the re-capture after startup.
