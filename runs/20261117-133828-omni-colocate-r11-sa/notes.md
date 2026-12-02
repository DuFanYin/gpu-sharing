## Record

S3 (0.70/0.20/0.05) + final Talker admission (ELASTIC_MODE=trace: the same controller code as v10, only without lending / returning). Review comment W1: the old baseline r6 used the old admission rule, "max over the last 32". vLLM-Omni `d64649c41`, same load as v10 (a48 a64 b32 b48 t32 t64 m64).

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  48/48          0/0            90.1    83.5    87.4    90.1
   a64    a  64/64          0/0           116.0    90.4    99.4   116.0
   b32    b  32/32          0/0            36.2    22.2    35.0    36.2
   b48    b  48/48          0/0            54.6    31.8    52.1    54.6
   t32    t  32/32          0/0            75.2    41.7    69.5    75.2
   t64    t  64/64          0/0           150.3    76.4   139.3   150.3
   m64    a  32/32          0/0           104.8   100.8   103.3   104.8
   m64    b  32/32          0/0           104.8    37.1    61.2    63.0
```

0 errors.
