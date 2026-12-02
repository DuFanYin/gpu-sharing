# Clean main with only the --parallel-stage-init registration added (one add_argument line), parallel start

Fails to start: this time the Talker profiles first, KV 0.41 GiB < the 1.25 GiB needed; then the Thinker gets 0 GiB (No available memory). The order differs from the earlier run (Thinker 0 first, Talker 60.99). Code: frozen snapshot; src-diff.txt in the local run directory (not kept in this repo) is the change mounted into the container. The final code after the 11-18 review.
