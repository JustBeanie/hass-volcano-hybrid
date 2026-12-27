"""Tests for coordinator behavior that entity tests do not reach."""

from __future__ import annotations

import asyncio
from datetime import timedelta
import logging
from unittest.mock import AsyncMock, patch

from homeassistant.components.bluetooth import BluetoothChange
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, issue_registry as ir
from homeassistant.helpers.update_coordinator import UpdateFailed
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_time_changed,
)

from custom_components.storzandbickel_ble.ble_device import (
    ConnectionFailure,
    DeviceConnectionError,
)
from custom_components.storzandbickel_ble.const import (
    ACTIVE_INTERVAL,
    DOMAIN,
    EVENT_DEVICE,
    IDLE_INTERVAL,
    ISSUE_CONNECTION_REFUSED,
    ISSUE_CONNECTION_UNRESPONSIVE,
    TRIGGER_FAULT_RAISED,
)
from custom_components.storzandbickel_ble.coordinator import UNRESPONSIVE_THRESHOLD
from custom_components.storzandbickel_ble.volcano import (
    CHAR_CURRENT_TEMP,
    CHAR_REGISTER2,
    CHAR_STATUS_REGISTER,
)

from .conftest import RAW_STATUS_HEATING, FakeBleakClient, make_service_info

CLIMATE = "climate.s_b_volcano_h"


async def test_command_failure_raises_a_translated_error(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """A failed write surfaces as a HomeAssistantError with a translation key."""
    coordinator = loaded_entry.runtime_data

    with (
        patch.object(
            coordinator.device,
            "async_turn_heater_on",
            side_effect=DeviceConnectionError("nope", ConnectionFailure.WRITE_FAILED),
        ),
        pytest.raises(HomeAssistantError) as err,
    ):
        await coordinator.async_turn_heater_on()

    assert err.value.translation_key == "command_failed"
    assert err.value.translation_domain == DOMAIN


async def test_an_unconfirmed_setting_raises_a_translated_error(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """A setting the device ignores fails the action, with its own message."""
    fake_client.write_gatt_char = AsyncMock()  # accepts, changes nothing

    with pytest.raises(HomeAssistantError) as err:
        await loaded_entry.runtime_data.async_set_vibration(False)

    assert err.value.translation_key == "setting_not_confirmed"
    assert err.value.translation_domain == DOMAIN


async def test_a_run_of_commands_shares_its_polls(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """One poll straight away and one after the cooldown, not one per command."""
    coordinator = loaded_entry.runtime_data
    device = coordinator.device

    with patch.object(device, "async_update", wraps=device.async_update) as update:
        for target in (180, 185, 190):
            await coordinator.async_set_temperature(target)
            # Every command still shows at once, whether or not it polled.
            assert hass.states.get(CLIMATE).attributes["temperature"] == target
        assert update.await_count == 1

        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=11))
        await hass.async_block_till_done()
        assert update.await_count == 2


async def test_a_command_brings_entities_back_after_a_failed_update(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """A command that got through shows the device available before any poll."""
    coordinator = loaded_entry.runtime_data
    with patch.object(
        coordinator.device,
        "async_update",
        side_effect=DeviceConnectionError("gone", ConnectionFailure.NOT_VISIBLE),
    ):
        await coordinator.async_refresh()
    assert hass.states.get(CLIMATE).state == "unavailable"

    with patch.object(coordinator, "async_request_refresh"):
        await coordinator.async_turn_heater_on()

    assert hass.states.get(CLIMATE).state == "heat"


async def test_unavailable_is_logged_once_and_recovery_once(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """One line when the link drops, one INFO when it comes back.

    The Silver rule is explicitly about not logging per poll.
    """
    coordinator = loaded_entry.runtime_data
    caplog.clear()

    with (
        caplog.at_level(
            logging.INFO, "custom_components.storzandbickel_ble.coordinator"
        ),
        patch.object(
            coordinator.device,
            "async_update",
            side_effect=DeviceConnectionError("gone", ConnectionFailure.NOT_VISIBLE),
        ),
    ):
        for _ in range(4):
            await coordinator.async_refresh()

        assert caplog.text.count("Lost connection to S&B VOLCANO H") == 1

        await coordinator.async_refresh()
        assert caplog.text.count("Lost connection to S&B VOLCANO H") == 1

    with caplog.at_level(
        logging.INFO, "custom_components.storzandbickel_ble.coordinator"
    ):
        await coordinator.async_refresh()
        await coordinator.async_refresh()

    assert caplog.text.count("Reconnected to S&B VOLCANO H") == 1
    assert hass.states.get(CLIMATE).state != "unavailable"


async def test_contention_raises_a_repair_issue(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """Advertising but refusing to connect points at the phone app."""
    coordinator = loaded_entry.runtime_data
    issue_id = f"{ISSUE_CONNECTION_REFUSED}_{loaded_entry.entry_id}"
    registry = ir.async_get(hass)

    with (
        patch(
            "custom_components.storzandbickel_ble.coordinator.async_address_present",
            return_value=True,
        ),
        patch.object(
            coordinator.device,
            "async_update",
            side_effect=DeviceConnectionError(
                "refused", ConnectionFailure.CONNECT_FAILED
            ),
        ),
    ):
        for _ in range(3):
            await coordinator.async_refresh()

    issue = registry.async_get_issue(DOMAIN, issue_id)
    assert issue is not None
    assert issue.is_fixable is True
    assert issue.severity is ir.IssueSeverity.WARNING
    assert issue.translation_key == ISSUE_CONNECTION_REFUSED

    # It clears itself as soon as the device lets us in again.
    await coordinator.async_refresh()
    assert registry.async_get_issue(DOMAIN, issue_id) is None


async def test_no_repair_issue_when_the_device_is_simply_away(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """An out-of-range vaporizer is not something closing an app would fix."""
    coordinator = loaded_entry.runtime_data
    issue_id = f"{ISSUE_CONNECTION_REFUSED}_{loaded_entry.entry_id}"

    with (
        patch(
            "custom_components.storzandbickel_ble.coordinator.async_address_present",
            return_value=False,
        ),
        patch.object(
            coordinator.device,
            "async_update",
            side_effect=DeviceConnectionError("gone", ConnectionFailure.NOT_VISIBLE),
        ),
    ):
        for _ in range(5):
            await coordinator.async_refresh()

    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None


@pytest.mark.parametrize(
    "kind", [ConnectionFailure.NO_READS, ConnectionFailure.STALE_GATT]
)
async def test_an_unresponsive_device_is_never_called_contention(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, kind: ConnectionFailure
) -> None:
    """A device that accepted the connection cannot be one another app holds.

    This is the regression. Every failure used to count toward the contention
    threshold, so a vaporizer that let Home Assistant in and then answered
    nothing raised the "close the Storz & Bickel app" repair -- advice that
    cannot be acted on, because Home Assistant itself held the only link.
    """
    coordinator = loaded_entry.runtime_data
    registry = ir.async_get(hass)
    refused = f"{ISSUE_CONNECTION_REFUSED}_{loaded_entry.entry_id}"
    unresponsive = f"{ISSUE_CONNECTION_UNRESPONSIVE}_{loaded_entry.entry_id}"

    with (
        patch(
            "custom_components.storzandbickel_ble.coordinator.async_address_present",
            return_value=True,
        ),
        patch.object(
            coordinator.device,
            "async_update",
            side_effect=DeviceConnectionError("answered no reads", kind),
        ),
    ):
        # Contention would already have been declared by now.
        for _ in range(UNRESPONSIVE_THRESHOLD - 1):
            await coordinator.async_refresh()
        assert registry.async_get_issue(DOMAIN, refused) is None
        # And nothing is asked of the user while the automatic remedies -- a
        # rebuilt link, then a cleared adapter cache -- still have a turn left.
        assert registry.async_get_issue(DOMAIN, unresponsive) is None

        await coordinator.async_refresh()

    assert registry.async_get_issue(DOMAIN, refused) is None
    # The accurate one is raised instead.
    assert registry.async_get_issue(DOMAIN, unresponsive) is not None

    await coordinator.async_refresh()
    assert registry.async_get_issue(DOMAIN, unresponsive) is None


async def test_contention_can_be_raised_more_than_once(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """A second episode raises the issue again.

    The failure counter has to reset on success. It previously did not -- the
    reset assigned a differently-spelled attribute -- so the `== THRESHOLD`
    check could only ever match once in a Home Assistant lifetime, and every
    later contention went unreported.
    """
    coordinator = loaded_entry.runtime_data
    issue_id = f"{ISSUE_CONNECTION_REFUSED}_{loaded_entry.entry_id}"
    registry = ir.async_get(hass)

    async def _episode() -> None:
        with (
            patch(
                "custom_components.storzandbickel_ble.coordinator.async_address_present",
                return_value=True,
            ),
            patch.object(
                coordinator.device,
                "async_update",
                side_effect=DeviceConnectionError(
                    "refused", ConnectionFailure.CONNECT_FAILED
                ),
            ),
        ):
            for _ in range(3):
                await coordinator.async_refresh()

    await _episode()
    assert registry.async_get_issue(DOMAIN, issue_id) is not None

    await coordinator.async_refresh()
    assert registry.async_get_issue(DOMAIN, issue_id) is None
    assert coordinator.consecutive_failures == 0

    await _episode()
    assert registry.async_get_issue(DOMAIN, issue_id) is not None


async def test_an_absent_device_is_not_reconnected_to(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    fake_client: FakeBleakClient,
    mock_establish_connection: AsyncMock,
) -> None:
    """Losing sight of the vaporizer clears the cached BLEDevice.

    Keeping the last known one meant every poll of an unplugged Volcano worked
    through a full connection ladder against six proxies while holding the GATT
    lock, so commands queued behind it. There is nothing to reconnect to; the
    poll has to fail immediately instead.
    """
    coordinator = loaded_entry.runtime_data
    coordinator.device._handle_disconnect(fake_client)
    before = mock_establish_connection.call_count

    with patch(
        "custom_components.storzandbickel_ble.coordinator.async_ble_device_from_address",
        return_value=None,
    ):
        await coordinator.async_refresh()

    assert coordinator.device._ble_device is None
    assert coordinator.last_update_success is False
    assert mock_establish_connection.call_count == before


async def test_a_live_link_is_kept_even_with_no_advertisement(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """A connected device often stops advertising; that must not drop the link."""
    coordinator = loaded_entry.runtime_data

    with patch(
        "custom_components.storzandbickel_ble.coordinator.async_ble_device_from_address",
        return_value=None,
    ):
        await coordinator.async_refresh()

    assert coordinator.last_update_success is True
    assert coordinator.data.connected is True


async def test_an_advertisement_refreshes_a_dropped_link(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """Hearing the device again reconnects now, not at the next scheduled poll.

    It must bypass async_request_refresh. That debouncer has a ten second
    cooldown which any recent command has already started, and a reconnect
    landing at the end of it measured 10-15s on real hardware.
    """
    coordinator = loaded_entry.runtime_data

    # Put the debouncer into cooldown, exactly as a button press would, and
    # only then drop the link -- priming it reconnects the fake device.
    await coordinator.async_request_refresh()
    await hass.async_block_till_done()
    coordinator.device._handle_disconnect(fake_client)

    with (
        patch.object(coordinator, "async_refresh") as refresh,
        patch.object(coordinator, "async_request_refresh") as debounced,
    ):
        coordinator.async_set_ble_device(
            make_service_info(), BluetoothChange.ADVERTISEMENT
        )
        await hass.async_block_till_done()

    assert refresh.call_count == 1
    assert debounced.call_count == 0


async def test_a_burst_of_advertisements_makes_one_attempt(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """Advertisements arrive continuously; only one reconnect runs at a time."""
    coordinator = loaded_entry.runtime_data
    coordinator.device._handle_disconnect(fake_client)

    # A real reconnect is a GATT connect, so it is in flight while the rest of
    # the burst arrives. Holding it open here is what makes that true in a test.
    calls = 0
    started = asyncio.Event()
    release = asyncio.Event()

    async def _slow_refresh() -> None:
        nonlocal calls
        calls += 1
        started.set()
        await release.wait()

    with patch.object(coordinator, "async_refresh", _slow_refresh):
        for _ in range(5):
            coordinator.async_set_ble_device(
                make_service_info(), BluetoothChange.ADVERTISEMENT
            )
        await started.wait()
        assert coordinator._reconnect_pending is True

        release.set()
        await hass.async_block_till_done()

    assert calls == 1

    # The flag clears afterward, so a later advertisement can try again.
    assert coordinator._reconnect_pending is False


async def test_an_advertisement_while_connected_does_not_refresh(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """A healthy link just adopts the new device; advertisements are frequent."""
    coordinator = loaded_entry.runtime_data

    with patch.object(coordinator, "async_refresh") as refresh:
        service_info = make_service_info()
        coordinator.async_set_ble_device(service_info, BluetoothChange.ADVERTISEMENT)
        await hass.async_block_till_done()

    assert refresh.call_count == 0
    assert coordinator.device._ble_device is service_info.device


async def test_a_disconnect_is_not_recorded_as_a_successful_update(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """A dropped link notifies listeners without claiming the poll succeeded.

    async_set_updated_data sets last_update_success and resets the refresh
    timer, so routing a disconnect through it left the failure counter at zero
    and the diagnostic sensors reporting available right through an outage.
    """
    coordinator = loaded_entry.runtime_data

    with (
        patch.object(coordinator, "async_set_updated_data") as set_data,
        patch.object(coordinator, "async_update_listeners") as notify,
    ):
        coordinator.device._handle_disconnect(fake_client)

    assert set_data.call_count == 0
    assert notify.call_count == 1


async def test_a_connected_push_does_not_postpone_the_next_poll(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """A notification reaches the entities without touching the poll timer.

    A push carries one value. Routing them through async_set_updated_data
    reset the refresh timer on every one, which stretched the 10 s cadence
    whenever the setpoint bit flickered.
    """
    coordinator = loaded_entry.runtime_data

    with (
        patch.object(coordinator, "async_set_updated_data") as set_data,
        patch.object(coordinator, "async_update_listeners") as notify,
        patch.object(coordinator, "_schedule_refresh") as reschedule,
    ):
        coordinator.device._notification_handler(None, bytearray(RAW_STATUS_HEATING))

    assert set_data.call_count == 0
    assert reschedule.call_count == 0
    assert notify.call_count == 1


async def test_the_interval_follows_whether_the_device_is_working(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """Poll fast while it is heating, slowly once it is sitting idle."""
    coordinator = loaded_entry.runtime_data

    # The fixture device is idle, so the first refresh should already have
    # backed off -- there is no ramp to watch.
    assert coordinator.update_interval == IDLE_INTERVAL

    fake_client.reads[CHAR_STATUS_REGISTER] = RAW_STATUS_HEATING
    await coordinator.async_refresh()
    assert coordinator.update_interval == ACTIVE_INTERVAL

    fake_client.reads[CHAR_STATUS_REGISTER] = bytes.fromhex("00000000")
    await coordinator.async_refresh()
    assert coordinator.update_interval == IDLE_INTERVAL


async def test_a_command_restores_the_fast_interval(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """Pressing heat must not leave the card a minute behind the ramp."""
    coordinator = loaded_entry.runtime_data
    assert coordinator.update_interval == IDLE_INTERVAL

    await coordinator.async_turn_heater_on()

    assert coordinator.update_interval == ACTIVE_INTERVAL


async def test_the_device_page_follows_a_firmware_change(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """Details an entity wrote at setup are kept current by later polls.

    They used to be written once, so a firmware update, or a portable that
    was asleep when Home Assistant started, left the device page stale until
    the entry was reloaded.
    """
    registry = dr.async_get(hass)
    coordinator = loaded_entry.runtime_data
    (device,) = dr.async_entries_for_config_entry(registry, loaded_entry.entry_id)
    assert device.sw_version == "V01.03.00.00"

    coordinator.device.state.firmware_version = "V01.04.00.00"
    await coordinator.async_refresh()

    updated = registry.async_get(device.id)
    assert updated is not None
    assert updated.sw_version == "V01.04.00.00"
    assert updated.serial_number == "VH38NHG700"


async def test_a_detail_the_device_has_not_reported_is_not_blanked(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """A value that is unknown right now never overwrites a known one."""
    registry = dr.async_get(hass)
    coordinator = loaded_entry.runtime_data
    (device,) = dr.async_entries_for_config_entry(registry, loaded_entry.entry_id)

    state = coordinator.device.state
    state.serial_number = state.firmware_version = state.model = None
    coordinator._async_sync_device_details()

    updated = registry.async_get(device.id)
    assert updated is not None
    assert updated.sw_version == "V01.03.00.00"
    assert updated.serial_number == "VH38NHG700"
    assert updated.model_id == device.model_id
    assert updated.hw_version == device.hw_version


# -- quiet outages, the poll cadence and the auto-connect race ---------------

OUR_LOGGERS = "custom_components.storzandbickel_ble"


async def test_an_unplugged_volcano_logs_no_error(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Unplugging is the Volcano's normal state between sessions, not a fault.

    One INFO line, nothing at WARNING or above -- Home Assistant's own
    "Error fetching" included -- and the entities still go unavailable.
    """
    coordinator = loaded_entry.runtime_data
    caplog.clear()

    with (
        caplog.at_level(logging.DEBUG, OUR_LOGGERS),
        patch.object(
            coordinator.device,
            "async_update",
            side_effect=DeviceConnectionError("gone", ConnectionFailure.NOT_VISIBLE),
        ),
    ):
        for _ in range(3):
            await coordinator.async_refresh()
        await hass.async_block_till_done()

    ours = [r for r in caplog.records if r.name.startswith(OUR_LOGGERS)]
    assert not [r for r in ours if r.levelno >= logging.WARNING]
    assert [r.levelno for r in ours if "Lost connection" in r.getMessage()] == [
        logging.INFO
    ]
    assert coordinator.last_update_success is False
    assert isinstance(coordinator.last_exception, UpdateFailed)
    assert coordinator.link_health.current_failure is ConnectionFailure.NOT_VISIBLE
    assert hass.states.get(CLIMATE).state == "unavailable"

    caplog.clear()
    with caplog.at_level(logging.INFO, OUR_LOGGERS):
        await coordinator.async_refresh()
        await hass.async_block_till_done()
    assert coordinator.last_update_success is True
    assert "Reconnected to S&B VOLCANO H" in caplog.text
    assert hass.states.get(CLIMATE).state != "unavailable"


@pytest.mark.parametrize(
    "kind",
    [
        ConnectionFailure.CONNECT_FAILED,
        ConnectionFailure.NO_READS,
        ConnectionFailure.STALE_GATT,
    ],
)
async def test_a_real_fault_still_logs_an_error(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
    kind: ConnectionFailure,
) -> None:
    """Only going out of sight is quiet; the faults still log as before."""
    coordinator = loaded_entry.runtime_data
    caplog.clear()

    with (
        caplog.at_level(logging.INFO, OUR_LOGGERS),
        patch.object(
            coordinator.device,
            "async_update",
            side_effect=DeviceConnectionError("broken", kind),
        ),
    ):
        await coordinator.async_refresh()

    levels = {r.levelno for r in caplog.records if r.name.startswith(OUR_LOGGERS)}
    assert {logging.WARNING, logging.ERROR} <= levels
    assert coordinator.last_update_success is False


async def test_a_lost_link_drops_to_the_idle_interval(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """Fast polls buy nothing while the device is gone; a command restores them."""
    coordinator = loaded_entry.runtime_data
    fake_client.reads[CHAR_STATUS_REGISTER] = RAW_STATUS_HEATING
    await coordinator.async_refresh()
    assert coordinator.update_interval == ACTIVE_INTERVAL

    with patch.object(
        coordinator.device,
        "async_update",
        side_effect=DeviceConnectionError("gone", ConnectionFailure.NOT_VISIBLE),
    ):
        await coordinator.async_refresh()
    assert coordinator.update_interval == IDLE_INTERVAL

    await coordinator.async_turn_heater_on()
    assert coordinator.update_interval == ACTIVE_INTERVAL


async def test_auto_connect_off_wins_over_a_poll_waiting_for_the_lock(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    fake_client: FakeBleakClient,
    mock_establish_connection: AsyncMock,
) -> None:
    """A poll that checked before auto-connect went off must not reconnect.

    The poll passed its check with auto-connect still on and then waited for
    the lock. By the time it got it the link was gone; it used to open a new
    one and hold it from the phone app until the next poll noticed.
    """
    coordinator = loaded_entry.runtime_data
    device = coordinator.device
    device._handle_disconnect(fake_client)
    before = mock_establish_connection.call_count

    await device._lock.acquire()
    poll = hass.async_create_task(coordinator.async_refresh())
    await asyncio.sleep(0)
    switch_off = hass.async_create_task(coordinator.async_set_auto_connect(False))
    await asyncio.sleep(0)
    device._lock.release()
    await poll
    await switch_off

    assert mock_establish_connection.call_count == before
    assert device.connected is False
    assert coordinator.last_update_success is True


async def test_nothing_reconnects_once_the_entry_is_unloading(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    mock_establish_connection: AsyncMock,
) -> None:
    """Unloading stops polling before dropping the link, and nothing reopens it."""
    coordinator = loaded_entry.runtime_data

    await coordinator.async_shutdown_device()
    before = mock_establish_connection.call_count
    await coordinator.async_refresh()

    assert coordinator.device.connected is False
    assert mock_establish_connection.call_count == before


async def test_the_device_page_shows_the_ble_firmware_as_hardware(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """The BLE firmware is on the device page before its sensor goes."""
    registry = dr.async_get(hass)
    coordinator = loaded_entry.runtime_data
    (device,) = dr.async_entries_for_config_entry(registry, loaded_entry.entry_id)
    assert device.hw_version == "V01.00.00.00"

    coordinator.device.state.ble_firmware_version = "V01.01.00.00"
    await coordinator.async_refresh()

    updated = registry.async_get(device.id)
    assert updated is not None
    assert updated.hw_version == "V01.01.00.00"


async def test_a_pushed_temperature_does_not_slow_the_polls(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """Shown without a poll, which still comes: a push may be lost."""
    coordinator = loaded_entry.runtime_data
    fake_client.reads[CHAR_STATUS_REGISTER] = RAW_STATUS_HEATING
    await coordinator.async_refresh()

    hot = (1000).to_bytes(4, "little")
    fake_client.reads[CHAR_CURRENT_TEMP] = hot
    fake_client.notify_callbacks[CHAR_CURRENT_TEMP](None, bytearray(hot))
    assert hass.states.get(CLIMATE).attributes["current_temperature"] == 100
    await coordinator.async_refresh()

    assert coordinator.update_interval == ACTIVE_INTERVAL


async def test_a_pushed_fault_is_polled_for_at_once(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """The fault trigger names the logged fault, which only a poll reads."""
    coordinator = loaded_entry.runtime_data
    events = async_capture_events(hass, EVENT_DEVICE)
    fault = (0x0008).to_bytes(4, "little")
    fake_client.reads[CHAR_REGISTER2] = fault

    fake_client.notify_callbacks[CHAR_REGISTER2](None, bytearray(fault))
    await hass.async_block_till_done()

    assert [event.data["type"] for event in events] == [TRIGGER_FAULT_RAISED]
    assert coordinator._last_any_fault is True
