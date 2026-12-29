# 19-pin-heater-sim

## Results in short

Every heater gets a fixed 240 V supply, so it gives 2000 W while it is on. The target is 30 kW on average. The limit is 673.15 K.

| Case | Duty of the working pins | Average power per working pin | Total average power | Hottest temperature |
|---|---:|---:|---:|---:|
| All 19 pins working | 78.9% | 1579 W | 30.0 kW | 627.8 K |
| Pin 1 fails, nothing done | 78.9% | 1579 W | 28.4 kW | 627.8 K |
| Pin 1 fails, the other 18 raised | 83.3% | 1667 W | 30.0 kW | 643.9 K |
| Pin 1 fails, only the 6 inner pins raised | inner 92.1%, outer 78.9% | inner 1842 W, outer 1579 W | 30.0 kW | 675.4 K (over the limit) |

## Folders

- Main folder — the simulation code (`pin_sim.py`, `pin_model.py`, `pin_duty.py`, `pin_layout.py`).
- `pin_failure.py` makes a pin fail and notices it, `pin_recovery.py` decides who takes its load, and `run_failure.py` runs it and prints the results.
- `plots/` — the scripts that draw the graphs.
- `results/base/` — runs with a duty for each pin (240 V supply).
- `results/failure/` — one pin fails and nobody reacts.
- `results/failure-1/` — one pin fails and all working pins take its load.
- `results/failure-2/` — one pin fails and only the inner pins take its load.
- `results/` — result of the always-on run (`python3 pin_sim.py`).

## Duty cycle

Run these from the main folder.

Fixed 240 V supply, with a duty for each pin (0 = off, 0.8 = on 80% of the time):

- `python3 pin_sim.py pins 5 all=0.8333 pin1=0` — 5 s period, pin 1 off, every other pin at 83.33%.
- `python3 pin_sim.py pins 5 all=0.8 pin1=0 pin8=0.95 time=120` — pin 8 also has its own duty, run for 120 s.

One pin fails during the run:

- `python3 pin_sim.py fail pin1` — all 19 pins at 78.9%, pin 1 goes off at 120 s, run ends at 240 s. The other pins do not change. Saved in `results/failure/`.
- `python3 pin_sim.py fail pin1 recover` — the same, but the failure is noticed (0 A for 2 s) and the other 18 pins go to 83.3% from the next cycle, so the total returns to 30 kW. Saved in `results/failure-1/`.
- `python3 pin_sim.py fail pin1 inner` — the same, but only the inner pins (2 to 7) go up, to 92.1%. Saved in `results/failure-2/`.

Graphs:

- `uv run plots/plot_all.py` — temperature, power, current and voltage over time for every CSV in `results/` and its folders.

The variables and formulas are explained at the top of `pin_duty.py`.

## What each graph shows

For each CSV, `plots/plot_all.py` writes:

- `pin_results_*.png` — temperature, total power, current, voltage; identical pins are grouped and labelled.
- `pin_results_*_by_pin.png` — one temperature panel for each of the 19 pins.
- `pin_results_*_zoom.png` — the last 4 on/off cycles of each pin (duty cycle runs only).
- `pin_results_*_duty.png` — duty cycle of each pin over the run (duty cycle runs only).
- `pin_results_*_response.png` — duty, voltage and total heat around the failure, measured from the CSV (only if a pin fails).

Across all graphs:

- Temperature rises exponentially to its steady value.
- With a duty cycle, current, voltage and power jump between full and zero, and the temperature zigzags around its average.
- A pin that is off from the start stays at 298.15 K. A pin that fails during the run cools down towards 298.15 K.

## Ideal conditions used

### Pin model

- **Lumped capacitance:** each pin has one uniform temperature `T_p` — no temperature gradient along its length or across its diameter.
- **Constant properties:** `c_p = 500 J/(kg·K)`, density `8000 kg/m³`, so heat capacity `C ≈ 80.87 J/K` per pin.
- **All electrical power becomes heat:** `Q_g = V × I`.
- **Heater rating:** 2000 W at 240 V AC, from the cartridge heater specification. This gives `R = V²/P = 28.8 Ω` and 8.33 A at full power.
- **Fixed resistance:** `R = 28.8 Ω` is used to derive V and I from the assigned power using `P = VI` and `V = IR`. Resistance does not change with temperature.
- **No other losses:** no radiation, no heat transfer to air or supports, no axial conduction between pins, no contact resistance.
- **Pins are thermally independent:** a pin that is off does not receive heat from its neighbours. Heat goes only from its own pin to the coolant.
- **Exact time update:** with constant `Q_g` and `T_c`, the update is solved exactly as  
  `T_p(t+dt) = T_p,ss + (T_p(t) − T_p,ss) exp(−dt/τ)`.  
  With `dt = 1 s`, there is no numerical instability.
- **Initial condition:** every pin starts at 298.15 K.
- **Duration:** 600 s (240 s for the `fail` command); thermal time constant `τ ≈ 16.4 s`, so steady state is essentially reached after roughly 80–100 s.

### Coolant / heat-sink model

- **Heat removed:** `Q_r = h × A × (T_p − T_c)`.
- **Pin surface area:** `A = π × D × L = π × 0.00655 × 0.6 ≈ 0.012346 m²`; only the cylindrical side is included, not the ends.
- **Heat transfer coefficient:** `h = 400 W/(m²·K)`, giving `hA ≈ 4.939 W/K`.
- **Fixed coolant temperature seen by the pin:** `T_c = 298.15 K` for the whole run.
- **Coolant warming is reported only:** `ΔT_c = Q_r / (m_dot × c_p,coolant)` and `T_out = T_c + ΔT_c`; it does not feed back into `T_p`.
- **Coolant properties:** water-like, `c_p,coolant = 4180 J/(kg·K)`, constant.
- **Flow assumption:** `m_dot = 0.1 kg/s per pin`. That means each active pin has its own 0.1 kg/s flow; total flow would be 1.9 kg/s with 19 active pins or 1.8 kg/s with one pin off.
- **No phase change, boiling, fouling, pressure drop, coolant mixing, or maldistribution** is modelled.

### Power allocation assumptions

- **Fixed supply:** every pin gives 2000 W while on, so its average power is `duty × 2000 W`.
- **All pins working:** 30 kW shared equally, so the duty is `30 / (19 × 2) = 78.9%`.
- **One pin off:** sharing 30 kW between the other 18 needs `30 / (18 × 2) = 83.3%`.
- **`fail` command:** the other pins only react if `recover` or `inner` is added. The 2 s it takes to notice the failure is assumed.

### Things not considered

- Heat transfer between neighbouring pins or across the bundle
- Coolant heating feeding back into pin temperature
- Temperature-dependent electrical resistance
- Temperature-dependent material properties
- Boiling or coolant phase change
- Non-uniform coolant flow or flow distribution between pins
- Radiation, ambient convection, supports, end effects, and contact resistance
