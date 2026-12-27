"""The Venty and Veazy ("Qvap") protocol. Experimental: never run on hardware here.

Re-implemented from the protocol description in SavageNL's
``VENTY_BLE_SPEC.md``, itself read from Storz & Bickel's web app. Unlike the
Volcano and Crafty there is one characteristic: the client writes a framed
command and the device notifies a frame back with the same command id, and the
device does not push on its own, so it is polled.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import timedelta
import logging
import struct
import time
from typing import ClassVar

from .ble_device import (
    ADAPTER_CACHE_RESET_AFTER,
    DEVICE_INFO_INTERVAL,
    ConnectionFailure,
    DeviceConnectionError,
    PortableState,
    StorzBickelDevice,
    _bit,
    _clamp_boost,
    _decode_string,
)
from .const import MIN_TEMP, PORTABLE_MAX_TEMP
from .firmware import parse_firmware_version

_LOGGER = logging.getLogger(__name__)

QVAP_SERVICE = "00000000-5354-4f52-5a26-4249434b454c"
CHAR_CONTROL = "00000001-5354-4f52-5a26-4249434b454c"

CMD_STATUS = 0x01
CMD_FIRMWARE = 0x02
CMD_USAGE = 0x04
CMD_SERIAL = 0x05
CMD_DISPLAY = 0x06
CMD_FIND = 0x0D

FRAME_LENGTH = 20
DISPLAY_FRAME_LENGTH = 7

# Byte 1 of every request: which fields the device should take, or a flag.
REQUEST_MASK = 1

# Where each value sits in a frame. Temperatures are tenths of a degree, and
# every number is little-endian.
#
# Status (0x01), the same layout both ways. Firmware V01.11 answers with 16
# bytes, which leaves out the second settings byte and its mask.
STATUS_CURRENT_TEMP = slice(2, 4)
STATUS_TARGET_TEMP = slice(4, 6)
STATUS_BOOST = 6
STATUS_SUPERBOOST = 7
STATUS_BATTERY = 8
STATUS_COUNTDOWN = slice(9, 11)
STATUS_HEATER = 11
STATUS_CHARGER = 13
STATUS_SETTINGS = 14
STATUS_SETTINGS_MASK = 15
STATUS_SETTINGS2 = 16
STATUS_SETTINGS2_MASK = 17
# Firmware (0x02).
FIRMWARE_FLAGS = 1
FIRMWARE_VERSION = slice(2, 8)
FIRMWARE_FLAG_APPLICATION = 0x01  # clear while the device is in its bootloader
# Usage (0x04), in minutes.
USAGE_HEATING = slice(1, 4)
USAGE_CHARGING = slice(4, 7)
# Serial number and color (0x05). Either mode byte being set means a special
# bootloader mode, in which the rest is laid out some other way.
SERIAL_MODE = slice(1, 3)
SERIAL_NUMBER = slice(9, 15)
SERIAL_PREFIX = slice(15, 17)
SERIAL_COLOR = 18
# Display (0x06), the same layout both ways.
DISPLAY_LEVEL = 2
DISPLAY_VIBRATES = 5
DISPLAY_NO_BOOST_TIMEOUT = 6

# A Venty has Permanent Bluetooth and Find from this firmware on. A Veazy
# always has them.
VENTY_EXTRAS_FIRMWARE = (1, 12)

# Status write mask: which fields of the frame the device should take.
WRITE_TARGET = 0x02
WRITE_BOOST = 0x04
WRITE_SUPERBOOST = 0x08
WRITE_HEATER = 0x20
WRITE_SETTINGS = 0x80

# Settings (status byte 14) and settings2 (byte 16).
SETTING_FAHRENHEIT = 0x01
SETTING_TARGET_REACHED = 0x02
SETTING_CHARGE_OPTIMIZATION = 0x08
SETTING_TARGET_CHANGED = 0x10
SETTING_CHARGE_LIMIT = 0x20
SETTING_BOOST_VISUALIZATION = 0x40  # inverted on the Veazy
SETTING2_PERMANENT_BLUETOOTH = 0x01

# Display frame (command 0x06) write mask.
DISPLAY_BRIGHTNESS = 0x01
DISPLAY_VIBRATION = 0x08
DISPLAY_BOOST_TIMEOUT = 0x10

HEATER_MODES = ("off", "heating", "boost", "superboost")
VEAZY_COLORS = {2: "blue", 3: "pink", 4: "orange"}

# A reply not arriving in this long is a dead link, the same as a Volcano read
# that answers nothing.
REPLY_TIMEOUT = 3.0


@dataclass
class QvapState(PortableState):
    """Snapshot of a Venty or Veazy's state."""

    superboost_offset: int | None = None
    heater_mode: str | None = None
    charging: bool | None = None
    settings: int | None = None
    settings2: int | None = None
    brightness: int | None = None
    vibration: bool | None = None
    boost_timeout_disabled: bool | None = None
    bootloader: bool | None = None
    heater_minutes: int | None = None
    charge_minutes: int | None = None
    color: str | None = None
    # The Veazy inverts the boost-visualization bit.
    veazy: bool = False

    @property
    def target_reached(self) -> bool | None:
        """Return the device's "setpoint reached" bit."""
        return _bit(self.settings, SETTING_TARGET_REACHED)

    @property
    def display_fahrenheit(self) -> bool | None:
        """Return whether the display shows Fahrenheit."""
        return _bit(self.settings, SETTING_FAHRENHEIT)

    @property
    def charge_optimization(self) -> bool | None:
        """Return whether charging is slowed to spare the battery."""
        return _bit(self.settings, SETTING_CHARGE_OPTIMIZATION)

    @property
    def charge_limit(self) -> bool | None:
        """Return whether charging stops short of full."""
        return _bit(self.settings, SETTING_CHARGE_LIMIT)

    @property
    def target_changed_on_device(self) -> bool | None:
        """Return whether the buttons moved the target since the last write."""
        return _bit(self.settings, SETTING_TARGET_CHANGED)

    @property
    def boost_visualization(self) -> bool | None:
        """Return whether boost is shown on the display."""
        bit = _bit(self.settings, SETTING_BOOST_VISUALIZATION)
        return None if bit is None else bit != self.veazy

    @property
    def permanent_bluetooth(self) -> bool | None:
        """Return whether Bluetooth stays on while the device sleeps."""
        return _bit(self.settings2, SETTING2_PERMANENT_BLUETOOTH)

    @property
    def findable(self) -> bool:
        """Return whether the device can signal where it is."""
        if self.veazy:
            return True
        version = parse_firmware_version(self.firmware_version)
        return version is not None and version >= VENTY_EXTRAS_FIRMWARE

    @property
    def has_permanent_bluetooth(self) -> bool:
        """Return whether the device has the Permanent Bluetooth setting.

        A Venty has to have shown it as well: a status frame too short for
        the setting would leave a write with nothing to confirm it.
        """
        return self.veazy or (self.findable and self.settings2 is not None)


def _number(data: bytes, where: slice) -> int:
    """Decode the little-endian number at ``where`` in a frame."""
    return int.from_bytes(data[where], "little")


def _frame(command: int, length: int = FRAME_LENGTH) -> bytearray:
    """Return an empty request frame for ``command``."""
    frame = bytearray(length)
    frame[0] = command
    return frame


class QvapDevice(StorzBickelDevice):
    """Bluetooth LE client for the Venty and Veazy."""

    required_characteristics: ClassVar[frozenset[str]] = frozenset({CHAR_CONTROL})
    notify_characteristics: ClassVar[tuple[str, ...]] = (CHAR_CONTROL,)
    active_interval: ClassVar[timedelta] = timedelta(seconds=5)
    idle_interval: ClassVar[timedelta] = timedelta(seconds=30)
    sleeps: ClassVar[bool] = True
    max_temp: ClassVar[int] = PORTABLE_MAX_TEMP
    # Every frame seen has 0x8000 where the current temperature would be.
    reports_temperature: ClassVar[bool] = False
    veazy: ClassVar[bool] = False

    def __init__(self, address: str) -> None:
        """Initialize the client for ``address``."""
        super().__init__(address, QvapState(veazy=self.veazy))
        self._state: QvapState
        self._replies: dict[int, asyncio.Future[bytes]] = {}
        self._usage_read_at: float | None = None
        self._missed_replies = 0

    @property
    def state(self) -> QvapState:
        """Return the last known state."""
        return self._state

    # -- frames ------------------------------------------------------------

    def _handle_notification(self, uuid: str, data: bytes) -> None:
        """Hand a reply to whoever is waiting for it, and apply a status."""
        if not data:
            return
        if (waiter := self._replies.pop(data[0], None)) and not waiter.done():
            waiter.set_result(data)
        if data[0] == CMD_STATUS and self._apply_status(data):
            self._notify_listeners()

    async def _command(self, frame: bytes | bytearray) -> bytes:
        """Send a frame and return the device's reply. Assumes the lock is held."""
        command = frame[0]
        waiter: asyncio.Future[bytes] = asyncio.get_running_loop().create_future()
        self._replies[command] = waiter
        try:
            await self._write(CHAR_CONTROL, bytes(frame))
            async with asyncio.timeout(REPLY_TIMEOUT):
                reply = await waiter
        except TimeoutError as err:
            self._missed_replies += 1
            await self._async_reset_link(
                reset_adapter_cache=self._missed_replies >= ADAPTER_CACHE_RESET_AFTER
            )
            raise DeviceConnectionError(
                f"{self.address} did not answer command 0x{command:02x}",
                ConnectionFailure.NO_READS,
            ) from err
        finally:
            self._replies.pop(command, None)
        self._missed_replies = 0
        return reply

    def _apply_status(self, data: bytes) -> bool:
        """Apply a status frame; return whether anything changed."""
        if len(data) <= STATUS_SETTINGS:
            return False
        state = self._state
        before = (state.heater_on, state.settings, state.heater_mode)
        current = _number(data, STATUS_CURRENT_TEMP) / 10
        state.current_temperature = current if current <= PORTABLE_MAX_TEMP else None
        target = _number(data, STATUS_TARGET_TEMP) / 10
        if MIN_TEMP <= target <= PORTABLE_MAX_TEMP:
            state.target_temperature = target
        state.boost_offset = data[STATUS_BOOST]
        state.superboost_offset = data[STATUS_SUPERBOOST]
        state.battery = data[STATUS_BATTERY]
        mode = data[STATUS_HEATER]
        state.heater_mode = HEATER_MODES[mode] if mode < len(HEATER_MODES) else None
        state.heater_on = mode != 0
        state.auto_off_countdown = _number(data, STATUS_COUNTDOWN)
        state.note_auto_off()
        state.charging = data[STATUS_CHARGER] > 0
        state.settings = data[STATUS_SETTINGS]
        state.settings2 = (
            data[STATUS_SETTINGS2] if len(data) > STATUS_SETTINGS2 else None
        )
        state.raw["status"] = data.hex()
        return before != (state.heater_on, state.settings, state.heater_mode)

    def _apply_firmware(self, data: bytes) -> None:
        """Apply a firmware-info reply."""
        state = self._state
        if len(data) >= FIRMWARE_VERSION.stop:
            state.bootloader = not data[FIRMWARE_FLAGS] & FIRMWARE_FLAG_APPLICATION
            state.firmware_version = (
                _decode_string(data[FIRMWARE_VERSION]) or state.firmware_version
            )
        state.raw["firmware"] = data.hex()

    def _apply_serial(self, data: bytes) -> None:
        """Apply a serial-and-color reply."""
        if any(data[SERIAL_MODE]):
            return
        state = self._state
        if len(data) >= SERIAL_PREFIX.stop:
            state.serial_number = _decode_string(
                data[SERIAL_PREFIX] + data[SERIAL_NUMBER]
            )
        if self.veazy and len(data) > SERIAL_COLOR:
            state.color = VEAZY_COLORS.get(data[SERIAL_COLOR], "black")

    def _apply_display(self, data: bytes) -> None:
        """Apply a brightness / vibration / boost-timeout reply."""
        if len(data) >= DISPLAY_FRAME_LENGTH:
            self._state.brightness = data[DISPLAY_LEVEL]
            self._state.vibration = bool(data[DISPLAY_VIBRATES])
            self._state.boost_timeout_disabled = bool(data[DISPLAY_NO_BOOST_TIMEOUT])

    def _apply_usage(self, data: bytes) -> None:
        """Apply a usage-counter reply."""
        if len(data) >= USAGE_CHARGING.stop:
            self._state.heater_minutes = _number(data, USAGE_HEATING)
            self._state.charge_minutes = _number(data, USAGE_CHARGING)

    # -- polling -----------------------------------------------------------

    async def async_update(self) -> QvapState:
        """Refresh and return the device state."""
        async with self._link():
            if not self._static_info_read:
                self._apply_firmware(await self._command(_frame(CMD_FIRMWARE)))
                self._apply_serial(await self._command(_frame(CMD_SERIAL)))
                self._apply_display(
                    await self._command(_frame(CMD_DISPLAY, DISPLAY_FRAME_LENGTH))
                )
                self._state.model = "Veazy" if self.veazy else "Venty"
                self._static_info_read = True
            self._apply_status(await self._command(_frame(CMD_STATUS)))
            if (
                self._usage_read_at is None
                or time.monotonic() - self._usage_read_at > DEVICE_INFO_INTERVAL
            ):
                self._apply_usage(await self._command(_frame(CMD_USAGE)))
                self._usage_read_at = time.monotonic()
            return self._state

    # -- commands ----------------------------------------------------------

    async def _async_status_write(self, frame: bytearray) -> None:
        """Send a status write and apply the full status the device answers."""
        if self._state.bootloader:
            raise DeviceConnectionError(
                "The device is in its bootloader and cannot be controlled",
                ConnectionFailure.WRITE_FAILED,
            )
        async with self._link():
            self._apply_status(await self._command(frame))

    async def async_turn_heater_on(self) -> None:
        """Turn the heater on."""
        frame = _frame(CMD_STATUS)
        frame[REQUEST_MASK], frame[STATUS_HEATER] = WRITE_HEATER, 1
        await self._async_status_write(frame)

    async def async_turn_heater_off(self) -> None:
        """Turn the heater off."""
        frame = _frame(CMD_STATUS)
        frame[REQUEST_MASK], frame[STATUS_HEATER] = WRITE_HEATER, 0
        await self._async_status_write(frame)

    async def async_set_target_temperature(self, celsius: float) -> None:
        """Set the target temperature."""
        frame = _frame(CMD_STATUS)
        frame[REQUEST_MASK] = WRITE_TARGET
        frame[STATUS_TARGET_TEMP] = struct.pack("<H", self._clamp_target(celsius) * 10)
        await self._async_status_write(frame)

    async def async_set_boost(self, offset: float) -> None:
        """Set the boost offset."""
        frame = _frame(CMD_STATUS)
        frame[REQUEST_MASK] = WRITE_BOOST
        frame[STATUS_BOOST] = _clamp_boost(offset)
        await self._async_status_write(frame)

    async def async_set_superboost(self, offset: float) -> None:
        """Set the superboost offset."""
        frame = _frame(CMD_STATUS)
        frame[REQUEST_MASK] = WRITE_SUPERBOOST
        frame[STATUS_SUPERBOOST] = _clamp_boost(offset)
        await self._async_status_write(frame)

    async def _async_setting(
        self, mask: int, on: bool, *, second: bool = False
    ) -> None:
        """Set or clear one settings bit; the device takes only that bit."""
        frame = _frame(CMD_STATUS)
        frame[REQUEST_MASK] = WRITE_SETTINGS
        value, which = (
            (STATUS_SETTINGS2, STATUS_SETTINGS2_MASK)
            if second
            else (STATUS_SETTINGS, STATUS_SETTINGS_MASK)
        )
        frame[value], frame[which] = (mask if on else 0), mask
        await self._async_status_write(frame)

    async def async_set_display_fahrenheit(self, enabled: bool) -> None:
        """Show Fahrenheit or Celsius on the display."""
        await self._async_setting(SETTING_FAHRENHEIT, enabled)

    async def async_set_charge_optimization(self, enabled: bool) -> None:
        """Slow charging to spare the battery, or not."""
        await self._async_setting(SETTING_CHARGE_OPTIMIZATION, enabled)

    async def async_set_charge_limit(self, enabled: bool) -> None:
        """Stop charging short of full, or not."""
        await self._async_setting(SETTING_CHARGE_LIMIT, enabled)

    async def async_set_boost_visualization(self, enabled: bool) -> None:
        """Show boost on the display, or not. The Veazy's bit is inverted."""
        await self._async_setting(SETTING_BOOST_VISUALIZATION, enabled != self.veazy)

    async def async_set_permanent_bluetooth(self, enabled: bool) -> None:
        """Keep Bluetooth on while asleep."""
        if not self._state.has_permanent_bluetooth:
            raise DeviceConnectionError(
                "This device's firmware has no Permanent Bluetooth setting",
                ConnectionFailure.WRITE_FAILED,
            )
        await self._async_setting(SETTING2_PERMANENT_BLUETOOTH, enabled, second=True)

    async def _async_display(self, mask: int, index: int, value: int) -> None:
        """Write one field of the brightness / vibration / timeout frame."""
        frame = _frame(CMD_DISPLAY, DISPLAY_FRAME_LENGTH)
        frame[REQUEST_MASK], frame[index] = mask, value
        async with self._link():
            self._apply_display(await self._command(frame))

    async def async_set_brightness(self, level: int) -> None:
        """Set the display brightness, 1-9."""
        await self._async_display(
            DISPLAY_BRIGHTNESS, DISPLAY_LEVEL, max(1, min(9, int(level)))
        )

    async def async_set_vibration(self, enabled: bool) -> None:
        """Turn vibration on or off."""
        await self._async_display(DISPLAY_VIBRATION, DISPLAY_VIBRATES, int(enabled))

    async def async_set_boost_timeout_disabled(self, disabled: bool) -> None:
        """Let boost run until switched off, or time out as usual."""
        await self._async_display(
            DISPLAY_BOOST_TIMEOUT, DISPLAY_NO_BOOST_TIMEOUT, int(disabled)
        )

    async def async_find(self) -> None:
        """Make the device signal so it can be found."""
        frame = _frame(CMD_FIND)
        frame[REQUEST_MASK] = 0x01
        async with self._link():
            await self._command(frame)


class VentyDevice(QvapDevice):
    """A Venty."""


class VeazyDevice(QvapDevice):
    """A Veazy: the Venty protocol with an inverted boost-display bit."""

    veazy: ClassVar[bool] = True
