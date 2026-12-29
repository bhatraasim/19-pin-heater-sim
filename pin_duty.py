"""Duty cycle: switch the heaters on and off in a repeating pattern.

How to run, giving each pin its own duty (fixed 240 V supply):
    python3 pin_sim.py pins 5 all=0.8333 pin1=0
        5 second period.  Pin 1 is off and every other pin is on 83.33% of the time.

    python3 pin_sim.py pins 5 all=0.8 pin1=0 pin8=0.95 time=120
        Pin 8 gets its own duty too, and the run lasts 120 seconds.
        Saved in results/base/ (or results/base_120s/ with time=120)

All the pins start their cycle together.  A pin with a smaller duty switches off
earlier, and a pin with duty 0 never switches on.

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

Formulas (worked out for each pin, using its own duty and power)
--------
1. On and off times:
       t_on  = D * t_p
       t_off = (1 - D) * t_p

2. Average power (P_on is always 2000 W, the heater rating):
       P_avg = D * P_on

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

PINS_USAGE = (
    "usage: python3 pin_sim.py pins <period_s> all=<duty> pin<N>=<duty> ... [time=<run_time_s>]\n"
    "       e.g. pins 5 all=0.8333 pin1=0"
)


class DutyCycle:
    """Switches every pin on and off, using its own duty.

    duties and on_powers_w hold one value for each pin: pin 1 first, then pin 2...
    """

    def __init__(
        self, duties: list[float], period_s: float, on_powers_w: list[float], resistance_ohm: float
    ) -> None:
        if not all(0 <= duty <= 1 for duty in duties):
            raise ValueError("every duty must be between 0 and 1 (0.8 means 80%)")
        if not 0 < period_s < math.inf:
            raise ValueError("period must be a positive number of seconds")

        self.duties = duties
        self.period_s = period_s
        self.on_powers_w = on_powers_w

        # Formula 1: how long each pin is on in one cycle.
        self.on_s = [duty * period_s for duty in duties]

        # Formula 2: average power of each pin.
        self.avg_powers_w = [duty * on_w for duty, on_w in zip(duties, on_powers_w)]

        # Formula 3: the (voltage, current) pair of each pin while it is on.
        self.on_inputs = [voltage_current_for_power(on_w, resistance_ohm) for on_w in on_powers_w]

    def is_on(self, pin_id: int, time_s: float) -> bool:
        """Formula 4: is this pin on at this time?"""
        # The tiny extra time hides rounding errors such as 9.9999999 instead of 10.
        time_in_cycle = (time_s + 1e-6) % self.period_s
        return time_in_cycle < self.on_s[pin_id - 1]

    def switch_pins(self, pins, time_s: float) -> None:
        """Give every pin its own voltage and current if it is on, or zero if it is off."""
        for pin in pins:
            if self.is_on(pin.pin_id, time_s):
                on_v, on_i = self.on_inputs[pin.pin_id - 1]
                pin.set_inputs(on_v, on_i)
            else:
                pin.set_inputs(0.0, 0.0)

    def switch_times(self, duration_s: float) -> list[float]:
        """Every moment when any pin switches on or off during the run."""
        times = []
        for cycle_number in range(math.ceil(duration_s / self.period_s)):
            cycle_start = cycle_number * self.period_s
            times.append(cycle_start)
            for on_s in set(self.on_s):
                times.append(cycle_start + on_s)
        return [time_s for time_s in times if time_s < duration_s]

    def settled_temperatures(self, pin) -> tuple[float, float, float]:
        """Formula 6: return (T_min, T_mean, T_max) of one pin once it has settled."""
        i = pin.pin_id - 1
        t_c = pin.coolant_temp_k
        h_a = pin.h_a_w_per_k
        tau = pin.time_constant_s
        off_s = self.period_s - self.on_s[i]

        heating = 1 - math.exp(-self.on_s[i] / tau)
        full_cycle = 1 - math.exp(-self.period_s / tau)

        t_max = t_c + (self.on_powers_w[i] / h_a) * heating / full_cycle
        t_min = t_c + (t_max - t_c) * math.exp(-off_s / tau)
        t_mean = t_c + self.avg_powers_w[i] / h_a
        return t_min, t_mean, t_max


def check_run_time(period_s: float, duration_s: float) -> None:
    """The run must be long enough for at least one full cycle."""
    if not 0 < duration_s < math.inf:
        raise ValueError("run time must be a positive number of seconds")
    if period_s > duration_s:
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


def print_temperature_check(cycle: DutyCycle, pins, sim) -> None:
    """Check the temperature limit."""
    # The hottest pin's peak matters for safety, not the average.
    peak = max(cycle.settled_temperatures(pin)[2] for pin in pins)
    if peak > sim.MAX_PIN_TEMP_K:
        print(f"WARNING: the hottest peak is {peak - sim.MAX_PIN_TEMP_K:.2f} K above "
              f"the {sim.MAX_PIN_TEMP_K:.2f} K limit")
    else:
        print(f"The hottest peak is {sim.MAX_PIN_TEMP_K - peak:.2f} K below "
              f"the {sim.MAX_PIN_TEMP_K:.2f} K limit")


# ---------------------------------------------------------------------------
# "pins" command: every pin gets its own duty
# ---------------------------------------------------------------------------

def parse_pin_duties(args: list[str], n_pins: int) -> tuple[list[float], float | None, str]:
    """Read 'all=0.8 pin1=0 time=120' and return (duties, run time, file name)."""
    given: dict[int, float] = {}    # duty of each pin that was named
    all_duty = None                 # duty of every pin that was not named
    run_time_s = None

    for arg in args:
        name, equals, text = arg.lower().partition("=")
        if not equals:
            raise ValueError(f"expected something like pin1=0.8, got {arg!r}")
        value = float(text)

        if name == "time":
            run_time_s = value
            continue
        if not 0 <= value <= 1:
            raise ValueError(f"{name}: duty must be between 0 and 1 (0.8 means 80%)")
        if name == "all":
            all_duty = value
        elif name.startswith("pin") and name[3:].isdigit() and 1 <= int(name[3:]) <= n_pins:
            given[int(name[3:])] = value
        else:
            raise ValueError(f"unknown name {name!r}: use all, time, or pin1 to pin{n_pins}")

    if all_duty is None and len(given) < n_pins:
        missing = [str(pin_id) for pin_id in range(1, n_pins + 1) if pin_id not in given]
        raise ValueError(f"no duty given for pin {', '.join(missing)} (add all=<duty> to set the rest)")

    duties = [given.get(pin_id, all_duty) for pin_id in range(1, n_pins + 1)]

    # File name such as all83.33_pin1-0
    parts = [] if all_duty is None else [f"all{all_duty * 100:g}"]
    parts += [f"pin{pin_id}-{duty * 100:g}" for pin_id, duty in sorted(given.items())]
    return duties, run_time_s, "_".join(parts)


def run_pins(duties: list[float], period_s: float, run_time_s: float | None, name: str, sim) -> None:
    """Run the simulation with one duty for each pin and a fixed 240 V supply."""
    duration_s = sim.DURATION_S if run_time_s is None else run_time_s
    folder = "base" if run_time_s is None else f"base_{run_time_s:g}s"
    csv_path = f"results/{folder}/pin_history_{name}_{period_s:g}s.csv"

    # The supply is fixed, so every heater gives its rated power while it is on.
    on_powers_w = [sim.HEATER_RATED_POWER_W] * sim.N_PINS
    cycle = DutyCycle(duties, period_s, on_powers_w, sim.PIN_RESISTANCE_OHM)
    check_run_time(period_s, duration_s)
    pins = sim.make_bundle(on_powers_w)

    on_v, on_i = cycle.on_inputs[0]
    print("19-pin heater simulation (each pin has its own duty)")
    print(f"While on, every pin gets {on_v:.0f} V, {on_i:.2f} A, {on_powers_w[0]:.0f} W")
    print(f"Period {period_s:g} s | run time {duration_s:g} s")
    print()
    print("Note: each line below is one instant, so it does not show the full swing.")
    energy_j = sim.simulate(
        pins, duration_s, sim.DT_S, sim.PRINT_EVERY_S, csv_path, duty_cycle=cycle
    )

    history = load_history(Path(csv_path))
    print()
    print("Lowest and highest temperatures are from the last cycle of the simulation.")
    print(f"{'Pin':>3} {'Duty (%)':>9} {'On (s)':>7} {'Off (s)':>8} {'Average (W)':>12} "
          f"{'Lowest (K)':>11} {'Highest (K)':>12}")
    for i, duty in enumerate(duties):
        low, high = last_cycle_min_max(history, [i + 1], period_s)
        print(f"{i + 1:>3} {duty * 100:>9.2f} {cycle.on_s[i]:>7.3f} {period_s - cycle.on_s[i]:>8.3f} "
              f"{cycle.avg_powers_w[i]:>12.1f} {low:>11.2f} {high:>12.2f}")
    print()

    total_w = sum(cycle.avg_powers_w)
    print(f"Total average power: {total_w / 1000:.2f} kW "
          f"(target {sim.TOTAL_POWER_W / 1000:g} kW, difference {(total_w - sim.TOTAL_POWER_W) / 1000:+.2f} kW)")
    print_temperature_check(cycle, pins, sim)
    print(f"Total heat generated: {energy_j / 1e6:.3f} MJ ({energy_j / 3.6e6:.3f} kWh)")
    print(f"Full history written to: {csv_path}")


def run_pins_cli(argv: list[str], sim) -> None:
    """Read 'pins <period_s> all=<duty> pin<N>=<duty> ...' and run it."""
    try:
        if len(argv) < 3:
            raise ValueError("pins needs a period and at least one duty")
        period_s = float(argv[1])
        duties, run_time_s, name = parse_pin_duties(argv[2:], sim.N_PINS)
        run_pins(duties, period_s, run_time_s, name, sim)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        print(PINS_USAGE, file=sys.stderr)
        raise SystemExit(2) from exc
