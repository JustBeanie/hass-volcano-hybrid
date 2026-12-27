"""The Bluetooth link every Storz & Bickel device shares.

Connecting, rebuilding a dead link, rediscovering a half-resolved service
table and serializing GATT traffic are the same whatever the device, so they
live here and each family only says what to read and how to decode it. The
Volcano is where all of this was learned; see ``volcano.py`` for why each
piece exists.

All GATT traffic is serialized through a single lock held at exactly one level:
the public coroutines acquire it through ``_link``, the private ``_read``/
``_write`` helpers assume it is already held. Nothing below the lock may
re-enter a public coroutine -- ``asyncio.Lock`` is not reentrant.

``_link`` is also the only place that connects. A link that drops part-way
through fails what was using it, rather than being reopened for each read
that is left while every command queues behind the lock.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
import logging
from typing import TYPE_CHECKING, Any, ClassVar

from bleak.backends.device import BLEDevice
from bleak.exc import BleakCharacteristicNotFoundError, BleakError
from bleak_retry_connector import (
    BleakClientWithServiceCache,
    BleakNotFoundError,
    clear_cache as clear_adapter_cache,
    establish_connection,
)

from .const import (
    ACTIVE_INTERVAL,
    IDLE_INTERVAL,
    MAX_BOOST,
    MAX_TEMP,
    MIN_BOOST,
    MIN_TEMP,
)

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Awaitable, Callable

_LOGGER = logging.getLogger(__name__)

# The coordinator retries on its own schedule, so a poll that cannot reach the
# device should give up quickly rather than work through a long retry ladder
# while holding the GATT lock -- every command queues behind that lock.
CONNECT_ATTEMPTS = 2

# Dropping the client and reconnecting is enough to clear most unresponsive
# links. This many in a row means the cached GATT table on the adapter itself is
# suspect, so the next reset clears that too.
ADAPTER_CACHE_RESET_AFTER = 3

# Device information changes rarely; re-read it on this cadence only.
DEVICE_INFO_INTERVAL = 600.0


# How often a written setting is read back before giving up on it, and the pause
# between reads, for firmware that applies a write a moment later.
SETTING_READS = 3
SETTING_RETRY_DELAY = 0.5

# How far below the target, in Celsius, the block may read and still count as
# there. It holds within about a degree.
REACHED_TOLERANCE = 1.0


class ConnectionFailure(StrEnum):
    """Why the device could not be reached.

    The shapes are not interchangeable and the coordinator acts on the
    difference. A vaporizer that accepts a connection and then answers nothing
    was reported as a *refused* connection for a while, which sent users looking
    for a phone app holding a link that Home Assistant itself held.
    """

    # Nothing can currently hear the device: no adapter, no proxy.
    NOT_VISIBLE = "not_visible"
    # Turned away at the connect stage. The only shape that points at another
    # client holding the single connection the device allows.
    CONNECT_FAILED = "connect_failed"
    # Connected, but GATT is unusable -- a stale service table or a wedged
    # device. Nothing the user can fix by closing an app.
    NO_READS = "no_reads"
    # Connected, but the service table is missing characteristics every
    # device of the family has, even after rediscovering it. Recovered the
    # same way as NO_READS; kept apart so the log says which one it was.
    STALE_GATT = "stale_gatt"
    WRITE_FAILED = "write_failed"


class DeviceConnectionError(Exception):
    """Raised when the device cannot be reached."""

    def __init__(self, message: str, kind: ConnectionFailure) -> None:
        """Record what kind of failure this was.

        ``kind`` is deliberately required rather than defaulted: guessing it is
        the exact bug this class exists to prevent.
        """
        super().__init__(message)
        self.kind = kind


class SettingNotConfirmedError(Exception):
    """Raised when the device took a settings write but never showed it.

    Not a ``DeviceConnectionError``: the write was sent and acknowledged.
    """


class ConnectNotWantedError(DeviceConnectionError):
    """Raised instead of opening a link that is no longer wanted.

    Not a fault: auto-connect was turned off while a poll waited for the
    lock, so the poll found no link and must not open a new one.
    """

    def __init__(self, address: str) -> None:
        """Say which device was left alone."""
        super().__init__(
            f"{address} is not connected and a new link is not wanted",
            ConnectionFailure.CONNECT_FAILED,
        )


@dataclass
class DeviceState:
    """What every family reports. Each family's state adds its own fields."""

    current_temperature: float | None = None
    target_temperature: float | None = None
    heater_on: bool = False
    # Only the Volcano has an air pump; the portables leave this False.
    fan_on: bool = False
    connected: bool = False
    serial_number: str | None = None
    firmware_version: str | None = None
    model: str | None = None
    # Signal strength of the last advertisement, and the adapter or proxy the
    # current link goes through.
    rssi: int | None = None
    connected_via: str | None = None
    raw: dict[str, str | None] = field(default_factory=dict)

    @property
    def target_reached(self) -> bool | None:
        """Return the device's own "at temperature" signal, None if unknown."""
        return None

    @property
    def fault_known(self) -> bool:
        """Return whether the fault flags have been read at all."""
        return False

    @property
    def any_fault(self) -> bool:
        """Return whether the device reports any fault."""
        return False

    @property
    def last_fault(self) -> int | None:
        """Return the newest logged fault code, where the device logs them."""
        return None

    @property
    def heat_or_air_reported_on(self) -> bool:
        """Return whether the device's own registers say it is still running.

        Used to confirm an "off" before letting go of the link, so it has to
        come from the device rather than from the optimistic state.
        """
        return self.heater_on or self.fan_on


# How far a new reading of the countdown may move the switch-off time before it
# counts as a new time. Readings are whole seconds and take a moment to arrive.
AUTO_OFF_JITTER = timedelta(seconds=5)


@dataclass
class PortableState(DeviceState):
    """What the battery devices report on top of that."""

    boost_offset: float | None = None
    battery: int | None = None
    # Seconds until the device switches its heater off by itself.
    auto_off_countdown: int | None = None
    # The same as a time, which stays put while the countdown runs.
    auto_off_deadline: datetime | None = None

    @property
    def auto_off_at(self) -> datetime | None:
        """Return when the device will switch its heater off, while it is on."""
        return self.auto_off_deadline if self.heater_on else None

    def note_auto_off(self) -> None:
        """Work out the switch-off time from a countdown that was just read."""
        if not self.heater_on or not self.auto_off_countdown:
            self.auto_off_deadline = None
            return
        deadline = datetime.now(UTC) + timedelta(seconds=self.auto_off_countdown)
        if (
            self.auto_off_deadline is None
            or abs(deadline - self.auto_off_deadline) > AUTO_OFF_JITTER
        ):
            self.auto_off_deadline = deadline


def _ble_device_source(ble_device: BLEDevice) -> str | None:
    """Return the adapter or proxy a BLEDevice was heard through.

    Home Assistant's Bluetooth stack records it as ``details["source"]`` for
    local adapters and ESPHome proxies alike; anything else has no source.
    """
    details = ble_device.details
    source = details.get("source") if isinstance(details, dict) else None
    return source if isinstance(source, str) else None


def _bit(value: int | None, mask: int) -> bool | None:
    """Return whether ``mask`` is set in ``value``, None if it is unknown."""
    return None if value is None else bool(value & mask)


# The sizes values come in, in bytes.
WORD = 2
DOUBLE_WORD = 4
# A firmware version sent as numbers: major, minor and patch, one byte each.
PACKED_VERSION = 3


def _decode_int(raw: bytes | None, *, signed: bool = False) -> int | None:
    """Decode a little-endian integer of whatever width the device sent."""
    if not raw:
        return None
    width = next((size for size in (DOUBLE_WORD, WORD) if len(raw) >= size), 1)
    return int.from_bytes(raw[:width], "little", signed=signed)


def _decode_string(raw: bytes | None) -> str | None:
    """Decode a text characteristic, tolerating padding and bad bytes."""
    if not raw:
        return None
    text = raw.decode("utf-8", errors="replace").replace("\x00", "").strip()
    return text or None


def _clamp_boost(offset: float, ceiling: float = MAX_BOOST) -> int:
    """Return a boost offset as the whole degree the device stores, in range.

    Rounded, not truncated: Home Assistant converts a delta set in °F to a
    fractional °C, and 19 °F (10.56 °C) is 11 °C, not 10.
    """
    return round(max(MIN_BOOST, min(MAX_BOOST, ceiling, offset)))


def _decode_firmware(raw: bytes | None) -> str | None:
    """Decode a firmware version, which may be text or packed bytes."""
    if not raw:
        return None
    text = _decode_string(raw)
    if text and (text.startswith("V") or "." in text):
        return text
    if len(raw) >= PACKED_VERSION:
        return f"V{raw[0]:02d}.{raw[1]:02d}.{raw[2]}"
    return f"V{raw.hex()}"


def _serves(client: BleakClientWithServiceCache, uuid: str) -> bool:
    """Return whether the client's service table has a characteristic."""
    try:
        return client.services.get_characteristic(uuid) is not None
    except BleakError:
        # Service discovery never completed: nothing is resolvable.
        return False


def _acknowledges(client: BleakClientWithServiceCache, uuid: str) -> bool:
    """Return whether to ask the device to acknowledge a write.

    Always, unless the characteristic says it only takes writes without one,
    where asking would make the write fail. Anything less clear is asked: some
    devices list their properties wrong.
    """
    char = client.services.get_characteristic(uuid)
    return (
        char is None
        or "write" in char.properties
        or "write-without-response" not in char.properties
    )


def _missing_characteristics(
    client: BleakClientWithServiceCache, required: frozenset[str]
) -> list[str]:
    """Return the required characteristics the client's service table lacks."""
    return sorted(uuid for uuid in required if not _serves(client, uuid))


def _is_characteristic_not_found(err: BaseException | None) -> bool:
    """Return whether bleak failed because the service table lacks the UUID.

    Matched on the text too: an ESPHome proxy reports it as a plain BleakError.
    """
    return isinstance(err, BleakCharacteristicNotFoundError) or (
        isinstance(err, BleakError) and "not found" in str(err).lower()
    )


class StorzBickelDevice:
    """The link to one Storz & Bickel device; a family subclass decodes it."""

    # Every device of the family has these. A link whose service table lacks
    # any of them resolved GATT only partly, which no amount of reconnecting
    # with the same cache fixes.
    required_characteristics: ClassVar[frozenset[str]] = frozenset()
    # Characteristics subscribed to on every new link.
    notify_characteristics: ClassVar[tuple[str, ...]] = ()
    # Polling cadence while the device is working, and while it is idle.
    active_interval: ClassVar[timedelta] = ACTIVE_INTERVAL
    idle_interval: ClassVar[timedelta] = IDLE_INTERVAL
    # Portable devices switch Bluetooth off when idle. For them "not visible"
    # is the normal state, not something to raise a repair about.
    sleeps: ClassVar[bool] = False
    # Whether the device says how hot it is, rather than only when it is ready.
    reports_temperature: ClassVar[bool] = True
    # The highest target the device accepts, in degrees Celsius.
    max_temp: ClassVar[int] = MAX_TEMP

    def __init__(self, address: str, state: DeviceState) -> None:
        """Initialize the link for ``address``."""
        self.address = address
        self._ble_device: BLEDevice | None = None
        self._client: BleakClientWithServiceCache | None = None
        self._lock = asyncio.Lock()
        self._state = state
        self._callbacks: list[Callable[[DeviceState], None]] = []
        self._static_info_read = False
        # The characteristics whose notifications the current link delivers.
        self._subscribed: set[str] = set()
        self._last_read_error: str | None = None
        # Writes per setting (characteristic, bit), so a check can tell that a
        # newer command has replaced the one it is checking.
        self._setting_writes: dict[tuple[str, int], int] = {}
        # Characteristics read on each poll only because an enabled entity
        # shows them; the entity adds and removes its own.
        self.wanted_reads: set[str] = set()
        # How often the link has been torn down and rebuilt, and how many of
        # those also cleared the adapter's cache. Shown on the link-health
        # sensor so the self-healing can be seen working.
        self.link_resets = 0
        self.adapter_cache_resets = 0
        # Asked under the lock, right before a new link is opened. Whether one
        # is wanted can change while a poll waits for the lock: turning
        # auto-connect off drops the link first, and a poll that then found
        # no link reconnected and held it from the phone app.
        self.may_connect: Callable[[], bool] = lambda: True

    def _clamp_target(self, celsius: float) -> int:
        """Return a target as the whole degree the device stores, in range.

        Rounded, not truncated: a target set in °F arrives as a fractional
        °C, and 379 °F (192.78 °C) is 193 °C, not 192.
        """
        return round(max(MIN_TEMP, min(self.max_temp, celsius)))

    # -- what a family provides --------------------------------------------

    async def async_update(self) -> DeviceState:
        """Refresh and return the device state."""
        raise NotImplementedError

    def _handle_notification(self, uuid: str, data: bytes) -> None:
        """Apply a notification from ``uuid``."""

    # Commands more than one family has. A family without one never offers
    # the entity that would call it.

    async def async_turn_heater_on(self) -> None:
        """Turn the heater on."""
        raise NotImplementedError

    async def async_turn_heater_off(self) -> None:
        """Turn the heater off."""
        raise NotImplementedError

    async def async_turn_everything_off(self) -> None:
        """Turn off whatever is running, before letting go of the link."""
        if self._state.heater_on:
            await self.async_turn_heater_off()

    async def async_set_target_temperature(self, celsius: float) -> None:
        """Set the target temperature."""
        raise NotImplementedError

    async def async_turn_fan_on(self) -> None:
        """Turn the air pump on."""
        raise NotImplementedError

    async def async_turn_fan_off(self) -> None:
        """Turn the air pump off."""
        raise NotImplementedError

    async def async_set_brightness(self, level: int) -> None:
        """Set the display or LED brightness, on the family's own scale."""
        raise NotImplementedError

    async def async_set_vibration(self, enabled: bool) -> None:
        """Turn vibration on or off."""
        raise NotImplementedError

    async def async_set_display_fahrenheit(self, enabled: bool) -> None:
        """Show Fahrenheit or Celsius on the device."""
        raise NotImplementedError

    # -- plumbing ----------------------------------------------------------

    @property
    def state(self) -> DeviceState:
        """Return the last known state, as the family's own dataclass."""
        return self._state

    @property
    def connected(self) -> bool:
        """Return whether a live GATT connection exists."""
        return self._client is not None and self._client.is_connected

    def set_ble_device(self, ble_device: BLEDevice | None) -> None:
        """Update the BLEDevice, so reconnects use the closest adapter/proxy.

        ``None`` means no adapter or proxy can currently hear the device, and
        must be recorded rather than ignored: holding on to the last known
        BLEDevice sends every later poll into a full connection attempt for a
        device that is unplugged, which is both slow and pointless.
        """
        self._ble_device = ble_device

    def register_callback(
        self, callback: Callable[[DeviceState], None]
    ) -> Callable[[], None]:
        """Register a listener for pushed state updates."""
        self._callbacks.append(callback)

        def _unregister() -> None:
            if callback in self._callbacks:
                self._callbacks.remove(callback)

        return _unregister

    def _notify_listeners(self) -> None:
        # A copy: a listener may unregister itself while being told.
        for callback in tuple(self._callbacks):
            callback(self._state)

    def _handle_disconnect(self, client: BleakClientWithServiceCache) -> None:
        """Handle the device dropping the link."""
        if self._client is not None and client is not self._client:
            # A client that was already replaced. Its disconnect can be
            # reported after the new link is up, and acting on it would forget
            # a client that is still connected -- which then holds the
            # device's only connection with nothing left to close it.
            _LOGGER.debug("%s: a replaced link reported its disconnect", self.address)
            return
        _LOGGER.debug("%s: disconnected", self.address)
        self._client = None
        # Serial number and firmware are read once per connection, so a new link
        # has to read them again -- the device may have been swapped.
        self._forget_link_info()
        self._state.connected = False
        self._state.connected_via = None
        self._notify_listeners()

    def _forget_link_info(self) -> None:
        """Make the next link subscribe and read the device's details again.

        Called wherever a link ends. A family that keeps its own schedule for
        those reads resets it here too, so the first poll on a new link reads
        them rather than whenever the schedule next falls due.
        """
        self._subscribed.clear()
        self._static_info_read = False

    # -- connection --------------------------------------------------------

    @asynccontextmanager
    async def _link(self) -> AsyncGenerator[None]:
        """Hold the lock with a live link, connecting first if there is none."""
        async with self._lock:
            await self._ensure_client()
            yield

    def _require_client(self) -> BleakClientWithServiceCache:
        """Return the live client, without ever connecting.

        A link that has gone was dropped by the device a moment ago, almost
        always because it was unplugged or went out of range.
        """
        if (client := self._client) is None or not client.is_connected:
            raise DeviceConnectionError(
                f"{self.address} dropped the connection",
                ConnectionFailure.NOT_VISIBLE,
            )
        return client

    async def _ensure_client(self) -> BleakClientWithServiceCache:
        """Return a live client, connecting if needed. Assumes the lock is held."""
        if self._client is not None and self._client.is_connected:
            return self._client

        if not self.may_connect():
            raise ConnectNotWantedError(self.address)

        if (ble_device := self._ble_device) is None:
            raise DeviceConnectionError(
                f"{self.address} is not currently visible to any Bluetooth adapter",
                ConnectionFailure.NOT_VISIBLE,
            )

        _LOGGER.debug("%s: connecting via %s", self.address, ble_device)
        client = await self._async_establish(ble_device, use_services_cache=True)

        # A partly resolved service table is not fixed by reconnecting with the
        # same cache -- the 2026-10-06 outage survived a drop and reconnect and
        # only cleared on a reload. Rediscover once before giving up on it.
        required = self.required_characteristics
        if missing := _missing_characteristics(client, required):
            _LOGGER.debug(
                "%s: service table lacks %s, rediscovering", self.address, missing
            )
            await self._async_drop_client(client)
            client = await self._async_establish(ble_device, use_services_cache=False)
            if missing := _missing_characteristics(client, required):
                await self._async_drop_client(client)
                await clear_adapter_cache(self.address)
                raise DeviceConnectionError(
                    f"{self.address} connected but its service table lacks"
                    f" {', '.join(missing)}",
                    ConnectionFailure.STALE_GATT,
                )

        self._client = client
        self._state.connected = True
        self._state.connected_via = _ble_device_source(ble_device)

        await self._async_subscribe(client)
        return client

    async def _async_subscribe(self, client: BleakClientWithServiceCache) -> None:
        """Subscribe to each notification the device serves.

        Each on its own: one failing says nothing about the others.
        Notifications are an optimization where a family also polls; a family
        that cannot work without them fails its first read.
        """
        for uuid in self.notify_characteristics:
            if not client.is_connected:
                return
            if not _serves(client, uuid):
                continue
            try:
                await client.start_notify(uuid, self._notification_callback(uuid))
            except (BleakError, TimeoutError) as err:
                _LOGGER.debug(
                    "%s: could not subscribe to %s: %s", self.address, uuid, err
                )
            else:
                self._subscribed.add(uuid)

    def _notification_callback(self, uuid: str) -> Callable[[Any, bytearray], None]:
        """Return the bleak callback that routes ``uuid``'s notifications."""

        def _callback(_sender: Any, data: bytearray) -> None:
            self._handle_notification(uuid, bytes(data))

        return _callback

    async def _async_establish(
        self, ble_device: BLEDevice, *, use_services_cache: bool
    ) -> BleakClientWithServiceCache:
        """Open a link, or say whether the device is gone or turned us away."""
        try:
            return await establish_connection(
                BleakClientWithServiceCache,
                ble_device,
                self.address,
                self._handle_disconnect,
                use_services_cache=use_services_cache,
                max_attempts=CONNECT_ATTEMPTS,
                # Prefer whatever advertisement arrived most recently, falling
                # back to the one we started with so retries always have a
                # device to work from.
                ble_device_callback=lambda: self._ble_device or ble_device,
            )
        except (BleakError, TimeoutError) as err:
            # It can go away between being looked up and being connected to.
            # The connector also reports an attempt that timed out as "not
            # found", and that is what a phone app holding the link looks
            # like, so a timeout still counts as being turned away.
            gone = isinstance(err, BleakNotFoundError) and not isinstance(
                err.__cause__, TimeoutError
            )
            raise DeviceConnectionError(
                f"Could not connect: {err}",
                ConnectionFailure.NOT_VISIBLE
                if gone
                else ConnectionFailure.CONNECT_FAILED,
            ) from err

    async def _async_drop_client(self, client: BleakClientWithServiceCache) -> None:
        """Clear a client's cached service table and disconnect it."""
        try:
            # Clears the cached service table this client resolved against,
            # local adapter or proxy, so the reconnect rediscovers GATT.
            await client.clear_cache()
        except (BleakError, TimeoutError, EOFError) as err:
            _LOGGER.debug("%s: clearing the cache failed: %s", self.address, err)
        finally:
            # Whatever happened to the clear, cancellation included: nothing
            # refers to this client anymore, so a disconnect skipped here
            # leaves it holding the device's only connection for good.
            try:
                await client.disconnect()
            except (BleakError, TimeoutError, EOFError) as err:
                _LOGGER.debug("%s: disconnect failed: %s", self.address, err)

    def gatt_table(self) -> dict[str, dict[str, list[str]]]:
        """Return what the device serves: service, characteristic, properties.

        From the table found when connecting, so it costs no traffic. Empty
        while there is no link.
        """
        if (client := self._client) is None or not client.is_connected:
            return {}
        try:
            return {
                service.uuid: {
                    char.uuid: sorted(char.properties)
                    for char in service.characteristics
                }
                for service in client.services
            }
        except BleakError:
            return {}

    async def async_read_extended_diagnostics(self) -> dict[str, int | None]:
        """Read values worth having in a diagnostics download only."""
        return {}

    async def async_connect(self) -> None:
        """Connect to the device, raising DeviceConnectionError on failure."""
        async with self._link():
            pass

    async def _async_reset_link(self, *, reset_adapter_cache: bool) -> None:
        """Throw the link away so the next attempt rebuilds it from scratch.

        Assumes the lock is held, which is why it cannot simply call
        ``async_disconnect`` -- that acquires the same non-reentrant lock and
        would deadlock the poll it is being called from.

        Without this, a client that bleak still considers connected but that
        answers no reads was handed straight back by ``_ensure_client`` on every
        later poll, so the integration could not recover on its own and needed
        the config entry reloading by hand.
        """
        client = self._client
        self._client = None
        # A new link has to read these again; they are only valid per-connection.
        self._forget_link_info()
        self._state.connected = False
        self._state.connected_via = None
        self.link_resets += 1

        if client is not None:
            await self._async_drop_client(client)

        if reset_adapter_cache:
            self.adapter_cache_resets += 1
            # Swallows its own errors and returns False off a local BlueZ
            # adapter, where the client-level clear above is the one that counts.
            cleared = await clear_adapter_cache(self.address)
            _LOGGER.debug("%s: adapter cache cleared: %s", self.address, cleared)

    async def async_disconnect(self) -> None:
        """Disconnect from the device."""
        async with self._lock:
            client = self._client
            self._client = None
            if client is None:
                return
            subscribed = tuple(self._subscribed)
            # Set here rather than left to the disconnect callback, which a
            # link that is already gone may never deliver. The next link
            # reads the device's details again.
            self._forget_link_info()
            self._state.connected = False
            self._state.connected_via = None
            for uuid in subscribed:
                try:
                    await client.stop_notify(uuid)
                except (BleakError, TimeoutError, EOFError) as err:
                    _LOGGER.debug("%s: stop_notify failed: %s", self.address, err)
            try:
                await client.disconnect()
            except (BleakError, TimeoutError, EOFError) as err:
                _LOGGER.debug("%s: disconnect failed: %s", self.address, err)

    # -- settings bits -----------------------------------------------------

    async def _async_change_setting(
        self, uuid: str, mask: int, set_: bool, write: Callable[[], Awaitable[None]]
    ) -> None:
        """Change one settings bit with ``write``, then read it back to confirm.

        A device can acknowledge a write and still ignore it, so the command
        only succeeds once the register shows the bit. The first read shares
        the lock with the write; the lock is not held across the waits, so
        other commands are not queued behind them. That also lets a newer
        command for the same bit in, and then its own check is the one that
        counts.
        """
        key = (uuid, mask)
        async with self._link():
            await write()
            number = self._setting_writes.get(key, 0) + 1
            self._setting_writes[key] = number
            if await self._setting_applied(uuid, mask, set_):
                return
        for _ in range(SETTING_READS - 1):
            await asyncio.sleep(SETTING_RETRY_DELAY)
            if self._setting_writes[key] != number:
                return
            try:
                async with self._link():
                    if await self._setting_applied(uuid, mask, set_):
                        return
            except DeviceConnectionError as err:
                _LOGGER.debug("%s: could not check %s: %s", self.address, uuid, err)
        raise SettingNotConfirmedError(
            f"{self.address} did not confirm 0x{mask:04x} in {uuid}"
        )

    async def _setting_applied(self, uuid: str, mask: int, set_: bool) -> bool:
        """Read a settings register and return whether the bit is as asked.

        Assumes the lock is held. A read that fails confirms nothing, and
        leaves the last known value in place.
        """
        try:
            raw = await self._read(uuid)
        except DeviceConnectionError as err:
            _LOGGER.debug("%s: could not check %s: %s", self.address, uuid, err)
            return False
        if raw is None or len(raw) < WORD:
            return False
        self._apply_setting(uuid, raw)
        return bool(int.from_bytes(raw[:WORD], "little") & mask) == set_

    def _apply_setting(self, uuid: str, raw: bytes) -> None:
        """Store a settings register that was read back."""
        raise NotImplementedError

    # -- GATT primitives (lock must already be held) -----------------------

    async def _read(self, uuid: str) -> bytes | None:
        """Read a characteristic, returning None if it is unavailable.

        An optional one the device does not serve is never asked for: that
        is a failed read on every poll, a timeout over a proxy, and an error
        that hides the one worth reporting.
        """
        client = self._require_client()
        if uuid not in self.required_characteristics and not _serves(client, uuid):
            return None
        try:
            return bytes(await client.read_gatt_char(uuid))
        except (BleakError, TimeoutError) as err:
            # Kept so a link that answers nothing can report why: a stale
            # service table (bleak says the characteristic was not found) and
            # a device that has stopped responding (a timeout) look the same
            # otherwise.
            self._last_read_error = f"{uuid}: {err}"
            _LOGGER.debug("%s: read %s failed: %s", self.address, uuid, err)
            return None

    def _offers(self, uuid: str) -> bool:
        """Return whether the current link serves a characteristic."""
        return self._client is not None and _serves(self._client, uuid)

    async def _write(self, uuid: str, data: bytes) -> None:
        """Write a characteristic, rebuilding a link that has lost it once.

        A required characteristic going missing means the service table is
        stale, not that the device lacks it, so the link is rebuilt and the
        write tried again rather than failing the button press. Optional ones
        really are absent on some firmware and fail straight through to their
        caller's fallback.
        """
        try:
            await self._write_once(uuid, data)
        except DeviceConnectionError as err:
            if uuid not in self.required_characteristics or not (
                _is_characteristic_not_found(err.__cause__)
            ):
                raise
            _LOGGER.debug("%s: %s, rebuilding the link", self.address, err)
            await self._async_reset_link(reset_adapter_cache=True)
            await self._ensure_client()
            await self._write_once(uuid, data)

    async def _write_once(self, uuid: str, data: bytes) -> None:
        """Write a characteristic on the current link."""
        client = self._require_client()
        try:
            await client.write_gatt_char(
                uuid, data, response=_acknowledges(client, uuid)
            )
        except (BleakError, TimeoutError) as err:
            raise DeviceConnectionError(
                f"Write to {uuid} failed: {err}", ConnectionFailure.WRITE_FAILED
            ) from err
