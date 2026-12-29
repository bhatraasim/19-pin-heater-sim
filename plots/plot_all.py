# /// script
# requires-python = ">=3.10"
# dependencies = ["matplotlib"]
# ///
"""Plot every pin_history CSV in results/ and the folders inside it.

Usage:
    uv run plots/plot_all.py
    uv run plots/plot_all.py results/failure/pin_history_fail_pin1.csv

For each CSV these graphs are written next to it:
    summary:     pin_results_fail_pin1.png
    all pins:    pin_results_fail_pin1_by_pin.png
    zoomed:      pin_results_fail_pin1_zoom.png   (duty cycle runs only)
    duty:        pin_results_fail_pin1_duty.png   (duty cycle runs only)
    response:    pin_results_fail_pin1_response.png   (only if a pin fails)

The baseline pin_history.csv writes pin_results.png and pin_results_by_pin.png.
"""

from __future__ import annotations

import sys
from pathlib import Path

from plot_by_pin import plot_per_pin_history
from plot_duty_by_pin import plot_duty_by_pin
from plot_response import plot_response
from plot_results import plot_history
from plot_zoom import plot_zoom


def output_path_for(csv_path: Path) -> Path:
    """Give each history CSV its own PNG name so plots do not overwrite."""
    stem = csv_path.stem
    if stem == "pin_history":
        suffix = ""
    elif stem.startswith("pin_history_"):
        suffix = "_" + stem[len("pin_history_") :]
    else:
        suffix = "_" + stem
    return csv_path.with_name(f"pin_results{suffix}.png")


def per_pin_output_path_for(csv_path: Path) -> Path:
    """Return the per-pin grid graph path for a history CSV."""
    summary_path = output_path_for(csv_path)
    return summary_path.with_name(f"{summary_path.stem}_by_pin.png")


def main() -> None:
    if len(sys.argv) > 1:
        csv_paths = [Path(arg) for arg in sys.argv[1:]]
    else:
        csv_paths = sorted(Path("results").rglob("pin_history*.csv"))

    if not csv_paths:
        raise SystemExit("No results/pin_history*.csv files found. Run pin_sim.py first.")

    for csv_path in csv_paths:
        if not csv_path.exists():
            raise SystemExit(f"CSV file not found: {csv_path}")
        plot_history(csv_path, output_path_for(csv_path))
        plot_per_pin_history(csv_path, per_pin_output_path_for(csv_path))

        # Only duty cycle runs get these: a close-up of the last few cycles,
        # and the duty of every pin.
        summary_path = output_path_for(csv_path)
        plot_zoom(csv_path, summary_path.with_name(f"{summary_path.stem}_zoom.png"))
        plot_duty_by_pin(csv_path, summary_path.with_name(f"{summary_path.stem}_duty.png"))

        # Only runs where a pin fails get this one.
        plot_response(csv_path, summary_path.with_name(f"{summary_path.stem}_response.png"))


if __name__ == "__main__":
    main()
