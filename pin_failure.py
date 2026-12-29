"""A pin that fails during the run, and how the failure is noticed.

FailingDutyCycle is a normal DutyCycle (see pin_duty.py) with two extra parts:
    1. One pin goes off at a chosen time and stays off.
    2. If new duties are given, it notices the failure and starts using them.

How a failure is noticed: a pin that should be on but has 0 A has failed.
The new duties start with the next cycle after that.
"""

from __future__ import annotations

import math

from pin_duty import DutyCycle


class FailingDutyCycle(DutyCycle):
    """A duty cycle where one pin fails."""

    def __init__(self, duties, period_s, on_powers_w, resistance_ohm,
                 failed_pin_id: int, fail_time_s: float) -> None:
        super().__init__(duties, period_s, on_powers_w, resistance_ohm)
        self.failed_pin_id = failed_pin_id
        self.fail_time_s = fail_time_s

        # Nothing reacts to the failure unless recover_with() is called.
        self.new_duties = None
        self.new_on_s = []
        self.delay_s = None
        self.zero_current_since_s = None    # when a pin was first seen with 0 A
        self.noticed_s = None               # when we decided that it has failed
        self.recover_s = None               # when the new duties start

    def recover_with(self, new_duties: list[float], delay_s: float) -> None:
        """Use these duties once a pin has had 0 A for delay_s seconds."""
        self.new_duties = new_duties
        self.new_on_s = [duty * self.period_s for duty in new_duties]
        self.delay_s = delay_s

    def should_be_on(self, pin_id: int, time_s: float) -> bool:
        """Is this pin planned to be on now?"""
        return super().is_on(pin_id, time_s)

    def is_on(self, pin_id: int, time_s: float) -> bool:
        """Is this pin really on?  A failed pin never switches on again."""
        if pin_id == self.failed_pin_id and time_s >= self.fail_time_s - 1e-6:
            return False
        return self.should_be_on(pin_id, time_s)

    def switch_pins(self, pins, time_s: float) -> None:
        """Switch the pins, and look for a failure if we are allowed to recover."""
        if self.recover_s is not None and time_s >= self.recover_s - 1e-6:
            self.on_s = self.new_on_s    # from now on, use the new duties

        super().switch_pins(pins, time_s)

        if self.new_duties is not None and self.recover_s is None:
            self.look_for_failure(pins, time_s)

    def look_for_failure(self, pins, time_s: float) -> None:
        """Notice a pin that should be on but has no current, then plan the recovery."""
        for pin in pins:
            if self.should_be_on(pin.pin_id, time_s) and pin.current_a == 0:
                if self.zero_current_since_s is None:
                    self.zero_current_since_s = time_s

                # Still 0 A after the delay, so the pin has failed.
                if time_s - self.zero_current_since_s >= self.delay_s - 1e-6:
                    self.noticed_s = time_s
                    next_cycle = math.ceil((time_s - 1e-6) / self.period_s)
                    self.recover_s = next_cycle * self.period_s

    def switch_times(self, duration_s: float) -> list[float]:
        """The normal switching times, plus the failure and the new switch-off times."""
        times = super().switch_times(duration_s)
        times.append(self.fail_time_s)

        # The new duties can only be used in cycles that end after the failure.
        first_cycle = int(self.fail_time_s // self.period_s)
        for cycle_number in range(first_cycle, math.ceil(duration_s / self.period_s)):
            for on_s in set(self.new_on_s):
                times.append(cycle_number * self.period_s + on_s)
        return [time_s for time_s in times if time_s < duration_s]
