## Record

Strongest static attempt 2: Code2Wav eager, Thinker 0.72/0.20/0.05 + final admission (set from r11-x's measurement that eager saves only about 2 GiB). vLLM-Omni `d64649c41`, same load as v10 (a48 a64 b32 b48 t32 t64 m64).

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  48/48          0/0            92.1    86.9    90.0    92.1
   a64    a  64/64          0/0           134.8   106.2   109.4   134.8
   b32    b   5/32          0/27           16.2     7.6     8.2     8.2
   b48    b   0/48          0/48            0.3 
   t32    t   0/32          0/32            0.2 
   t64    t   0/64          0/64            0.4 
   m64    a   0/32          0/32            0.5 
   m64    b   0/32          0/32            0.5 
```

235 errors; service log: OutOfMemoryError: CUDA out of memory. Tried to allocate 174.00 MiB (whole-card OOM in the first b burst after the a bursts; everything failed after that).
