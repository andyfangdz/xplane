# SR20 G6 Field Edition · Stationary power on 1.38H

These stationary tests compare two X-Plane builds. The
[reference and measurement method](recorded-1.38.md#comparing-a-stationary-sweep)
defines the mixture settings, preheat and fleet selection. Mixture
is a fraction of simulator control travel. The reference aircraft's
mixture settings are unknown. See the [results](results-1.38.md)
for the thermal stop, the cylinder check and the moving tests.
The figures below apply only to these scripted simulator exercises.

## Full sweeps

Each pair of numbers shows 1.37G → 1.38H. Errors are mean absolute
differences from the recorded file median at that RPM. The count
includes only common, stable steps with at least 140 °F oil and
three or more reference files. The range column counts fuel readings
within the observed minimum and maximum. Rows with different temperature
histories use different test orders and may have different eligible
speeds.

| Candidate | Schedule | Mixture | Bins | Flow error, US gal/h | Within range | CHT error, °F | EGT error, °F |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1.38H | No preheat | 100% | 4 | 1.884 → 0.968 | 1 → 3 | 46.0 → 46.1 | 158.5 → 158.8 |
| 1.38H | No preheat | 80% | 4 | 3.117 → 2.648 | 0 → 1 | 47.8 → 47.9 | 23.1 → 23.1 |
| 1.38H | Preheated | 100% | 12 | 1.199 → 0.435 | 3 → 10 | 39.1 → 39.5 | 197.8 → 198.4 |
| 1.38H | Preheated descending | 80% | 12 | 1.821 → 1.245 | 0 → 1 | 48.6 → 48.3 | 39.1 → 39.8 |

Both preheated ascending tests with 80% mixture reached the
410 °F test stop during the last step. Neither contributed partial
data to this comparison. Both builds used additional descending sweeps.

## Fuel accounting

Each row starts at the first observation of the 1,000 RPM hold and
ends with the last hold. The integral includes all intervening
power changes. Right tank consumption stayed at zero. Tank error
is left tank loss divided by integrated engine flow, less one,
expressed as a percentage. The peak temperature is the highest
sample across the whole run. RPM range gives the largest peak-to-peak
variation in any of the final six-second windows.

| Build | Schedule | Mixture | Max CHT, °F | RPM range | Left tank, kg | Engine, kg | Gauge, kg | Tank error, % |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1.38H | No preheat | 100% | 377.7 | 2.3 | 0.8370 | 0.8397 | 0.8368 | −0.32 |
| 1.38H | No preheat | 80% | 388.1 | 3.9 | 0.6691 | 0.6761 | 0.6739 | −1.04 |
| 1.38H | Preheated | 100% | 401.4 | 4.9 | 0.8333 | 0.8334 | 0.8305 | −0.01 |
| 1.38H | Lower | 100% | 352.9 | 2.6 | 0.4144 | 0.4164 | 0.4130 | −0.49 |
| 1.38H | Upper | 100% | 386.8 | 2.4 | 0.5140 | 0.5147 | 0.5103 | −0.14 |
| 1.38H | Lower | 80% | 360.0 | 2.2 | 0.3217 | 0.3266 | 0.3238 | −1.49 |
| 1.38H | Upper | 80% | 403.2 | 4.3 | 0.4279 | 0.4313 | 0.4277 | −0.79 |
| 1.38H | Lower | 66% | 362.6 | 2.3 | 0.3019 | 0.3016 | 0.2991 | 0.12 |
| 1.38H | Upper | 66% | 401.7 | 2.0 | 0.3914 | 0.3911 | 0.3878 | 0.06 |
| 1.38H | Preheated descending | 80% | 386.6 | 2.5 | 0.6947 | 0.6995 | 0.6994 | −0.68 |

## Upper range

Each row is a fresh engine start without preheat. Read the settings
in order after the 1,000 RPM reference point. The final column
compares engine flow to the [estimated C-3 best-power line](../../tools/sr20g6/reference_static.py)
at the measured RPM and simulated shaft power. A dash indicates that
power is below the chart region. There is no full-rich target on
this line.

| Build | Mixture | Series | RPM | US gal/h | Shaft hp | Difference, US gal/h |
| --- | ---: | --- | --- | --- | --- | --- |
| 1.38H | 100% | lower | 2196 / 2239 / 2289 | 10.17 / 10.73 / 11.62 | 94.5 / 100.7 / 108.4 | — / 2.28 / 2.58 |
| 1.38H | 100% | upper | 2338 / 2388 / 2438 | 12.54 / 13.42 / 14.28 | 116.4 / 124.9 / 134.0 | 2.88 / 3.11 / 3.28 |
| 1.38H | 80% | lower | 2200 / 2238 / 2286 | 8.05 / 8.44 / 9.22 | 95.2 / 100.7 / 108.0 | — / −0.01 / 0.21 |
| 1.38H | 80% | upper | 2336 / 2387 / 2437 | 10.12 / 11.01 / 11.75 | 116.0 / 124.7 / 133.7 | 0.49 / 0.72 / 0.78 |
| 1.38H | 66% | lower | 2192 / 2239 / 2287 | 7.38 / 7.90 / 8.47 | 93.9 / 100.7 / 108.0 | — / −0.55 / −0.54 |
| 1.38H | 66% | upper | 2339 / 2389 / 2438 | 9.22 / 10.01 / 10.67 | 116.4 / 124.9 / 133.7 | −0.43 / −0.30 / −0.31 |

## Individual steps

Medians cover the last six seconds of each hold. CHT and EGT are
the means of the four individual medians. Flow, gauge and difference
use US gal/h. A negative difference means less flow than the fleet
median. A dash indicates an ineligible comparison. Rounded flow and
gauge readings can match even when their integrated totals differ.

### 1.38H · No preheat, 100% mixture

| Target RPM | RPM | inHg | Shaft hp | Flow | Gauge | Oil, °F | CHT, °F | EGT, °F | Difference |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1000 | 993.5 | 10.01 | 7.9 | 1.863 | 1.863 | 120.1 | 230.6 | 918.1 | — |
| 900 | 907.6 | 9.73 | 6.0 | 1.893 | 1.893 | 121.2 | 229.9 | 902.4 | — |
| 1100 | 1104.7 | 10.44 | 10.9 | 2.194 | 2.195 | 122.7 | 230.2 | 936.4 | — |
| 1200 | 1205.4 | 10.90 | 14.3 | 2.721 | 2.721 | 124.1 | 231.4 | 951.5 | — |
| 1300 | 1308.7 | 11.43 | 18.4 | 2.938 | 2.938 | 125.8 | 234.0 | 966.4 | — |
| 1400 | 1407.5 | 12.02 | 23.0 | 3.276 | 3.276 | 127.8 | 238.2 | 980.2 | — |
| 1500 | 1502.4 | 12.65 | 28.2 | 3.834 | 3.834 | 130.2 | 244.4 | 993.2 | — |
| 1600 | 1604.3 | 13.40 | 34.7 | 4.791 | 4.791 | 133.3 | 253.4 | 1007.0 | — |
| 1700 | 1694.8 | 14.14 | 41.2 | 5.465 | 5.465 | 137.0 | 265.0 | 1019.2 | — |
| 1800 | 1795.9 | 15.04 | 49.5 | 6.279 | 6.279 | 141.6 | 279.9 | 1032.7 | −0.42 |
| 1900 | 1892.5 | 16.00 | 58.5 | 7.025 | 7.025 | 146.9 | 297.5 | 1045.6 | −0.33 |
| 2000 | 1989.0 | 17.04 | 68.6 | 7.880 | 7.880 | 153.2 | 318.1 | 1058.6 | — |
| 2100 | 2087.0 | 18.21 | 80.1 | 8.881 | 8.881 | 160.5 | 341.4 | 1071.9 | −1.92 |
| 2200 | 2187.3 | 19.51 | 93.3 | 10.059 | 10.059 | 168.9 | 368.1 | 1085.6 | −1.21 |

### 1.38H · No preheat, 80% mixture

| Target RPM | RPM | inHg | Shaft hp | Flow | Gauge | Oil, °F | CHT, °F | EGT, °F | Difference |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1000 | 1005.8 | 9.85 | 8.2 | 1.542 | 1.542 | 120.0 | 231.2 | 1087.0 | — |
| 900 | 913.4 | 9.58 | 6.1 | 1.563 | 1.563 | 121.3 | 231.0 | 1065.9 | — |
| 1100 | 1108.1 | 10.21 | 11.0 | 1.812 | 1.812 | 122.9 | 231.8 | 1107.2 | — |
| 1200 | 1204.8 | 10.60 | 14.2 | 2.209 | 2.209 | 124.5 | 233.6 | 1124.1 | — |
| 1300 | 1307.9 | 11.09 | 18.3 | 2.557 | 2.557 | 126.3 | 236.7 | 1140.9 | — |
| 1400 | 1412.0 | 11.64 | 23.3 | 2.958 | 2.958 | 128.4 | 241.4 | 1156.9 | — |
| 1500 | 1506.6 | 12.21 | 28.5 | 3.372 | 3.372 | 131.1 | 248.4 | 1170.8 | — |
| 1600 | 1602.7 | 12.85 | 34.5 | 3.847 | 3.847 | 134.3 | 257.9 | 1184.6 | — |
| 1700 | 1698.9 | 13.57 | 41.5 | 4.384 | 4.384 | 138.4 | 270.5 | 1198.1 | — |
| 1800 | 1794.8 | 14.35 | 49.4 | 4.987 | 4.987 | 143.1 | 285.9 | 1211.2 | −1.71 |
| 1900 | 1896.5 | 15.27 | 58.8 | 5.593 | 5.593 | 148.8 | 304.9 | 1225.1 | −1.76 |
| 2000 | 1992.7 | 16.24 | 69.0 | 6.255 | 6.255 | 155.5 | 326.7 | 1238.0 | — |
| 2100 | 2088.8 | 17.29 | 80.3 | 7.017 | 7.017 | 163.2 | 351.4 | 1251.0 | −3.79 |
| 2200 | 2188.1 | 18.49 | 93.5 | 7.926 | 7.926 | 172.0 | 378.9 | 1264.4 | −3.34 |

### 1.38H · Preheated, 100% mixture

| Target RPM | RPM | inHg | Shaft hp | Flow | Gauge | Oil, °F | CHT, °F | EGT, °F | Difference |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1000 | 988.6 | 9.99 | 7.7 | 1.864 | 1.864 | 145.9 | 276.0 | 917.1 | 0.03 |
| 900 | 909.4 | 9.73 | 6.0 | 1.892 | 1.892 | 146.4 | 273.7 | 902.6 | 0.03 |
| 1100 | 1108.6 | 10.45 | 11.0 | 2.216 | 2.216 | 147.2 | 272.1 | 936.8 | −0.16 |
| 1200 | 1210.5 | 10.91 | 14.4 | 2.739 | 2.739 | 147.9 | 271.9 | 952.1 | −0.05 |
| 1300 | 1315.1 | 11.46 | 18.6 | 2.951 | 2.951 | 148.8 | 273.0 | 967.2 | 0.07 |
| 1400 | 1409.8 | 12.02 | 23.1 | 3.281 | 3.281 | 150.0 | 275.8 | 980.3 | −0.56 |
| 1500 | 1505.5 | 12.65 | 28.3 | 3.847 | 3.847 | 151.5 | 280.6 | 993.4 | −0.35 |
| 1600 | 1601.3 | 13.36 | 34.4 | 4.740 | 4.740 | 153.6 | 287.8 | 1006.4 | 0.16 |
| 1700 | 1697.2 | 14.14 | 41.3 | 5.474 | 5.474 | 156.4 | 297.9 | 1019.2 | — |
| 1800 | 1798.9 | 15.05 | 49.6 | 6.293 | 6.293 | 160.0 | 311.4 | 1032.8 | −0.40 |
| 1900 | 1895.0 | 16.00 | 58.6 | 7.034 | 7.034 | 164.5 | 327.6 | 1045.7 | −0.32 |
| 2000 | 1991.2 | 17.05 | 68.7 | 7.889 | 7.889 | 169.7 | 346.2 | 1058.7 | — |
| 2100 | 2091.1 | 18.24 | 80.5 | 8.913 | 8.913 | 175.9 | 367.7 | 1072.2 | −1.89 |
| 2200 | 2190.1 | 19.53 | 93.6 | 10.082 | 10.082 | 183.0 | 392.0 | 1085.8 | −1.18 |

### 1.38H · Preheated descending, 80% mixture

| Target RPM | RPM | inHg | Shaft hp | Flow | Gauge | Oil, °F | CHT, °F | EGT, °F | Difference |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1000 | 986.1 | 9.78 | 7.7 | 1.542 | 1.542 | 146.0 | 276.7 | 1082.6 | −0.29 |
| 2200 | 2199.9 | 18.64 | 95.1 | 8.042 | 8.042 | 154.2 | 312.4 | 1265.9 | −3.22 |
| 2100 | 2112.6 | 17.57 | 83.3 | 7.222 | 7.222 | 162.7 | 344.7 | 1254.2 | −3.58 |
| 2000 | 2012.6 | 16.45 | 71.2 | 6.404 | 6.404 | 169.8 | 365.3 | 1240.7 | — |
| 1900 | 1908.6 | 15.39 | 60.0 | 5.672 | 5.672 | 175.5 | 377.1 | 1226.7 | −1.68 |
| 1800 | 1804.1 | 14.43 | 50.2 | 5.046 | 5.046 | 179.7 | 382.4 | 1212.6 | −1.65 |
| 1700 | 1699.5 | 13.57 | 41.6 | 4.389 | 4.389 | 182.7 | 383.1 | 1198.2 | — |
| 1600 | 1601.3 | 12.85 | 34.5 | 3.841 | 3.841 | 184.5 | 380.5 | 1184.5 | −0.74 |
| 1500 | 1497.2 | 12.15 | 27.9 | 3.329 | 3.329 | 185.4 | 375.5 | 1169.5 | −0.87 |
| 1400 | 1392.1 | 11.53 | 22.3 | 2.877 | 2.877 | 185.5 | 369.5 | 1153.9 | −0.96 |
| 1300 | 1286.6 | 10.98 | 17.4 | 2.481 | 2.481 | 185.1 | 362.9 | 1137.5 | −0.40 |
| 1200 | 1187.3 | 10.53 | 13.6 | 2.154 | 2.154 | 184.3 | 356.4 | 1121.2 | −0.63 |
| 1100 | 1095.9 | 10.17 | 10.6 | 1.758 | 1.759 | 183.3 | 350.4 | 1105.0 | −0.62 |
| 900 | 906.6 | 9.56 | 6.0 | 1.566 | 1.566 | 182.0 | 344.1 | 1064.3 | −0.29 |
