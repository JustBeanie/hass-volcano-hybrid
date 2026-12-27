"""Tests for the shared Bluetooth link: who connects, and what is subscribed."""

from __future__ import annotations

import asyncio
import logging
from unittest.mock import AsyncMock, MagicMock, PropertyMock, patch

from bleak.exc import BleakError
from bleak_retry_connector import BleakNotFoundError
from homeassistant.components.bluetooth import BluetoothChange
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.storzandbickel_ble.ble_device import (
    ConnectionFailure,
    DeviceConnectionError,
    SettingNotConfirmedError,
)
from custom_components.storzandbickel_ble.crafty import CraftyDevice
from custom_components.storzandbickel_ble.volcano import (
    CHAR_CURRENT_TEMP,
    CHAR_REGISTER5,
    CHAR_TARGET_TEMP,
    VolcanoHybrid,
)

from .conftest import ADDRESS, FakeBleakClient, make_ble_device, make_service_info


def _device() -> VolcanoHybrid:
    device = VolcanoHybrid(ADDRESS)
    device.set_ble_device(make_ble_device())
    return device


# -- a link that goes away ---------------------------------------------------


async def test_a_link_dropped_mid_poll_is_not_reopened(
    mock_establish_connection: AsyncMock, fake_client: FakeBleakClient
) -> None:
    """The poll fails; reconnecting under the lock would hold up every command."""
    device = _device()
    await device.async_update()
    connects = mock_establish_connection.call_count
    reads: list[str] = []
    real_read = fake_client.read_gatt_char

    async def _drop_after_the_first(uuid: str) -> bytes:
        reads.append(uuid)
        value = await real_read(uuid)
        fake_client.is_connected = False
        device._handle_disconnect(fake_client)  # type: ignore[arg-type]
        return value

    with (
        patch.object(fake_client, "read_gatt_char", _drop_after_the_first),
        pytest.raises(DeviceConnectionError) as err,
    ):
        await device.async_update()

    assert err.value.kind is ConnectionFailure.NOT_VISIBLE
    assert reads == [CHAR_CURRENT_TEMP]
    assert mock_establish_connection.call_count == connects
    assert device.state.connected is False


async def test_a_command_still_connects_on_demand(
    mock_establish_connection: AsyncMock, fake_client: FakeBleakClient
) -> None:
    """With no link up, a command opens one."""
    device = _device()

    await device.async_set_target_temperature(190)

    assert [uuid for uuid, _ in fake_client.writes] == [CHAR_TARGET_TEMP]


async def test_a_setting_that_cannot_be_checked_again_is_not_confirmed(
    mock_establish_connection: AsyncMock, fake_client: FakeBleakClient
) -> None:
    """The write went out, so losing the link for good is not a lost command."""
    device = _device()
    await device.async_update()

    async def _write_then_vanish(*_args: object, **_kwargs: object) -> None:
        fake_client.is_connected = False
        device.set_ble_device(None)

    with (
        patch.object(fake_client, "write_gatt_char", _write_then_vanish),
        pytest.raises(SettingNotConfirmedError),
    ):
        await device.async_set_vibration(False)


# -- a device that goes away while connecting --------------------------------


async def test_a_device_gone_mid_connect_is_quiet(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    mock_establish_connection: AsyncMock,
    fake_client: FakeBleakClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Not found is out of range: no refusal counted, nothing above INFO."""
    coordinator = loaded_entry.runtime_data
    coordinator.device._handle_disconnect(fake_client)
    mock_establish_connection.side_effect = BleakNotFoundError("gone")
    caplog.clear()

    await coordinator.async_refresh()

    assert coordinator.health_state == "not_visible"
    assert coordinator.last_update_success is False
    assert coordinator.consecutive_refusals == 0
    ours = [r for r in caplog.records if "storzandbickel_ble" in r.name]
    assert max(r.levelno for r in ours) == logging.INFO


async def test_a_connect_that_times_out_is_still_a_refusal(
    mock_establish_connection: AsyncMock,
) -> None:
    """The connector calls a timeout "not found" too.

    A phone app holding the link looks exactly like that, and the repair that
    says so depends on it being counted.
    """
    err = BleakNotFoundError("Failed to connect after 2 attempt(s)")
    err.__cause__ = TimeoutError()
    mock_establish_connection.side_effect = err

    with pytest.raises(DeviceConnectionError) as raised:
        await _device().async_connect()

    assert raised.value.kind is ConnectionFailure.CONNECT_FAILED


# -- subscriptions -----------------------------------------------------------


@pytest.mark.parametrize("failing", [0, 2, -1])
async def test_one_failed_subscription_leaves_the_others(
    mock_establish_connection: AsyncMock, fake_client: FakeBleakClient, failing: int
) -> None:
    """First, middle or last: only the one that failed is missing."""
    device = CraftyDevice(ADDRESS)
    device.set_ble_device(make_ble_device())
    refused = device.notify_characteristics[failing]
    real = fake_client.start_notify

    async def _start(uuid: str, callback: object) -> None:
        if uuid == refused:
            raise BleakError("nope")
        await real(uuid, callback)

    with patch.object(fake_client, "start_notify", _start):
        await device.async_connect()

    assert device._subscribed == {*device.notify_characteristics} - {refused}


async def test_subscribing_stops_when_the_link_is_gone(
    mock_establish_connection: AsyncMock, fake_client: FakeBleakClient
) -> None:
    """The rest would only fail one by one."""
    device = CraftyDevice(ADDRESS)
    device.set_ble_device(make_ble_device())

    async def _drop(_uuid: str, _callback: object) -> None:
        fake_client.is_connected = False
        raise BleakError("disconnected")

    with patch.object(
        fake_client, "start_notify", AsyncMock(side_effect=_drop)
    ) as start:
        await device.async_connect()

    assert start.await_count == 1
    assert device._subscribed == set()


async def test_a_characteristic_the_device_lacks_is_not_subscribed_to(
    mock_establish_connection: AsyncMock, fake_client: FakeBleakClient
) -> None:
    """Older firmware has fewer; that is not a failure."""
    device = CraftyDevice(ADDRESS)
    device.set_ble_device(make_ble_device())
    absent = device.notify_characteristics[-1]
    fake_client.missing = {absent}

    await device.async_connect()

    assert device._subscribed == {*device.notify_characteristics} - {absent}


# -- optional characteristics ------------------------------------------------


async def test_an_absent_optional_characteristic_is_never_read(
    mock_establish_connection: AsyncMock, fake_client: FakeBleakClient
) -> None:
    """No traffic for it, and no error to hide the one worth reporting."""
    fake_client.missing = {CHAR_REGISTER5}
    device = _device()

    with patch.object(
        fake_client, "read_gatt_char", wraps=fake_client.read_gatt_char
    ) as read:
        await device.async_update()

    assert CHAR_REGISTER5 not in [call.args[0] for call in read.await_args_list]
    assert device._last_read_error is None or CHAR_REGISTER5 not in (
        device._last_read_error
    )
    assert device.link_resets == 0


async def test_a_table_that_vanishes_reads_as_absent(
    mock_establish_connection: AsyncMock, fake_client: FakeBleakClient
) -> None:
    """Bleak raises for the table itself when discovery never finished."""
    device = _device()
    await device.async_connect()

    with patch.object(
        type(fake_client), "services", PropertyMock(side_effect=BleakError("none"))
    ):
        assert await device._read(CHAR_REGISTER5) is None


# -- one poll at a time ------------------------------------------------------


async def test_an_advertisement_during_a_poll_does_not_add_another(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """The poll that is connecting is the reconnect."""
    coordinator = loaded_entry.runtime_data
    coordinator.device._handle_disconnect(fake_client)
    release = asyncio.Event()
    real_update = coordinator.device.async_update

    async def _slow() -> object:
        await release.wait()
        return await real_update()

    with patch.object(
        coordinator.device, "async_update", AsyncMock(side_effect=_slow)
    ) as update:
        poll = asyncio.create_task(coordinator.async_refresh())
        await asyncio.sleep(0)
        coordinator.async_set_ble_device(
            make_service_info(), BluetoothChange.ADVERTISEMENT
        )
        await asyncio.sleep(0)
        release.set()
        await poll
        await hass.async_block_till_done()

    assert update.await_count == 1
    assert coordinator.device.connected is True
    assert coordinator._reconnect_pending is False


async def test_a_reconnect_follows_a_poll_that_did_not_connect(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """Waiting for the running poll must not lose the advertisement."""
    coordinator = loaded_entry.runtime_data
    coordinator.device._handle_disconnect(fake_client)
    release = asyncio.Event()
    calls = MagicMock()
    real_update = coordinator.device.async_update

    async def _fail_first() -> object:
        calls()
        if calls.call_count == 1:
            await release.wait()
            raise DeviceConnectionError("away", ConnectionFailure.NOT_VISIBLE)
        return await real_update()

    with patch.object(coordinator.device, "async_update", _fail_first):
        poll = asyncio.create_task(coordinator.async_refresh())
        await asyncio.sleep(0)
        coordinator.async_set_ble_device(
            make_service_info(), BluetoothChange.ADVERTISEMENT
        )
        release.set()
        await poll
        await hass.async_block_till_done()

    assert calls.call_count == 2
    assert coordinator.device.connected is True
