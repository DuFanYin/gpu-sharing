## Record

S3 (0.70/0.20/0.05) + final Talker admission (ELASTIC_MODE=trace: the same controller code as v10, only without lending / returning). Review comment W1: the old baseline r6 used the old admission rule, "max over the last 32". vLLM-Omni `d64649c41`, same load as v10 (a48 a64 b32 b48 t32 t64 m64).

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  48/48          0/0            98.2    92.5    95.5    98.2
   a64    a  64/64          0/0           136.8   110.8   118.4   136.7
   b32    b  32/32          0/0            36.5    22.4    35.5    36.5
   b48    b  48/48          0/0            54.1    31.9    51.7    54.1
   t32    t  32/32          0/0            76.2    42.3    70.4    76.2
   t64    t  64/64          0/0           152.7    77.5   141.4   152.7
   m64    a  32/32          0/0           107.3   101.3   105.1   107.3
   m64    b  32/32          0/0           107.3    37.2    61.0    63.2
```

0 errors.
