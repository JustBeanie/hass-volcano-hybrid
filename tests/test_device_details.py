"""Tests for what the device layer added in 4.1: off confirmation and details."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine, Generator
from typing import Any
from unittest.mock import AsyncMock, patch

from bleak.backends.device import BLEDevice
from bleak.exc import BleakError
import pytest

from custom_components.storzandbickel_ble.ble_device import (
    DeviceConnectionError,
    _ble_device_source,
)
from custom_components.storzandbickel_ble.volcano import (
    CHAR_AUTO_OFF_SETTING,
    CHAR_CURRENT_TEMP,
    CHAR_FAN_OFF,
    CHAR_FAN_ON,
    CHAR_HEAT_OFF,
    CHAR_HEAT_ON,
    CHAR_MAINS_VOLTAGE,
    CHAR_MODEL,
    CHAR_STATUS_REGISTER,
    CHAR_TARGET_TEMP,
    MASK_FAN,
    MASK_HEATER,
    MASK_TARGET_REACHED,
    VolcanoHybrid,
    VolcanoState,
)

from .conftest import ADDRESS, FakeBleakClient, make_ble_device


def _device() -> VolcanoHybrid:
    """Return a client pointed at the test device."""
    device = VolcanoHybrid(ADDRESS)
    device.set_ble_device(make_ble_device())
    return device


async def test_an_off_that_does_not_take_is_sent_again(
    fake_client: FakeBleakClient, mock_establish_connection: AsyncMock
) -> None:
    """An off the device ignores is re-sent once."""
    fake_client.reads[CHAR_STATUS_REGISTER] = MASK_HEATER.to_bytes(2, "little")
    real_write = fake_client.write_gatt_char

    async def _drop_heat_off(uuid: str, data: bytes, response: bool = True) -> None:
        """Record a heater-off but leave the heater bit set."""
        if uuid == CHAR_HEAT_OFF:
            fake_client.writes.append((uuid, bytes(data)))
            return
        await real_write(uuid, data, response)

    fake_client.write_gatt_char = _drop_heat_off  # type: ignore[method-assign]

    await _device().async_turn_heater_off()

    assert [uuid for uuid, _ in fake_client.writes].count(CHAR_HEAT_OFF) == 2


async def test_an_off_that_took_is_not_repeated(
    fake_client: FakeBleakClient, mock_establish_connection: AsyncMock
) -> None:
    """Once the register shows the fan off, nothing more is written."""
    fake_client.reads[CHAR_STATUS_REGISTER] = MASK_FAN.to_bytes(2, "little")

    await _device().async_turn_fan_off()

    assert [uuid for uuid, _ in fake_client.writes] == [CHAR_FAN_OFF]


@pytest.fixture
def confirm_wait() -> Generator[tuple[asyncio.Event, asyncio.Event]]:
    """Hold an off command in its wait: (it has got there, let it go on)."""
    waiting, release = asyncio.Event(), asyncio.Event()

    async def _sleep(_delay: float) -> None:
        waiting.set()
        await release.wait()

    with patch("custom_components.storzandbickel_ble.volcano.asyncio.sleep", _sleep):
        yield waiting, release


type Command = Callable[[VolcanoHybrid], Coroutine[Any, Any, None]]


@pytest.mark.parametrize(
    ("turn_off", "turn_on", "mask", "off_uuid", "on_uuid"),
    [
        (
            VolcanoHybrid.async_turn_heater_off,
            VolcanoHybrid.async_turn_heater_on,
            MASK_HEATER,
            CHAR_HEAT_OFF,
            CHAR_HEAT_ON,
        ),
        (
            VolcanoHybrid.async_turn_fan_off,
            VolcanoHybrid.async_turn_fan_on,
            MASK_FAN,
            CHAR_FAN_OFF,
            CHAR_FAN_ON,
        ),
    ],
    ids=["heater", "fan"],
)
async def test_an_on_during_the_confirmation_is_kept(
    fake_client: FakeBleakClient,
    mock_establish_connection: AsyncMock,
    confirm_wait: tuple[asyncio.Event, asyncio.Event],
    turn_off: Command,
    turn_on: Command,
    mask: int,
    off_uuid: str,
    on_uuid: str,
) -> None:
    """Switched back on while an off is being checked, it stays on."""
    waiting, release = confirm_wait
    device = _device()

    async with asyncio.timeout(5), asyncio.TaskGroup() as group:
        group.create_task(turn_off(device))
        await waiting.wait()
        await turn_on(device)
        release.set()

    assert [uuid for uuid, _ in fake_client.writes] == [off_uuid, on_uuid]
    assert int.from_bytes(fake_client.reads[CHAR_STATUS_REGISTER], "little") & mask


async def test_the_other_output_does_not_stop_a_resend(
    fake_client: FakeBleakClient,
    mock_establish_connection: AsyncMock,
    confirm_wait: tuple[asyncio.Event, asyncio.Event],
) -> None:
    """A fan command, or a heater-on that failed, leaves a lost off to resend."""
    waiting, release = confirm_wait
    device = _device()
    real_write = fake_client.write_gatt_char

    async def _write(uuid: str, data: bytes, response: bool = True) -> None:
        """Lose the heater-off, and refuse the heater-on."""
        if uuid == CHAR_HEAT_ON:
            raise BleakError("nope")
        await real_write(uuid, data, response)
        if uuid == CHAR_HEAT_OFF:
            fake_client.reads[CHAR_STATUS_REGISTER] = MASK_HEATER.to_bytes(2, "little")

    fake_client.write_gatt_char = _write  # type: ignore[method-assign]

    async with asyncio.timeout(5), asyncio.TaskGroup() as group:
        group.create_task(device.async_turn_heater_off())
        await waiting.wait()
        await device.async_turn_fan_on()
        with pytest.raises(DeviceConnectionError):
            await device.async_turn_heater_on()
        release.set()

    assert [uuid for uuid, _ in fake_client.writes] == [
        CHAR_HEAT_OFF,
        CHAR_FAN_ON,
        CHAR_HEAT_OFF,
    ]


async def test_an_off_is_published_before_it_is_checked(
    fake_client: FakeBleakClient,
    mock_establish_connection: AsyncMock,
    confirm_wait: tuple[asyncio.Event, asyncio.Event],
) -> None:
    """Listeners hear "off" straight away, and the check updates the register."""
    waiting, release = confirm_wait
    fake_client.reads[CHAR_STATUS_REGISTER] = MASK_HEATER.to_bytes(2, "little")
    device = _device()
    await device.async_update()
    heard: list[tuple[bool, int | None]] = []
    device.register_callback(
        lambda state: heard.append((state.heater_on, device.state.status1))
    )

    task = asyncio.create_task(device.async_turn_heater_off())
    await waiting.wait()
    assert heard == [(False, MASK_HEATER)]
    release.set()
    await task

    assert heard[-1] == (False, 0)


async def test_everything_off_resends_only_what_is_still_on(
    fake_client: FakeBleakClient, mock_establish_connection: AsyncMock
) -> None:
    """One status read checks both."""
    both = MASK_HEATER | MASK_FAN
    fake_client.reads[CHAR_STATUS_REGISTER] = both.to_bytes(2, "little")
    device = _device()
    await device.async_update()
    real_write = fake_client.write_gatt_char

    async def _lose_fan_off(uuid: str, data: bytes, response: bool = True) -> None:
        if uuid == CHAR_FAN_OFF:
            fake_client.writes.append((uuid, bytes(data)))
            return
        await real_write(uuid, data, response)

    fake_client.write_gatt_char = _lose_fan_off  # type: ignore[method-assign]

    await device.async_turn_everything_off()

    assert [uuid for uuid, _ in fake_client.writes] == [
        CHAR_HEAT_OFF,
        CHAR_FAN_OFF,
        CHAR_FAN_OFF,
    ]


async def test_model_and_mains_are_read(
    fake_client: FakeBleakClient, mock_establish_connection: AsyncMock
) -> None:
    """The device's own model class and mains rating are read once per link."""
    fake_client.reads[CHAR_MODEL] = b"HYBRID"
    fake_client.reads[CHAR_MAINS_VOLTAGE] = b"230VAC"

    state = await _device().async_update()

    assert state.model == "HYBRID"
    assert state.mains_voltage == "230VAC"


async def test_the_link_records_its_adapter(
    fake_client: FakeBleakClient, mock_establish_connection: AsyncMock
) -> None:
    """The proxy a link goes through is shown, and forgotten when it drops."""
    device = VolcanoHybrid(ADDRESS)
    device.set_ble_device(BLEDevice(ADDRESS, "S&B VOLCANO H", {"source": "proxy-1"}))

    await device.async_connect()
    assert device.state.connected_via == "proxy-1"

    await device.async_disconnect()
    assert device.state.connected_via is None


def test_a_device_without_a_source_has_no_adapter() -> None:
    """Anything that is not Home Assistant's stack names no adapter."""
    assert _ble_device_source(BLEDevice(ADDRESS, None, None)) is None
    assert _ble_device_source(BLEDevice(ADDRESS, None, {"source": 7})) is None


def test_target_reached_needs_the_bit_and_the_temperature() -> None:
    """The device sets its bit halfway up, so the bit alone is not enough."""
    state = VolcanoState(target_temperature=192.0, current_temperature=20.0)
    assert state.target_reached is None

    def _reached(status1: int, current: float | None) -> bool | None:
        state.status1, state.current_temperature = status1, current
        state.note_target()
        return state.target_reached

    heating = MASK_HEATER
    signaled = MASK_HEATER | MASK_TARGET_REACHED
    assert _reached(heating, 125.0) is False
    # As on a real heat-up to 192 C, which set the bit at 127 C.
    assert _reached(signaled, 127.0) is False
    assert _reached(signaled, None) is False
    assert _reached(signaled, 190.0) is False
    assert _reached(signaled, 191.0) is True
    # A draw cools the block; the device keeps its bit, and so does this.
    assert _reached(signaled, 185.0) is True
    assert _reached(signaled, None) is True
    # The bit clearing starts it over.
    assert _reached(heating, 185.0) is False
    assert _reached(signaled, 186.0) is False


async def test_a_lost_link_forgets_the_target_was_reached(
    fake_client: FakeBleakClient, mock_establish_connection: AsyncMock
) -> None:
    """The block may have cooled down and started again while out of range."""
    device = _device()
    fake_client.reads[CHAR_STATUS_REGISTER] = (
        MASK_HEATER | MASK_TARGET_REACHED
    ).to_bytes(4, "little")
    fake_client.reads[CHAR_CURRENT_TEMP] = fake_client.reads[CHAR_TARGET_TEMP]
    await device.async_update()
    assert device.state.target_reached is True

    device._forget_link_info()

    assert device.state.target_reached is False


async def test_an_auto_off_below_the_offered_floor_is_still_shown(
    fake_client: FakeBleakClient, mock_establish_connection: AsyncMock
) -> None:
    """Set to 5 minutes elsewhere, the device's own value is reported."""
    fake_client.reads[CHAR_AUTO_OFF_SETTING] = (300).to_bytes(2, "little")

    state = await _device().async_update()

    assert state.auto_off_minutes == 5
