## Record

Strongest static attempt 2: Code2Wav eager, Thinker 0.72/0.20/0.05 + final admission (set from r11-x's measurement that eager saves only about 2 GiB). vLLM-Omni `d64649c41`, same load as v10 (a48 a64 b32 b48 t32 t64 m64).

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  48/48          0/0            95.7    91.2    93.4    95.6
   a64    a  64/64          0/0           131.9   103.3   108.3   131.8
   b32    b  32/32          0/0            31.2    22.0    31.1    31.2
   b48    b  48/48          0/0            46.3    29.2    45.9    46.2
   t32    t  32/32          0/0            55.1    29.5    49.3    55.1
   t64    t  64/64          0/0           108.0    59.7    99.7   108.0
   m64    a  32/32          0/0            98.1    94.5    97.6    98.1
   m64    b  32/32          0/0            98.1    29.9    51.9    52.7
```

0 errors.
