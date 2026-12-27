"""DataUpdateCoordinator for the Storz & Bickel BLE integration."""

from __future__ import annotations

import asyncio
from collections.abc import Coroutine
from dataclasses import dataclass
from datetime import datetime, timedelta
import logging
import time
from typing import Any

from homeassistant.components.bluetooth import (
    BluetoothChange,
    BluetoothServiceInfoBleak,
    async_address_present,
    async_ble_device_from_address,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_DEVICE_ID, CONF_TYPE
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, issue_registry as ir
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .ble_device import (
    ConnectionFailure,
    ConnectNotWantedError,
    DeviceConnectionError,
    DeviceState,
    SettingNotConfirmedError,
    StorzBickelDevice,
)
from .const import (
    CONF_AUTO_CONNECT,
    CONF_AUTO_CONNECT_DELAY,
    CONF_DELAYED_RECONNECT_DELAY,
    DEFAULT_AUTO_CONNECT_DELAY,
    DEFAULT_DELAYED_RECONNECT_DELAY,
    DOMAIN,
    EVENT_DEVICE,
    ISSUE_CONNECTION_REFUSED,
    ISSUE_CONNECTION_UNRESPONSIVE,
    ON_DEMAND_GRACE,
    TRIGGER_CONNECTION_LOST,
    TRIGGER_CONNECTION_RESTORED,
    TRIGGER_FAULT_RAISED,
    TRIGGER_TARGET_REACHED,
)
from .crafty import CraftyDevice
from .families import Family
from .heat_wait import WAIT_DISCONNECTED, WAIT_HEATER_OFF, HeatWait
from .qvap import QvapDevice
from .volcano import VolcanoHybrid, VolcanoState

_LOGGER = logging.getLogger(__name__)

type StorzBickelConfigEntry = ConfigEntry[StorzBickelCoordinator]

# The vaporizer accepts one BLE connection at a time. This many consecutive
# refusals while it is still advertising means something else holds the link.
CONTENTION_THRESHOLD = 3

# One past ADAPTER_CACHE_RESET_AFTER, deliberately. Every one of these has
# already had the link torn down and rebuilt underneath it, and the last one
# also cleared the adapter's cached service table -- so this is the first
# failure that has had every automatic remedy tried on it and still come back
# dead. Raising it any earlier would ask the user to power-cycle a vaporizer
# that the next poll was about to fix on its own.
UNRESPONSIVE_THRESHOLD = 4

# Half a degree Fahrenheit, in °C.
HALF_FAHRENHEIT = 0.5 / 1.8

# Link-health states beyond the ConnectionFailure kinds.
HEALTH_CONNECTED = "connected"
HEALTH_AUTO_CONNECT_OFF = "auto_connect_off"


@dataclass
class LinkHealth:
    """What has happened to the Bluetooth link since the entry was set up."""

    # The failure the link is in right now; None while it is healthy.
    current_failure: ConnectionFailure | None = None
    last_failure: ConnectionFailure | None = None
    last_failure_at: datetime | None = None
    last_restored_at: datetime | None = None
    last_outage_seconds: float | None = None
    recoveries: int = 0


class StorzBickelCoordinator(DataUpdateCoordinator[DeviceState]):
    """Coordinate polling and commands for one Storz & Bickel device.

    The data is the device family's own state dataclass, which always
    extends ``DeviceState``.
    """

    config_entry: StorzBickelConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: StorzBickelConfigEntry,
        device: StorzBickelDevice,
        family: Family = Family.VOLCANO_HYBRID,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=entry.title,
            update_interval=device.active_interval,
        )
        self.device = device
        self.family = family
        self.address = device.address
        self._was_available = True
        # Lost/restored triggers only make sense for a link that existed; a
        # vaporizer that was unplugged at startup has lost nothing.
        self._ever_connected = False
        self._outage_started: float | None = None
        self.consecutive_failures = 0
        # Counted separately from the total: the two repair issues describe
        # different failures, and a poll that failed for one reason must never
        # push the other one over its threshold.
        self.consecutive_refusals = 0
        self.consecutive_no_reads = 0
        self._reconnect_pending = False
        self._cancel_reconnect: CALLBACK_TYPE | None = None
        self.link_health = LinkHealth()
        # When a command or button last asked for the link, for auto-connect
        # off: see ON_DEMAND_GRACE.
        self._demanded_at: float | None = None
        # The last value of each edge-triggered signal. None until the first
        # reading, so nothing fires for a state the device was already in.
        self._last_target_reached: bool | None = None
        # The target being heated to, None with the heater off, and whether
        # reaching it has been announced.
        self._heating_to: float | None = None
        self._reached_announced = False
        self._last_any_fault: bool | None = None
        # The serial number, firmware and model last written to the device
        # registry; see _async_sync_device_details.
        self._registered_details: tuple[str | None, ...] | None = None
        # The options this entry was set up with that need a reload to change;
        # see _async_options_updated in __init__.py.
        self.reload_options: dict[str, Any] = {}
        # Set while a poll runs, for whoever needs its result; see
        # _async_bring_up.
        self._poll_done: asyncio.Event | None = None
        # Polls are numbered so that a wait can tell a reading taken after
        # the last command from an older one: the newest poll started, the
        # newest that succeeded, and the newest started when the last command
        # finished.
        self._polls_started = 0
        self._last_good_poll = 0
        self._polls_at_command = 0
        # Waits for the target that are running. They hold on to a link that
        # was opened on demand.
        self._heat_waits: set[HeatWait] = set()
        # Set by a poll that found nothing can hear the device; see
        # _async_refresh_finished.
        self._quiet_failure: UpdateFailed | None = None
        # Set once the entry starts unloading: nothing may open a link then.
        self._unloading = False
        device.may_connect = lambda: self._may_connect
        entry.async_on_unload(device.register_callback(self._handle_push_update))
        entry.async_on_unload(self._async_cancel_reconnect)

    # -- options -----------------------------------------------------------

    @property
    def auto_connect(self) -> bool:
        """Return whether Home Assistant connects on its own."""
        return bool(self.config_entry.options.get(CONF_AUTO_CONNECT, True))

    @property
    def auto_connect_delay(self) -> float:
        """Return how long to wait after an advertisement before connecting."""
        return float(
            self.config_entry.options.get(
                CONF_AUTO_CONNECT_DELAY, DEFAULT_AUTO_CONNECT_DELAY
            )
        )

    @property
    def delayed_reconnect_delay(self) -> float:
        """Return how long the delayed reconnect stays off the link."""
        return float(
            self.config_entry.options.get(
                CONF_DELAYED_RECONNECT_DELAY, DEFAULT_DELAYED_RECONNECT_DELAY
            )
        )

    @property
    def _may_connect(self) -> bool:
        """Return whether a poll may open a link that is not already up."""
        return not self._unloading and (self.auto_connect or self._within_demand_grace)

    @property
    def _within_demand_grace(self) -> bool:
        """Return whether a command asked for the link recently, or still needs it."""
        return bool(self._heat_waits) or (
            self._demanded_at is not None
            and time.monotonic() - self._demanded_at < ON_DEMAND_GRACE.total_seconds()
        )

    @property
    def health_state(self) -> str:
        """Return the link-health sensor's state."""
        if self.last_update_success and self.data.connected:
            return HEALTH_CONNECTED
        if not self.auto_connect and not self.data.connected:
            return HEALTH_AUTO_CONNECT_OFF
        failure = self.link_health.current_failure
        return str(failure) if failure else str(ConnectionFailure.NOT_VISIBLE)

    # -- pushes and advertisements ----------------------------------------

    @callback
    def _handle_push_update(self, _state: DeviceState) -> None:
        """Handle a state update pushed from the device.

        Never routed through async_set_updated_data. That call resets the
        refresh timer, and a push carries a single value. Each push therefore
        postponed the next full read by an interval; once 3.3.0 published
        every status-bit change, "target reached" flickering around the
        setpoint stretched the 10 s cadence to 15 s and more, and with a push
        for every degree there would be no polls at all. It would also have
        recorded a dropped link as a successful update. The coordinator's data
        is the same DeviceState object the device mutates, so notifying the
        listeners is all a push needs.
        """
        self.async_update_listeners()
        # Not the fault trigger: its payload names the newest logged fault,
        # and the log is only re-read by a poll, so ask for one.
        self._async_fire_edges(include_fault=False)
        if (
            self._last_any_fault is False
            and self.device.state.any_fault
            and self._poll_done is None
            and not self._unloading
        ):
            self.config_entry.async_create_task(
                self.hass, self.async_request_refresh(), eager_start=True
            )

    @callback
    def async_set_ble_device(
        self, service_info: BluetoothServiceInfoBleak, change: BluetoothChange
    ) -> None:
        """Adopt a fresh BLEDevice so reconnects use the nearest adapter/proxy.

        The Bluetooth manager always calls its callbacks with two positional
        arguments, including when it replays advertisement history at
        registration time. Omitting ``change`` silently breaks the callback.
        """
        self.device.set_ble_device(service_info.device)
        self.device.state.rssi = service_info.rssi

        # Hearing the vaporizer again is the earliest possible signal that it is
        # back, so this reconnects rather than waiting for the next scheduled
        # poll. It deliberately does not go through async_request_refresh: that
        # debouncer has a ten second cooldown which any recent command has
        # already started, so a reconnect could sit behind it for the remainder
        # -- measured at 10-15s on real hardware, against under a second when
        # the cooldown happened to have expired.
        # Nor while a reconnect is already scheduled. That includes the delayed
        # reconnect button's: the first advertisement after it dropped the
        # link used to replace its timer with this shorter one, so the
        # configured wait never ran.
        if (
            (self.auto_connect or self._heat_waits)
            and not self.device.connected
            and not self._reconnect_pending
            and self._cancel_reconnect is None
        ):
            # Set first: with no delay the reconnect can run to completion
            # inside this call, and it clears the flag when it ends.
            self._reconnect_pending = True
            self._async_schedule_reconnect(self.auto_connect_delay)

    @callback
    def _async_schedule_reconnect(self, delay: float, *, demand: bool = False) -> None:
        """Reconnect after ``delay`` seconds, or straight away for zero.

        A short wait lets every adapter and proxy that heard the advertisement
        report it, so the connection goes through the strongest rather than
        whichever happened to be first. ``demand`` marks the reconnect as one
        the user asked for, as a command does.
        """

        @callback
        def _fire(_now: datetime | None = None) -> None:
            self._cancel_reconnect = None
            if demand:
                self._demanded_at = time.monotonic()
            self._async_start_reconnect()

        self._async_cancel_reconnect()
        if delay <= 0:
            _fire()
        else:
            self._cancel_reconnect = async_call_later(self.hass, delay, _fire)

    @callback
    def _async_start_reconnect(self) -> None:
        """Run the reconnect as a task owned by the entry."""
        self.config_entry.async_create_task(
            self.hass, self._async_reconnect(), eager_start=True
        )

    @callback
    def _async_cancel_reconnect(self) -> None:
        """Cancel a scheduled reconnect, if there is one."""
        if self._cancel_reconnect is not None:
            self._cancel_reconnect()
            self._cancel_reconnect = None
            # The reconnect that would have cleared this will not run now.
            # Left set, it made every later advertisement look like one
            # already being acted on, so nothing reconnected until a reload.
            self._reconnect_pending = False

    async def _async_reconnect(self) -> None:
        """Reconnect on an advertisement, then let the next one try again.

        Advertisements arrive continuously, so the guard flag keeps this to one
        attempt at a time. Clearing it on failure as well as success is
        deliberate: an advertisement means the device really is there, so the
        next one is worth acting on. A device that is switched off sends none,
        which is what stops this from becoming a retry loop.
        """
        try:
            await self._async_bring_up()
        finally:
            self._reconnect_pending = False

    async def _async_bring_up(self) -> None:
        """Poll to bring the link up, unless a running poll does so first.

        The vaporizer keeps advertising while a poll is connecting to it, so
        a second poll would only repeat every read of the first.
        """
        while (running := self._poll_done) is not None:
            await running.wait()
        if not self.device.connected:
            await self.async_refresh()

    # -- polling -----------------------------------------------------------

    async def _async_update_data(self) -> DeviceState:
        """Fetch the current device state."""
        self._poll_done = done = asyncio.Event()
        self._polls_started += 1
        number = self._polls_started
        try:
            state = await self._async_poll()
            if self._quiet_failure is None:
                self._last_good_poll = number
            return state
        finally:
            self._poll_done = None
            done.set()

    async def _async_poll(self) -> DeviceState:
        """Run one poll and act on how it went."""
        # Assigned unconditionally: None means nothing can hear the device, and
        # recording that lets the connect attempt fail immediately instead of
        # working through a retry ladder against a BLEDevice that has gone.
        ble_device = async_ble_device_from_address(
            self.hass, self.address, connectable=True
        )
        self.device.set_ble_device(ble_device)
        if ble_device is None and not self.device.connected:
            # Nothing hears it, so the last signal strength means nothing.
            self.device.state.rssi = None

        if not self.auto_connect and self.device.connected:
            if not self._within_demand_grace:
                # The command that opened this link is done with it; hand the
                # vaporizer back so the phone app can connect.
                await self.device.async_disconnect()
                return self.device.state
        elif not self._may_connect:
            # Auto-connect is off and nothing asked for the link: report what
            # is known without opening one. Not a failure, so no repairs.
            return self.device.state

        try:
            state = await self.device.async_update()
        except ConnectNotWantedError:
            # Auto-connect went off while this poll waited for the lock. Not
            # a failure: the same as finding it off to begin with.
            return self.device.state
        except DeviceConnectionError as err:
            self._handle_update_failure(err)
            # Nothing gained by the fast cadence while the device is gone:
            # an advertisement is what brings it back (async_set_ble_device),
            # and a command switches back to active on its own.
            self._async_set_interval(self.device.idle_interval)
            if err.kind is ConnectionFailure.NOT_VISIBLE:
                # Unplugged, out of range or asleep: the normal state of a
                # Volcano between sessions, not a fault. Raising here would
                # have Home Assistant log an ERROR for every outage, so the
                # failure is recorded quietly instead; see
                # _async_refresh_finished.
                self._quiet_failure = UpdateFailed(str(err))
                self.last_update_success = True
                return self.device.state
            raise UpdateFailed(str(err)) from err

        self._handle_update_success()
        self._async_set_interval(
            self.device.active_interval
            if state.heater_on or state.fan_on
            else self.device.idle_interval
        )
        self._async_fire_edges()
        self._async_sync_device_details()
        return state

    @callback
    def _async_refresh_finished(self) -> None:
        """Mark a quiet failure as failed, before the listeners are told.

        Home Assistant's hook for subclasses, run after every refresh. A poll
        that found nothing can hear the device returns rather than raising,
        which keeps Home Assistant's ERROR out of the log, and lands here to
        be counted as the failed update it is: entities go unavailable
        exactly as before. ``last_update_success`` was set to True first so
        the refresh did not log "recovered" on the way through.
        """
        if (err := self._quiet_failure) is not None:
            self._quiet_failure = None
            self.last_exception = err
            self.last_update_success = False

    @callback
    def _async_set_interval(self, interval: timedelta) -> None:
        """Switch polling cadence, leaving the schedule alone if unchanged."""
        if self.update_interval != interval:
            self.update_interval = interval

    @callback
    def _handle_update_failure(self, err: DeviceConnectionError) -> None:
        """Log the outage once and raise the repair that fits the failure."""
        self.consecutive_failures += 1
        health = self.link_health
        health.current_failure = err.kind
        health.last_failure = err.kind
        health.last_failure_at = dt_util.utcnow()

        if self._was_available:
            self._was_available = False
            self._outage_started = time.monotonic()
            # Going out of sight is normal: a Volcano is unplugged between
            # sessions and a portable sleeps. Anything else is a fault.
            quiet = self.device.sleeps or err.kind is ConnectionFailure.NOT_VISIBLE
            _LOGGER.log(
                logging.INFO if quiet else logging.WARNING,
                "Lost connection to %s at %s: %s",
                self.config_entry.title,
                self.address,
                err,
            )
            if self._ever_connected:
                self._async_fire(TRIGGER_CONNECTION_LOST, kind=str(err.kind))

        # Asked for by a command or button, not by Home Assistant itself: the
        # user has said they are managing the link, so no repairs. And a
        # portable that has gone to sleep is doing what it is meant to.
        if not self.auto_connect or self.device.sleeps:
            return

        if err.kind is ConnectionFailure.CONNECT_FAILED:
            self.consecutive_refusals += 1
            # Only a device that is advertising but refusing to connect points
            # at something else holding the link. One that is simply switched
            # off or out of range is not something the user can fix by closing
            # an app -- and neither is one that let us in and then went quiet,
            # which used to land here and send people looking for a phone app
            # that was never open.
            if self.consecutive_refusals == CONTENTION_THRESHOLD and (
                async_address_present(self.hass, self.address, connectable=True)
            ):
                self._async_raise_issue(ISSUE_CONNECTION_REFUSED)
        elif err.kind in (ConnectionFailure.NO_READS, ConnectionFailure.STALE_GATT):
            self.consecutive_no_reads += 1
            if self.consecutive_no_reads == UNRESPONSIVE_THRESHOLD:
                self._async_raise_issue(ISSUE_CONNECTION_UNRESPONSIVE)

    @callback
    def _async_raise_issue(self, issue: str) -> None:
        """Raise one of this integration's repair issues."""
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            f"{issue}_{self.config_entry.entry_id}",
            # Removing the entry removes its issues with it.
            config_entry_id=self.config_entry.entry_id,
            is_fixable=True,
            severity=ir.IssueSeverity.WARNING,
            translation_key=issue,
            translation_placeholders={"name": self.config_entry.title},
            data={"entry_id": self.config_entry.entry_id},
        )

    @callback
    def _async_clear_issues(self) -> None:
        """Clear both connection issues."""
        for issue in (ISSUE_CONNECTION_REFUSED, ISSUE_CONNECTION_UNRESPONSIVE):
            ir.async_delete_issue(
                self.hass, DOMAIN, f"{issue}_{self.config_entry.entry_id}"
            )

    @callback
    def _handle_update_success(self) -> None:
        """Log recovery once and clear both connection issues."""
        self.consecutive_failures = 0
        self.consecutive_refusals = 0
        self.consecutive_no_reads = 0
        self.link_health.current_failure = None
        if not self._was_available:
            self._was_available = True
            _LOGGER.info(
                "Reconnected to %s at %s", self.config_entry.title, self.address
            )
            if self._ever_connected and self._outage_started is not None:
                outage = round(time.monotonic() - self._outage_started, 1)
                self.link_health.recoveries += 1
                self.link_health.last_restored_at = dt_util.utcnow()
                self.link_health.last_outage_seconds = outage
                self._async_fire(TRIGGER_CONNECTION_RESTORED, outage_seconds=outage)
        self._outage_started = None
        self._ever_connected = True
        self._async_clear_issues()

    # -- device triggers ---------------------------------------------------

    @callback
    def _async_fire_edges(self, *, include_fault: bool = True) -> None:
        """Fire the triggers whose signal has just gone from off to on."""
        state = self.device.state
        heating_to = state.target_temperature if state.heater_on else None
        if heating_to != self._heating_to:
            self._heating_to = heating_to
            self._reached_announced = False
        reached = state.target_reached
        if reached is not None:
            # Only while heating: the bit can stay set after the heater stops.
            reached = reached and state.heater_on
            # Once per heat-up: a Crafty clears the bit whenever it dips about
            # 2 °C, and recovering from that is not news.
            if reached and not self._reached_announced:
                if self._last_target_reached is False:
                    self._async_fire(
                        TRIGGER_TARGET_REACHED, temperature=state.target_temperature
                    )
                    self._reached_announced = True
                elif self._last_target_reached is None:
                    # Already there when first read.
                    self._reached_announced = True
            self._last_target_reached = reached

        if include_fault and state.fault_known:
            fault = state.any_fault
            if self._last_any_fault is False and fault:
                self._async_fire(TRIGGER_FAULT_RAISED, last_fault=state.last_fault)
            self._last_any_fault = fault

    @callback
    def _async_registry_device(self) -> dr.DeviceEntry | None:
        """Return this device's registry entry, once an entity has made it."""
        return dr.async_get(self.hass).async_get_device_by_identifier(
            (DOMAIN, dr.format_mac(self.address)), self.config_entry.entry_id
        )

    @callback
    def _async_sync_device_details(self) -> None:
        """Keep the device page's serial, firmware, hardware and model current.

        Entities write these once, when they are created. A portable that was
        asleep at startup had none to write, and a firmware update changes one
        afterward; either way the device page kept the old value until the
        entry was reloaded. Only what the device has actually reported is
        written, so a value never goes back to blank.
        """
        state = self.device.state
        hardware = (
            state.ble_firmware_version if isinstance(state, VolcanoState) else None
        )
        details = (state.serial_number, state.firmware_version, state.model, hardware)
        if details == self._registered_details:
            return
        if (device := self._async_registry_device()) is None:
            # No entity yet; they write what is known when they are created.
            return
        serial, firmware, model, hardware = details
        # A detail the device has not reported keeps the registry's value.
        # Passing that value works on every supported version; the sentinel
        # Home Assistant offers for this was renamed in 2026.12.
        dr.async_get(self.hass).async_update_device(
            device.id,
            serial_number=device.serial_number if serial is None else serial,
            sw_version=device.sw_version if firmware is None else firmware,
            model_id=device.model_id if model is None else model,
            hw_version=device.hw_version if hardware is None else hardware,
        )
        self._registered_details = details

    @callback
    def _async_fire(self, trigger_type: str, **data: Any) -> None:
        """Fire a device trigger event, if the device is registered yet."""
        if (device := self._async_registry_device()) is None:
            return
        self.hass.bus.async_fire(
            EVENT_DEVICE,
            {CONF_DEVICE_ID: device.id, CONF_TYPE: trigger_type, **data},
        )

    # -- link control ------------------------------------------------------

    async def async_shutdown_device(self) -> None:
        """Stop polling, then drop the BLE link for good.

        In that order, and with ``_unloading`` set first: a poll or
        reconnect still in flight must find it may not open a new link, or it
        would hold the device's only connection after the entry is gone.
        """
        self._unloading = True
        self._async_end_heat_waits(WAIT_DISCONNECTED)
        self._async_cancel_reconnect()
        await self.async_shutdown()
        await self.device.async_disconnect()

    async def async_reconnect(self) -> None:
        """Drop the link and connect again straight away."""
        self._demanded_at = time.monotonic()
        await self.device.async_disconnect()
        await self.async_refresh()

    async def async_delayed_reconnect(self) -> None:
        """Drop the link, then reconnect once a fresh advertisement is due.

        Staying off long enough for the vaporizer to advertise again lets the
        reconnect go through whichever adapter or proxy now hears it best.
        """
        await self.device.async_disconnect()
        self.async_update_listeners()
        self._async_schedule_reconnect(self.delayed_reconnect_delay, demand=True)

    async def async_set_auto_connect(self, enabled: bool) -> None:
        """Turn automatic connecting on or off, and remember the choice."""
        self.hass.config_entries.async_update_entry(
            self.config_entry,
            options={**self.config_entry.options, CONF_AUTO_CONNECT: enabled},
        )
        if enabled:
            self.config_entry.async_create_task(
                self.hass, self._async_bring_up(), eager_start=True
            )
            return

        # Off means off now: free the link for the phone app, forget any
        # pending reconnect and withdraw repairs nobody should act on.
        self._async_end_heat_waits(WAIT_DISCONNECTED)
        self._async_cancel_reconnect()
        self._demanded_at = None
        self._async_clear_issues()
        await self.device.async_disconnect()
        self.async_update_listeners()

    # -- waits for actions -------------------------------------------------

    async def async_wait_until_reached(self, seconds: float) -> None:
        """Wait for the device to report its current target reached.

        Raises if that does not happen; see HeatWait.
        """
        state = self.device.state
        await self._async_wait_for_heat(
            HeatWait(self, state.target_temperature, heating=bool(state.heater_on)),
            seconds,
        )

    async def async_heat_to(
        self,
        celsius: float | None,
        *,
        turn_on: bool,
        seconds: float,
        tolerance: float,
    ) -> None:
        """Set the target, turn the heater on, and wait for the target.

        Without ``celsius`` it waits for the target the device has. Raises if
        a command cannot be sent, or if the target is not reached.
        """
        target = None
        if celsius is not None:
            await self._async_run_command(
                self.device.async_set_target_temperature(celsius)
            )
            target = self.device.state.target_temperature
        if turn_on:
            await self._async_run_command(self.device.async_turn_heater_on())
        # Without a command there is still an old reading not to go by.
        self._polls_at_command = self._polls_started
        await self._async_wait_for_heat(
            HeatWait(self, target, heating=turn_on, tolerance=tolerance), seconds
        )

    @property
    def fresh(self) -> bool:
        """Return whether the device was read since the last command."""
        return self._last_good_poll > self._polls_at_command

    async def _async_wait_for_heat(self, wait: HeatWait, seconds: float) -> None:
        """Run a wait for the target, with the link kept up meanwhile."""
        self._heat_waits.add(wait)
        remove = self.async_add_listener(wait.check)
        try:
            wait.start(seconds)
            if not self.fresh:
                # A command's own refresh is debounced, so it may be a while.
                # Owned by the entry, so a wait that ends does not cancel it:
                # Home Assistant records a canceled poll as a failed update.
                # Checked after it too, as listeners are not told about a
                # second failure in a row.
                self.config_entry.async_create_task(
                    self.hass, self.async_refresh(), eager_start=True
                ).add_done_callback(lambda _task: wait.check())
            wait.check()
            await wait.done
        finally:
            remove()
            wait.stop()
            self._heat_waits.discard(wait)
            # What follows a wait is usually another command.
            self._demanded_at = time.monotonic()

    @callback
    def _async_end_heat_waits(self, reason: str) -> None:
        """End every wait for the target: the user no longer wants it."""
        for wait in self._heat_waits:
            wait.finish(reason)
        self._heat_waits.clear()

    async def async_wait_connected(self, seconds: float) -> None:
        """Wait for a live link."""
        connected = asyncio.Event()

        @callback
        def _check() -> None:
            if self.device.state.connected:
                connected.set()

        remove = self.async_add_listener(_check)
        try:
            async with asyncio.timeout(seconds):
                # Owned by the entry and shielded from the timeout. Canceling
                # a poll part-way makes Home Assistant record it as a failed
                # update, so a wait that ran out of time used to turn every
                # entity unavailable until the next.
                await asyncio.shield(
                    self.config_entry.async_create_task(
                        self.hass, self._async_bring_up(), eager_start=True
                    )
                )
                _check()
                await connected.wait()
        except TimeoutError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="connect_timeout",
                translation_placeholders={"seconds": str(round(seconds))},
            ) from err
        finally:
            remove()

    async def async_release(self) -> None:
        """Switch heat and air off, confirm it, then let go of the link.

        Turning auto-connect off is what makes the release stick; otherwise
        the next advertisement would reconnect. Read from the raw register,
        not the state, which is optimistic for a few seconds after a command.
        """
        self._async_end_heat_waits(WAIT_HEATER_OFF)
        state = self.device.state
        if state.heater_on or state.fan_on:
            await self._async_run_command(self.device.async_turn_everything_off())
        await self.async_refresh()
        if state.heat_or_air_reported_on:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="release_unconfirmed"
            )
        await self.async_set_auto_connect(False)

    # -- commands ----------------------------------------------------------

    def device_as[DeviceT: StorzBickelDevice](self, kind: type[DeviceT]) -> DeviceT:
        """Return the device as ``kind``, for a command only that family has.

        Entities only offer such a command on that family, so a mismatch is a
        bug, not a user error.
        """
        if not isinstance(self.device, kind):
            raise TypeError(f"{self.config_entry.title} is not a {kind.__name__}")
        return self.device

    @property
    def portable(self) -> CraftyDevice | QvapDevice:
        """Return the device, for a command every portable family has."""
        if not isinstance(self.device, CraftyDevice | QvapDevice):
            raise TypeError(f"{self.config_entry.title} is not a portable device")
        return self.device

    async def async_command(self, coro: Coroutine[Any, Any, None]) -> None:
        """Run a device command, then refresh."""
        await self._async_run_command(coro)
        await self.async_request_refresh()

    async def _async_run_command(self, coro: Coroutine[Any, Any, None]) -> None:
        """Run a device command and publish what it changed."""
        self._demanded_at = time.monotonic()
        try:
            await coro
        except DeviceConnectionError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        except SettingNotConfirmedError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="setting_not_confirmed"
            ) from err
        self._polls_at_command = self._polls_started
        # Any command means someone is using the device, so drop back to the
        # fast cadence before publishing -- otherwise turning the heater on from
        # an idle state would leave the climate card a minute behind the ramp.
        self._async_set_interval(self.device.active_interval)
        # Publish the optimistic result straight away. The refresh after it is
        # debounced, so without this the UI snaps back to the previous state
        # until it runs. Listeners only, as for a push: async_set_updated_data
        # also cancels the debouncer, which made every command poll. It is
        # still what brings the entities back when a command reopened the link
        # after a failed update.
        if self.last_update_success:
            self.async_update_listeners()
        else:
            self.async_set_updated_data(self.device.state)

    async def async_turn_heater_on(self) -> None:
        """Turn the heater on."""
        await self.async_command(self.device.async_turn_heater_on())

    async def async_turn_heater_off(self) -> None:
        """Turn the heater off."""
        self._async_end_heat_waits(WAIT_HEATER_OFF)
        await self.async_command(self.device.async_turn_heater_off())

    async def async_turn_fan_on(self) -> None:
        """Turn the fan on."""
        await self.async_command(self.device.async_turn_fan_on())

    async def async_turn_fan_off(self) -> None:
        """Turn the fan off."""
        await self.async_command(self.device.async_turn_fan_off())

    async def async_set_temperature(self, celsius: float) -> None:
        """Set the target temperature."""
        await self.async_command(self.device.async_set_target_temperature(celsius))

    async def async_adjust_temperature(self, celsius: float) -> None:
        """Set the target from a control, where a step has to move it.

        One °F is 0.56 °C and the device stores whole °C, so a step down from
        186 °C, shown as 367 °F, asks for 185.56 °C and would round back to
        186. When that happens the target goes one °C the way it was asked.
        """
        current = self.device.state.target_temperature
        if current is not None and round(celsius) == current:
            asked = celsius - current
            # Half a °F, so that asking for the value shown changes nothing.
            if abs(asked) > HALF_FAHRENHEIT:
                celsius = current + (1 if asked > 0 else -1)
        await self.async_set_temperature(celsius)

    async def async_set_brightness(self, percent: int) -> None:
        """Set the screen brightness."""
        await self.async_command(self.device.async_set_brightness(percent))

    async def async_set_auto_off_minutes(self, minutes: int) -> None:
        """Set the auto-off delay."""
        await self.async_command(
            self.device_as(VolcanoHybrid).async_set_auto_off_minutes(minutes)
        )

    async def async_set_vibration(self, enabled: bool) -> None:
        """Enable or disable vibration."""
        await self.async_command(self.device.async_set_vibration(enabled))

    async def async_set_display_while_cooling(self, enabled: bool) -> None:
        """Keep the display on while cooling, or not."""
        await self.async_command(
            self.device_as(VolcanoHybrid).async_set_display_while_cooling(enabled)
        )

    async def async_set_display_fahrenheit(self, enabled: bool) -> None:
        """Show Fahrenheit or Celsius on the device."""
        await self.async_command(self.device.async_set_display_fahrenheit(enabled))
