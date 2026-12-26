# /// script
# requires-python = ">=3.10"
# dependencies = ["matplotlib"]
# ///
"""Plot how the duty cycle changes the voltage, current and temperature.

Usage (from the project folder):
    uv run plots/plot_duty.py 5                  (all 19 pins, 5 second period)
    uv run plots/plot_duty.py 5 option3 1750     (middle pin off, inner pins 1750 W)

The graph is saved in results/base/ or results/center_off/ with three panels:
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
from pin_layout import INNER_PIN_IDS, OUTER_PIN_IDS
from pin_scenarios import parse_scenario_args, scenario_csv_path, scenario_powers

DUTY_PERCENTS = range(10, 101)    # 10%, 11%, ... 100%

BLUE = "#257de0"
ORANGE = "#f47230"
GREEN = "#00b894"
RED = "#dc3c3d"


def calculate(period_s: float, powers_w: list[float], pin_id: int) -> dict[str, list[float]]:
    """Work out the voltage, current and temperatures of one pin for every duty."""
    pin = sim.make_bundle(powers_w)[pin_id - 1]

    results = {"voltage": [], "current": [], "lowest": [], "average": [], "highest": []}
    for percent in DUTY_PERCENTS:
        cycle = DutyCycle(percent / 100, period_s, powers_w, sim.PIN_RESISTANCE_OHM)
        on_v, on_i = cycle.on_inputs[pin_id - 1]
        t_min, t_mean, t_max = cycle.settled_temperatures(pin)

        results["voltage"].append(on_v)
        results["current"].append(on_i)
        results["lowest"].append(t_min)
        results["average"].append(t_mean)
        results["highest"].append(t_max)
    return results


def draw_all_pins(axes, period_s: float) -> None:
    """All 19 pins are the same, so one set of lines is enough."""
    ax_v, ax_i, ax_t = axes
    data = calculate(period_s, sim.uniform_pin_powers(sim.TOTAL_POWER_W), pin_id=1)

    ax_v.plot(DUTY_PERCENTS, data["voltage"], color=BLUE, linewidth=2)
    ax_i.plot(DUTY_PERCENTS, data["current"], color=BLUE, linewidth=2)
    ax_t.plot(DUTY_PERCENTS, data["highest"], color=ORANGE, linewidth=2, label="Highest")
    ax_t.plot(DUTY_PERCENTS, data["average"], color=GREEN, linewidth=2, linestyle="--", label="Average")
    ax_t.plot(DUTY_PERCENTS, data["lowest"], color=BLUE, linewidth=2, label="Lowest")


def draw_center_off(axes, period_s: float, powers_w: list[float]) -> None:
    """Inner and outer pins have different powers, so each gets its own colour."""
    ax_v, ax_i, ax_t = axes
    for name, pin_id, color in (("Inner", INNER_PIN_IDS[0], ORANGE), ("Outer", OUTER_PIN_IDS[0], BLUE)):
        data = calculate(period_s, powers_w, pin_id)
        label = f"{name} pins ({powers_w[pin_id - 1]:.0f} W average)"

        ax_v.plot(DUTY_PERCENTS, data["voltage"], color=color, linewidth=2, label=label)
        ax_i.plot(DUTY_PERCENTS, data["current"], color=color, linewidth=2, label=label)
        ax_t.plot(DUTY_PERCENTS, data["highest"], color=color, linewidth=2, label=f"{name} highest")
        ax_t.plot(DUTY_PERCENTS, data["lowest"], color=color, linewidth=2, linestyle="--",
                  label=f"{name} lowest")
    ax_v.legend(fontsize=9)
    ax_i.legend(fontsize=9)


def plot_duty(period_s: float, option: str | None, inner_power_w: float | None) -> None:
    """Draw the three panels and save them as one PNG."""
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    ax_v, ax_i, ax_t = axes

    if option is None:
        draw_all_pins(axes, period_s)
        title = "Effect of the duty cycle on one pin"
        output_path = PROJECT_DIR / "results" / "base" / f"duty_comparison_{period_s:g}s.png"
    else:
        draw_center_off(axes, period_s, scenario_powers(option, sim.TOTAL_POWER_W, inner_power_w))
        title = f"Effect of the duty cycle with the middle pin off ({option})"
        option_name = Path(scenario_csv_path(option, inner_power_w)).stem.replace("pin_history_", "")
        output_path = (PROJECT_DIR / "results" / "center_off"
                       / f"duty_comparison_{option_name}_{period_s:g}s.png")

    ax_v.set_title("Duty cycle vs voltage")
    ax_v.set_ylabel("Voltage while on (V)")
    ax_v.set_ylim(bottom=0)

    ax_i.set_title("Duty cycle vs current")
    ax_i.set_ylabel("Current while on (A)")
    ax_i.set_ylim(bottom=0)

    ax_t.axhline(sim.MAX_PIN_TEMP_K, color=RED, linewidth=1.2, linestyle=":",
                 label=f"Limit ({sim.MAX_PIN_TEMP_K:.2f} K)")
    ax_t.set_title("Duty cycle vs temperature")
    ax_t.set_ylabel("Pin temperature once settled (K)")
    ax_t.legend(fontsize=9)

    for ax in axes:
        ax.set_xlabel("Duty cycle (% of time on)")
        ax.set_xlim(0, 100)
        ax.grid(True, alpha=0.3)

    fig.suptitle(f"{title} ({period_s:g} s period, same average power)")
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
    print(f"Saved graph to {output_path}")


def main() -> None:
    try:
        period_s = float(sys.argv[1]) if len(sys.argv) > 1 else 10.0
        option, inner_power_w = None, None
        if len(sys.argv) > 2:
            option, inner_power_w = parse_scenario_args(sys.argv[2:])
        plot_duty(period_s, option, inner_power_w)
    except ValueError as exc:
        raise SystemExit(f"error: {exc}\nusage: uv run plots/plot_duty.py [period_s] [option]") from exc


if __name__ == "__main__":
    main()
