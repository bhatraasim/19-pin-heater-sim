"""Simple 19-pin heater simulator with a coolant heat sink.

The thermal model lives in pin_model.py.  Each pin is an independently powered
resistive heater, and all electrical power becomes heat in the pin.  Heat leaves
the pin to a coolant held at a fixed temperature:

    Q_g = V * I                         heat generated in the pin (W)
    Q_r = h * A * (T_p - T_c)           heat removed to the coolant (W)
    C * dT_p/dt = Q_g - Q_r             pin heat balance

At steady state (dT_p/dt = 0):

    Q_g = Q_r
    T_p,ss = T_c + Q_g / (h * A)

The coolant temperature rise is reported from the energy balance
Q = m_dot * c_p,coolant * (T_out - T_c), so:

    dT_c = Q_r / (m_dot * c_p,coolant)
    T_out = T_c + dT_c

For simplicity T_c is fixed at 298.15 K: the coolant outlet temperature is for
reporting only and does not feed back into the pin temperature.

Files:
    pin_model.py   lumped Pin class, geometry helpers, and all equations
    pin_sim.py     configuration, 19-pin bundle, CLI, time loop, CSV, tables
    pin_duty.py      optional duty cycle (heaters switching on and off)
    pin_failure.py   a pin that fails during the run, and how it is noticed
    pin_recovery.py  who takes the load of the failed pin
    run_failure.py   the "fail" command and its result tables
    plots/         scripts that draw the graphs
    results/       CSV files and graphs are saved here

Defaults follow the 19-pin bundle from the attached paper:
  * 19 pins, each with the same electrical power
  * pin diameter 6.55 mm, active length 600 mm
  * 30 kW total electrical power
  * stainless-steel pins, water-like coolant
"""

from __future__ import annotations

import csv
import math
import sys
from pathlib import Path

from pin_model import Pin, pin_surface_area, steel_pin_heat_capacity, voltage_current_for_power

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

N_PINS = 19

# Electrical input
TOTAL_POWER_W = 30_000.0          # total power, shared equally by all 19 pins

# Heater rating, from the cartridge heater specification (DPS/MRPU/1/4/15556)
HEATER_RATED_POWER_W = 2_000.0    # most power one heater is built to give (W)
HEATER_RATED_VOLTAGE_V = 240.0    # supply voltage that gives the rated power (V, AC)

# R = V^2 / P = 240^2 / 2000 = 28.8 ohm.  Used to work out V and I from power.
PIN_RESISTANCE_OHM = HEATER_RATED_VOLTAGE_V**2 / HEATER_RATED_POWER_W

# Pin geometry / material (paper values)
PIN_DIAMETER_M = 6.55e-3          # D, pin diameter (m)
ACTIVE_LENGTH_M = 0.600           # L, active pin length (m)
PIN_DENSITY_KG_M3 = 8_000.0       # stainless steel (kg/m^3)
PIN_CP_J_KG_K = 500.0             # pin specific heat c_p (J/(kg*K))

# Coolant / heat sink
COOLANT_TEMP_K = 298.15            # T_c, fixed coolant temperature seen by the pin (K)
H_W_M2_K = 400.0                  # h, pin-to-coolant heat transfer coefficient (W/(m^2*K))
COOLANT_CP_J_KG_K = 4_180.0       # c_p,c, coolant specific heat (J/(kg*K))
COOLANT_MDOT_KG_S = 0.10          # m_dot, coolant mass flow rate per pin (kg/s)
MAX_PIN_TEMP_K = 673.15           # target upper limit for steady pin temperature (K)

# Initial condition
INITIAL_TEMP_K = 298.15           # T_p(0), starting pin temperature (K)

# Time stepping
DT_S = 1.0                        # simulation time step (s)
DURATION_S = 600.0                # total simulated time (s)
PRINT_EVERY_S = 60.0              # status print interval (s)
CSV_PATH = "results/pin_history.csv"  # set to None to disable CSV output


# ---------------------------------------------------------------------------
# Bundle helpers
# ---------------------------------------------------------------------------

def uniform_pin_powers(total_power_w: float) -> list[float]:
    """Split the total power equally across all 19 pins."""
    if total_power_w < 0:
        raise ValueError("total_power_w must be >= 0")
    return [total_power_w / N_PINS] * N_PINS


def make_bundle(powers_w: list[float]) -> list[Pin]:
    """Build the 19 pins with V and I derived from each pin's power.

    All pins share the same C, T_c, hA, coolant c_p, and m_dot.  The surface
    area is A = pi * D * L and the pin-to-coolant conductance is hA = h * A.
    """
    heat_capacity = steel_pin_heat_capacity(
        PIN_DIAMETER_M, ACTIVE_LENGTH_M, PIN_DENSITY_KG_M3, PIN_CP_J_KG_K
    )
    area_m2 = pin_surface_area(PIN_DIAMETER_M, ACTIVE_LENGTH_M)
    h_a_w_per_k = H_W_M2_K * area_m2

    pins: list[Pin] = []
    for pin_id, power_w in enumerate(powers_w, start=1):
        voltage_v, current_a = voltage_current_for_power(power_w, PIN_RESISTANCE_OHM)
        pins.append(
            Pin(
                pin_id=pin_id,
                voltage_v=voltage_v,
                current_a=current_a,
                heat_capacity_j_per_k=heat_capacity,
                coolant_temp_k=COOLANT_TEMP_K,
                h_a_w_per_k=h_a_w_per_k,
                coolant_cp_j_kg_k=COOLANT_CP_J_KG_K,
                coolant_mdot_kg_s=COOLANT_MDOT_KG_S,
                initial_temp_k=INITIAL_TEMP_K,
            )
        )
    return pins


def parse_pin_overrides(args: list[str]) -> dict[int, dict[str, float]]:
    """Parse per-pin V/I overrides.

    Valid pattern, repeated once per pin:
        pin<N> v=<volts> i=<amps>

    Example:
        python3 pin_sim.py pin1 v=2343 i=124
        python3 pin_sim.py pin1 v=2343 i=124 pin2 v=4 i=300
    """
    if not args:
        return {}
    if len(args) % 3 != 0:
        raise ValueError("usage: pin<N> v=<volts> i=<amps>  e.g. pin1 v=2343 i=124")

    overrides: dict[int, dict[str, float]] = {}

    for start in range(0, len(args), 3):
        pin_token, v_token, i_token = args[start : start + 3]

        if not pin_token.lower().startswith("pin"):
            raise ValueError(f"expected pin<N>, got {pin_token!r}")
        if not v_token.lower().startswith("v="):
            raise ValueError(f"expected v=<volts>, got {v_token!r}")
        if not i_token.lower().startswith("i="):
            raise ValueError(f"expected i=<amps>, got {i_token!r}")

        pin_id = int(pin_token[3:])
        voltage_v = float(v_token[2:])
        current_a = float(i_token[2:])

        if voltage_v < 0 or current_a < 0:
            raise ValueError("voltage and current must be >= 0")

        overrides[pin_id] = {"v": voltage_v, "i": current_a}

    return overrides


def apply_pin_overrides(pins: list[Pin], overrides: dict[int, dict[str, float]]) -> None:
    """Apply manual V/I settings while keeping all other pins unchanged."""
    for pin_id, values in overrides.items():
        if not 1 <= pin_id <= len(pins):
            raise ValueError(f"pin{pin_id} does not exist (valid: 1..{len(pins)})")
        pins[pin_id - 1].set_inputs(values["v"], values["i"])


# ---------------------------------------------------------------------------
# Simulation
# ---------------------------------------------------------------------------

def make_time_steps(duration_s: float, dt_s: float, duty_cycle=None) -> list[float]:
    """List every time the simulation stops at, from 0 to duration_s.

    These are the normal steps (every dt_s) plus the exact moments when a pin
    switches on or off.  The power is then constant inside every step, which is
    what the exact formula in Pin.update() needs.
    """
    times = [i * dt_s for i in range(math.ceil(duration_s / dt_s - 1e-9))]
    times.append(duration_s)
    if duty_cycle:
        times += duty_cycle.switch_times(duration_s)

    # Rounding makes 4.0 and 4.0000000001 count as the same moment.
    return sorted({round(time_s, 9) for time_s in times})


def simulate(
    pins: list[Pin],
    duration_s: float,
    dt_s: float,
    print_every_s: float,
    csv_path: str | None = None,
    duty_cycle=None,
) -> float:
    """Run the time loop and return the total heat generated (J).

    Each step records the current state, advances every pin with Pin.update()
    (see pin_model.py for the exact exponential solution), and accumulates
    generated energy Q_g * dt.

    duty_cycle is optional (see pin_duty.py).  When given, it switches the pins
    on or off at the start of each step.  Without it the power never changes.
    """
    if dt_s <= 0:
        raise ValueError("dt_s must be positive")

    csv_file = None
    writer = None
    if csv_path:
        Path(csv_path).parent.mkdir(parents=True, exist_ok=True)  # create the folder if needed
        csv_file = open(csv_path, "w", newline="")
        writer = csv.writer(csv_file)
        writer.writerow([
            "time_s", "pin_id", "voltage_v", "current_a", "power_w",
            "heat_removed_w", "temperature_k", "coolant_outlet_k",
        ])

    total_energy_j = 0.0
    times = make_time_steps(duration_s, dt_s, duty_cycle)
    next_print_s = 0.0

    def write_row(t: float, pin: Pin) -> None:
        if writer:
            writer.writerow([
                f"{t:.3f}",
                pin.pin_id,
                f"{pin.voltage_v:.6f}",
                f"{pin.current_a:.6f}",
                f"{pin.power_w:.6f}",
                f"{pin.heat_removed_w:.6f}",
                f"{pin.temperature_k:.6f}",
                f"{pin.coolant_outlet_k:.6f}",
            ])

    try:
        for time_s, next_time_s in zip(times, times[1:]):
            step_s = next_time_s - time_s

            if duty_cycle:
                duty_cycle.switch_pins(pins, time_s)

            total_power_w = sum(p.power_w for p in pins)

            if time_s >= next_print_s - 1e-9:
                print_status(time_s, pins, total_power_w, total_energy_j)
                next_print_s += print_every_s

            for p in pins:
                write_row(time_s, p)

            for p in pins:
                p.update(step_s)

            total_energy_j += total_power_w * step_s

        # Final state at t = duration_s.
        total_power_w = sum(p.power_w for p in pins)
        print_status(times[-1], pins, total_power_w, total_energy_j)
        for p in pins:
            write_row(times[-1], p)
    finally:
        if csv_file:
            csv_file.close()

    return total_energy_j


def print_status(time_s: float, pins: list[Pin], total_power_w: float, total_energy_j: float) -> None:
    """Print one status line during the time loop."""
    temps = [p.temperature_k for p in pins]
    print(
        f"t={time_s:6.1f} s | "
        f"P_total={total_power_w / 1000.0:7.3f} kW | "
        f"E_total={total_energy_j / 3.6e6:7.3f} kWh | "
        f"T min/avg/max = {min(temps):7.2f} / {sum(temps) / len(temps):7.2f} / {max(temps):7.2f} K"
    )


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

def print_pin_table(pins: list[Pin]) -> None:
    """Print final electrical and thermal values for each pin.

    Q_r = hA * (T_p - T_c) is the heat removed to the coolant, and
    T_out = T_c + Q_r / (m_dot * c_p,coolant) is the coolant outlet temperature.
    """
    print()
    print(
        f"{'Pin':>4}  {'V (V)':>8}  {'I (A)':>9}  {'P (kW)':>8}  "
        f"{'R (Ohm)':>9}  {'Q_r (W)':>9}  {'T (K)':>10}  {'T_out (K)':>10}"
    )
    print("-" * 91)
    for p in pins:
        resistance_text = "inf" if math.isinf(p.resistance_ohm) else f"{p.resistance_ohm:.2f}"
        print(
            f"{p.pin_id:>4}  {p.voltage_v:>8.3f}  {p.current_a:>9.2f}  "
            f"{p.power_w / 1000.0:>8.3f}  {resistance_text:>9}  "
            f"{p.heat_removed_w:>9.1f}  {p.temperature_k:>10.2f}  {p.coolant_outlet_k:>10.2f}"
        )
    print("-" * 91)
    print(f"Total electrical power: {sum(p.power_w for p in pins) / 1000.0:.3f} kW")
    print(f"Total heat removed:     {sum(p.heat_removed_w for p in pins) / 1000.0:.3f} kW")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> None:
    if argv is None:
        argv = sys.argv[1:]

    # Each pin gets its own duty, for example:  pins 5 all=0.8333 pin1=0
    if argv and argv[0].lower() == "pins":
        from pin_duty import run_pins_cli

        run_pins_cli(argv, sim=sys.modules[__name__])
        return

    # One pin fails during the run:  fail pin1 inner
    if argv and argv[0].lower() == "fail":
        from run_failure import run_failure_cli

        run_failure_cli(argv, sim=sys.modules[__name__])
        return

    # Build the uniform 19-pin bundle, then apply any per-pin V/I overrides.
    powers_w = uniform_pin_powers(TOTAL_POWER_W)
    pins = make_bundle(powers_w)

    overrides = parse_pin_overrides(argv)
    apply_pin_overrides(pins, overrides)

    # Shared geometry / thermal constants (same for every pin).
    heat_capacity = steel_pin_heat_capacity(
        PIN_DIAMETER_M, ACTIVE_LENGTH_M, PIN_DENSITY_KG_M3, PIN_CP_J_KG_K
    )
    area_m2 = pin_surface_area(PIN_DIAMETER_M, ACTIVE_LENGTH_M)
    h_a_w_per_k = H_W_M2_K * area_m2
    time_constant_s = heat_capacity / h_a_w_per_k

    print("19-pin heater simulation (coolant heat sink)")
    print(
        f"Pin: D={PIN_DIAMETER_M * 1000.0:.2f} mm, L={ACTIVE_LENGTH_M * 1000.0:.0f} mm, "
        f"A={area_m2:.5f} m^2, h={H_W_M2_K:.0f} W/(m^2*K), hA={h_a_w_per_k:.3f} W/K"
    )
    print(
        f"Heat capacity: C={heat_capacity:.2f} J/K | "
        f"time constant: tau=C/hA={time_constant_s:.1f} s"
    )
    print(
        f"Coolant: T_c={COOLANT_TEMP_K:.2f} K, m_dot={COOLANT_MDOT_KG_S:.3f} kg/s per pin, "
        f"c_p={COOLANT_CP_J_KG_K:.0f} J/(kg*K)"
    )
    print(
        f"Initial pin temperature: {INITIAL_TEMP_K:.2f} K | "
        f"dt: {DT_S:.2f} s | duration: {DURATION_S:.0f} s"
    )
    print(f"Total power: {sum(p.power_w for p in pins) / 1000.0:.3f} kW")
    print(f"Steady state: T_p,ss = T_c + Q_g/hA = {COOLANT_TEMP_K:.2f} K + Q_g/{h_a_w_per_k:.3f} W/K")
    if overrides:
        print("Manual pin settings:")
        for pin_id in sorted(overrides):
            pin = pins[pin_id - 1]
            print(f"  pin{pin_id}: V={pin.voltage_v:.3f} V, I={pin.current_a:.2f} A, P={pin.power_w / 1000.0:.3f} kW")

    # Steady-state summary across pins (differs per pin only when overridden).
    ss_temps = [p.steady_state_temperature_k for p in pins]
    print(
        f"Steady-state pin temperature min/avg/max = "
        f"{min(ss_temps):.2f} / {sum(ss_temps) / len(ss_temps):.2f} / {max(ss_temps):.2f} K"
    )
    hot_pins = [p for p in pins if p.steady_state_temperature_k > MAX_PIN_TEMP_K]
    if hot_pins:
        print(
            f"WARNING: {len(hot_pins)} pin(s) exceed {MAX_PIN_TEMP_K:.2f} K at steady state "
            f"(max {max(p.steady_state_temperature_k for p in hot_pins):.2f} K)"
        )
    print()

    energy_j = simulate(pins, DURATION_S, DT_S, PRINT_EVERY_S, CSV_PATH)

    print_pin_table(pins)
    print()
    print(f"Total heat generated: {energy_j / 1e6:.3f} MJ ({energy_j / 3.6e6:.3f} kWh)")
    if CSV_PATH:
        print(f"Full history written to: {CSV_PATH}")


if __name__ == "__main__":
    main()
