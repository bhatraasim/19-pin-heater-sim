"""Hexagonal 19-pin bundle layout.

This file only groups pins by ring; it contains no thermal physics.

Pin IDs are 1-based:
    centre : pin 1
    inner  : pins 2-7   (6 direct neighbours of the centre)
    outer  : pins 8-19  (12 farther pins)
"""

from __future__ import annotations

N_PINS = 19

CENTER_PIN_IDS = (1,)
INNER_PIN_IDS = (2, 3, 4, 5, 6, 7)
OUTER_PIN_IDS = tuple(range(8, 20))

RING_PIN_IDS = {
    "center": CENTER_PIN_IDS,
    "inner": INNER_PIN_IDS,
    "outer": OUTER_PIN_IDS,
}


def validate_layout(n_pins: int = N_PINS) -> None:
    """Check that the rings cover pins 1..n_pins exactly once."""
    all_ids = CENTER_PIN_IDS + INNER_PIN_IDS + OUTER_PIN_IDS
    expected = set(range(1, n_pins + 1))
    if len(all_ids) != n_pins or set(all_ids) != expected:
        raise ValueError(
            f"ring layout must cover pins 1..{n_pins} exactly once; got {sorted(all_ids)}"
        )


validate_layout()
