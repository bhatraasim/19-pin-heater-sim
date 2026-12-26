# Middle pin off, 80% duty cycle, 5 s period, 120 s run

The middle pin is switched off and the other 18 pins make up for its power, so the average total stays at **30 kW**. All the active pins switch together: **4 s on, 1 s off**.

This is the same case as `results/center_off-600s/`, but simulated for **120 s** instead of 600 s. The pins settle after about 100 s, so the longer run only repeats the same cycle.

**Main result:** the hottest pins peak at **662.74 K** in this run, about **10 K below** the 673.15 K limit.

## Results

| Pins | Count | Average power (W) | Power while on (W) | Voltage while on (V) | Current while on (A) |
|---|---:|---:|---:|---:|---:|
| Middle (pin 1) | 1 | 0 | 0 | 0 | 0 |
| Inner (pins 2-7) | 6 | 1750.0 | 2187.5 | 5.374 | 407.09 |
| Outer (pins 8-19) | 12 | 1625.0 | 2031.2 | 5.178 | 392.28 |

Temperatures in the last cycle (115-120 s):

| Pins | Lowest (K) | Highest (K) | Swing (K) | Below the limit (K) |
|---|---:|---:|---:|---:|
| Middle | 298.15 | 298.15 | 0 | - |
| Inner | 641.06 | 662.74 | 21.68 | 10.41 |
| Outer | 616.57 | 636.70 | 20.13 | 36.45 |

- Total power: 37.5 kW while on, 30 kW on average.
- Total heat over 120 s: 3.6 MJ (1 kWh).

## 120 s compared with 600 s

| | 120 s | 600 s |
|---|---:|---:|
| Inner pins, highest (K) | 662.74 | 662.98 |
| Outer pins, highest (K) | 636.70 | 636.92 |
| Number of cycles | 24 | 120 |
| Average power (kW) | 30 | 30 |
| Total heat (MJ) | 3.6 | 18 |

The 120 s peaks are only about 0.2 K lower, because the warm-up is almost finished. For the safety margin, use the fully settled value: 662.98 K, which is **10.17 K** below the limit.

## Compared with all 19 pins on

Same duty cycle (80%, 5 s). These are the fully settled values; the all-pins results are in `results/base/`.

| Case | Hottest peak (K) | Below the limit (K) |
|---|---:|---:|
| All 19 pins on | 627.32 | 45.83 |
| Middle pin off | 662.98 | 10.17 |

Switching the middle pin off makes the hottest pins about 36 K hotter, because the inner pins carry more power.

## Formulas

| Step | Formula |
|---|---|
| Outer pin power | `P_outer = (30000 - 6 * P_inner) / 12` |
| Power while on | `P_on = P_avg / D` |
| Current while on | `I_on = sqrt(P_on / R)` |
| Voltage while on | `V_on = I_on * R` |
| Highest temperature | `T_max = T_c + (P_on / hA) * (1 - exp(-t_on / tau)) / (1 - exp(-t_p / tau))` |
| Lowest temperature | `T_min = T_c + (T_max - T_c) * exp(-t_off / tau)` |
| Average temperature | `T_mean = T_c + P_avg / hA` |

| Symbol | Meaning | Value |
|---|---|---:|
| `P_inner` | average power of each inner pin (chosen) | 1750 W |
| `D` | duty, fraction of the time on | 0.8 |
| `t_p`, `t_on`, `t_off` | period, on time, off time | 5 s, 4 s, 1 s |
| `R` | pin resistance | 0.0132 ohm |
| `T_c` | coolant temperature | 298.15 K |
| `hA` | heat removed per kelvin of difference | 4.939 W/K |
| `tau` | time constant of the pin | 16.4 s |

1750 W was chosen because it leaves about 10 K of safety margin on the inner pins.

## Files

| File | What it shows |
|---|---|
| `duty_comparison_option3_1750_5s.png` | duty cycle vs voltage, current and temperature |
| `pin_results_option3_1750_duty80_5s_voltage.png` | voltage of each pin, last 4 cycles |
| `pin_results_option3_1750_duty80_5s_current.png` | current of each pin, last 4 cycles |
| `pin_results_option3_1750_duty80_5s_zoom.png` | temperature of each pin, last 4 cycles |
| `pin_results_option3_1750_duty80_5s_by_pin.png` | temperature of each pin, full 120 s |
| `pin_results_option3_1750_duty80_5s.png` | summary of the full 120 s |
| `pin_history_option3_1750_duty80_5s.csv` | all the simulation data |

In the `_by_pin.png` graph, the temperature and `P=0.0 W` labels show only the last instant of the run. Use the tables above for the real values.

## Things to keep in mind

- **Keep the duty above about 62%** with these powers and a 5 s period. Below that, the inner pins go over the limit.
- **The pins do not heat each other in this model**, so the middle pin stays at the coolant temperature. In a real bundle its neighbours would warm it.
- **The inner and outer pins need different voltages**, so a real setup would need to control them separately.

## Run it again

From the main project folder:

```bash
python3 pin_sim.py option3 1750 duty 0.8 5 120
uv run plots/plot_all.py
uv run plots/plot_duty.py 5 option3 1750
```

The last command saves in `results/center_off/`. Its graph does not depend on the run time, so the copy here is the same as the 600 s one.
