"""Duty cycle of every pin over time, with one panel per pin.

The duty is measured from the simulation data, one value for each cycle:
    duty = time the pin was on in the cycle / length of the cycle

plots/plot_all.py draws it automatically for every duty cycle CSV.
"""

from __future__ import annotations

import math
from pathlib import Path

from plot_by_pin import _ring_for_pin
from plot_results import load_history
from plot_zoom import find_on_times

WORKING_COLOR = "#257de0"    # duty never changed
CHANGED_COLOR = "#dc3c3d"    # duty changed during the run, for example a failed pin


def duty_of_each_cycle(data, period_s: float) -> list[float]:
    """Return the duty (%) of one pin in every cycle of the run."""
    times = data["time"]
    n_cycles = round(times[-1] / period_s)
    on_s = [0.0] * n_cycles    # time the pin was on in each cycle

    for i in range(len(times) - 1):
        # The tiny extra time hides rounding errors such as 9.9999999 instead of 10.
        cycle = int((times[i] + 1e-3) // period_s)
        if data["power"][i] > 0 and cycle < n_cycles:
            on_s[cycle] += times[i + 1] - times[i]

    return [seconds / period_s * 100 for seconds in on_s]


def plot_duty_by_pin(csv_path: Path, output_path: Path) -> None:
    """Draw the duty of every pin.  Does nothing if the pins never switch."""
    _times, pins = load_history(csv_path)

    # The period is the time between two switch-ons.
    on_times = max((find_on_times(data) for data in pins.values()), key=len)
    if len(on_times) < 2:
        return
    period_s = on_times[-1] - on_times[-2]

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ncols = 5
    nrows = math.ceil(len(pins) / ncols)
    fig, axes = plt.subplots(nrows, ncols, figsize=(16, 2.9 * nrows), sharex=True, sharey=True)

    for ax, pin_id in zip(axes.flat, sorted(pins)):
        duties = duty_of_each_cycle(pins[pin_id], period_s)
        edges = [cycle * period_s for cycle in range(len(duties) + 1)]
        first, last = duties[0], duties[-1]
        changed = abs(last - first) > 0.1

        # Each value holds for one full cycle, so repeat the last one to reach the end.
        ax.plot(edges, duties + [last], drawstyle="steps-post", linewidth=2,
                color=CHANGED_COLOR if changed else WORKING_COLOR)

        ring = _ring_for_pin(pin_id)
        name = f"Pin {pin_id} ({ring})" if ring else f"Pin {pin_id}"
        value = f"{first:.1f}% to {last:.1f}%" if changed else f"{last:.1f}%"
        ax.set_title(f"{name} | {value}", fontsize=9)
        ax.set_xlim(0, edges[-1])
        ax.set_ylim(-4, 104)
        ax.grid(True, alpha=0.25)
        ax.tick_params(labelsize=8)

    # Hide the empty panels after the last pin.
    for ax in axes.flat[len(pins):]:
        ax.axis("off")

    fig.suptitle(
        f"Duty cycle of every pin, {period_s:g} s period ({csv_path.name})\n"
        "Blue = duty stayed the same.  Red = duty changed during the run."
    )
    fig.supxlabel("Time (s)")
    fig.supylabel("Duty cycle (%)")
    fig.tight_layout(rect=(0.02, 0.01, 1, 1))    # leave room for the axis names
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
    print(f"Saved duty cycle graph to {output_path}")
