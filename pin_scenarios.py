"""Centre-pin-off power allocation scenarios.

Scenarios
---------
option1 : centre pin off; the other 18 pins share 30 kW equally.
option2 : centre pin off; the 6 inner pins take the centre pin's share,
          the 12 outer pins keep the normal 30 kW / 19 value.
option3 : centre pin off; inner pins get a chosen power (default 1750 W),
          outer pins share the remaining power equally.

Only the electrical power allocation lives here.  Voltage, current, pin
temperature, heat removed, coolant outlet, CSV history, and plots all reuse
the existing pin_model.py and pin_sim.py code.

Usage:
    python3 pin_sim.py option1
    python3 pin_sim.py option2
    python3 pin_sim.py option3
    python3 pin_sim.py option3 1800

The same scenarios also run directly:
    python3 pin_scenarios.py option3 1800
"""

from __future__ import annotations

import sys

from pin_layout import (
    CENTER_PIN_IDS,
    INNER_PIN_IDS,
    N_PINS,
    OUTER_PIN_IDS,
    RING_PIN_IDS,
    validate_layout,
)
from pin_model import steel_pin_heat_capacity, pin_surface_area

DEFAULT_OPTION3_INNER_W = 1750.0
ACTIVE_PIN_IDS = INNER_PIN_IDS + OUTER_PIN_IDS

USAGE = "usage: python3 pin_sim.py option1 | option2 | option3 [inner_power_w]"


def option_key(option: str | int) -> str:
    """Normalize '1', 'option1', 'option 1' etc. to 'option1'."""
    text = str(option).strip().lower()
    if text.startswith("option"):
        text = text[6:].strip()
    if text not in {"1", "2", "3"}:
        raise ValueError(f"unknown option {option!r}; expected option1, option2, or option3")
    return f"option{text}"


def scenario_powers(
    option: str | int,
    total_power_w: float,
    inner_power_w: float | None = None,
) -> list[float]:
    """Return one electrical power (W) per pin, indexed by pin_id - 1.

    Equations used for each scenario:
      option1:
        P = total / 18                    (each active pin)
      option2:
        base = total / 19
        inner = base + base / 6           (centre share split by 6)
        outer = base                      (unchanged)
      option3:
        inner = inner_power_w             (default 1750 W)
        outer = (total - 6 * inner) / 12

    The centre pin is always 0 W.
    """
    validate_layout()
    if total_power_w < 0:
        raise ValueError("total_power_w must be >= 0")

    key = option_key(option)
    if inner_power_w is not None and key != "option3":
        raise ValueError("inner_power_w is only valid for option3")

    powers = [0.0] * len(CENTER_PIN_IDS + INNER_PIN_IDS + OUTER_PIN_IDS)

    if key == "option1":
        power_w = total_power_w / len(ACTIVE_PIN_IDS)
        for pin_id in ACTIVE_PIN_IDS:
            powers[pin_id - 1] = power_w

    elif key == "option2":
        base_w = total_power_w / N_PINS
        inner_w = base_w + base_w / len(INNER_PIN_IDS)
        for pin_id in INNER_PIN_IDS:
            powers[pin_id - 1] = inner_w
        for pin_id in OUTER_PIN_IDS:
            powers[pin_id - 1] = base_w

    else:  # option3
        inner_w = DEFAULT_OPTION3_INNER_W if inner_power_w is None else float(inner_power_w)
        if inner_w < 0:
            raise ValueError("inner_power_w must be >= 0")
        outer_total_w = total_power_w - inner_w * len(INNER_PIN_IDS)
        if outer_total_w < 0:
            raise ValueError(
                f"inner_power_w too large: 6 * {inner_w:.3f} W exceeds total {total_power_w:.3f} W"
            )
        outer_w = outer_total_w / len(OUTER_PIN_IDS)
        for pin_id in INNER_PIN_IDS:
            powers[pin_id - 1] = inner_w
        for pin_id in OUTER_PIN_IDS:
            powers[pin_id - 1] = outer_w

    allocated_w = sum(powers)
    if abs(allocated_w - total_power_w) > 1e-6 * max(1.0, total_power_w):
        raise ValueError(
            f"power balance failed: allocated {allocated_w:.6f} W, expected {total_power_w:.6f} W"
        )

    return powers


def scenario_csv_path(option: str, inner_power_w: float | None = None) -> str:
    """Return a separate history filename for each scenario."""
    key = option_key(option)
    if key == "option3":
        inner_w = DEFAULT_OPTION3_INNER_W if inner_power_w is None else float(inner_power_w)
        return f"results/pin_history_option3_{inner_w:g}.csv"
    return f"results/pin_history_{key}.csv"


def print_ring_summary(pins) -> None:
    """Print per-ring average P, V, I, and steady-state temperature."""
    print()
    print(f"{'Ring':<7}  {'Pins':>4}  {'P (W)':>9}  {'V (V)':>8}  {'I (A)':>8}  {'T_ss (K)':>10}")
    print("-" * 58)
    for ring_name in ("center", "inner", "outer"):
        ring_pins = [
            p for p in pins if p.pin_id in RING_PIN_IDS[ring_name]
        ]
        count = len(ring_pins)
        avg_power = sum(p.power_w for p in ring_pins) / count
        avg_voltage = sum(p.voltage_v for p in ring_pins) / count
        avg_current = sum(p.current_a for p in ring_pins) / count
        avg_t_ss = sum(p.steady_state_temperature_k for p in ring_pins) / count
        print(
            f"{ring_name:<7}  {count:>4}  {avg_power:>9.1f}  {avg_voltage:>8.3f}  "
            f"{avg_current:>8.2f}  {avg_t_ss:>10.2f}"
        )
    print("-" * 58)


def print_scenario_summary(
    option: str,
    pins,
    max_pin_temp_k: float = 673.15,
) -> None:
    """Print ring summary, total power, and steady-state warning."""
    key = option_key(option)
    center_w = sum(p.power_w for p in pins if p.pin_id in CENTER_PIN_IDS)
    inner_w = sum(p.power_w for p in pins if p.pin_id in INNER_PIN_IDS) / len(INNER_PIN_IDS)
    outer_w = sum(p.power_w for p in pins if p.pin_id in OUTER_PIN_IDS) / len(OUTER_PIN_IDS)

    if key == "option1":
        description = "equal share across all 18 active pins"
    elif key == "option2":
        description = "centre share split only across the 6 inner pins"
    else:
        description = f"inner pins {inner_w:.1f} W, outer pins take the rest"

    print(
        f"Case: {key} | centre pin OFF ({center_w:.1f} W) | {description}"
    )
    print(
        f"Allocation: inner={inner_w:.1f} W/pin ({len(INNER_PIN_IDS)} pins), "
        f"outer={outer_w:.1f} W/pin ({len(OUTER_PIN_IDS)} pins)"
    )

    print_ring_summary(pins)
    print(f"Total electrical power: {sum(p.power_w for p in pins) / 1000.0:.3f} kW")

    max_ss = max(p.steady_state_temperature_k for p in pins)
    print(f"Maximum steady-state pin temperature: {max_ss:.2f} K")
    too_hot = [p for p in pins if p.steady_state_temperature_k > max_pin_temp_k]
    if too_hot:
        print(
            f"WARNING: {len(too_hot)} pin(s) exceed {max_pin_temp_k:.2f} K at steady state "
            f"(max {max(p.steady_state_temperature_k for p in too_hot):.2f} K)"
        )
    print()


def parse_scenario_args(argv: list[str]) -> tuple[str, float | None]:
    """Parse 'option1', 'option2', or 'option3 [inner_w]'."""
    if not argv:
        raise ValueError("missing option")
    if len(argv) > 2:
        raise ValueError("too many arguments")
    if argv[0].strip().lower().endswith("3") and len(argv) == 2:
        key = option_key(argv[0])
        try:
            inner_w = float(argv[1])
        except ValueError as exc:
            raise ValueError(f"inner power must be a number, got {argv[1]!r}") from exc
        if inner_w < 0:
            raise ValueError("inner power must be >= 0")
        return key, inner_w
    key = option_key(argv[0])
    if len(argv) == 2:
        raise ValueError(f"{key} does not accept an extra argument")
    return key, None


def run_scenario(option: str, inner_power_w: float | None = None, sim=None) -> None:
    """Run one centre-off scenario through the existing simulator code."""
    if sim is None:
        import pin_sim as sim

    validate_layout(sim.N_PINS)
    key = option_key(option)
    powers_w = scenario_powers(key, sim.TOTAL_POWER_W, inner_power_w)
    pins = sim.make_bundle(powers_w)

    heat_capacity = steel_pin_heat_capacity(
        sim.PIN_DIAMETER_M,
        sim.ACTIVE_LENGTH_M,
        sim.PIN_DENSITY_KG_M3,
        sim.PIN_CP_J_KG_K,
    )
    area_m2 = pin_surface_area(sim.PIN_DIAMETER_M, sim.ACTIVE_LENGTH_M)
    h_a_w_per_k = sim.H_W_M2_K * area_m2
    time_constant_s = heat_capacity / h_a_w_per_k

    print("19-pin heater simulation (coolant heat sink, centre pin off)")
    print(
        f"Pin: D={sim.PIN_DIAMETER_M * 1000.0:.2f} mm, L={sim.ACTIVE_LENGTH_M * 1000.0:.0f} mm, "
        f"A={area_m2:.5f} m^2, h={sim.H_W_M2_K:.0f} W/(m^2*K), hA={h_a_w_per_k:.3f} W/K"
    )
    print(
        f"Heat capacity: C={heat_capacity:.2f} J/K | "
        f"time constant: tau=C/hA={time_constant_s:.1f} s"
    )
    print(
        f"Coolant: T_c={sim.COOLANT_TEMP_K:.2f} K, m_dot={sim.COOLANT_MDOT_KG_S:.3f} kg/s per pin, "
        f"c_p={sim.COOLANT_CP_J_KG_K:.0f} J/(kg*K)"
    )
    print(
        f"Initial pin temperature: {sim.INITIAL_TEMP_K:.2f} K | "
        f"dt: {sim.DT_S:.2f} s | duration: {sim.DURATION_S:.0f} s"
    )

    print_scenario_summary(key, pins, sim.MAX_PIN_TEMP_K)

    csv_path = scenario_csv_path(key, inner_power_w)
    energy_j = sim.simulate(pins, sim.DURATION_S, sim.DT_S, sim.PRINT_EVERY_S, csv_path)

    sim.print_pin_table(pins)
    print()
    print(f"Total heat generated: {energy_j / 1e6:.3f} MJ ({energy_j / 3.6e6:.3f} kWh)")
    print(f"Full history written to: {csv_path}")


def run_scenario_cli(argv: list[str], sim=None) -> None:
    """CLI wrapper with a friendly usage error."""
    try:
        option, inner_power_w = parse_scenario_args(argv)
        run_scenario(option, inner_power_w, sim=sim)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        raise SystemExit(2) from exc


if __name__ == "__main__":
    run_scenario_cli(sys.argv[1:])
