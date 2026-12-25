"""Lumped pin thermal model with a simple coolant heat sink.

Variables
---------
T_p   : pin temperature (K)
T_c   : coolant temperature seen by the pin (K), fixed at 298.15 K
C     : pin heat capacity = m * c_p (J/K)
V, I  : pin voltage (V) and current (A)
Q_g   : heat generated in the pin = V * I (W)
Q_r   : heat removed to the coolant = hA * (T_p - T_c) (W)
h     : pin-to-coolant heat transfer coefficient (W/(m^2*K))
A     : pin surface area = pi * D * L (m^2)
hA    : overall pin-to-coolant conductance = h * A (W/K)
m_dot : coolant mass flow rate (kg/s)
c_p,c : coolant specific heat capacity (J/(kg*K))
dT_c  : coolant temperature rise = Q_r / (m_dot * c_p,c) (K)
T_out : coolant outlet temperature = T_c + dT_c (K)

Equations
---------
Pin heat balance:
    C * dT_p/dt = Q_g - Q_r
    Q_r = hA * (T_p - T_c)

At steady state (dT_p/dt = 0):
    Q_g = Q_r
    T_p,ss = T_c + Q_g / hA

Coolant warming (for reporting only; it does not feed back into T_p):
    dT_c = Q_r / (m_dot * c_p,c)
    T_out = T_c + dT_c

Exact update over dt for constant Q_g and T_c:
    tau = C / hA
    T_p(t + dt) = T_p,ss + (T_p(t) - T_p,ss) * exp(-dt / tau)
"""

from __future__ import annotations

import math


# ---------------------------------------------------------------------------
# Geometry / electrical helpers
# ---------------------------------------------------------------------------

def steel_pin_heat_capacity(
    diameter_m: float,
    length_m: float,
    density_kg_m3: float,
    cp_j_kg_k: float,
) -> float:
    """Pin heat capacity C = m * c_p (J/K)."""
    volume_m3 = math.pi * diameter_m**2 / 4.0 * length_m
    mass_kg = volume_m3 * density_kg_m3
    return mass_kg * cp_j_kg_k


def pin_surface_area(diameter_m: float, length_m: float) -> float:
    """Cylindrical pin surface area A = pi * D * L (m^2)."""
    return math.pi * diameter_m * length_m


def voltage_current_for_power(power_w: float, resistance_ohm: float) -> tuple[float, float]:
    """Return (V, I) for a resistor dissipating power_w: P = V*I, V = I*R."""
    if power_w < 0:
        raise ValueError("power_w must be >= 0")
    if power_w == 0:
        return 0.0, 0.0
    current_a = math.sqrt(power_w / resistance_ohm)
    voltage_v = current_a * resistance_ohm
    return voltage_v, current_a


# ---------------------------------------------------------------------------
# Pin
# ---------------------------------------------------------------------------

class Pin:
    """One lumped heater pin cooled by a fixed-temperature coolant sink."""

    def __init__(
        self,
        pin_id: int,
        voltage_v: float,
        current_a: float,
        heat_capacity_j_per_k: float,
        coolant_temp_k: float,
        h_a_w_per_k: float,
        coolant_cp_j_kg_k: float,
        coolant_mdot_kg_s: float,
        initial_temp_k: float,
    ) -> None:
        if heat_capacity_j_per_k <= 0:
            raise ValueError("heat_capacity_j_per_k must be positive")
        if h_a_w_per_k <= 0:
            raise ValueError("h_a_w_per_k must be positive")
        if coolant_cp_j_kg_k <= 0:
            raise ValueError("coolant_cp_j_kg_k must be positive")
        if coolant_mdot_kg_s <= 0:
            raise ValueError("coolant_mdot_kg_s must be positive")

        self.pin_id = pin_id

        # Electrical inputs
        self.voltage_v = voltage_v
        self.current_a = current_a

        # Thermal state and properties
        self.heat_capacity_j_per_k = heat_capacity_j_per_k  # C
        self.coolant_temp_k = coolant_temp_k                # T_c
        self.h_a_w_per_k = h_a_w_per_k                      # hA
        self.coolant_cp_j_kg_k = coolant_cp_j_kg_k          # c_p,c
        self.coolant_mdot_kg_s = coolant_mdot_kg_s          # m_dot
        self.temperature_k = initial_temp_k                 # T_p

    @property
    def power_w(self) -> float:
        """Heat generated in the pin, Q_g = V * I (W)."""
        return self.voltage_v * self.current_a

    @property
    def resistance_ohm(self) -> float:
        """Implied resistance V / I (Ohm); infinite when current is zero."""
        if self.current_a == 0:
            return math.inf
        return self.voltage_v / self.current_a

    @property
    def heat_removed_w(self) -> float:
        """Heat flowing from pin to coolant, Q_r = hA * (T_p - T_c) (W)."""
        return self.h_a_w_per_k * (self.temperature_k - self.coolant_temp_k)

    @property
    def steady_state_temperature_k(self) -> float:
        """Steady pin temperature, T_p,ss = T_c + Q_g / hA (K)."""
        return self.coolant_temp_k + self.power_w / self.h_a_w_per_k

    @property
    def coolant_delta_t_k(self) -> float:
        """Coolant temperature rise, dT_c = Q_r / (m_dot * c_p,c) (K)."""
        return self.heat_removed_w / (self.coolant_mdot_kg_s * self.coolant_cp_j_kg_k)

    @property
    def coolant_outlet_k(self) -> float:
        """Coolant outlet temperature, T_out = T_c + dT_c (K)."""
        return self.coolant_temp_k + self.coolant_delta_t_k

    @property
    def time_constant_s(self) -> float:
        """Thermal time constant, tau = C / hA (s)."""
        return self.heat_capacity_j_per_k / self.h_a_w_per_k

    def set_inputs(self, voltage_v: float, current_a: float) -> None:
        """Change the pin's voltage and current."""
        self.voltage_v = voltage_v
        self.current_a = current_a

    def update(self, dt_s: float) -> float:
        """Advance T_p by dt_s using the exact solution of C dT/dt = Q_g - hA(T - T_c)."""
        if dt_s < 0:
            raise ValueError("dt_s must be >= 0")

        t_eq = self.steady_state_temperature_k
        tau = self.time_constant_s
        self.temperature_k = t_eq + (self.temperature_k - t_eq) * math.exp(-dt_s / tau)
        return self.temperature_k

    def __repr__(self) -> str:
        return (
            f"Pin(id={self.pin_id}, V={self.voltage_v:.3f} V, "
            f"I={self.current_a:.2f} A, P={self.power_w:.1f} W, "
            f"T={self.temperature_k:.1f} K)"
        )
