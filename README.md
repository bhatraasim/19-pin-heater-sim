# 19-pin-heater-sim

## Nutshell of all graph results

All four runs reach steady state at **30.000 kW total power**, with **30.000 kW total heat removed** to the coolant. Total energy over 600 s is **18 MJ = 5 kWh** in every case. All temperatures are in kelvin (K).

| Case / CSV | Ring | Pins | P per pin (W) | V (V) | I (A) | Q_r per pin (W) | T_steady (K) | T_out (K) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Baseline `pin_history.csv` | all pins | 19 | 1578.9 | 4.565 | 345.86 | 1578.9 | 617.87 | 301.93 |
| Option 1 `pin_history_option1.csv` | centre | 1 | 0.0 | 0.000 | 0.00 | 0.0 | 298.15 | 298.15 |
| | inner | 6 | 1666.7 | 4.690 | 355.33 | 1666.7 | 635.63 | 302.14 |
| | outer | 12 | 1666.7 | 4.690 | 355.33 | 1666.7 | 635.63 | 302.14 |
| Option 2 `pin_history_option2.csv` | centre | 1 | 0.0 | 0.000 | 0.00 | 0.0 | 298.15 | 298.15 |
| | inner | 6 | 1842.1 | 4.931 | 373.57 | 1842.1 | 671.15 | 302.56 |
| | outer | 12 | 1578.9 | 4.565 | 345.86 | 1578.9 | 617.87 | 301.93 |
| Option 3 `pin_history_option3_1750.csv` | centre | 1 | 0.0 | 0.000 | 0.00 | 0.0 | 298.15 | 298.15 |
| | inner | 6 | 1750.0 | 4.806 | 364.11 | 1750.0 | 652.50 | 302.34 |
| | outer | 12 | 1625.0 | 4.631 | 350.86 | 1625.0 | 627.19 | 302.04 |

Margin below 673.15 K:

| Case | Hottest stable temperature | Margin to 673.15 K |
|---|---:|---:|
| Baseline | 617.87 K | 55.28 K |
| Option 1 — equal share | 635.63 K | 37.52 K |
| Option 2 — neighbours only | 671.15 K | 2.00 K — tight |
| Option 3 — 1750 W inner | 652.50 K | 20.65 K |

## Folders

- Main folder — the simulation code (`pin_sim.py`, `pin_model.py`, `pin_duty.py`, `pin_scenarios.py`, `pin_layout.py`).
- `plots/` — the scripts that draw the graphs.
- `results/base/` — duty cycle results with all 19 pins on.
- `results/center_off/` — duty cycle results with the middle pin off.
- `results/` — results of the always-on runs.

## Duty cycle

Run these from the main folder:

- `python3 pin_sim.py duty 0.5 10` — heaters on for 50% of every 10 s, same average power.
- `python3 pin_sim.py option3 1750 duty 0.8 5` — middle pin off, inner pins 1750 W, outer pins share the rest, on for 80% of every 5 s.
- `python3 pin_sim.py option3 1750 duty 0.8 5 120` — the same, but run for 120 s and saved in `results/center_off_120s/`.
- `uv run plots/plot_all.py` — temperature, power, current and voltage over time for every CSV in `results/` and its folders.
- `uv run plots/plot_duty.py 10` — duty cycle vs voltage, current and temperature for a 10 s period.
- `uv run plots/plot_duty.py 5 option3 1750` — the same graph with the middle pin off, for a 5 s period.

The variables and formulas are explained at the top of `pin_duty.py`.

## What each graph shows

For each CSV, `plots/plot_all.py` writes:

- `pin_results_*.png` — temperature, total power, current, voltage; identical pins are grouped and labelled.
- `pin_results_*_by_pin.png` — one temperature panel for each of the 19 pins.
- `pin_results_*_zoom.png` — the last 4 on/off cycles of each pin (duty cycle runs only).
- `pin_results_*_voltage.png` and `pin_results_*_current.png` — voltage and current of each pin over the last 4 cycles (duty cycle runs only).

Across all graphs:

- Temperature rises exponentially to its steady value.
- Current and voltage are flat in time for every active pin because power and resistance are constant.
- Total electrical power is flat at 30 kW.
- The centre pin, when off, stays at 298.15 K with 0 W, 0 V, 0 A.

## Ideal conditions used

### Pin model

- **Lumped capacitance:** each pin has one uniform temperature `T_p` — no temperature gradient along its length or across its diameter.
- **Constant properties:** `c_p = 500 J/(kg·K)`, density `8000 kg/m³`, so heat capacity `C ≈ 80.87 J/K` per pin.
- **All electrical power becomes heat:** `Q_g = V × I`.
- **Fixed assumed resistance:** `R = 0.0132 Ω` (13.2 mΩ) is used only to derive V and I from the assigned power using `P = VI` and `V = IR`. Resistance does not change with temperature.
- **No other losses:** no radiation, no heat transfer to air or supports, no axial conduction between pins, no contact resistance.
- **Pins are thermally independent:** the off centre pin does not receive heat from its neighbours. Heat goes only from its own pin to the coolant.
- **Exact time update:** with constant `Q_g` and `T_c`, the update is solved exactly as  
  `T_p(t+dt) = T_p,ss + (T_p(t) − T_p,ss) exp(−dt/τ)`.  
  With `dt = 1 s`, there is no numerical instability.
- **Initial condition:** every pin starts at 298.15 K.
- **Duration:** 600 s; thermal time constant `τ ≈ 16.4 s`, so steady state is essentially reached after roughly 80–100 s.

### Coolant / heat-sink model

- **Heat removed:** `Q_r = h × A × (T_p − T_c)`.
- **Pin surface area:** `A = π × D × L = π × 0.00655 × 0.6 ≈ 0.012346 m²`; only the cylindrical side is included, not the ends.
- **Heat transfer coefficient:** `h = 400 W/(m²·K)`, giving `hA ≈ 4.939 W/K`.
- **Fixed coolant temperature seen by the pin:** `T_c = 298.15 K` for the whole run.
- **Coolant warming is reported only:** `ΔT_c = Q_r / (m_dot × c_p,coolant)` and `T_out = T_c + ΔT_c`; it does not feed back into `T_p`.
- **Coolant properties:** water-like, `c_p,coolant = 4180 J/(kg·K)`, constant.
- **Flow assumption:** `m_dot = 0.1 kg/s per pin`. That means each active pin has its own 0.1 kg/s flow; total flow would be 1.9 kg/s with 19 active pins or 1.8 kg/s with the centre pin off.
- **No phase change, boiling, fouling, pressure drop, coolant mixing, or maldistribution** is modelled.

### Power allocation assumptions

- **Baseline:** 30 kW shared equally across all 19 pins, 1578.9 W each.
- **Ring symmetry:** pins in the same ring carry the same power, voltage, current, and temperature.
- **Centre pin off:** centre is assigned 0 W; the other 18 keep the total at 30 kW.
- **Option 1:** all 18 active pins share equally.
- **Option 2:** centre's original 1578.9 W is split between the 6 inner pins; outer pins stay at baseline.
- **Option 3:** inner pins are fixed at 1750 W each; the 12 outer pins share the remaining power equally.

### Things not considered

- Heat transfer between neighbouring pins or across the bundle
- Coolant heating feeding back into pin temperature
- Temperature-dependent electrical resistance
- Temperature-dependent material properties
- Boiling or coolant phase change
- Non-uniform coolant flow or flow distribution between pins
- Radiation, ambient convection, supports, end effects, and contact resistance
