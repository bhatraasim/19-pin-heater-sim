# /// script
# requires-python = ">=3.10"
# dependencies = ["matplotlib"]
# ///
"""Plot how the duty cycle changes the voltage, current and temperature.

Usage (from the project folder):
    uv run plots/plot_duty.py          (10 second period)
    uv run plots/plot_duty.py 4        (4 second period)

The graph is saved as results/duty_comparison_<period>s.png with three panels:
    1. duty cycle vs voltage      (V_on, while the heater is on)
    2. duty cycle vs current      (I_on, while the heater is on)
    3. duty cycle vs temperature  (lowest, average and highest, once settled)

The average power stays at 30 kW for every duty.  All values come from the
formulas in pin_duty.py, so no simulation has to be run first.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Let this file find pin_sim.py and pin_duty.py in the main project folder.
PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

import pin_sim as sim
from pin_duty import DutyCycle

DUTY_PERCENTS = range(10, 101)    # 10%, 11%, ... 100%

BLUE = "#257de0"
ORANGE = "#f47230"
GREEN = "#00b894"
RED = "#dc3c3d"


def calculate(period_s: float) -> dict[str, list[float]]:
    """Work out the voltage, current and temperatures for every duty."""
    powers_w = sim.uniform_pin_powers(sim.TOTAL_POWER_W)
    pin = sim.make_bundle(powers_w)[0]    # all pins are the same, so one is enough

    results = {"voltage": [], "current": [], "lowest": [], "average": [], "highest": []}
    for percent in DUTY_PERCENTS:
        cycle = DutyCycle(percent / 100, period_s, powers_w[0], sim.PIN_RESISTANCE_OHM)
        t_min, t_mean, t_max = cycle.settled_temperatures(pin)

        results["voltage"].append(cycle.on_v)
        results["current"].append(cycle.on_i)
        results["lowest"].append(t_min)
        results["average"].append(t_mean)
        results["highest"].append(t_max)
    return results


def plot_duty(period_s: float, output_path: Path) -> None:
    """Draw the three panels and save them as one PNG."""
    data = calculate(period_s)
    fig, (ax_v, ax_i, ax_t) = plt.subplots(1, 3, figsize=(16, 5))

    ax_v.plot(DUTY_PERCENTS, data["voltage"], color=BLUE, linewidth=2)
    ax_v.set_title("Duty cycle vs voltage")
    ax_v.set_ylabel("Voltage while on (V)")
    ax_v.set_ylim(bottom=0)

    ax_i.plot(DUTY_PERCENTS, data["current"], color=BLUE, linewidth=2)
    ax_i.set_title("Duty cycle vs current")
    ax_i.set_ylabel("Current while on (A)")
    ax_i.set_ylim(bottom=0)

    ax_t.plot(DUTY_PERCENTS, data["highest"], color=ORANGE, linewidth=2, label="Highest")
    ax_t.plot(DUTY_PERCENTS, data["average"], color=GREEN, linewidth=2, linestyle="--", label="Average")
    ax_t.plot(DUTY_PERCENTS, data["lowest"], color=BLUE, linewidth=2, label="Lowest")
    ax_t.axhline(sim.MAX_PIN_TEMP_K, color=RED, linewidth=1.2, linestyle=":",
                 label=f"Limit ({sim.MAX_PIN_TEMP_K:.2f} K)")
    ax_t.set_title("Duty cycle vs temperature")
    ax_t.set_ylabel("Pin temperature once settled (K)")
    ax_t.legend(fontsize=9)

    for ax in (ax_v, ax_i, ax_t):
        ax.set_xlabel("Duty cycle (% of time on)")
        ax.set_xlim(0, 100)
        ax.grid(True, alpha=0.3)

    fig.suptitle(f"Effect of the duty cycle on one pin ({period_s:g} s period, same average power)")
    fig.tight_layout()
    output_path.parent.mkdir(exist_ok=True)
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
    print(f"Saved graph to {output_path}")


def main() -> None:
    try:
        period_s = float(sys.argv[1]) if len(sys.argv) > 1 else 10.0
        plot_duty(period_s, PROJECT_DIR / "results" / f"duty_comparison_{period_s:g}s.png")
    except ValueError as exc:
        raise SystemExit(f"error: {exc}\nusage: uv run plots/plot_duty.py [period_s]") from exc


if __name__ == "__main__":
    main()
