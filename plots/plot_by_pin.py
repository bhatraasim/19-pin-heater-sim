"""Per-pin temperature grid: every pin gets its own panel.

All pins are visible individually even when several pins have identical
values.  Each panel shows one highlighted pin plus faint grey lines for every
other pin, so comparisons are still possible.
"""

from __future__ import annotations

import math
from pathlib import Path

from plot_results import load_history

MAX_PIN_TEMP_K = 673.15

try:
    from pin_layout import RING_PIN_IDS
except ImportError:
    RING_PIN_IDS = {}


def _ring_for_pin(pin_id: int) -> str | None:
    for ring, pin_ids in RING_PIN_IDS.items():
        if pin_id in pin_ids:
            return "centre" if ring == "center" else ring
    return None


def plot_per_pin_history(csv_path: Path, output_path: Path) -> None:
    """Create a grid with one temperature panel for every pin."""
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError as exc:
        raise SystemExit(
            "matplotlib is required. Run with:\n"
            "  uv run plots/plot_all.py\n"
            "or install it with:\n"
            "  python3 -m pip install matplotlib"
        ) from exc

    _times, pins = load_history(csv_path)
    ordered = sorted(pins)
    n_pins = len(ordered)
    ncols = 5
    nrows = math.ceil((n_pins + 1) / ncols)

    fig, axes = plt.subplots(
        nrows,
        ncols,
        figsize=(16, 2.75 * nrows),
        sharex=True,
        sharey=True,
    )
    flat_axes = axes.flat

    all_temps = [v for data in pins.values() for v in data["temperature"]]
    top_temp = max(MAX_PIN_TEMP_K + 5.0, max(all_temps) * 1.05)
    bottom_temp = max(0.0, min(all_temps) - 25.0)
    color_map = plt.get_cmap("tab20")

    for index, pin_id in enumerate(ordered):
        ax = flat_axes[index]
        data = pins[pin_id]

        # Faint background of all pins for comparison.
        for other_id in ordered:
            other = pins[other_id]
            ax.plot(
                other["time"],
                other["temperature"],
                color="0.82",
                linewidth=0.6,
                zorder=1,
            )

        ax.plot(
            data["time"],
            data["temperature"],
            color=color_map(index % 20),
            linewidth=1.8,
            zorder=2,
        )
        ax.axhline(MAX_PIN_TEMP_K, color="#d62728", linestyle=":", linewidth=0.8, alpha=0.55)

        final_temp = data["temperature"][-1]
        final_power = data["power"][-1]
        ring = _ring_for_pin(pin_id)
        ring_text = f" ({ring})" if ring else ""

        ax.set_title(f"Pin {pin_id}{ring_text} | {final_temp:.2f} K", fontsize=8.5, pad=3)
        ax.text(
            0.97,
            0.08,
            f"P={final_power:.1f} W",
            transform=ax.transAxes,
            ha="right",
            va="bottom",
            fontsize=6.5,
            bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.7, "pad": 1.0},
        )
        ax.set_ylim(bottom=bottom_temp, top=top_temp)
        ax.grid(True, alpha=0.25)
        ax.tick_params(labelsize=7)

    # Summary / legend panel (the extra grid slot).
    summary_ax = flat_axes[n_pins]
    summary_ax.axis("off")
    hottest_id = max(ordered, key=lambda pin_id: pins[pin_id]["temperature"][-1])
    hottest_temp = pins[hottest_id]["temperature"][-1]
    summary_ax.text(
        0.02,
        0.95,
        (
            f"ALL {n_pins} PINS\n"
            f"{csv_path.name}\n\n"
            "Each panel highlights one pin.\n"
            "Grey lines = all pins.\n"
            f"Dotted red = {MAX_PIN_TEMP_K:.2f} K limit.\n\n"
            f"Final hottest: pin {hottest_id}\n"
            f"T = {hottest_temp:.2f} K"
        ),
        va="top",
        ha="left",
        fontsize=9,
        family="monospace",
    )

    for index in range(n_pins + 1, nrows * ncols):
        flat_axes[index].axis("off")

    fig.suptitle(f"Pin temperatures - all pins individually visible ({csv_path.name})", fontsize=14)
    fig.supxlabel("Time (s)", fontsize=10)
    fig.supylabel("Temperature (K)", fontsize=10)
    fig.tight_layout(rect=(0.02, 0.03, 1, 0.96))
    fig.savefig(output_path, dpi=150)
    plt.close(fig)

    print(f"Saved pin-by-pin graph to {output_path}")
