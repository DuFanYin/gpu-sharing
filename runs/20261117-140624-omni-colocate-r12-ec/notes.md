## Record

Strongest static attempt 2: Code2Wav eager, Thinker 0.72/0.20/0.05 + final admission (set from r11-x's measurement that eager saves only about 2 GiB). vLLM-Omni `d64649c41`, same load as v10 (a48 a64 b32 b48 t32 t64 m64).

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  48/48          0/0            95.7    91.2    93.7    95.7
   a64    a  64/64          0/0           129.1   103.7   110.7   129.1
   b32    b  32/32          0/0            31.6    21.5    30.9    31.6
   b48    b  48/48          0/0            47.1    30.1    46.9    47.1
   t32    t  32/32          0/0            56.3    30.4    50.4    56.3
   t64    t  64/64          0/0           109.8    60.8   101.3   109.8
   m64    a  32/32          0/0           103.1    98.9   101.1   103.1
   m64    b  32/32          0/0           103.1    28.6    53.8    54.4
```

0 errors.
