# /// script
# requires-python = ">=3.10"
# dependencies = ["matplotlib"]
# ///
"""Plot the results stored in results/pin_history.csv.

Usage:
    uv run plots/plot_results.py
    uv run plots/plot_results.py results/pin_history.csv

Summary figure: pin_results.png next to the CSV.
Pins with identical series are drawn once and labelled with all of their pin
IDs (for example "pins 2-7 (inner, 6 pins)"), so no line is hidden underneath
another.  For one panel per pin, use plot_all.py (which also writes *_by_pin.png).
"""

from __future__ import annotations

import csv
import sys
from collections import defaultdict
from pathlib import Path

# Let this file find pin_layout.py in the main project folder.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

try:
    from pin_layout import RING_PIN_IDS
except ImportError:
    RING_PIN_IDS = {}


# One colour per group of pins, in this order: blue, pink, green, purple, yellow.
LINE_COLORS = ("#257de0", "#d6336c", "#00b894", "#6a4ce2", "#f2a600")


def load_history(csv_path: Path) -> tuple[list[float], dict[int, dict[str, list[float]]]]:
    """Read the CSV and group the values by pin."""
    pins: dict[int, dict[str, list[float]]] = defaultdict(
        lambda: {"time": [], "voltage": [], "current": [], "power": [], "temperature": []}
    )
    times: set[float] = set()

    with csv_path.open(newline="") as file:
        reader = csv.DictReader(file)
        required = {"time_s", "pin_id", "voltage_v", "current_a", "power_w", "temperature_k"}
        if reader.fieldnames is None or not required.issubset(reader.fieldnames):
            raise ValueError(f"{csv_path} does not contain the expected columns: {sorted(required)}")

        for row in reader:
            time_s = float(row["time_s"])
            pin_id = int(row["pin_id"])

            times.add(time_s)
            pins[pin_id]["time"].append(time_s)
            pins[pin_id]["voltage"].append(float(row["voltage_v"]))
            pins[pin_id]["current"].append(float(row["current_a"]))
            pins[pin_id]["power"].append(float(row["power_w"]))
            pins[pin_id]["temperature"].append(float(row["temperature_k"]))

    if not pins:
        raise ValueError(f"{csv_path} contains no data rows")

    return sorted(times), dict(pins)


def _ring_for_pin(pin_id: int) -> str | None:
    """Return the ring name for a pin, if pin_layout.py is available."""
    for ring, pin_ids in RING_PIN_IDS.items():
        if pin_id in pin_ids:
            return "centre" if ring == "center" else ring
    return None


def _pin_ranges(pin_ids: list[int]) -> str:
    """Format sorted pin IDs compactly: e.g. [2,3,4,5,6,7] -> '2-7'."""
    ids = sorted(pin_ids)
    ranges: list[tuple[int, int]] = []
    start = previous = ids[0]
    for pin_id in ids[1:]:
        if pin_id == previous + 1:
            previous = pin_id
        else:
            ranges.append((start, previous))
            start = previous = pin_id
    ranges.append((start, previous))
    return ", ".join(f"{a}" if a == b else f"{a}-{b}" for a, b in ranges)


def describe_pin_group(pin_ids: list[int]) -> str:
    """Human-readable group label, e.g. 'pins 2-7 (inner, 6 pins)'."""
    prefix = "pin " if len(pin_ids) == 1 else "pins "
    label = prefix + _pin_ranges(pin_ids)

    rings = {_ring_for_pin(pin_id) for pin_id in pin_ids}
    ring = next(iter(rings)) if len(rings) == 1 else None

    details: list[str] = []
    if ring:
        details.append(ring)
    if len(pin_ids) > 1:
        details.append(f"{len(pin_ids)} pins")
    if details:
        return f"{label} ({', '.join(details)})"
    return label


def group_pins(pins, field: str):
    """Group pins with identical series for one field (temperature/current/etc.)."""
    groups: dict[tuple[float, ...], list[int]] = defaultdict(list)
    for pin_id in sorted(pins):
        groups[tuple(pins[pin_id][field])].append(pin_id)
    return sorted(groups.items(), key=lambda item: item[1][0])


def _plot_grouped(ax, pins, field: str, plt) -> None:
    """Plot one line per unique series so identical pins never hide each other."""
    groups = group_pins(pins, field)
    for index, (_values, pin_ids) in enumerate(groups):
        representative = pins[pin_ids[0]]
        if len(groups) <= len(LINE_COLORS):
            color = LINE_COLORS[index]
        else:
            color = plt.get_cmap("tab20")(index % 20)    # many groups need more colours
        ax.plot(
            representative["time"],
            representative[field],
            color=color,
            linewidth=1.8,
            label=describe_pin_group(pin_ids),
        )


def plot_history(csv_path: Path, output_path: Path) -> None:
    """Create a 2x2 summary plot and save it as a PNG."""
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError as exc:
        raise SystemExit(
            "matplotlib is required. Run with:\n"
            "  uv run plots/plot_results.py\n"
            "or install it with:\n"
            "  python3 -m pip install matplotlib"
        ) from exc

    _times, pins = load_history(csv_path)

    fig, axes = plt.subplots(2, 2, figsize=(13, 8), sharex=True)
    ax_temperature, ax_power, ax_current, ax_voltage = axes.flat

    _plot_grouped(ax_temperature, pins, "temperature", plt)
    _plot_grouped(ax_current, pins, "current", plt)
    _plot_grouped(ax_voltage, pins, "voltage", plt)

    total_power: dict[float, float] = defaultdict(float)
    for data in pins.values():
        for time_s, power_w in zip(data["time"], data["power"]):
            total_power[time_s] += power_w

    power_times = sorted(total_power)
    ax_power.plot(
        power_times,
        [total_power[time_s] / 1000.0 for time_s in power_times],
        color="black",
        linewidth=1.8,
    )

    ax_temperature.set_title("Pin temperature (identical pins grouped)")
    ax_power.set_title("Total electrical power")
    ax_current.set_title("Pin current (identical pins grouped)")
    ax_voltage.set_title("Pin voltage (identical pins grouped)")

    ax_temperature.set_ylabel("Temperature (K)")
    ax_power.set_ylabel("Power (kW)")
    ax_current.set_ylabel("Current (A)")
    ax_voltage.set_ylabel("Voltage (V)")

    for ax in axes.flat:
        ax.set_xlabel("Time (s)")
        ax.grid(True, alpha=0.3)

    for ax in (ax_temperature, ax_current, ax_voltage):
        ax.legend(fontsize=7, loc="best")

    fig.suptitle("19-pin simulation results")
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)

    print(f"Saved graph to {output_path}")


def main() -> None:
    if len(sys.argv) > 1:
        csv_path = Path(sys.argv[1])
    else:
        csv_path = Path("results/pin_history.csv")

    if not csv_path.exists():
        raise SystemExit(f"CSV file not found: {csv_path}")

    output_path = csv_path.with_name("pin_results.png")
    plot_history(csv_path, output_path)


if __name__ == "__main__":
    main()
