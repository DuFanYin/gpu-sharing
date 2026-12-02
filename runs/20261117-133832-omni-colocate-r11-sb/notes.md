## Record

S3 (0.70/0.20/0.05) + final Talker admission (ELASTIC_MODE=trace: the same controller code as v10, only without lending / returning). Review comment W1: the old baseline r6 used the old admission rule, "max over the last 32". vLLM-Omni `d64649c41`, same load as v10 (a48 a64 b32 b48 t32 t64 m64).

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  48/48          0/0            95.9    90.9    93.2    95.9
   a64    a  64/64          0/0           134.1   109.0   113.7   134.1
   b32    b  32/32          0/0            36.4    22.4    35.7    36.4
   b48    b  48/48          0/0            54.1    31.7    52.0    54.1
   t32    t  32/32          0/0            75.6    41.7    69.8    75.6
   t64    t  64/64          0/0           151.9    77.1   140.4   151.9
   m64    a  32/32          0/0           110.2   104.6   107.1   110.2
   m64    b  32/32          0/0           110.2    33.5    62.0    64.0
```

0 errors.
