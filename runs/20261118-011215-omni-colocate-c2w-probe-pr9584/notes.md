# Same as above, with bench/omni/deploy/qwen3-omni-pr9584.yaml added (codec_graph_batch_sizes [2, 4], 25 graphs, GPU 2)

Private pool 4480 MiB / 125 segments (38 MiB in use); empty_cache does nothing (with this config main already calls empty_cache after warmup); dropping the graphs returns 4.38 GiB; after re-capturing the 25 graphs (0.42 s), 1510 MiB / 24 segments. Same behavior as the default config.
