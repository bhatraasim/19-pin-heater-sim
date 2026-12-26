"""Duty cycle: switch the heaters on and off in a repeating pattern.

How to run:
    python3 pin_sim.py duty 0.5 10
        All 19 pins, on for 50% of every 10 seconds.
        Saved in results/base/

    python3 pin_sim.py option3 1750 duty 0.8 5
        Middle pin off, inner pins 1750 W each, outer pins share the rest,
        on for 80% of every 5 seconds.  Saved in results/center_off/

    python3 pin_sim.py option3 1750 duty 0.8 5 120
        The same, but run for 120 seconds instead of the normal DURATION_S.
        Saved in its own folder: results/center_off_120s/

All the pins switch on and off together, but each pin can have its own power.
The average power stays at 30 kW, so the pins get extra power while they are on
to make up for the time they are off.

Variables
---------
duty     : D, fraction of the time the heater is on (0.5 means 50%)
period_s : t_p, length of one full on + off cycle (s)
on_s     : t_on, time the heater is on in each cycle (s)
off_s    : t_off, time the heater is off in each cycle (s)
avg_w    : P_avg, average power of a pin (W)
on_w     : P_on, power of a pin while the heater is on (W)
on_v     : V_on, voltage while the heater is on (V)
on_i     : I_on, current while the heater is on (A)
T_c      : coolant temperature (K)
hA       : heat removed per kelvin of temperature difference (W/K)
tau      : time constant, how slowly the pin reacts to a change (s)

Formulas (2, 3 and 6 are worked out for each pin, using its own power)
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

With option 3 the average powers come from pin_scenarios.py:
       P_middle = 0
       P_inner  = the chosen value (for example 1750 W)
       P_outer  = (30000 - 6 * P_inner) / 12
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

from pin_layout import RING_PIN_IDS
from pin_model import voltage_current_for_power
from pin_scenarios import parse_scenario_args, scenario_csv_path, scenario_powers
from plots.plot_results import load_history

USAGE = (
    "usage: python3 pin_sim.py duty <fraction> <period_s> [run_time_s]           e.g. duty 0.5 10\n"
    "       python3 pin_sim.py <option> duty <fraction> <period_s> [run_time_s]  e.g. option3 1750 duty 0.8 5 120"
)


class DutyCycle:
    """Turns all the pins on and off together.

    avg_powers_w holds the average power of each pin: pin 1 first, then pin 2...
    """

    def __init__(
        self, duty: float, period_s: float, avg_powers_w: list[float], resistance_ohm: float
    ) -> None:
        if not 0 < duty <= 1:
            raise ValueError("duty must be above 0 and at most 1 (0.5 means 50%)")
        if not 0 < period_s < math.inf:
            raise ValueError("period must be a positive number of seconds")

        self.duty = duty
        self.period_s = period_s
        self.avg_powers_w = avg_powers_w

        # Formula 1: on and off times.
        self.on_s = duty * period_s
        self.off_s = period_s - self.on_s

        # Formula 2: extra power while on, to make up for the off time.
        self.on_powers_w = [avg_w / duty for avg_w in avg_powers_w]

        # Formula 3: the (voltage, current) pair that gives each pin its power.
        self.on_inputs = [voltage_current_for_power(on_w, resistance_ohm) for on_w in self.on_powers_w]

    def is_on(self, time_s: float) -> bool:
        """Formula 4: is the heater on at this time?"""
        # The tiny extra time hides rounding errors such as 9.9999999 instead of 10.
        time_in_cycle = (time_s + 1e-6) % self.period_s
        return time_in_cycle < self.on_s

    def switch_pins(self, pins, time_s: float) -> None:
        """Give every pin its own full power if the heater is on, or zero if it is off."""
        for pin in pins:
            if self.is_on(time_s):
                on_v, on_i = self.on_inputs[pin.pin_id - 1]
                pin.set_inputs(on_v, on_i)
            else:
                pin.set_inputs(0.0, 0.0)

    def settled_temperatures(self, pin) -> tuple[float, float, float]:
        """Formula 6: return (T_min, T_mean, T_max) of one pin once it has settled."""
        avg_w = self.avg_powers_w[pin.pin_id - 1]
        on_w = self.on_powers_w[pin.pin_id - 1]
        t_c = pin.coolant_temp_k
        h_a = pin.h_a_w_per_k
        tau = pin.time_constant_s

        heating = 1 - math.exp(-self.on_s / tau)
        full_cycle = 1 - math.exp(-self.period_s / tau)

        t_max = t_c + (on_w / h_a) * heating / full_cycle
        t_min = t_c + (t_max - t_c) * math.exp(-self.off_s / tau)
        t_mean = t_c + avg_w / h_a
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


def last_cycle_min_max(history, pin_ids, period_s: float) -> tuple[float, float]:
    """Lowest and highest simulated temperature of the given pins in the last cycle."""
    times, pins = history
    last_cycle_start = times[-1] - period_s

    temps = []
    for pin_id in pin_ids:
        for time_s, temp in zip(pins[pin_id]["time"], pins[pin_id]["temperature"]):
            if time_s >= last_cycle_start - 1e-6:
                temps.append(temp)

    return min(temps), max(temps)


def print_power_table(cycle: DutyCycle) -> None:
    """Show the power, voltage and current of each ring of pins."""
    print(f"{'Ring':<7} {'Pins':>4} {'Average (W)':>12} {'While on (W)':>13} {'V on':>7} {'I on (A)':>9}")
    for ring, pin_ids in RING_PIN_IDS.items():
        # Pins in the same ring are identical, so the first one is enough.
        i = pin_ids[0] - 1
        on_v, on_i = cycle.on_inputs[i]
        print(f"{ring:<7} {len(pin_ids):>4} {cycle.avg_powers_w[i]:>12.1f} "
              f"{cycle.on_powers_w[i]:>13.1f} {on_v:>7.3f} {on_i:>9.2f}")
    print(f"Total power: {sum(cycle.on_powers_w) / 1000:.1f} kW while on, "
          f"{sum(cycle.avg_powers_w) / 1000:.1f} kW on average")


def print_temperature_table(cycle: DutyCycle, pins, csv_path: str) -> None:
    """Compare the formulas with the simulation for each ring of pins."""
    history = load_history(Path(csv_path))

    print("Pin temperature (K)      Formula (settled)      Simulation (last cycle)")
    print(f"{'Ring':<7} {'Average':>9} {'Lowest':>10} {'Highest':>9} {'Lowest':>14} {'Highest':>9}")
    for ring, pin_ids in RING_PIN_IDS.items():
        t_min, t_mean, t_max = cycle.settled_temperatures(pins[pin_ids[0] - 1])
        sim_min, sim_max = last_cycle_min_max(history, pin_ids, cycle.period_s)
        print(f"{ring:<7} {t_mean:>9.2f} {t_min:>10.2f} {t_max:>9.2f} {sim_min:>14.2f} {sim_max:>9.2f}")


def run_duty(duty: float, period_s: float, sim, option: str | None = None,
             inner_power_w: float | None = None, run_time_s: float | None = None) -> None:
    """Run the 19-pin simulation with a duty cycle.  sim is the pin_sim module.

    Without an option all 19 pins share the power equally.  With an option the
    middle pin is off and pin_scenarios.py decides the power of the other pins.

    run_time_s is how long to simulate.  Without it, DURATION_S is used.
    """
    # A run with its own time gets its own folder, so it never overwrites the others.
    if run_time_s is None:
        duration_s = sim.DURATION_S
        folder_end = ""
    else:
        duration_s = run_time_s
        folder_end = f"_{run_time_s:g}s"

    duty_name = f"duty{duty * 100:g}_{period_s:g}s"
    if option is None:
        title = "all 19 pins on"
        powers_w = sim.uniform_pin_powers(sim.TOTAL_POWER_W)
        csv_path = f"results/base{folder_end}/pin_history_{duty_name}.csv"
    else:
        title = f"{option}, middle pin off"
        powers_w = scenario_powers(option, sim.TOTAL_POWER_W, inner_power_w)
        option_name = Path(scenario_csv_path(option, inner_power_w)).stem
        csv_path = f"results/center_off{folder_end}/{option_name}_{duty_name}.csv"

    pins = sim.make_bundle(powers_w)
    cycle = DutyCycle(duty, period_s, powers_w, sim.PIN_RESISTANCE_OHM)
    check_time_step(cycle, sim.DT_S, duration_s)

    print(f"19-pin heater simulation (duty cycle, {title})")
    print(f"Duty: {duty * 100:g}% | on {cycle.on_s:g} s, off {cycle.off_s:g} s, period {period_s:g} s | "
          f"run time {duration_s:g} s")
    print()
    print_power_table(cycle)
    print()
    print("Note: each line below is one instant, so it does not show the full swing.")
    energy_j = sim.simulate(
        pins, duration_s, sim.DT_S, sim.PRINT_EVERY_S, csv_path, duty_cycle=cycle
    )
    print()
    print_temperature_table(cycle, pins, csv_path)
    print()

    # The hottest pin's peak matters for safety, not the average.
    peak = max(cycle.settled_temperatures(pin)[2] for pin in pins)
    if peak > sim.MAX_PIN_TEMP_K:
        print(f"WARNING: the hottest peak is {peak - sim.MAX_PIN_TEMP_K:.2f} K above "
              f"the {sim.MAX_PIN_TEMP_K:.2f} K limit")
    else:
        print(f"The hottest peak is {sim.MAX_PIN_TEMP_K - peak:.2f} K below "
              f"the {sim.MAX_PIN_TEMP_K:.2f} K limit")

    print(f"Total heat generated: {energy_j / 1e6:.3f} MJ ({energy_j / 3.6e6:.3f} kWh)")
    print(f"Full history written to: {csv_path}")


def run_duty_cli(argv: list[str], sim) -> None:
    """Read '[option] duty <fraction> <period_s> [run_time_s]' from the command line and run it."""
    try:
        # Everything before the word "duty" is the option, everything after is numbers.
        split = [arg.lower() for arg in argv].index("duty")
        option_args, duty_args = argv[:split], argv[split + 1:]
        if len(duty_args) not in (2, 3):
            raise ValueError("duty needs two numbers, and an optional run time")
        numbers = [float(arg) for arg in duty_args]
        duty, period_s = numbers[0], numbers[1]
        run_time_s = numbers[2] if len(numbers) == 3 else None
        if run_time_s is not None and not 0 < run_time_s < math.inf:
            raise ValueError("run time must be a positive number of seconds")

        option, inner_power_w = None, None
        if option_args:
            option, inner_power_w = parse_scenario_args(option_args)

        run_duty(duty, period_s, sim, option, inner_power_w, run_time_s)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        raise SystemExit(2) from exc
