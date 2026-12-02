## Record

Strongest static attempt 1: Code2Wav eager (deploy qwen3-omni-pr9584-c2w-eager.yaml), with the savings given to the Thinker: 0.74/0.20/0.05 + final admission. vLLM-Omni `d64649c41`, same load as v10 (a48 a64 b32 b48 t32 t64 m64).

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  48/48          0/0            90.6    86.8    88.9    90.6
   a64    a  64/64          0/0           139.3   107.3   112.0   139.3
   b32    b   0/32          0/32            4.0 
   b48    b   0/48          0/48            0.4 
   t32    t   0/32          0/32            0.2 
   t64    t   0/64          0/64            0.5 
   m64    a   0/32          0/32            0.5 
   m64    b   0/32          0/32            0.5 
```

240 errors; service log: OutOfMemoryError: CUDA out of memory. Tried to allocate 206.00 MiB (whole-card OOM in the first b burst after the a bursts; everything failed after that).
