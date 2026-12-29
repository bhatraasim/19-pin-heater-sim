"""The "fail" command: run a simulation where one pin fails, and print the results.

How to run:
    python3 pin_sim.py fail pin1
        Pin 1 fails at 120 s and nobody reacts.             Saved in results/failure/

    python3 pin_sim.py fail pin1 recover
        All the working pins take its load.                 Saved in results/failure-1/

    python3 pin_sim.py fail pin1 inner
        Only the inner pins (2 to 7) take its load.         Saved in results/failure-2/

The rules for sharing the load are in pin_recovery.py.
The failure itself, and how it is noticed, is in pin_failure.py.
"""

from __future__ import annotations

import sys
from pathlib import Path

from pin_failure import FailingDutyCycle
from pin_recovery import share_with_all, share_with_inner
from plots.plot_results import describe_pin_group, load_history

RUN_TIME_S = 240.0    # total length of the run (s)
FAIL_TIME_S = 120.0   # the moment the pin fails (s)
PERIOD_S = 5.0        # length of one full on + off cycle (s)
DELAY_S = 2.0         # how long a pin must have 0 A before we act (s), assumed

# Word in the command: (rule for the new duties, results folder, explanation)
# To add a scenario, write a rule in pin_recovery.py and add a line here.
SCENARIOS = {
    "": (None, "failure", "nobody reacts"),
    "recover": (share_with_all, "failure-1", "all working pins take the load"),
    "inner": (share_with_inner, "failure-2", "only the inner pins take the load"),
}

USAGE = "usage: python3 pin_sim.py fail pin<N> [recover | inner]      e.g. fail pin1 inner"


def one_cycle_summary(pin_data, start_s: float, end_s: float) -> tuple[float, float, float]:
    """Return (average power, lowest and highest temperature) of a pin from start_s to end_s."""
    times = pin_data["time"]
    energy_j = 0.0
    temps = []
    for i, time_s in enumerate(times):
        if start_s - 1e-6 <= time_s <= end_s + 1e-6:
            temps.append(pin_data["temperature"][i])
            if time_s < end_s - 1e-6:
                energy_j += pin_data["power"][i] * (times[i + 1] - time_s)
    return energy_j / (end_s - start_s), min(temps), max(temps)


def print_events(cycle: FailingDutyCycle) -> None:
    """Show when the pin failed, when it was noticed, and which duties changed."""
    failed = cycle.failed_pin_id
    print()
    print("What happened")
    print(f"{cycle.fail_time_s:>6g} s  pin {failed} fails")
    print(f"{cycle.noticed_s:>6g} s  failure noticed: pin {failed} should be on but has 0 A")
    print(f"{cycle.recover_s:>6g} s  next cycle starts with the new duties:")

    # Put the working pins with the same new duty together.
    groups: dict[float, list[int]] = {}
    for pin_id, new_duty in enumerate(cycle.new_duties, start=1):
        if pin_id != failed:
            groups.setdefault(new_duty, []).append(pin_id)
    for new_duty, pin_ids in groups.items():
        old_duty = cycle.duties[pin_ids[0] - 1]
        print(f"          {describe_pin_group(pin_ids)}: {old_duty * 100:.1f}% to {new_duty * 100:.1f}%")


def print_cycle_table(title: str, history, end_s: float, cycle: FailingDutyCycle, sim) -> None:
    """Show the power and temperature of every pin in the cycle that ends at end_s."""
    start_s = end_s - cycle.period_s
    print()
    print(f"{title} (cycle from {start_s:g} to {end_s:g} s)")
    print(f"{'Pin':>3} {'Average (W)':>12} {'Lowest (K)':>11} {'Highest (K)':>12}")

    total_w = 0.0
    hottest = 0.0
    for pin_id in sorted(history):
        avg_w, low, high = one_cycle_summary(history[pin_id], start_s, end_s)
        total_w += avg_w
        hottest = max(hottest, high)
        note = "  <- failed" if pin_id == cycle.failed_pin_id and end_s > cycle.fail_time_s else ""
        print(f"{pin_id:>3} {avg_w:>12.1f} {low:>11.2f} {high:>12.2f}{note}")

    print(f"Total average power: {total_w / 1000:.2f} kW")
    print(f"Hottest pin: {hottest:.2f} K (limit {sim.MAX_PIN_TEMP_K:.2f} K)")
    if hottest > sim.MAX_PIN_TEMP_K:
        print(f"WARNING: the hottest pin is {hottest - sim.MAX_PIN_TEMP_K:.2f} K above the limit")


def run_failure(failed_pin_id: int, scenario: str, sim) -> None:
    """All pins share 30 kW, then one pin fails.  scenario is a word from SCENARIOS."""
    rule, folder, explanation = SCENARIOS[scenario]

    # Every working heater gives 2000 W while on, so:  duty = 30000 / (19 * 2000) = 78.9%
    duty = sim.TOTAL_POWER_W / (sim.N_PINS * sim.HEATER_RATED_POWER_W)
    duties = [duty] * sim.N_PINS
    on_powers_w = [sim.HEATER_RATED_POWER_W] * sim.N_PINS

    cycle = FailingDutyCycle(duties, PERIOD_S, on_powers_w, sim.PIN_RESISTANCE_OHM,
                             failed_pin_id, FAIL_TIME_S)
    if rule is not None:
        cycle.recover_with(rule(duties, failed_pin_id), DELAY_S)

    name_end = f"_{scenario}" if scenario else ""
    csv_path = f"results/{folder}/pin_history_fail_pin{failed_pin_id}{name_end}.csv"

    print(f"19-pin heater simulation (pin {failed_pin_id} fails at {FAIL_TIME_S:g} s, {explanation})")
    print(f"Duty {duty * 100:.1f}% | period {PERIOD_S:g} s | run time {RUN_TIME_S:g} s")
    print()
    print("Note: each line below is one instant, so it does not show the full swing.")
    pins = sim.make_bundle(on_powers_w)
    sim.simulate(pins, RUN_TIME_S, sim.DT_S, sim.PRINT_EVERY_S, csv_path, duty_cycle=cycle)

    _times, history = load_history(Path(csv_path))
    if cycle.recover_s is not None:
        print_events(cycle)
    print_cycle_table("Before the failure", history, FAIL_TIME_S, cycle, sim)
    if cycle.recover_s is not None:
        print_cycle_table("Last cycle before the recovery", history, cycle.recover_s, cycle, sim)
    print_cycle_table("End of the run", history, RUN_TIME_S, cycle, sim)

    print()
    print(f"Full history written to: {csv_path}")


def run_failure_cli(argv: list[str], sim) -> None:
    """Read 'fail pin<N> [recover | inner]' and run it."""
    words = [arg.lower() for arg in argv[1:]] + ["", ""]
    name, scenario = words[0], words[1]
    number = name.removeprefix("pin")

    pin_ok = name.startswith("pin") and number.isdigit() and 1 <= int(number) <= sim.N_PINS
    if not pin_ok or scenario not in SCENARIOS or len(argv) > 3:
        print(f"error: expected a pin from pin1 to pin{sim.N_PINS}, then nothing, recover or inner",
              file=sys.stderr)
        print(USAGE, file=sys.stderr)
        raise SystemExit(2)
    run_failure(int(number), scenario, sim)
