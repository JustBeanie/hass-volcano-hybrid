"""Tests for the set_temperature, heat_to, connect and disconnect actions."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable
from datetime import timedelta
from unittest.mock import AsyncMock, patch

from homeassistant.auth.models import User
from homeassistant.components.bluetooth import BluetoothChange
from homeassistant.const import ATTR_DEVICE_ID, ATTR_TEMPERATURE
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import (
    HomeAssistantError,
    ServiceValidationError,
    Unauthorized,
)
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.storzandbickel_ble.ble_device import (
    ConnectionFailure,
    DeviceConnectionError,
)
from custom_components.storzandbickel_ble.const import (
    CONF_AUTO_CONNECT,
    DOMAIN,
    HEATER_BLIP,
    LINK_BLIP,
)
from custom_components.storzandbickel_ble.heat_wait import WAIT_TIMEOUT, HeatWait
from custom_components.storzandbickel_ble.volcano import (
    CHAR_CURRENT_TEMP,
    CHAR_FAN_OFF,
    CHAR_HEAT_OFF,
    CHAR_HEAT_ON,
    CHAR_STATUS_REGISTER,
    CHAR_TARGET_TEMP,
    MASK_FAN,
    MASK_HEATER,
    MASK_TARGET_REACHED,
    VolcanoHybrid,
)

from .conftest import ADDRESS, FORMATTED_MAC, FakeBleakClient, make_service_info

GONE = DeviceConnectionError("gone", ConnectionFailure.CONNECT_FAILED)
CLIMATE = "climate.s_b_volcano_h"
UPDATE = "custom_components.storzandbickel_ble.volcano.VolcanoHybrid.async_update"


def _device_id(hass: HomeAssistant) -> str:
    """Return the registry id of the test vaporizer."""
    (device,) = dr.async_get(hass).async_get_devices(
        identifiers={(DOMAIN, FORMATTED_MAC)}
    )
    return device.id


def _status(fake_client: FakeBleakClient, value: int) -> None:
    """Set what the status register reads back."""
    fake_client.reads[CHAR_STATUS_REGISTER] = value.to_bytes(2, "little")


async def _call(hass: HomeAssistant, service: str, **data: object) -> None:
    """Call one of the actions and wait for it to finish."""
    await hass.services.async_call(DOMAIN, service, data, blocking=True)


async def _settle() -> None:
    """Let a waiting action get as far as it can."""
    for _ in range(20):
        await asyncio.sleep(0.001)


@pytest.fixture
async def waits() -> AsyncGenerator[list[asyncio.Task[object]]]:
    """Collect the waits a test starts, so a failed one is not left running.

    Home Assistant would wait for it to end when it stops.
    """
    tasks: list[asyncio.Task[object]] = []
    yield tasks
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


# -- device selection --------------------------------------------------------


async def test_the_device_can_be_left_out_with_one_vaporizer(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """A single Volcano needs no device picked."""
    await _call(hass, "set_temperature", **{ATTR_TEMPERATURE: 190})

    assert (CHAR_TARGET_TEMP, (1900).to_bytes(4, "little")) in fake_client.writes


async def test_the_device_can_be_named(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """Naming the device works the same."""
    await _call(
        hass,
        "set_temperature",
        **{ATTR_DEVICE_ID: _device_id(hass), ATTR_TEMPERATURE: 185},
    )

    assert (CHAR_TARGET_TEMP, (1850).to_bytes(4, "little")) in fake_client.writes


async def test_a_target_above_the_device_maximum_is_refused(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """A portable stops at 210 °C; the action says so instead of clamping."""
    fake_client.writes.clear()
    with (
        patch.object(VolcanoHybrid, "max_temp", 210),
        pytest.raises(ServiceValidationError) as err,
    ):
        await _call(hass, "set_temperature", **{ATTR_TEMPERATURE: 220})

    assert err.value.translation_key == "above_max_temp"
    assert err.value.translation_placeholders == {
        "temperature": "220",
        "max_temp": "210",
    }
    assert not fake_client.writes


async def test_an_unknown_device_is_refused(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """A device that is not a loaded Volcano is a validation error."""
    with pytest.raises(ServiceValidationError) as err:
        await _call(
            hass,
            "set_temperature",
            **{ATTR_DEVICE_ID: "nope", ATTR_TEMPERATURE: 185},
        )
    assert err.value.translation_key == "invalid_device"


async def test_no_loaded_vaporizer_is_refused(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """With nothing loaded there is nothing to act on."""
    assert await hass.config_entries.async_unload(loaded_entry.entry_id)

    with pytest.raises(ServiceValidationError) as err:
        await _call(hass, "disconnect")
    assert err.value.translation_key == "no_device"


async def test_two_vaporizers_need_a_device(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """With more than one, the call has to say which."""
    second = MockConfigEntry(
        domain=DOMAIN,
        unique_id="11:22:33:44:55:66",
        data={"address": "11:22:33:44:55:66"},
    )
    second.add_to_hass(hass)
    assert await hass.config_entries.async_setup(second.entry_id)
    await hass.async_block_till_done()

    with pytest.raises(ServiceValidationError) as err:
        await _call(hass, "disconnect")
    assert err.value.translation_key == "ambiguous_device"


async def test_a_read_only_user_cannot_drive_the_vaporizer(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, hass_read_only_user: User
) -> None:
    """Actions respect permissions, the same as the entities."""
    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            DOMAIN,
            "disconnect",
            {},
            blocking=True,
            context=Context(user_id=hass_read_only_user.id),
        )


# -- set_temperature with wait ----------------------------------------------


async def test_waiting_finishes_when_the_device_reports_reached(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """The wait ends on the device's own signal, read after the change."""
    _status(fake_client, MASK_HEATER)
    fake_client.reads[CHAR_CURRENT_TEMP] = (1500).to_bytes(4, "little")
    await loaded_entry.runtime_data.async_refresh()

    # Untracked, so waiting for Home Assistant to settle does not wait on it.
    task = asyncio.create_task(
        _call(
            hass,
            "set_temperature",
            **{ATTR_TEMPERATURE: 190, "wait_until_reached": True, "timeout": 30},
        )
    )
    await _settle()
    assert not task.done()

    fake_client.reads[CHAR_CURRENT_TEMP] = (1900).to_bytes(4, "little")
    _status(fake_client, MASK_HEATER | MASK_TARGET_REACHED)
    await loaded_entry.runtime_data.async_refresh()
    await task


async def test_a_stale_reached_bit_does_not_end_the_wait(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """A small raise keeps the bit set; the temperature must get there too."""
    _status(fake_client, MASK_HEATER | MASK_TARGET_REACHED)
    fake_client.reads[CHAR_CURRENT_TEMP] = (2050).to_bytes(4, "little")

    with pytest.raises(HomeAssistantError) as err:
        await _call(
            hass,
            "set_temperature",
            **{ATTR_TEMPERATURE: 207, "wait_until_reached": True, "timeout": 1},
        )
    assert err.value.translation_key == "wait_timeout"


async def test_waiting_with_the_heater_off_fails_at_once(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """The target cannot be reached, so the script is stopped."""
    with pytest.raises(HomeAssistantError) as err:
        await _call(
            hass,
            "set_temperature",
            **{ATTR_TEMPERATURE: 190, "wait_until_reached": True},
        )
    assert err.value.translation_key == "wait_heater_off"


async def test_a_changed_target_ends_the_wait(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """Someone else setting the target means this wait can never finish."""
    _status(fake_client, MASK_HEATER)
    task = asyncio.create_task(
        _call(
            hass,
            "set_temperature",
            **{ATTR_TEMPERATURE: 190, "wait_until_reached": True},
        )
    )
    await _settle()
    assert not task.done()

    fake_client.reads[CHAR_TARGET_TEMP] = (2000).to_bytes(4, "little")
    await loaded_entry.runtime_data.async_refresh()

    with pytest.raises(HomeAssistantError) as err:
        await task
    assert err.value.translation_key == "wait_target_changed"


type Start = Callable[..., Awaitable[asyncio.Task[object]]]


@pytest.fixture
def start(hass: HomeAssistant, waits: list[asyncio.Task[object]]) -> Start:
    """Return a way to start heat_to that cleans up after itself."""

    async def _started(**data: object) -> asyncio.Task[object]:
        task = await _start(hass, **data)  # type: ignore[arg-type]
        waits.append(task)
        return task

    return _started


async def _start(
    hass: HomeAssistant, *, response: bool = False, **data: object
) -> asyncio.Task[object]:
    """Start heat_to and let it get as far as its wait.

    Untracked, so waiting for Home Assistant to settle does not wait on it.
    """
    task: asyncio.Task[object] = asyncio.create_task(
        hass.services.async_call(
            DOMAIN,
            "heat_to",
            {"entity_id": CLIMATE, **data},
            blocking=True,
            return_response=response,
        )
    )
    await _settle()
    return task


async def _later(hass: HomeAssistant, seconds: float) -> None:
    """Let ``seconds`` go by for the timers of a wait."""
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=seconds))
    await _settle()


def _heat(fake_client: FakeBleakClient, celsius: float, *, ready: bool) -> None:
    """Set what a heating vaporizer reads back."""
    fake_client.reads[CHAR_CURRENT_TEMP] = int(celsius * 10).to_bytes(4, "little")
    _status(fake_client, MASK_HEATER | (MASK_TARGET_REACHED if ready else 0))


async def test_heat_to_sets_heats_and_waits(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    fake_client: FakeBleakClient,
    start: Start,
) -> None:
    """One action for the target, the heater and the wait."""
    _heat(fake_client, 150, ready=False)
    task = await start(temperature=190)

    written = [uuid for uuid, _ in fake_client.writes]
    assert written == [CHAR_TARGET_TEMP, CHAR_HEAT_ON]
    assert not task.done()

    _heat(fake_client, 190, ready=True)
    await loaded_entry.runtime_data.async_refresh()

    assert await task is None


async def test_heat_to_answers_when_asked(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    fake_client: FakeBleakClient,
    start: Start,
) -> None:
    """A response says it got there."""
    _heat(fake_client, 190, ready=True)

    task = await start(response=True, temperature=190)

    assert await task == {CLIMATE: {"reached": True, "reason": "reached"}}


async def _user_heater_off(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await entry.runtime_data.async_turn_heater_off()


async def _user_auto_connect_off(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await entry.runtime_data.async_set_auto_connect(False)


async def _user_changes_target(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await entry.runtime_data.async_set_temperature(200)


async def _user_unloads(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await hass.config_entries.async_unload(entry.entry_id)


async def _user_disconnects(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await entry.runtime_data.async_release()


async def _nothing_happens(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await _later(hass, 61)


@pytest.mark.parametrize("response", [True, False])
@pytest.mark.parametrize(
    ("event", "reason"),
    [
        (_user_heater_off, "heater_off"),
        (_user_disconnects, "heater_off"),
        (_user_auto_connect_off, "disconnected"),
        (_user_unloads, "disconnected"),
        (_user_changes_target, "target_changed"),
        (_nothing_happens, "timeout"),
    ],
)
async def test_heat_to_ends_at_once_when_it_is_no_use(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    fake_client: FakeBleakClient,
    event: Callable[[HomeAssistant, MockConfigEntry], Awaitable[None]],
    reason: str,
    response: bool,
    start: Start,
) -> None:
    """An answer if one was asked for, an error if not."""
    _heat(fake_client, 150, ready=False)
    task = await start(response=response, temperature=190, timeout=60)
    assert not task.done()

    await event(hass, loaded_entry)
    await _settle()

    assert task.done()
    if response:
        assert await task == {CLIMATE: {"reached": False, "reason": reason}}
        return
    with pytest.raises(HomeAssistantError) as err:
        await task
    assert err.value.translation_key == f"wait_{reason}"


async def test_a_heater_blip_does_not_end_the_wait(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    fake_client: FakeBleakClient,
    start: Start,
) -> None:
    """Reading off for a moment is a normal part of heating up."""
    coordinator = loaded_entry.runtime_data
    _heat(fake_client, 150, ready=False)
    task = await start(temperature=190)
    # Past the few seconds in which the command counts for more than the
    # register.
    coordinator.device._optimistic.clear()

    _status(fake_client, 0)
    await coordinator.async_refresh()
    await coordinator.async_refresh()
    assert coordinator.device.state.heater_on is False
    await _later(hass, HEATER_BLIP - 2)
    assert not task.done()

    # Back on, and the count starts over with the next one.
    _heat(fake_client, 170, ready=False)
    await coordinator.async_refresh()
    await _later(hass, HEATER_BLIP + 5)
    assert not task.done()

    _status(fake_client, 0)
    await coordinator.async_refresh()
    await _later(hass, HEATER_BLIP + 1)

    with pytest.raises(HomeAssistantError) as err:
        await task
    assert err.value.translation_key == "wait_heater_off"


@pytest.mark.parametrize("auto_connect", [True, False])
async def test_a_link_drop_does_not_end_the_wait(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    fake_client: FakeBleakClient,
    auto_connect: bool,
    start: Start,
) -> None:
    """The next advertisement brings the link back, and the wait goes on.

    With auto-connect off too: the wait is what still wants the link.
    """
    hass.config_entries.async_update_entry(
        loaded_entry,
        options={**loaded_entry.options, CONF_AUTO_CONNECT: auto_connect},
    )
    await hass.async_block_till_done()
    coordinator = loaded_entry.runtime_data
    _heat(fake_client, 150, ready=False)
    task = await start(temperature=190)

    # Longer than a link opened on demand is otherwise kept.
    coordinator._demanded_at = None
    await coordinator.async_refresh()
    assert coordinator.device.connected

    coordinator.device._handle_disconnect(fake_client)
    await _settle()
    assert not task.done()

    _heat(fake_client, 190, ready=True)
    coordinator.async_set_ble_device(make_service_info(), BluetoothChange.ADVERTISEMENT)
    await _later(hass, 2)

    assert coordinator.device.connected
    await task


async def test_a_lost_link_ends_the_wait(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """Gone for longer than a blip stops the script."""
    coordinator = loaded_entry.runtime_data
    _status(fake_client, MASK_HEATER)
    await coordinator.async_set_temperature(190)
    task = asyncio.create_task(coordinator.async_wait_until_reached(600))
    await _settle()

    coordinator.device._handle_disconnect(fake_client)
    with patch(UPDATE, AsyncMock(side_effect=GONE)):
        await _later(hass, LINK_BLIP + 1)

        with pytest.raises(HomeAssistantError) as err:
            await task
    assert err.value.translation_key == "wait_disconnected"


async def test_heat_to_can_use_the_target_and_heater_as_they_are(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    fake_client: FakeBleakClient,
    start: Start,
) -> None:
    """Without a temperature or turning anything on, it only waits."""
    fake_client.reads[CHAR_TARGET_TEMP] = (1900).to_bytes(4, "little")
    _heat(fake_client, 190, ready=True)

    assert await (await start(turn_on=False)) is None
    assert fake_client.writes == []

    # With the heater off there is nothing to wait for.
    _status(fake_client, 0)
    task = await start(response=True, turn_on=False)
    assert await task == {CLIMATE: {"reached": False, "reason": "heater_off"}}


@pytest.mark.parametrize(
    ("current", "tolerance", "reached"),
    [(184, 5, False), (185, 5, True), (185, 4, False), (None, 5, False)],
)
async def test_heat_to_can_finish_a_few_degrees_early(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    fake_client: FakeBleakClient,
    current: int | None,
    tolerance: int,
    reached: bool,
    start: Start,
) -> None:
    """Without the ready signal, on the temperature alone."""
    _heat(fake_client, current or 150, ready=False)
    if current is None:
        # The placeholder a cold block reports.
        fake_client.reads[CHAR_CURRENT_TEMP] = (-180).to_bytes(4, "little", signed=True)
    task = await start(response=True, temperature=190, tolerance=tolerance)

    assert task.done() is reached
    await _later(hass, 601)
    assert (await task)[CLIMATE]["reached"] is reached


async def test_heat_to_uses_the_units_of_home_assistant(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    fake_client: FakeBleakClient,
    start: Start,
) -> None:
    """374 °F is 190 °C, and 9 °F of tolerance is 5 °C."""
    hass.config.units = US_CUSTOMARY_SYSTEM
    _heat(fake_client, 185, ready=False)

    await (await start(temperature=374, tolerance=9))

    assert (CHAR_TARGET_TEMP, (1900).to_bytes(4, "little")) in fake_client.writes

    for outside in (103, 447):
        with pytest.raises(ServiceValidationError) as err:
            await (await start(temperature=outside))
        assert err.value.translation_key == "target_out_of_range"
        assert err.value.translation_placeholders == {
            "temperature": str(outside),
            "min_temp": "104",
            "max_temp": "446",
            "unit": "°F",
        }


@pytest.mark.parametrize("response", [True, False])
async def test_heat_to_fails_if_the_command_does(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    response: bool,
    start: Start,
) -> None:
    """Nothing was set, so there is nothing to answer."""
    with patch.object(
        VolcanoHybrid,
        "async_set_target_temperature",
        AsyncMock(side_effect=GONE),
    ):
        task = await start(response=response, temperature=190)
        with pytest.raises(HomeAssistantError) as err:
            await task
    assert err.value.translation_key == "command_failed"


async def test_heat_to_on_an_unavailable_vaporizer(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    fake_client: FakeBleakClient,
    start: Start,
) -> None:
    """Home Assistant skips it, and only says so if a response is wanted.

    The documentation describes this.
    """
    with patch(UPDATE, AsyncMock(side_effect=GONE)):
        await loaded_entry.runtime_data.async_refresh()
        await (await start(temperature=190))
        assert fake_client.writes == []
        with pytest.raises(HomeAssistantError):
            await (await start(response=True, temperature=190))


async def test_a_wait_that_times_out_does_not_cancel_the_poll(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """The poll a wait started finishes even though the wait gave up on it.

    Canceled part-way, it was recorded as a failed update and every entity
    went unavailable until the next poll.
    """
    coordinator = loaded_entry.runtime_data
    await coordinator.device.async_disconnect()
    release = asyncio.Event()
    real_update = coordinator.device.async_update

    async def _slow_update() -> object:
        await release.wait()
        return await real_update()

    with patch(UPDATE, AsyncMock(side_effect=_slow_update)):
        with pytest.raises(HomeAssistantError) as err:
            await coordinator.async_wait_connected(0.01)
        assert err.value.translation_key == "connect_timeout"

        release.set()
        await hass.async_block_till_done()

    assert coordinator.last_update_success is True
    assert hass.states.get("climate.s_b_volcano_h").state != "unavailable"


async def test_a_wait_after_the_command_polls_once(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """The refresh the command made is the reading the wait needs."""
    _status(fake_client, MASK_HEATER | MASK_TARGET_REACHED)
    fake_client.reads[CHAR_CURRENT_TEMP] = (1900).to_bytes(4, "little")
    device = loaded_entry.runtime_data.device

    with patch.object(device, "async_update", wraps=device.async_update) as update:
        await _call(
            hass,
            "set_temperature",
            **{ATTR_TEMPERATURE: 190, "wait_until_reached": True},
        )

    assert update.await_count == 1


async def test_a_wait_never_ends_on_a_reading_from_before_the_command(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """At 190 a moment ago is not 190 now, while the refresh is held back."""
    coordinator = loaded_entry.runtime_data
    _status(fake_client, MASK_HEATER | MASK_TARGET_REACHED)
    fake_client.reads[CHAR_CURRENT_TEMP] = (1900).to_bytes(4, "little")
    await coordinator.async_refresh()
    # Uses up the refresh a command may make straight away.
    await coordinator.async_set_brightness(50)
    fake_client.reads[CHAR_CURRENT_TEMP] = (1500).to_bytes(4, "little")

    with pytest.raises(HomeAssistantError) as err:
        await _call(
            hass,
            "set_temperature",
            **{ATTR_TEMPERATURE: 190, "wait_until_reached": True, "timeout": 1},
        )

    assert err.value.translation_key == "wait_timeout"
    assert coordinator.device.state.current_temperature == 150


# -- connect and disconnect -------------------------------------------------


async def test_connect_turns_auto_connect_on_and_waits(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """After a disconnect, connect brings the link back before returning."""
    coordinator = loaded_entry.runtime_data
    await coordinator.async_set_auto_connect(False)
    assert coordinator.device.connected is False

    await _call(hass, "connect")

    assert loaded_entry.options[CONF_AUTO_CONNECT] is True
    assert coordinator.device.connected is True


async def test_connect_while_connected_does_not_poll(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """The link is up, which is all it was asked for."""
    with patch(UPDATE) as update:
        await _call(hass, "connect")

    update.assert_not_called()


async def test_connect_polls_once(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """The wait uses the refresh that turning auto-connect on started."""
    coordinator = loaded_entry.runtime_data
    await coordinator.async_set_auto_connect(False)
    device = coordinator.device

    real_update = device.async_update
    calls = 0

    async def _count() -> object:
        nonlocal calls
        calls += 1
        await asyncio.sleep(0)
        return await real_update()

    with patch.object(device, "async_update", _count):
        await _call(hass, "connect")

    assert calls == 1
    assert device.connected is True


async def test_connect_times_out_on_an_absent_device(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """No link within the timeout is an error, not a silent success."""
    coordinator = loaded_entry.runtime_data
    await coordinator.async_set_auto_connect(False)
    failing = AsyncMock(
        side_effect=DeviceConnectionError("away", ConnectionFailure.NOT_VISIBLE)
    )

    with patch(UPDATE, failing), pytest.raises(HomeAssistantError) as err:
        await _call(hass, "connect", timeout=1)
    assert err.value.translation_key == "connect_timeout"


async def test_connect_without_waiting_returns_at_once(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """wait: false only turns auto-connect back on."""
    coordinator = loaded_entry.runtime_data
    await coordinator.async_set_auto_connect(False)

    with patch.object(coordinator, "async_wait_connected") as wait:
        await _call(hass, "connect", wait=False)

    wait.assert_not_called()
    assert loaded_entry.options[CONF_AUTO_CONNECT] is True


async def test_disconnect_switches_off_then_releases(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """Heat and air go off and are confirmed off before the link is dropped."""
    _status(fake_client, MASK_HEATER | MASK_FAN)
    await loaded_entry.runtime_data.async_refresh()

    await _call(hass, "disconnect")

    written = [uuid for uuid, _ in fake_client.writes]
    assert CHAR_HEAT_OFF in written
    assert CHAR_FAN_OFF in written
    assert loaded_entry.options[CONF_AUTO_CONNECT] is False
    assert loaded_entry.runtime_data.device.connected is False


async def test_disconnect_sends_both_offs_before_checking_either(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """The air stops with the heat, not a confirmation and a poll later."""
    _status(fake_client, MASK_HEATER | MASK_FAN)
    await loaded_entry.runtime_data.async_refresh()
    order: list[str] = []
    real_read, real_write = fake_client.read_gatt_char, fake_client.write_gatt_char

    async def _read(uuid: str) -> bytes:
        order.append(f"read {uuid}")
        return await real_read(uuid)

    async def _write(uuid: str, data: bytes, response: bool = True) -> None:
        order.append(f"write {uuid}")
        await real_write(uuid, data, response)

    with (
        patch.object(fake_client, "read_gatt_char", _read),
        patch.object(fake_client, "write_gatt_char", _write),
    ):
        await _call(hass, "disconnect")

    assert order[:4] == [
        f"write {CHAR_HEAT_OFF}",
        f"write {CHAR_FAN_OFF}",
        f"read {CHAR_STATUS_REGISTER}",
        f"read {CHAR_CURRENT_TEMP}",
    ]
    assert order.count(f"read {CHAR_CURRENT_TEMP}") == 1


async def test_disconnect_keeps_the_link_if_off_is_not_confirmed(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """A vaporizer still heating is not abandoned without saying so."""
    _status(fake_client, MASK_HEATER)
    await loaded_entry.runtime_data.async_refresh()

    async def _ignore(uuid: str, data: bytes, response: bool = True) -> None:
        fake_client.writes.append((uuid, bytes(data)))

    fake_client.write_gatt_char = _ignore  # type: ignore[method-assign]

    with pytest.raises(HomeAssistantError) as err:
        await _call(hass, "disconnect")
    assert err.value.translation_key == "release_unconfirmed"
    assert loaded_entry.options.get(CONF_AUTO_CONNECT, True) is True
    assert loaded_entry.runtime_data.device.connected is True


async def test_disconnect_with_everything_already_off(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """Nothing to switch off: no commands, just the release."""
    await _call(hass, "disconnect")

    assert fake_client.writes == []
    assert loaded_entry.options[CONF_AUTO_CONNECT] is False


def test_the_address_fixture_is_the_one_used() -> None:
    """Guard: the tests above assume the conftest vaporizer."""
    assert ADDRESS.lower() == FORMATTED_MAC


async def test_a_reading_from_before_the_command_decides_nothing(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """Nor does anything that comes in after the wait has ended."""
    coordinator = loaded_entry.runtime_data
    _heat(fake_client, 190, ready=True)
    fake_client.reads[CHAR_TARGET_TEMP] = (1900).to_bytes(4, "little")
    await coordinator.async_refresh()
    coordinator._polls_at_command = coordinator._polls_started
    wait = HeatWait(coordinator, 190, heating=True)

    wait.check()
    assert not wait.done.done()

    await coordinator.async_refresh()
    wait.check()
    assert wait.done.done()
    wait.finish(WAIT_TIMEOUT)
    assert wait.done.result() is None
