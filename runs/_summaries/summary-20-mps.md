> Generated 2026-11-05 16:25: `python3 bench/analysis/summarize-20.py --since 20261105-133031` (no later runs existed yet). Runs used: main matrix `20261105-133032` … `20261105-161300`, 45 cells.

## light
| Engine | Placement | n | tok/s | TTFT p50 | TTFT p99 | TPOT p50 | TPOT p99 | ITL p99 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| e0 | split | 3 | 547 [546–548] | 80 [80–80] | 83 [82–83] | 7.07 [7.05–7.07] | 7.30 [7.29–7.31] | 7.5 [7.5–7.5] |
| e0 | shared | 3 | 255 [255–255] | 150 [143–162] | 182 [172–187] | 15.24 [15.17–15.28] | 15.62 [15.61–15.63] | 17.7 [17.6–17.8] |
| e0 | mps | 3 | 352 [352–352] | 91 [88–92] | 106 [99–111] | 11.08 [11.06–11.11] | 11.53 [11.52–11.55] | 17.7 [17.2–18.6] |
| e0 | mps50 | 3 | 323 [323–323] | 152 [150–154] | 165 [161–171] | 11.96 [11.96–11.97] | 12.44 [12.43–12.44] | 12.8 [12.7–12.9] |
| e0 | mpssm | 3 | 326 [326–326] | 142 [127–151] | 167 [160–170] | 11.87 [11.86–11.89] | 12.33 [12.32–12.33] | 12.8 [12.8–12.9] |
| e1 | split | 3 | 1040 [1040–1041] | 34 [34–34] | 38 [38–38] | 3.73 [3.72–3.73] | 3.80 [3.80–3.80] | 4.1 [4.1–4.1] |
| e1 | shared | 3 | 477 [477–478] | 74 [72–75] | 83 [82–84] | 8.14 [8.13–8.14] | 8.32 [8.31–8.32] | 9.9 [9.9–10.0] |
| e1 | mps | 3 | 515 [515–515] | 43 [40–46] | 92 [80–100] | 7.66 [7.66–7.66] | 7.89 [7.89–7.90] | 13.9 [13.8–14.0] |
| e1 | mps50 | 3 | 599 [599–599] | 61 [54–69] | 79 [77–81] | 6.49 [6.47–6.50] | 6.67 [6.66–6.67] | 7.0 [7.0–7.0] |
| e1 | mpssm | 3 | 602 [601–602] | 61 [55–67] | 79 [78–81] | 6.46 [6.46–6.47] | 6.65 [6.64–6.66] | 7.1 [7.0–7.2] |
- shared e0: vs split: throughput -53%, TPOT p50 ×2.16, TTFT p50 ×1.87
- shared e1: vs split: throughput -54%, TPOT p50 ×2.18, TTFT p50 ×2.17
- shared: sum of retained throughput ratios 0.93
- shared window (e0): SM MHz 2202.5, W 286.6, SM active % 68.2, occupancy % 7.1, DRAM BW % nan
- shared window (e1): SM MHz 2229.3, W 276.0, SM active % 65.2, occupancy % 6.8, DRAM BW % 52.3
- mps e0: vs split: throughput -36%, TPOT p50 ×1.57, TTFT p50 ×1.13
- mps e1: vs split: throughput -51%, TPOT p50 ×2.05, TTFT p50 ×1.27
- mps: sum of retained throughput ratios 1.14
- mps window (e0): SM MHz 1939.1, W 286.9, SM active % 83.2, occupancy % 9.5, DRAM BW % 65.4
- mps window (e1): SM MHz 1972.8, W 281.3, SM active % 81.1, occupancy % 9.3, DRAM BW % 64.1
- mps50 e0: vs split: throughput -41%, TPOT p50 ×1.69, TTFT p50 ×1.90
- mps50 e1: vs split: throughput -42%, TPOT p50 ×1.74, TTFT p50 ×1.79
- mps50: sum of retained throughput ratios 1.17
- mps50 window (e0): SM MHz 1961.9, W 288.0, SM active % 74.5, occupancy % 4.0, DRAM BW % 66.5
- mps50 window (e1): SM MHz 2013.2, W 278.7, SM active % 71.4, occupancy % 3.8, DRAM BW % 64.3
- mpssm e0: vs split: throughput -40%, TPOT p50 ×1.68, TTFT p50 ×1.77
- mpssm e1: vs split: throughput -42%, TPOT p50 ×1.73, TTFT p50 ×1.80
- mpssm: sum of retained throughput ratios 1.17
- mpssm window (e0): SM MHz 1952.5, W 286.5, SM active % 76.4, occupancy % 3.9, DRAM BW % 66.5
- mpssm window (e1): SM MHz 2006.3, W 276.3, SM active % 72.6, occupancy % 3.7, DRAM BW % 63.8

## saturated
| Engine | Placement | n | tok/s | TTFT p50 | TTFT p99 | TPOT p50 | TPOT p99 | ITL p99 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| e0 | split | 3 | 2752 [2749–2756] | 331 [300–391] | 537 [506–552] | 10.34 [10.29–10.39] | 11.66 [11.63–11.68] | 11.4 [11.3–11.6] |
| e0 | shared | 3 | 1275 [1273–1278] | 696 [638–732] | 1168 [1141–1198] | 21.91 [21.43–22.19] | 25.33 [25.28–25.35] | 24.0 [23.9–24.1] |
| e0 | mps | 3 | 1707 [1706–1709] | 412 [410–416] | 635 [586–723] | 17.20 [17.13–17.26] | 19.31 [19.30–19.33] | 57.3 [53.1–64.9] |
| e0 | mps50 | 3 | 1557 [1556–1558] | 854 [779–967] | 1189 [1164–1206] | 17.43 [17.35–17.53] | 20.86 [20.80–20.92] | 18.7 [18.5–19.0] |
| e0 | mpssm | 3 | 1569 [1568–1572] | 819 [725–866] | 1109 [1069–1174] | 17.26 [17.17–17.42] | 20.67 [20.65–20.70] | 19.1 [18.7–19.3] |
| e1 | split | 3 | 5264 [5260–5270] | 148 [131–164] | 224 [218–226] | 5.53 [5.49–5.57] | 6.04 [6.04–6.04] | 6.7 [6.7–6.8] |
| e1 | shared | 3 | 2400 [2398–2402] | 294 [284–315] | 413 [360–470] | 12.29 [12.22–12.34] | 13.39 [13.38–13.40] | 22.8 [15.0–26.8] |
| e1 | mps | 3 | 2243 [2242–2245] | 159 [135–195] | 336 [215–534] | 14.12 [14.04–14.17] | 14.84 [14.82–14.86] | 80.0 [77.6–81.7] |
| e1 | mps50 | 3 | 2729 [2726–2732] | 278 [261–294] | 388 [350–436] | 10.69 [10.53–10.78] | 11.98 [11.97–11.99] | 28.0 [27.0–28.7] |
| e1 | mpssm | 3 | 2738 [2732–2744] | 299 [291–312] | 402 [373–432] | 10.63 [10.58–10.67] | 11.88 [11.84–11.93] | 26.8 [25.1–28.5] |
- shared e0: vs split: throughput -54%, TPOT p50 ×2.12, TTFT p50 ×2.10
- shared e1: vs split: throughput -54%, TPOT p50 ×2.22, TTFT p50 ×1.99
- shared: sum of retained throughput ratios 0.92
- shared window (e0): SM MHz 1916.2, W 286.3, SM active % 71.9, occupancy % 7.5, DRAM BW % 50.5
- shared window (e1): SM MHz 1972.2, W 275.4, SM active % 68.1, occupancy % 7.1, DRAM BW % 48.4
- mps e0: vs split: throughput -38%, TPOT p50 ×1.66, TTFT p50 ×1.25
- mps e1: vs split: throughput -57%, TPOT p50 ×2.55, TTFT p50 ×1.08
- mps: sum of retained throughput ratios 1.05
- mps window (e0): SM MHz 1712.7, W 282.7, SM active % 86.3, occupancy % 10.5, DRAM BW % 55.4
- mps window (e1): SM MHz 1734.7, W 277.8, SM active % 84.3, occupancy % 10.2, DRAM BW % 54.3
- mps50 e0: vs split: throughput -43%, TPOT p50 ×1.68, TTFT p50 ×2.58
- mps50 e1: vs split: throughput -48%, TPOT p50 ×1.93, TTFT p50 ×1.88
- mps50: sum of retained throughput ratios 1.08
- mps50 window (e0): SM MHz 1628.4, W 283.9, SM active % 73.7, occupancy % 8.5, DRAM BW % 57.9
- mps50 window (e1): SM MHz 1679.8, W 273.3, SM active % 69.9, occupancy % 8.1, DRAM BW % 55.4
- mpssm e0: vs split: throughput -43%, TPOT p50 ×1.67, TTFT p50 ×2.47
- mpssm e1: vs split: throughput -48%, TPOT p50 ×1.92, TTFT p50 ×2.02
- mpssm: sum of retained throughput ratios 1.09
- mpssm window (e0): SM MHz 1617.1, W 283.8, SM active % 75.3, occupancy % 8.7, DRAM BW % 58.4
- mpssm window (e1): SM MHz 1668.8, W 273.2, SM active % 71.4, occupancy % 8.3, DRAM BW % 56.0

## mixed
| Engine | Placement | n | tok/s | TTFT p50 | TTFT p99 | TPOT p50 | TPOT p99 | ITL p99 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| e0 | split | 3 | 561 [560–562] | 463 [463–463] | 814 [782–865] | 22.06 [22.05–22.08] | 27.97 [27.95–27.98] | 230.8 [230.5–231.0] |
| e0 | shared | 3 | 265 [264–265] | 1231 [1141–1285] | 1799 [1755–1848] | 41.32 [39.83–42.12] | 59.06 [58.99–59.17] | 480.1 [479.4–480.7] |
| e0 | mps | 3 | 465 [465–465] | 578 [572–586] | 871 [868–875] | 25.48 [25.45–25.51] | 33.78 [33.76–33.81] | 239.1 [239.0–239.1] |
| e0 | mps50 | 3 | 298 [297–298] | 1147 [1087–1211] | 1567 [1441–1697] | 36.38 [36.34–36.43] | 52.63 [52.61–52.67] | 456.7 [456.2–457.4] |
| e0 | mpssm | 3 | 303 [303–304] | 1126 [1064–1177] | 1552 [1404–1638] | 35.77 [35.71–35.85] | 51.57 [51.50–51.65] | 445.6 [445.0–446.6] |
| e1 | split | 3 | 3871 [3868–3877] | 29 [26–31] | 40 [38–41] | 4.08 [4.07–4.09] | 4.14 [4.13–4.14] | 4.8 [4.7–4.9] |
| e1 | shared | 3 | 1870 [1867–1874] | 59 [48–67] | 76 [74–76] | 9.13 [9.11–9.15] | 9.28 [9.27–9.30] | 11.9 [11.9–12.0] |
| e1 | mps | 3 | 930 [927–932] | 52 [47–56] | 309 [270–331] | 18.61 [18.58–18.65] | 20.64 [20.53–20.70] | 66.9 [66.9–67.0] |
| e1 | mps50 | 3 | 2192 [2190–2194] | 65 [59–68] | 74 [71–78] | 7.48 [7.47–7.49] | 7.66 [7.64–7.67] | 8.9 [8.6–9.1] |
| e1 | mpssm | 3 | 2170 [2168–2173] | 55 [48–66] | 74 [69–79] | 7.57 [7.56–7.58] | 7.73 [7.71–7.75] | 9.0 [8.9–9.2] |
- shared e0: vs split: throughput -53%, TPOT p50 ×1.87, TTFT p50 ×2.66
- shared e1: vs split: throughput -52%, TPOT p50 ×2.24, TTFT p50 ×2.05
- shared: sum of retained throughput ratios 0.95
- shared window (e0): SM MHz 1912.9, W 293.5, SM active % 74.6, occupancy % 9.9, DRAM BW % 43.0
- shared window (e1): SM MHz 1973.0, W 283.2, SM active % 70.4, occupancy % 9.4, DRAM BW % 41.5
- mps e0: vs split: throughput -17%, TPOT p50 ×1.15, TTFT p50 ×1.25
- mps e1: vs split: throughput -76%, TPOT p50 ×4.56, TTFT p50 ×1.82
- mps: sum of retained throughput ratios 1.07
- mps window (e0): SM MHz 1632.8, W 288.1, SM active % 89.1, occupancy % 13.3, DRAM BW % 39.8
- mps window (e1): SM MHz 1616.8, W 290.5, SM active % 90.4, occupancy % 13.5, DRAM BW % 40.0
- mps50 e0: vs split: throughput -47%, TPOT p50 ×1.65, TTFT p50 ×2.48
- mps50 e1: vs split: throughput -43%, TPOT p50 ×1.83, TTFT p50 ×2.25
- mps50: sum of retained throughput ratios 1.10
- mps50 window (e0): SM MHz 1617.1, W 291.9, SM active % 81.5, occupancy % 6.5, DRAM BW % 49.8
- mps50 window (e1): SM MHz 1710.7, W 278.2, SM active % 74.8, occupancy % 6.0, DRAM BW % 47.3
- mpssm e0: vs split: throughput -46%, TPOT p50 ×1.62, TTFT p50 ×2.43
- mpssm e1: vs split: throughput -44%, TPOT p50 ×1.85, TTFT p50 ×1.94
- mpssm: sum of retained throughput ratios 1.10
- mpssm window (e0): SM MHz 1602.1, W 291.9, SM active % 84.0, occupancy % 6.7, DRAM BW % 50.0
- mpssm window (e1): SM MHz 1693.4, W 278.9, SM active % 77.4, occupancy % 6.2, DRAM BW % 47.6
