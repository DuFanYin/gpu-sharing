Started via `nixie run -d 0`, daemon `--device-limit g:12g`. Output same as 00, 32 tokens in 66.7 ms. init 15.30 s (compile 0.09 s), CUDA graph capture 2 s / 2 s, memory 0.06 / 0.06 GiB; KV cache 4.65 GiB. The daemon log shows the EngineCore process (4022672) repeatedly "requests scheduling / becomes idle".

After cleanup, `vllm serve` (4021452) and EngineCore were still running and held 7.8 GB; killed by hand. `/tmp/nixie-ctl.sock` was left behind and has been deleted. `/tmp/nixie.sock` was missed at the time and was also left behind.
