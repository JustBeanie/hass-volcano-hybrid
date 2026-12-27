"""The Crafty and Crafty+ protocol. Experimental: never run on hardware here.

Re-implemented from the protocol description in SavageNL's
``CRAFTY_BLE_SPEC.md``, itself read from Storz & Bickel's web app. The Crafty is
the Volcano's closest relative -- one characteristic per value, uint16
little-endian, temperatures in tenths -- on a different UUID base, and it
sleeps: Bluetooth goes off when it is idle.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
import logging
import struct
import time
from typing import ClassVar

from .ble_device import (
    DEVICE_INFO_INTERVAL,
    ConnectionFailure,
    DeviceConnectionError,
    PortableState,
    StorzBickelDevice,
    _bit,
    _clamp_boost,
    _decode_firmware,
    _decode_int,
    _decode_string,
)
from .const import PORTABLE_MAX_TEMP
from .firmware import parse_firmware_version

_LOGGER = logging.getLogger(__name__)


def _uuid(short: int) -> str:
    """Expand a Crafty characteristic id onto its base ("STORZ&BICKEL" reversed)."""
    return f"{short:08x}-4c45-4b43-4942-265a524f5453"


CRAFTY_SERVICE = _uuid(0x01)

CHAR_CURRENT_TEMP = _uuid(0x11)
CHAR_TARGET_TEMP = _uuid(0x21)
CHAR_BOOST = _uuid(0x31)
CHAR_BATTERY = _uuid(0x41)
CHAR_LED_BRIGHTNESS = _uuid(0x51)
CHAR_AUTO_OFF_COUNTDOWN = _uuid(0x71)
CHAR_HEAT_ON = _uuid(0x81)
CHAR_HEAT_OFF = _uuid(0x91)
CHAR_FIRMWARE = _uuid(0x32)
CHAR_SERIAL_NUMBER = _uuid(0x52)
CHAR_HOURS = _uuid(0x23)
CHAR_MINUTES = _uuid(0x1E3)
CHAR_STATUS1 = _uuid(0x93)
CHAR_STATUS2 = _uuid(0x1C3)
# Three more status words, from firmware V02.51 on.
CHAR_SYSTEM_STATUS = _uuid(0x83)
CHAR_BATTERY_STATUS1 = _uuid(0x63)
CHAR_BATTERY_STATUS2 = _uuid(0x73)
# The vendor app reads none of these. Their meaning comes from community
# clients, checked against downloads from one or two Crafty+.
CHAR_CHARGER_STATUS = _uuid(0xA3)
CHAR_BATTERY_VOLTAGE = _uuid(0xB3)  # mV
CHAR_BATTERY_CURRENT = _uuid(0xE3)  # mA, positive whether charging or heating
CHAR_FULL_CAPACITY = _uuid(0x143)  # mAh
CHAR_DISCHARGE_CYCLES = _uuid(0x163)
CHAR_CHARGE_CYCLES = _uuid(0x173)
CHAR_DESIGN_CAPACITY = _uuid(0x183)  # mAh; advertised as writable, never written

# Read raw for a diagnostics download: every battery and power value the
# community has documented (voltages, currents, temperatures, capacities, cycles).
EXTENDED_DIAGNOSTICS = (0x13, 0x43, *range(0xB3, 0x184, 0x10))

# Status register 1.
MASK_HEATER = 0x0010
MASK_BOOST = 0x0020
MASK_SUPERBOOST = 0x0040
# At temperature. Follows the device's own hysteresis of about 2 °C.
MASK_READY = 0x0100
MASK_ERROR = 0x2008
MASK_NEEDS_FACTORY_RESET = 0x8000
# Status register 2, written back as a whole word.
MASK_VIBRATION_OFF = 0x0001  # inverted
MASK_CHARGE_LED_OFF = 0x0002  # inverted
# What the vendor app uses for "at temperature". A Crafty+ on V04.26 clears it
# again 2.4 s after setting it, so it only counts where MASK_READY never shows.
MASK_TARGET_REACHED = 0x0004
MASK_FIND = 0x0008  # buzzes for 30 s, then clears itself
MASK_PERMANENT_BLUETOOTH = 0x1000
# System status.
MASK_PLUGGED_IN = 0x0001
MASK_SYSTEM_ERROR = 0x0280
# Battery status 1. Both "full" bits are set once charging has finished.
MASK_BATTERY_FULL = 0x0050
MASK_BATTERY_ERROR = 0x0600
# Battery status 2.
MASK_BATTERY_PLUGGED_IN = 0x2000

CHARGER_CHARGING = 2

# Values the device pushes are still re-read this often, in seconds, in case a
# notification was lost.
PUSHED_READ_INTERVAL = 60.0

# Below this firmware the heater cannot be switched over Bluetooth at all, and
# the settings are not exposed: the device can only be watched.
CONTROL_FIRMWARE = (2, 51)
# Major 3 and up is the Crafty+, which adds "find my Crafty".
PLUS_FIRMWARE_MAJOR = 3

# A Crafty set to show Fahrenheit reports its target in tenths of a degree
# Fahrenheit, on the same characteristic. Anything above the Celsius range is
# read as that.
FAHRENHEIT_ABOVE = PORTABLE_MAX_TEMP * 10


@dataclass
class CraftyState(PortableState):
    """Snapshot of a Crafty's state."""

    led_brightness: int | None = None
    hours_of_operation: int | None = None
    minutes_of_operation: int | None = None
    status1: int | None = None
    status2: int | None = None
    system_status: int | None = None
    battery_status1: int | None = None
    battery_status2: int | None = None
    charger_status: int | None = None
    battery_voltage: int | None = None
    battery_current: int | None = None
    full_capacity: int | None = None
    design_capacity: int | None = None
    charge_cycles: int | None = None
    discharge_cycles: int | None = None
    # Whether register 1 has ever shown the ready bit; older firmware may not.
    ready_bit_seen: bool = False

    @property
    def target_reached(self) -> bool | None:
        """Return whether the device reports it is at temperature."""
        if self.ready_bit_seen:
            return _bit(self.status1, MASK_READY)
        return _bit(self.status2, MASK_TARGET_REACHED)

    @property
    def fault_known(self) -> bool:
        """Return whether status register 1 has been read."""
        return self.status1 is not None

    @property
    def any_fault(self) -> bool:
        """Return whether any status word asks for support."""
        return bool(
            (self.status1 or 0) & MASK_ERROR
            or (self.system_status or 0) & MASK_SYSTEM_ERROR
            or (self.battery_status1 or 0) & MASK_BATTERY_ERROR
        )

    @property
    def plugged_in(self) -> bool | None:
        """Return whether the charger is connected."""
        plugged = _bit(self.system_status, MASK_PLUGGED_IN)
        if plugged is None:
            plugged = _bit(self.battery_status2, MASK_BATTERY_PLUGGED_IN)
        return plugged

    @property
    def charging(self) -> bool | None:
        """Return whether the battery is charging: plugged in and not full."""
        plugged = self.plugged_in
        if plugged and self.battery_status1 is not None:
            return self.battery_status1 & MASK_BATTERY_FULL != MASK_BATTERY_FULL
        if plugged is False:
            return False
        if self.charger_status is None:
            return None
        return self.charger_status == CHARGER_CHARGING

    @property
    def battery_health(self) -> float | None:
        """Return what a full charge holds, as a percentage of a new battery."""
        if self.full_capacity is None or not self.design_capacity:
            return None
        return round(100 * self.full_capacity / self.design_capacity, 1)

    @property
    def boost(self) -> bool | None:
        """Return whether boost is active."""
        return _bit(self.status1, MASK_BOOST)

    @property
    def superboost(self) -> bool | None:
        """Return whether superboost is active."""
        return _bit(self.status1, MASK_SUPERBOOST)

    @property
    def needs_factory_reset(self) -> bool | None:
        """Return whether the device asks for a factory reset."""
        return _bit(self.status1, MASK_NEEDS_FACTORY_RESET)

    @property
    def vibration(self) -> bool | None:
        """Return whether vibration is on (inverted bit)."""
        off = _bit(self.status2, MASK_VIBRATION_OFF)
        return None if off is None else not off

    @property
    def charge_led(self) -> bool | None:
        """Return whether the charge LED is on (inverted bit)."""
        off = _bit(self.status2, MASK_CHARGE_LED_OFF)
        return None if off is None else not off

    @property
    def permanent_bluetooth(self) -> bool | None:
        """Return whether Bluetooth stays on while the device is idle."""
        return _bit(self.status2, MASK_PERMANENT_BLUETOOTH)

    @property
    def controllable(self) -> bool:
        """Return whether this firmware accepts heater and settings writes."""
        version = parse_firmware_version(self.firmware_version)
        return version is not None and version >= CONTROL_FIRMWARE

    @property
    def is_plus(self) -> bool:
        """Return whether this is a Crafty+, judged by its firmware."""
        version = parse_firmware_version(self.firmware_version)
        return version is not None and version[0] >= PLUS_FIRMWARE_MAJOR


def _decode_target(raw: bytes | None) -> float | None:
    """Decode the target, undoing the Fahrenheit quirk."""
    value = _decode_int(raw)
    if value is None:
        return None
    if value > FAHRENHEIT_ABOVE:
        return round((value / 10 - 32) / 1.8, 1)
    return value / 10


def _decode_tenths(raw: bytes | None) -> float | None:
    """Decode a uint16 in tenths of a degree."""
    value = _decode_int(raw)
    return None if value is None else value / 10


def _decode_word(raw: bytes | None) -> int | None:
    """Decode a 16-bit status word."""
    value = _decode_int(raw)
    return None if value is None else value & 0xFFFF


# Where each characteristic's value goes, and how it is decoded.
VALUES: dict[str, tuple[str, Callable[[bytes | None], float | int | None]]] = {
    CHAR_CURRENT_TEMP: ("current_temperature", _decode_tenths),
    CHAR_TARGET_TEMP: ("target_temperature", _decode_target),
    CHAR_BOOST: ("boost_offset", _decode_tenths),
    CHAR_BATTERY: ("battery", _decode_int),
    CHAR_LED_BRIGHTNESS: ("led_brightness", _decode_int),
    CHAR_AUTO_OFF_COUNTDOWN: ("auto_off_countdown", _decode_int),
    CHAR_HOURS: ("hours_of_operation", _decode_int),
    CHAR_MINUTES: ("minutes_of_operation", _decode_int),
    CHAR_STATUS1: ("status1", _decode_word),
    CHAR_STATUS2: ("status2", _decode_word),
    CHAR_SYSTEM_STATUS: ("system_status", _decode_word),
    CHAR_BATTERY_STATUS1: ("battery_status1", _decode_word),
    CHAR_BATTERY_STATUS2: ("battery_status2", _decode_word),
    CHAR_CHARGER_STATUS: ("charger_status", _decode_word),
    CHAR_BATTERY_VOLTAGE: ("battery_voltage", _decode_int),
    CHAR_BATTERY_CURRENT: ("battery_current", _decode_int),
    CHAR_FULL_CAPACITY: ("full_capacity", _decode_int),
    CHAR_DESIGN_CAPACITY: ("design_capacity", _decode_int),
    CHAR_CHARGE_CYCLES: ("charge_cycles", _decode_int),
    CHAR_DISCHARGE_CYCLES: ("discharge_cycles", _decode_int),
}

# The firmware that has the three extra status words also accepts commands.
STATUS_WORDS = (CHAR_SYSTEM_STATUS, CHAR_BATTERY_STATUS1, CHAR_BATTERY_STATUS2)
BATTERY_DETAILS = (
    CHAR_FULL_CAPACITY,
    CHAR_DESIGN_CAPACITY,
    CHAR_CHARGE_CYCLES,
    CHAR_DISCHARGE_CYCLES,
)


class CraftyDevice(StorzBickelDevice):
    """Bluetooth LE client for a Crafty or Crafty+."""

    required_characteristics: ClassVar[frozenset[str]] = frozenset(
        {CHAR_CURRENT_TEMP, CHAR_TARGET_TEMP, CHAR_STATUS1}
    )
    notify_characteristics: ClassVar[tuple[str, ...]] = (
        CHAR_CURRENT_TEMP,
        CHAR_BATTERY,
        CHAR_STATUS1,
        CHAR_STATUS2,
        CHAR_AUTO_OFF_COUNTDOWN,
        CHAR_BATTERY_STATUS1,
    )
    active_interval: ClassVar[timedelta] = timedelta(seconds=10)
    idle_interval: ClassVar[timedelta] = timedelta(seconds=30)
    sleeps: ClassVar[bool] = True
    max_temp: ClassVar[int] = PORTABLE_MAX_TEMP

    def __init__(self, address: str) -> None:
        """Initialize the client for ``address``."""
        super().__init__(address, CraftyState())
        self._state: CraftyState
        # When the pushed values and the slow ones were last read, and the
        # charging state the battery details were read in.
        self._pushed_read_at: float | None = None
        self._slow_read_at: float | None = None
        self._details_read = False
        self._details_charging: bool | None = None

    def _forget_link_info(self) -> None:
        """Make the first poll on the next link read everything."""
        super()._forget_link_info()
        self._pushed_read_at = None
        self._slow_read_at = None
        self._details_read = False

    @property
    def state(self) -> CraftyState:
        """Return the last known state."""
        return self._state

    # -- reading -----------------------------------------------------------

    def _apply(self, uuid: str, raw: bytes | None) -> bool:
        """Store one characteristic's value; return whether anything changed.

        A read that gave nothing keeps the last value, except for the current
        temperature, which must not go on showing an old one.
        """
        state = self._state
        name, decode = VALUES[uuid]
        value = decode(raw)
        state.raw[uuid[:8]] = raw.hex() if raw else None
        if value is None and uuid != CHAR_CURRENT_TEMP:
            return False
        changed = bool(getattr(state, name) != value)
        setattr(state, name, value)
        if uuid == CHAR_AUTO_OFF_COUNTDOWN:
            state.note_auto_off()
        if uuid == CHAR_STATUS1:
            heater = bool(_bit(state.status1, MASK_HEATER))
            changed = changed or state.heater_on != heater
            state.heater_on = heater
            if not heater:
                state.auto_off_deadline = None
            if _bit(state.status1, MASK_READY):
                state.ready_bit_seen = True
        return changed

    def _handle_notification(self, uuid: str, data: bytes) -> None:
        """Apply a pushed value, and tell the coordinator if it is news."""
        if self._apply(uuid, data):
            self._notify_listeners()

    async def _refresh(self, *uuids: str) -> None:
        """Read and store characteristics. Assumes the lock is held."""
        for uuid in uuids:
            self._apply(uuid, await self._read(uuid))

    async def async_update(self) -> CraftyState:
        """Refresh and return the device state.

        The target and register 1 are read every time: the target is not
        pushed, and the register is worth a re-read in case a notification was
        lost. What the device does push is otherwise only read once a minute,
        or every time where subscribing to it failed.
        """
        async with self._link():
            now = time.monotonic()
            pushed_due = (
                self._pushed_read_at is None
                or now - self._pushed_read_at >= PUSHED_READ_INTERVAL
            )
            slow_due = (
                self._slow_read_at is None
                or now - self._slow_read_at >= DEVICE_INFO_INTERVAL
            )

            def _due(*uuids: str) -> list[str]:
                return [u for u in uuids if pushed_due or u not in self._subscribed]

            raw_target = await self._read(CHAR_TARGET_TEMP)
            self._apply(CHAR_TARGET_TEMP, raw_target)
            raw_current = None
            if raw_target is None or _due(CHAR_CURRENT_TEMP):
                raw_current = await self._read(CHAR_CURRENT_TEMP)
                self._apply(CHAR_CURRENT_TEMP, raw_current)

            # The same guard as the Volcano: a link that answers nothing is
            # dead even though bleak has not noticed.
            if raw_target is None and raw_current is None:
                await self._async_reset_link(reset_adapter_cache=False)
                raise DeviceConnectionError(
                    f"{self.address} accepted the connection but answered no"
                    f" reads ({self._last_read_error})",
                    ConnectionFailure.NO_READS,
                )

            await self._refresh(CHAR_STATUS1)
            if not self._static_info_read:
                await self._read_identity()
            await self._refresh(
                *_due(CHAR_STATUS2, CHAR_BATTERY, CHAR_AUTO_OFF_COUNTDOWN)
            )
            await self._refresh_power(_due(CHAR_BATTERY_STATUS1), pushed_due)
            if slow_due:
                await self._refresh(CHAR_BOOST, CHAR_LED_BRIGHTNESS)
                self._slow_read_at = now
            if pushed_due:
                self._pushed_read_at = now
            return self._state

    async def _refresh_power(self, battery_status: list[str], pushed_due: bool) -> None:
        """Read the charger and battery. Assumes the lock is held."""
        state = self._state
        if state.controllable:
            await self._refresh(CHAR_SYSTEM_STATUS, *battery_status)
            if pushed_due:
                await self._refresh(CHAR_BATTERY_STATUS2)
        if not state.controllable or not all(map(self._offers, STATUS_WORDS)):
            await self._refresh(CHAR_CHARGER_STATUS)

        # Capacity and cycles only move with a charge.
        if not self._details_read or state.charging != self._details_charging:
            await self._refresh(*BATTERY_DETAILS)
            self._details_read = True
            self._details_charging = state.charging
        await self._refresh(*sorted(self.wanted_reads))

    async def _read_identity(self) -> None:
        """Read what is fixed for a link. Assumes the lock is held."""
        state = self._state
        serial = _decode_string(await self._read(CHAR_SERIAL_NUMBER))
        # The app keeps the first eight characters.
        state.serial_number = serial[:8] if serial else state.serial_number
        state.firmware_version = (
            _decode_firmware(await self._read(CHAR_FIRMWARE)) or state.firmware_version
        )
        state.model = "Crafty+" if state.is_plus else "Crafty"
        await self._refresh(CHAR_HOURS, CHAR_MINUTES)
        self._static_info_read = True

    async def async_read_extended_diagnostics(self) -> dict[str, int | None]:
        """Read every documented battery and power value, None if not served.

        Never connects: a download must not wake a device, or take it from
        the phone app.
        """
        values: dict[str, int | None] = {}
        async with self._lock:
            try:
                for short in EXTENDED_DIAGNOSTICS:
                    raw = await self._read(_uuid(short))
                    values[f"0x{short:02x}"] = _decode_int(raw)
            except DeviceConnectionError as err:
                _LOGGER.debug("%s: diagnostics stopped: %s", self.address, err)
        return values

    # -- commands ----------------------------------------------------------

    def _require_control(self) -> None:
        """Refuse a write the firmware does not accept."""
        if not self._state.controllable:
            raise DeviceConnectionError(
                "This Crafty's firmware does not accept commands over Bluetooth",
                ConnectionFailure.WRITE_FAILED,
            )

    async def async_turn_heater_on(self) -> None:
        """Turn the heater on."""
        self._require_control()
        async with self._link():
            await self._write(CHAR_HEAT_ON, b"\x00\x00")
        self._state.heater_on = True

    async def async_turn_heater_off(self) -> None:
        """Turn the heater off."""
        self._require_control()
        async with self._link():
            await self._write(CHAR_HEAT_OFF, b"\x00\x00")
        self._state.heater_on = False
        self._state.auto_off_deadline = None

    async def async_set_target_temperature(self, celsius: float) -> None:
        """Set the target, then rewrite the boost the way the app does.

        The app always follows a target write with the current boost; the
        firmware most likely re-derives the boost from the target, so leaving
        it out could lose the user's boost setting. The boost is read off the
        device first, under the same lock: the polled value can be 30 s old,
        and writing that back would undo a boost changed on the device since.
        """
        value = self._clamp_target(celsius)
        async with self._link():
            if (raw_boost := await self._read(CHAR_BOOST)) is not None:
                self._apply(CHAR_BOOST, raw_boost)
            await self._write(CHAR_TARGET_TEMP, struct.pack("<H", value * 10))
            if (boost := self._state.boost_offset) is not None:
                await self._write(CHAR_BOOST, struct.pack("<H", round(boost * 10)))
        self._state.target_temperature = float(value)

    async def async_set_boost(self, offset: float) -> None:
        """Set the boost offset added to the target while boosting."""
        headroom = self.max_temp - (self._state.target_temperature or 0)
        value = _clamp_boost(offset, headroom)
        async with self._link():
            await self._write(CHAR_BOOST, struct.pack("<H", value * 10))
        self._state.boost_offset = float(value)

    async def async_set_led_brightness(self, percent: int) -> None:
        """Set the LED brightness, 0-100."""
        value = max(0, min(100, int(percent)))
        async with self._link():
            await self._write(CHAR_LED_BRIGHTNESS, struct.pack("<H", value))
        self._state.led_brightness = value

    async def _async_write_status2(self, mask: int, set_: bool) -> None:
        """Read-modify-write status register 2. Assumes the lock is held.

        The find bit is dropped from every write but Find's own. It stays set
        for the 30 s the device buzzes, so writing back the word as read
        within that window could start the buzz again or make it last longer.
        """
        current = _decode_int(await self._read(CHAR_STATUS2))
        if current is None:
            raise DeviceConnectionError(
                "Could not read the settings register",
                ConnectionFailure.WRITE_FAILED,
            )
        if mask != MASK_FIND:
            current &= ~MASK_FIND
        word = (current | mask) if set_ else (current & ~mask)
        await self._write(CHAR_STATUS2, struct.pack("<H", word & 0xFFFF))

    async def _async_set_status2_bit(self, mask: int, set_: bool) -> None:
        """Change one setting in status register 2, and confirm it."""
        self._require_control()
        await self._async_change_setting(
            CHAR_STATUS2, mask, set_, lambda: self._async_write_status2(mask, set_)
        )

    def _apply_setting(self, uuid: str, raw: bytes) -> None:
        """Store status register 2 after a settings write."""
        self._apply(uuid, raw)

    async def async_set_vibration(self, enabled: bool) -> None:
        """Turn vibration on or off (inverted bit)."""
        await self._async_set_status2_bit(MASK_VIBRATION_OFF, not enabled)

    async def async_set_charge_led(self, enabled: bool) -> None:
        """Turn the charge LED on or off (inverted bit)."""
        await self._async_set_status2_bit(MASK_CHARGE_LED_OFF, not enabled)

    async def async_set_permanent_bluetooth(self, enabled: bool) -> None:
        """Keep Bluetooth on while the device is idle, or let it go off."""
        await self._async_set_status2_bit(MASK_PERMANENT_BLUETOOTH, enabled)

    async def async_find(self) -> None:
        """Make a Crafty+ buzz for thirty seconds.

        Not confirmed like a setting: the bit is a trigger, which the device
        clears itself.
        """
        self._require_control()
        async with self._link():
            await self._async_write_status2(MASK_FIND, True)
            self._apply(CHAR_STATUS2, await self._read(CHAR_STATUS2))
