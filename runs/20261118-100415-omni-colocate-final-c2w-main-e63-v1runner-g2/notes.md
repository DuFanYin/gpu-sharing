# main (e63fe7792 frozen snapshot) + Code2Wav with the V1 runner (g2)

Fails to start: graphs are captured at load, reserved 0.67 → 4.70 GiB; the V1 warmup dummy run needs 1.41 GiB with only 1.08 GiB left → torch.OutOfMemoryError. 3 out of 3 times on e63fe7792, exactly like the 3 runs on 0f9420c1c.
