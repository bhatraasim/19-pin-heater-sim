# 19-pin-heater-sim

## Nutshell of all graph results

All four runs reach steady state at **30.000 kW total power**, with **30.000 kW total heat removed** to the coolant. Total energy over 600 s is **18 MJ = 5 kWh** in every case.

| Case / CSV | Ring | Pins | P per pin (W) | V (V) | I (A) | Q_r per pin (W) | T_steady (°C) | T_out (°C) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Baseline `pin_history.csv` | all pins | 19 | 1578.9 | 4.565 | 345.86 | 1578.9 | 344.7 | 28.8 |
| Option 1 `pin_history_option1.csv` | centre | 1 | 0.0 | 0.000 | 0.00 | 0.0 | 25.0 | 25.0 |
| | inner | 6 | 1666.7 | 4.690 | 355.33 | 1666.7 | 362.5 | 29.0 |
| | outer | 12 | 1666.7 | 4.690 | 355.33 | 1666.7 | 362.5 | 29.0 |
| Option 2 `pin_history_option2.csv` | centre | 1 | 0.0 | 0.000 | 0.00 | 0.0 | 25.0 | 25.0 |
| | inner | 6 | 1842.1 | 4.931 | 373.57 | 1842.1 | 398.0 | 29.4 |
| | outer | 12 | 1578.9 | 4.565 | 345.86 | 1578.9 | 344.7 | 28.8 |
| Option 3 `pin_history_option3_1750.csv` | centre | 1 | 0.0 | 0.000 | 0.00 | 0.0 | 25.0 | 25.0 |
| | inner | 6 | 1750.0 | 4.806 | 364.11 | 1750.0 | 379.4 | 29.2 |
| | outer | 12 | 1625.0 | 4.631 | 350.86 | 1625.0 | 354.0 | 28.9 |

Margin below 400 °C:

| Case | Hottest stable temperature | Margin to 400 °C |
|---|---:|---:|
| Baseline | 344.7 °C | 55.3 °C |
| Option 1 — equal share | 362.5 °C | 37.5 °C |
| Option 2 — neighbours only | 398.0 °C | 2.0 °C — tight |
| Option 3 — 1750 W inner | 379.4 °C | 20.6 °C |

## What each graph shows

For each CSV, `plot_all.py` writes:

- `pin_results_*.png` — temperature, total power, current, voltage; identical pins are grouped and labelled.
- `pin_results_*_by_pin.png` — one temperature panel for each of the 19 pins.

Across all graphs:

- Temperature rises exponentially to its steady value.
- Current and voltage are flat in time for every active pin because power and resistance are constant.
- Total electrical power is flat at 30 kW.
- The centre pin, when off, stays at 25 °C with 0 W, 0 V, 0 A.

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
- **Initial condition:** every pin starts at 25 °C.
- **Duration:** 600 s; thermal time constant `τ ≈ 16.4 s`, so steady state is essentially reached after roughly 80–100 s.

### Coolant / heat-sink model

- **Heat removed:** `Q_r = h × A × (T_p − T_c)`.
- **Pin surface area:** `A = π × D × L = π × 0.00655 × 0.6 ≈ 0.012346 m²`; only the cylindrical side is included, not the ends.
- **Heat transfer coefficient:** `h = 400 W/(m²·K)`, giving `hA ≈ 4.939 W/K`.
- **Fixed coolant temperature seen by the pin:** `T_c = 25 °C` for the whole run.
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
