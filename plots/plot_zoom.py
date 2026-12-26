"""Zoomed per-pin graph for duty cycle runs.

The full graph squeezes every on/off cycle into one small panel, so the
temperature looks like a thick flat line.  This graph shows only the last few
cycles, so the rise (heater on) and the fall (heater off) are easy to see.

plots/plot_all.py draws it automatically for every duty cycle CSV.
"""

from __future__ import annotations

import math
from pathlib import Path

from plot_by_pin import _ring_for_pin
from plot_results import load_history

CYCLES_TO_SHOW = 4    # change this to see more or fewer cycles

LINE_COLOR = "#257de0"
HEATER_ON_COLOR = "#f47230"


def find_on_times(data) -> list[float]:
    """Return every time the heater switched from off to on."""
    on_times = []
    for i in range(1, len(data["time"])):
        if data["power"][i - 1] == 0 and data["power"][i] > 0:
            on_times.append(data["time"][i])
    return on_times


def plot_zoom(csv_path: Path, output_path: Path) -> None:
    """Draw the last few cycles of every pin.  Does nothing if there are no cycles."""
    _times, pins = load_history(csv_path)

    # The period is the time between two switch-ons.
    on_times = max((find_on_times(data) for data in pins.values()), key=len)
    if len(on_times) < 2:
        return
    period_s = on_times[-1] - on_times[-2]
    start_s = max(0.0, _times[-1] - CYCLES_TO_SHOW * period_s)

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ncols = 5
    nrows = math.ceil(len(pins) / ncols)
    fig, axes = plt.subplots(nrows, ncols, figsize=(16, 2.9 * nrows), sharex=True, sharey=True)

    for ax, pin_id in zip(axes.flat, sorted(pins)):
        data = pins[pin_id]

        # Keep only the rows inside the zoom window.
        rows = [i for i, time_s in enumerate(data["time"]) if time_s >= start_s - 1e-6]
        times = [data["time"][i] for i in rows]
        temps = [data["temperature"][i] for i in rows]
        heater_on = [data["power"][i] > 0 for i in rows]

        # Shade each time step where the heater is on.
        for i in range(len(times) - 1):
            if heater_on[i]:
                ax.axvspan(times[i], times[i + 1], color=HEATER_ON_COLOR, alpha=0.18, linewidth=0)

        ax.plot(times, temps, color=LINE_COLOR, linewidth=2)

        ring = _ring_for_pin(pin_id)
        name = f"Pin {pin_id} ({ring})" if ring else f"Pin {pin_id}"
        ax.set_title(f"{name} | {min(temps):.1f} to {max(temps):.1f} K", fontsize=9)
        ax.set_xlim(start_s, times[-1])
        ax.margins(y=0.1)
        ax.locator_params(axis="both", nbins=5)    # fewer numbers, so they do not overlap
        ax.grid(True, alpha=0.25)
        ax.tick_params(labelsize=8)

    # Hide the empty panels after the last pin.
    for ax in axes.flat[len(pins):]:
        ax.axis("off")

    fig.suptitle(
        f"Last {CYCLES_TO_SHOW} cycles of every pin ({csv_path.name})\n"
        "Shaded = heater on, temperature rises.  White = heater off, temperature falls."
    )
    fig.supxlabel("Time (s)")
    fig.supylabel("Temperature (K)")
    fig.tight_layout(rect=(0.02, 0.01, 1, 1))    # leave room for the axis names
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
    print(f"Saved zoomed graph to {output_path}")
