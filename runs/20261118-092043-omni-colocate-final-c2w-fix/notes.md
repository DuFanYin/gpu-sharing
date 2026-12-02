# Final Code2Wav (capture in a hook + capture right after reload + capture while the NPU is still loading)

Code2Wav process 3058 MiB after startup, 4954 after 8 concurrent, 9118 after 32; whole-card peak 95676 MiB; latency same as main. Code: frozen snapshot; src-diff.txt in the local run directory (not kept in this repo) is the change mounted into the container. The final code after the 11-18 review.
