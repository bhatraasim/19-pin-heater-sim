"""Duty, voltage and total heat around the moment a heater fails.

Every value is measured from the simulation CSV, one value for each on/off cycle:
    duty    = time the pin was on in the cycle / length of the cycle
    voltage = voltage of the pin while it was on (0 if it never came on)
    heat    = heat made by all the pins in the cycle / length of the cycle

plots/plot_all.py draws it automatically for every CSV where a pin fails.
"""

from __future__ import annotations

from pathlib import Path

from plot_duty_by_pin import duty_of_each_cycle
from plot_results import describe_pin_group, load_history
from plot_zoom import find_on_times

SHOW_BEFORE_S = 20.0    # how much of the run to show before the failure (s)
SHOW_AFTER_S = 40.0     # how much of the run to show after the failure (s)

WORKING_COLORS = ("#257de0", "#00b894", "#6a4ce2")    # one for each group of working pins
FAILED_COLOR = "#dc3c3d"
HEAT_COLOR = "#222222"


def voltage_of_each_cycle(data, period_s: float, n_cycles: int) -> list[float]:
    """Return the voltage (V) of one pin while it was on, for every cycle."""
    voltages = [0.0] * n_cycles
    for time_s, voltage_v in zip(data["time"], data["voltage"]):
        cycle = int((time_s + 1e-3) // period_s)
        if cycle < n_cycles:
            voltages[cycle] = max(voltages[cycle], voltage_v)
    return voltages


def heat_of_each_cycle(pins, period_s: float, n_cycles: int) -> list[float]:
    """Return the average heat rate (kW) of all the pins together, for every cycle."""
    energy_j = [0.0] * n_cycles
    for data in pins.values():
        times = data["time"]
        for i in range(len(times) - 1):
            cycle = int((times[i] + 1e-3) // period_s)
            if cycle < n_cycles:
                energy_j[cycle] += data["power"][i] * (times[i + 1] - times[i])
    return [energy / period_s / 1000 for energy in energy_j]


def find_fail_time(failed_data, working_data) -> float:
    """The first moment the working pin is on but the failed pin never comes on again."""
    last_on_s = max(t for t, p in zip(failed_data["time"], failed_data["power"]) if p > 0)
    return min(t for t, p in zip(working_data["time"], working_data["power"])
               if p > 0 and t > last_on_s)


def plot_response(csv_path: Path, output_path: Path) -> None:
    """Draw duty, voltage and heat around the failure.  Does nothing if no pin fails."""
    _times, pins = load_history(csv_path)

    # The period is the time between two switch-ons.
    on_times = max((find_on_times(data) for data in pins.values()), key=len)
    if len(on_times) < 2:
        return
    period_s = on_times[-1] - on_times[-2]

    # A failed pin was on in the first cycle and is off in the last one.
    duties = {pin_id: duty_of_each_cycle(pins[pin_id], period_s) for pin_id in sorted(pins)}
    failed = [pin_id for pin_id, values in duties.items() if values[0] > 0 and values[-1] == 0]
    working = [pin_id for pin_id, values in duties.items() if values[-1] > 0]
    if not failed or not working:
        return

    n_cycles = len(duties[working[0]])
    fail_s = find_fail_time(pins[failed[0]], pins[working[0]])
    heat_kw = heat_of_each_cycle(pins, period_s, n_cycles)

    # Start of every cycle, counted from the failure.
    edges = [cycle * period_s - fail_s for cycle in range(n_cycles + 1)]

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, (ax_duty, ax_voltage, ax_heat) = plt.subplots(3, 1, figsize=(10, 10), sharex=True)

    def draw(ax, values, color, label=None):
        # Each value holds for one full cycle, so repeat the last one to reach the end.
        ax.plot(edges, values + [values[-1]], color=color, linewidth=2.2,
                drawstyle="steps-post", label=label)

    # Working pins with the same duty in every cycle form one group.
    same_duty: dict[tuple[float, ...], list[int]] = {}
    for pin_id in working:
        same_duty.setdefault(tuple(duties[pin_id]), []).append(pin_id)
    groups = [(group, WORKING_COLORS[i % len(WORKING_COLORS)])
              for i, group in enumerate(same_duty.values())]
    groups.append((failed, FAILED_COLOR))

    for group, color in groups:
        for pin_id in group:
            # Name the group once, not once for every pin.
            label = describe_pin_group(group) if pin_id == group[0] else None
            draw(ax_duty, duties[pin_id], color, label)
            draw(ax_voltage, voltage_of_each_cycle(pins[pin_id], period_s, n_cycles), color)
    draw(ax_heat, heat_kw, HEAT_COLOR)

    # Write the heat of the last full cycle before the failure, and at the end of the run.
    before_kw = [kw for kw, end in zip(heat_kw, edges[1:]) if end <= 1e-6][-1]
    after_kw = heat_kw[-1]
    ax_heat.annotate(f"{before_kw:.2f} kW", (-SHOW_BEFORE_S, before_kw), xytext=(6, 6),
                     textcoords="offset points")
    ax_heat.annotate(f"{after_kw:.2f} kW", (SHOW_AFTER_S, after_kw), xytext=(-6, 6),
                     textcoords="offset points", ha="right")

    # If the heat came back after the failure, write the lowest value too.
    lowest_kw = min(heat_kw)
    if lowest_kw < after_kw - 0.05:
        lowest_end = edges[heat_kw.index(lowest_kw) + 1]
        ax_heat.annotate(f"{lowest_kw:.2f} kW", (lowest_end, lowest_kw), xytext=(6, -3),
                         textcoords="offset points")

    ax_duty.set_ylabel("Input: duty (%)")
    ax_duty.set_ylim(-4, 104)
    ax_voltage.set_ylabel("Input: voltage while on (V)")
    ax_voltage.set_ylim(-10, 265)
    ax_heat.set_ylabel("Output: heat rate (kW)")
    ax_heat.set_ylim(min(heat_kw) - 1, max(heat_kw) + 1)
    ax_heat.set_xlabel("Time after one heater fails (s)")
    ax_heat.set_xlim(-SHOW_BEFORE_S, SHOW_AFTER_S)

    for ax in (ax_duty, ax_voltage, ax_heat):
        ax.axvline(0, color="#999999", linewidth=1)    # the moment of the failure
        ax.grid(True, alpha=0.25)
        ax.spines[["top", "right"]].set_visible(False)

    fig.legend(loc="lower center", ncol=len(groups), frameon=False)
    fig.suptitle(
        f"Input and output around the failure at {fail_s:g} s ({csv_path.name})\n"
        f"Measured from the simulation, one value for each {period_s:g} s cycle"
    )
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
    print(f"Saved response graph to {output_path}")
