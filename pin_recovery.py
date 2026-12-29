"""Recovery rules: who takes the load of a failed pin?

This file only answers "what duty does each pin get after the failure?".
Every rule returns one duty for each pin: pin 1 first, then pin 2, and so on.

Variables
---------
duty     : duty of every pin before the failure (0.789)
P_on     : power of a pin while it is on (2000 W)
lost     : duty that the failed pin no longer gives (the same 0.789)

Formula
-------
The lost duty is split equally between the helpers (the pins that take the load):

    new duty of a helper = duty + lost / number of helpers

Examples when pin 1 fails:
    all 18 pins help   : 0.789 + 0.789 / 18 = 0.833
    6 inner pins help  : 0.789 + 0.789 / 6  = 0.921   (the outer pins stay at 0.789)
"""

from __future__ import annotations

from pin_layout import INNER_PIN_IDS


def share_load(duties: list[float], failed_pin_id: int, helpers: list[int]) -> list[float]:
    """Give the load of the failed pin to the helpers, in equal parts."""
    lost = duties[failed_pin_id - 1]
    new_duties = list(duties)
    new_duties[failed_pin_id - 1] = 0.0
    for pin_id in helpers:
        new_duties[pin_id - 1] += lost / len(helpers)

    if max(new_duties) > 1:
        raise ValueError("the helping pins would need a duty above 100%")
    return new_duties


def share_with_all(duties: list[float], failed_pin_id: int) -> list[float]:
    """Every working pin helps."""
    helpers = [pin_id for pin_id in range(1, len(duties) + 1) if pin_id != failed_pin_id]
    return share_load(duties, failed_pin_id, helpers)


def share_with_inner(duties: list[float], failed_pin_id: int) -> list[float]:
    """Only the working inner pins (pins 2 to 7) help."""
    helpers = [pin_id for pin_id in INNER_PIN_IDS if pin_id != failed_pin_id]
    return share_load(duties, failed_pin_id, helpers)
