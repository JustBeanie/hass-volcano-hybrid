"""Waiting for the vaporizer to reach its target."""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import TYPE_CHECKING

from homeassistant.core import CALLBACK_TYPE, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_call_later

from .const import DOMAIN, HEATER_BLIP, LINK_BLIP

if TYPE_CHECKING:
    from .coordinator import StorzBickelCoordinator

# How far below the target the block may read and still count as reached. The
# device holds within about a degree and reports in tenths.
REACHED_TOLERANCE = 1.0

# Why a wait ended without the target reached: the translation keys of its
# errors.
WAIT_TIMEOUT = "wait_timeout"
WAIT_HEATER_OFF = "wait_heater_off"
WAIT_TARGET_CHANGED = "wait_target_changed"
WAIT_DISCONNECTED = "wait_disconnected"


class HeatWait:
    """One wait for a target, checked on every poll and push.

    It ends well on the device's own ready signal plus the temperature: the
    signal is not cleared by a small rise in the target, so on its own it can
    still be set from the last one. A device that never says how hot it is
    only has the signal.

    It ends badly when the target is changed, when time runs out, or when the
    heater reads off or the link is gone for longer than either does during a
    normal heat-up. A heater that was off to begin with ends it at once.
    """

    def __init__(
        self,
        coordinator: StorzBickelCoordinator,
        target: float | None,
        *,
        heating: bool,
        tolerance: float = 0,
    ) -> None:
        """Initialize the wait; no ``target`` means the one the device has."""
        self.done: asyncio.Future[None] = coordinator.hass.loop.create_future()
        self._coordinator = coordinator
        self._target = target
        self._heating = heating
        self._tolerance = tolerance
        self._seconds = 0.0
        self._timers: dict[str, CALLBACK_TYPE] = {}

    @callback
    def start(self, seconds: float) -> None:
        """Start the clock."""
        self._seconds = seconds
        self._give_up_after(seconds, WAIT_TIMEOUT)

    @callback
    def stop(self) -> None:
        """Cancel every timer."""
        for reason in list(self._timers):
            self._carry_on(reason)

    @callback
    def finish(self, reason: str | None = None) -> None:
        """End the wait: well, or with the reason it did not work out."""
        if self.done.done():
            return
        if reason is None:
            self.done.set_result(None)
            return
        self.done.set_exception(
            HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key=reason,
                translation_placeholders={"seconds": str(round(self._seconds))},
            )
        )

    @callback
    def check(self) -> None:
        """Act on the newest reading."""
        if self.done.done():
            return
        state = self._coordinator.device.state
        if self._target is not None and state.target_temperature != self._target:
            self.finish(WAIT_TARGET_CHANGED)
            return
        if not state.connected:
            # What the heater did last says nothing about what it does now.
            self._carry_on(WAIT_HEATER_OFF)
            self._give_up_after(LINK_BLIP, WAIT_DISCONNECTED)
            return
        self._carry_on(WAIT_DISCONNECTED)
        if not self._coordinator.fresh:
            return
        self._target = state.target_temperature
        if state.heater_on:
            self._heating = True
            self._carry_on(WAIT_HEATER_OFF)
            if self._reached():
                self.finish()
        elif self._heating:
            self._give_up_after(HEATER_BLIP, WAIT_HEATER_OFF)
        else:
            self.finish(WAIT_HEATER_OFF)

    def _reached(self) -> bool:
        """Return whether the last reading is the target reached."""
        state = self._coordinator.device.state
        ready = bool(state.target_reached)
        if not self._coordinator.device.reports_temperature:
            return ready
        if state.current_temperature is None or self._target is None:
            return False
        short = self._target - state.current_temperature
        return (ready and short <= REACHED_TOLERANCE) or (
            self._tolerance > 0 and short <= self._tolerance
        )

    @callback
    def _give_up_after(self, seconds: float, reason: str) -> None:
        """End the wait in ``seconds``, unless already counting down to it."""
        if reason in self._timers:
            return

        @callback
        def _expired(_now: datetime) -> None:
            del self._timers[reason]
            self.finish(reason)

        self._timers[reason] = async_call_later(
            self._coordinator.hass, seconds, _expired
        )

    @callback
    def _carry_on(self, reason: str) -> None:
        """Stop counting down to ``reason``."""
        if (cancel := self._timers.pop(reason, None)) is not None:
            cancel()
