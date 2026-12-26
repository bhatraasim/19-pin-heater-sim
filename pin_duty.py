"""Duty cycle: switch the heaters on and off in a repeating pattern.

How to run:
    python3 pin_sim.py duty 0.5 10      (on for 50% of every 10 seconds)

All 19 pins switch on and off together.  The average power stays at 30 kW, so
the pins get extra power while they are on to make up for the time they are off.

Variables
---------
duty     : D, fraction of the time the heater is on (0.5 means 50%)
period_s : t_p, length of one full on + off cycle (s)
on_s     : t_on, time the heater is on in each cycle (s)
off_s    : t_off, time the heater is off in each cycle (s)
avg_w    : P_avg, average power per pin (W)
on_w     : P_on, power per pin while the heater is on (W)
on_v     : V_on, voltage while the heater is on (V)
on_i     : I_on, current while the heater is on (A)
T_c      : coolant temperature (K)
hA       : heat removed per kelvin of temperature difference (W/K)
tau      : time constant, how slowly the pin reacts to a change (s)

Formulas
--------
1. On and off times:
       t_on  = D * t_p
       t_off = (1 - D) * t_p

2. Power while on (keeps the average power the same):
       P_on = P_avg / D

3. Current and voltage while on (both are 0 while off):
       I_on = sqrt(P_on / R)
       V_on = I_on * R

4. Is the heater on at time t?
       on  if (t mod t_p) < t_on
       off otherwise

5. Pin temperature: not calculated here.  Pin.update() in pin_model.py already
   does it; it simply sees full power while on and zero power while off.

6. Highest and lowest temperature once the cycle has settled:
       T_max  = T_c + (P_on / hA) * (1 - exp(-t_on / tau)) / (1 - exp(-t_p / tau))
       T_min  = T_c + (T_max - T_c) * exp(-t_off / tau)
       T_mean = T_c + P_avg / hA
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

from pin_model import voltage_current_for_power
from plots.plot_results import load_history

USAGE = "usage: python3 pin_sim.py duty <fraction> <period_s>   e.g. duty 0.5 10"


class DutyCycle:
    """Turns all the pins on and off together."""

    def __init__(self, duty: float, period_s: float, avg_w: float, resistance_ohm: float) -> None:
        if not 0 < duty <= 1:
            raise ValueError("duty must be above 0 and at most 1 (0.5 means 50%)")
        if not 0 < period_s < math.inf:
            raise ValueError("period must be a positive number of seconds")

        self.duty = duty
        self.period_s = period_s
        self.avg_w = avg_w

        # Formula 1: on and off times.
        self.on_s = duty * period_s
        self.off_s = period_s - self.on_s

        # Formula 2: extra power while on, to make up for the off time.
        self.on_w = avg_w / duty

        # Formula 3: voltage and current that give this power.
        self.on_v, self.on_i = voltage_current_for_power(self.on_w, resistance_ohm)

    def is_on(self, time_s: float) -> bool:
        """Formula 4: is the heater on at this time?"""
        # The tiny extra time hides rounding errors such as 9.9999999 instead of 10.
        time_in_cycle = (time_s + 1e-6) % self.period_s
        return time_in_cycle < self.on_s

    def switch_pins(self, pins, time_s: float) -> None:
        """Give every pin full power if the heater is on, or zero if it is off."""
        for pin in pins:
            if self.is_on(time_s):
                pin.set_inputs(self.on_v, self.on_i)
            else:
                pin.set_inputs(0.0, 0.0)

    def settled_temperatures(self, pin) -> tuple[float, float, float]:
        """Formula 6: return (T_min, T_mean, T_max) once the cycle has settled."""
        t_c = pin.coolant_temp_k
        h_a = pin.h_a_w_per_k
        tau = pin.time_constant_s

        heating = 1 - math.exp(-self.on_s / tau)
        full_cycle = 1 - math.exp(-self.period_s / tau)

        t_max = t_c + (self.on_w / h_a) * heating / full_cycle
        t_min = t_c + (t_max - t_c) * math.exp(-self.off_s / tau)
        t_mean = t_c + self.avg_w / h_a
        return t_min, t_mean, t_max


def check_time_step(cycle: DutyCycle, dt_s: float, duration_s: float) -> None:
    """Make sure the heater only ever switches at the start of a time step."""
    for name, seconds in (("on time", cycle.on_s), ("period", cycle.period_s)):
        steps = seconds / dt_s
        if round(steps) < 1 or abs(steps - round(steps)) > 1e-6:
            raise ValueError(
                f"{name} is {seconds:g} s, but it must be a multiple of the {dt_s:g} s "
                "time step. Change the duty or period, or use a smaller DT_S in pin_sim.py"
            )
    if cycle.period_s > duration_s:
        raise ValueError(f"period must not be longer than the {duration_s:g} s simulation")


def last_cycle_min_max(csv_path: str, period_s: float) -> tuple[float, float]:
    """Read the lowest and highest temperature of all pins in the last cycle."""
    times, pins = load_history(Path(csv_path))
    last_cycle_start = times[-1] - period_s

    # Check every pin, because pins can differ (for example, if one is switched off).
    temps = []
    for pin in pins.values():
        for time_s, temp in zip(pin["time"], pin["temperature"]):
            if time_s >= last_cycle_start - 1e-6:
                temps.append(temp)

    return min(temps), max(temps)


def run_duty(duty: float, period_s: float, sim) -> None:
    """Run the 19-pin simulation with a duty cycle.  sim is the pin_sim module."""
    powers_w = sim.uniform_pin_powers(sim.TOTAL_POWER_W)
    pins = sim.make_bundle(powers_w)

    cycle = DutyCycle(duty, period_s, powers_w[0], sim.PIN_RESISTANCE_OHM)
    check_time_step(cycle, sim.DT_S, sim.DURATION_S)

    print("19-pin heater simulation (duty cycle, all pins switch together)")
    print(f"Duty: {duty * 100:g}% | on {cycle.on_s:g} s, off {cycle.off_s:g} s, period {period_s:g} s")
    print(f"Per pin while on: P={cycle.on_w:.1f} W, V={cycle.on_v:.3f} V, I={cycle.on_i:.2f} A")
    print(f"Total power: {cycle.on_w * len(pins) / 1000:.1f} kW while on, "
          f"{cycle.avg_w * len(pins) / 1000:.1f} kW on average")
    print("Note: each line below is one instant, so it does not show the full swing.")
    print()

    csv_path = f"results/pin_history_duty{duty * 100:g}_{period_s:g}s.csv"
    energy_j = sim.simulate(
        pins, sim.DURATION_S, sim.DT_S, sim.PRINT_EVERY_S, csv_path, duty_cycle=cycle
    )

    # Compare the simulation with the formulas.
    t_min, t_mean, t_max = cycle.settled_temperatures(pins[0])
    sim_min, sim_max = last_cycle_min_max(csv_path, period_s)

    print()
    print("Pin temperature      Formula (settled)   Simulation (last cycle)")
    print(f"  Lowest  (K)        {t_min:>17.2f}   {sim_min:>23.2f}")
    print(f"  Highest (K)        {t_max:>17.2f}   {sim_max:>23.2f}")
    print(f"  Average (K)        {t_mean:>17.2f}")
    print()

    # The peak matters for safety, not the average.
    if t_max > sim.MAX_PIN_TEMP_K:
        print(f"WARNING: the peak is {t_max - sim.MAX_PIN_TEMP_K:.2f} K above "
              f"the {sim.MAX_PIN_TEMP_K:.2f} K limit")
    else:
        print(f"The peak is {sim.MAX_PIN_TEMP_K - t_max:.2f} K below the {sim.MAX_PIN_TEMP_K:.2f} K limit")

    print(f"Total heat generated: {energy_j / 1e6:.3f} MJ ({energy_j / 3.6e6:.3f} kWh)")
    print(f"Full history written to: {csv_path}")


def run_duty_cli(argv: list[str], sim) -> None:
    """Read 'duty <fraction> <period_s>' from the command line and run it."""
    try:
        if len(argv) != 3:
            raise ValueError("duty needs two numbers")
        run_duty(float(argv[1]), float(argv[2]), sim)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        raise SystemExit(2) from exc
