"""Tests for the Crafty protocol, decoded from the vendor app (no hardware)."""

from __future__ import annotations

from collections.abc import Callable, Generator
import struct
from unittest.mock import AsyncMock, patch

from bleak.exc import BleakError
import pytest

from custom_components.storzandbickel_ble.ble_device import (
    ConnectionFailure,
    DeviceConnectionError,
    SettingNotConfirmedError,
)
from custom_components.storzandbickel_ble.crafty import (
    CHAR_AUTO_OFF_COUNTDOWN,
    CHAR_BATTERY,
    CHAR_BATTERY_CURRENT,
    CHAR_BATTERY_STATUS1,
    CHAR_BATTERY_STATUS2,
    CHAR_BATTERY_VOLTAGE,
    CHAR_BOOST,
    CHAR_CHARGE_CYCLES,
    CHAR_CHARGER_STATUS,
    CHAR_CURRENT_TEMP,
    CHAR_DESIGN_CAPACITY,
    CHAR_DISCHARGE_CYCLES,
    CHAR_FIRMWARE,
    CHAR_FULL_CAPACITY,
    CHAR_HEAT_OFF,
    CHAR_HEAT_ON,
    CHAR_HOURS,
    CHAR_LED_BRIGHTNESS,
    CHAR_MINUTES,
    CHAR_SERIAL_NUMBER,
    CHAR_STATUS1,
    CHAR_STATUS2,
    CHAR_SYSTEM_STATUS,
    CHAR_TARGET_TEMP,
    MASK_BOOST,
    MASK_CHARGE_LED_OFF,
    MASK_ERROR,
    MASK_FIND,
    MASK_HEATER,
    MASK_NEEDS_FACTORY_RESET,
    MASK_PERMANENT_BLUETOOTH,
    MASK_READY,
    MASK_SUPERBOOST,
    MASK_TARGET_REACHED,
    MASK_VIBRATION_OFF,
    CraftyDevice,
    CraftyState,
)

from .conftest import ADDRESS, FakeBleakClient, make_ble_device


def _u16(value: int) -> bytes:
    return struct.pack("<H", value)


CRAFTY_READS: dict[str, bytes] = {
    CHAR_CURRENT_TEMP: _u16(1795),
    CHAR_TARGET_TEMP: _u16(1850),
    CHAR_BOOST: _u16(100),
    CHAR_BATTERY: _u16(76),
    CHAR_LED_BRIGHTNESS: _u16(60),
    CHAR_AUTO_OFF_COUNTDOWN: _u16(95),
    CHAR_STATUS1: _u16(MASK_HEATER),
    CHAR_STATUS2: _u16(MASK_TARGET_REACHED),
    CHAR_SERIAL_NUMBER: b"CY12345678XYZ",
    CHAR_FIRMWARE: b"V02.51",
    CHAR_HOURS: _u16(42),
    CHAR_MINUTES: _u16(17),
}


class FakeCraftyClient(FakeBleakClient):
    """A Crafty: writes are stored as the new value, like the device does."""

    def __init__(self) -> None:
        """Start from a Crafty on current firmware, heating and at target."""
        super().__init__(reads=CRAFTY_READS)
        self.asked: list[str] = []

    def get_characteristic(self, uuid: str) -> object | None:
        """Serve what there is a value for, and the two heater commands."""
        if uuid in self.reads or uuid in (*CRAFTY_READS, CHAR_HEAT_ON, CHAR_HEAT_OFF):
            return super().get_characteristic(uuid)
        return None

    async def read_gatt_char(self, uuid: str) -> bytes:
        """Note every read."""
        self.asked.append(uuid)
        return await super().read_gatt_char(uuid)

    async def write_gatt_char(
        self, uuid: str, data: bytes, response: bool = True
    ) -> None:
        """Record the write and reflect it back."""
        self.writes.append((uuid, bytes(data)))
        self.acknowledged.append(response)
        if uuid not in (CHAR_HEAT_ON, CHAR_HEAT_OFF):
            self.reads[uuid] = bytes(data)


@pytest.fixture
def fake_client() -> FakeCraftyClient:
    """Hand the connection mock a Crafty."""
    return FakeCraftyClient()


def _device() -> CraftyDevice:
    device = CraftyDevice(ADDRESS)
    device.set_ble_device(make_ble_device())
    return device


async def test_a_poll_decodes_everything(
    fake_client: FakeCraftyClient, mock_establish_connection: AsyncMock
) -> None:
    """Every value lands where it should, in degrees and percent."""
    state = await _device().async_update()

    assert state.current_temperature == 179.5
    assert state.target_temperature == 185.0
    assert state.boost_offset == 10.0
    assert state.battery == 76
    assert state.led_brightness == 60
    assert state.auto_off_countdown == 95
    assert state.heater_on is True
    assert state.target_reached is True
    # The app keeps the first eight characters of the serial.
    assert state.serial_number == "CY123456"
    assert state.firmware_version == "V02.51"
    assert state.model == "Crafty"
    assert state.hours_of_operation == 42
    assert state.minutes_of_operation == 17
    assert state.controllable is True
    assert state.is_plus is False


async def test_a_fahrenheit_target_is_converted(
    fake_client: FakeCraftyClient, mock_establish_connection: AsyncMock
) -> None:
    """A Crafty showing Fahrenheit reports its target in tenths of a degree F."""
    fake_client.reads[CHAR_TARGET_TEMP] = _u16(3650)  # 365.0 F

    state = await _device().async_update()

    assert state.target_temperature == 185.0


async def test_a_crafty_plus_is_recognized(
    fake_client: FakeCraftyClient, mock_establish_connection: AsyncMock
) -> None:
    """Firmware major 3 and up is the Crafty+."""
    fake_client.reads[CHAR_FIRMWARE] = b"V03.10"

    state = await _device().async_update()

    assert state.is_plus is True
    assert state.model == "Crafty+"


async def test_old_firmware_cannot_be_controlled(
    fake_client: FakeCraftyClient, mock_establish_connection: AsyncMock
) -> None:
    """Below V02.51 the heater and settings are out of reach over Bluetooth."""
    fake_client.reads[CHAR_FIRMWARE] = b"V02.40"
    device = _device()
    await device.async_update()

    assert device.state.controllable is False
    with pytest.raises(DeviceConnectionError) as err:
        await device.async_turn_heater_on()
    assert err.value.kind is ConnectionFailure.WRITE_FAILED
    assert fake_client.writes == []


async def test_a_link_that_answers_nothing_is_rebuilt(
    fake_client: FakeCraftyClient, mock_establish_connection: AsyncMock
) -> None:
    """The same guard as the Volcano: no temperatures means a dead link."""
    fake_client.reads.clear()
    device = _device()

    with pytest.raises(DeviceConnectionError) as err:
        await device.async_update()

    assert err.value.kind is ConnectionFailure.NO_READS
    assert device.link_resets == 1


async def test_heater_commands(
    fake_client: FakeCraftyClient, mock_establish_connection: AsyncMock
) -> None:
    """On and off are two zero bytes to their own characteristics."""
    device = _device()
    await device.async_update()

    await device.async_turn_heater_off()
    assert device.state.heater_on is False
    await device.async_turn_heater_on()
    assert device.state.heater_on is True

    assert fake_client.writes == [
        (CHAR_HEAT_OFF, b"\x00\x00"),
        (CHAR_HEAT_ON, b"\x00\x00"),
    ]


@pytest.mark.parametrize(
    ("properties", "acknowledged"),
    [
        (["write"], True),
        (["write", "write-without-response"], True),
        (["write-without-response"], False),
        (["read"], True),
    ],
)
async def test_a_write_is_acknowledged_where_the_device_can(
    fake_client: FakeCraftyClient,
    mock_establish_connection: AsyncMock,
    properties: list[str],
    acknowledged: bool,
) -> None:
    """Asking for an acknowledgment the device never gives fails the write."""
    device = _device()
    await device.async_update()
    fake_client.properties[CHAR_HEAT_ON] = properties

    await device.async_turn_heater_on()

    assert fake_client.writes == [(CHAR_HEAT_ON, b"\x00\x00")]
    assert fake_client.acknowledged == [acknowledged]


async def test_setting_the_target_rewrites_the_boost(
    fake_client: FakeCraftyClient, mock_establish_connection: AsyncMock
) -> None:
    """The app always follows a target write with the current boost."""
    device = _device()
    await device.async_update()

    await device.async_set_target_temperature(250)  # clamped to 210

    assert fake_client.writes == [
        (CHAR_TARGET_TEMP, _u16(2100)),
        (CHAR_BOOST, _u16(100)),
    ]
    assert device.state.target_temperature == 210.0


async def test_setting_the_target_without_a_known_boost(
    fake_client: FakeCraftyClient, mock_establish_connection: AsyncMock
) -> None:
    """Nothing to preserve, so only the target is written."""
    device = _device()
    # Neither polled nor readable now.
    del fake_client.reads[CHAR_BOOST]

    await device.async_set_target_temperature(190)
    # A Fahrenheit target, 379 °F: rounded to the nearest degree.
    await device.async_set_target_temperature(192.78)

    assert fake_client.writes == [
        (CHAR_TARGET_TEMP, _u16(1900)),
        (CHAR_TARGET_TEMP, _u16(1930)),
    ]


async def test_the_boost_stays_inside_the_range(
    fake_client: FakeCraftyClient, mock_establish_connection: AsyncMock
) -> None:
    """Target plus boost may not pass 210, and boost is at least 1."""
    device = _device()
    await device.async_update()  # target 185

    await device.async_set_boost(40)
    assert fake_client.writes[-1] == (CHAR_BOOST, _u16(250))
    await device.async_set_boost(0)
    assert fake_client.writes[-1] == (CHAR_BOOST, _u16(10))
    # A delta of 19 °F arrives as 10.56 °C: rounded, not truncated.
    await device.async_set_boost(10.56)
    assert fake_client.writes[-1] == (CHAR_BOOST, _u16(110))


async def test_led_brightness(
    fake_client: FakeCraftyClient, mock_establish_connection: AsyncMock
) -> None:
    """Written as a plain percentage, clamped."""
    device = _device()

    await device.async_set_led_brightness(130)

    assert fake_client.writes == [(CHAR_LED_BRIGHTNESS, _u16(100))]
    assert device.state.led_brightness == 100


@pytest.mark.parametrize(
    ("method", "value", "expected"),
    [
        # Inverted bits: "on" clears them.
        ("async_set_vibration", False, MASK_TARGET_REACHED | MASK_VIBRATION_OFF),
        ("async_set_vibration", True, MASK_TARGET_REACHED),
        ("async_set_charge_led", False, MASK_TARGET_REACHED | MASK_CHARGE_LED_OFF),
        (
            "async_set_permanent_bluetooth",
            True,
            MASK_TARGET_REACHED | MASK_PERMANENT_BLUETOOTH,
        ),
    ],
)
async def test_settings_are_a_whole_word_read_modify_write(
    fake_client: FakeCraftyClient,
    mock_establish_connection: AsyncMock,
    method: str,
    value: bool,
    expected: int,
) -> None:
    """Register 2 is read, changed and written back whole, then re-read."""
    device = _device()
    await device.async_update()

    await getattr(device, method)(value)

    assert fake_client.writes == [(CHAR_STATUS2, _u16(expected))]
    assert device.state.status2 == expected


async def test_find_sets_its_bit(
    fake_client: FakeCraftyClient, mock_establish_connection: AsyncMock
) -> None:
    """Find is the same masked write, with bit 3."""
    device = _device()
    await device.async_update()

    await device.async_find()

    assert fake_client.writes == [(CHAR_STATUS2, _u16(MASK_TARGET_REACHED | MASK_FIND))]


async def test_an_unreadable_settings_register_is_not_written(
    fake_client: FakeCraftyClient, mock_establish_connection: AsyncMock
) -> None:
    """Writing a guessed word would clobber the other settings."""
    device = _device()
    await device.async_update()
    del fake_client.reads[CHAR_STATUS2]

    with pytest.raises(DeviceConnectionError):
        await device.async_set_vibration(True)
    assert fake_client.writes == []


async def test_notifications_update_and_tell_listeners(
    fake_client: FakeCraftyClient, mock_establish_connection: AsyncMock
) -> None:
    """Pushed values apply straight away."""
    device = _device()
    await device.async_update()
    pushed: list[CraftyState] = []
    device.register_callback(pushed.append)

    fake_client.notify_callbacks[CHAR_STATUS1](None, bytearray(_u16(0)))
    fake_client.notify_callbacks[CHAR_BATTERY](None, bytearray(_u16(50)))

    assert device.state.heater_on is False
    assert device.state.battery == 50
    assert len(pushed) == 2


def test_state_flags() -> None:
    """Each documented bit reads through; unknown registers stay unknown."""
    empty = CraftyState()
    assert empty.target_reached is None
    assert empty.fault_known is False
    assert empty.any_fault is False
    assert empty.vibration is None
    assert empty.charge_led is None
    assert empty.boost is None
    assert empty.controllable is False
    assert empty.is_plus is False

    busy = CraftyState(
        status1=MASK_BOOST | MASK_SUPERBOOST | MASK_ERROR | MASK_NEEDS_FACTORY_RESET,
        status2=MASK_VIBRATION_OFF | MASK_PERMANENT_BLUETOOTH,
    )
    assert busy.fault_known is True
    assert busy.any_fault is True
    assert busy.boost is True
    assert busy.superboost is True
    assert busy.needs_factory_reset is True
    assert busy.vibration is False
    assert busy.charge_led is True
    assert busy.permanent_bluetooth is True


async def test_a_setting_write_never_repeats_find(
    fake_client: FakeCraftyClient, mock_establish_connection: AsyncMock
) -> None:
    """Find stays set while the device buzzes; a write must not send it back."""
    device = _device()
    await device.async_update()
    fake_client.reads[CHAR_STATUS2] = _u16(MASK_TARGET_REACHED | MASK_FIND)
    fake_client.writes.clear()

    await device.async_set_vibration(False)

    assert fake_client.writes == [
        (CHAR_STATUS2, _u16(MASK_TARGET_REACHED | MASK_VIBRATION_OFF))
    ]


async def test_find_still_sets_its_own_bit(
    fake_client: FakeCraftyClient, mock_establish_connection: AsyncMock
) -> None:
    """Only Find's own write carries the find bit."""
    device = _device()
    await device.async_update()
    fake_client.writes.clear()

    await device.async_find()

    assert fake_client.writes == [(CHAR_STATUS2, _u16(MASK_TARGET_REACHED | MASK_FIND))]


async def test_a_setting_the_device_ignores_is_an_error(
    fake_client: FakeCraftyClient, mock_establish_connection: AsyncMock
) -> None:
    """An acknowledged write that changes nothing must not look applied."""
    device = _device()
    await device.async_update()
    fake_client.write_gatt_char = AsyncMock()  # accepts, changes nothing

    with pytest.raises(SettingNotConfirmedError):
        await device.async_set_vibration(False)

    assert fake_client.write_gatt_char.await_count == 1
    assert device.state.vibration is True


async def test_find_is_not_confirmed(
    fake_client: FakeCraftyClient, mock_establish_connection: AsyncMock
) -> None:
    """Its bit is a trigger, which may be clear again by the time it is read."""
    device = _device()
    await device.async_update()
    fake_client.write_gatt_char = AsyncMock()  # the bit never shows

    await device.async_find()

    assert fake_client.write_gatt_char.await_count == 1


async def test_a_boost_changed_on_the_device_survives_a_target_change(
    fake_client: FakeCraftyClient, mock_establish_connection: AsyncMock
) -> None:
    """The boost is read fresh, not taken from a poll up to 30 s old."""
    device = _device()
    await device.async_update()  # boost 10
    fake_client.reads[CHAR_BOOST] = _u16(150)  # changed on the device
    fake_client.writes.clear()

    await device.async_set_target_temperature(190)

    assert fake_client.writes == [
        (CHAR_TARGET_TEMP, _u16(1900)),
        (CHAR_BOOST, _u16(150)),
    ]
    assert device.state.boost_offset == 15.0


async def test_the_polled_boost_is_kept_when_the_read_fails(
    fake_client: FakeCraftyClient, mock_establish_connection: AsyncMock
) -> None:
    """Without a fresh read, the last polled boost is still written back."""
    device = _device()
    await device.async_update()  # boost 10
    del fake_client.reads[CHAR_BOOST]
    fake_client.writes.clear()

    await device.async_set_target_temperature(190)

    assert fake_client.writes == [
        (CHAR_TARGET_TEMP, _u16(1900)),
        (CHAR_BOOST, _u16(100)),
    ]


async def test_everything_off_is_just_the_heater(
    fake_client: FakeCraftyClient, mock_establish_connection: AsyncMock
) -> None:
    """A portable has no pump, and nothing is sent when it is already off."""
    device = _device()
    await device.async_update()

    await device.async_turn_everything_off()
    await device.async_turn_everything_off()

    assert [uuid for uuid, _ in fake_client.writes] == [CHAR_HEAT_OFF]


# -- what is read, and how often ---------------------------------------------


@pytest.fixture
def clock() -> Generator[Callable[[float], None]]:
    """Move the time the Crafty schedules its reads by."""
    now = [1000.0]

    def _advance(seconds: float) -> None:
        now[0] += seconds

    with patch(
        "custom_components.storzandbickel_ble.crafty.time.monotonic", lambda: now[0]
    ):
        yield _advance


async def test_pushed_values_are_not_read_on_every_poll(
    fake_client: FakeCraftyClient,
    mock_establish_connection: AsyncMock,
    clock: Callable[[float], None],
) -> None:
    """Between safety reads, a poll asks for the target and one register."""
    device = _device()
    await device.async_update()
    fake_client.asked.clear()

    clock(10)
    await device.async_update()
    assert fake_client.asked == [CHAR_TARGET_TEMP, CHAR_STATUS1]

    fake_client.asked.clear()
    clock(60)
    await device.async_update()
    assert {CHAR_CURRENT_TEMP, CHAR_STATUS2, CHAR_BATTERY} <= set(fake_client.asked)
    # These change by command or on the device only.
    assert CHAR_BOOST not in fake_client.asked

    fake_client.asked.clear()
    clock(600)
    await device.async_update()
    assert {CHAR_BOOST, CHAR_LED_BRIGHTNESS} <= set(fake_client.asked)


async def test_values_that_are_not_pushed_are_read_every_time(
    fake_client: FakeCraftyClient,
    mock_establish_connection: AsyncMock,
    clock: Callable[[float], None],
) -> None:
    """A device that refuses every subscription is polled as before."""
    device = _device()
    with patch.object(fake_client, "start_notify", side_effect=BleakError("no")):
        await device.async_update()
    fake_client.asked.clear()

    clock(10)
    await device.async_update()

    assert set(fake_client.asked) == {
        CHAR_TARGET_TEMP,
        CHAR_CURRENT_TEMP,
        CHAR_STATUS1,
        CHAR_STATUS2,
        CHAR_BATTERY,
        CHAR_AUTO_OFF_COUNTDOWN,
    }


async def test_a_dead_link_is_noticed_between_safety_reads(
    fake_client: FakeCraftyClient, mock_establish_connection: AsyncMock
) -> None:
    """The target failing is checked against the temperature first."""
    device = _device()
    await device.async_update()

    del fake_client.reads[CHAR_TARGET_TEMP]
    await device.async_update()  # the temperature still answers
    fake_client.reads.clear()
    with pytest.raises(DeviceConnectionError) as err:
        await device.async_update()

    assert err.value.kind is ConnectionFailure.NO_READS


async def test_a_new_link_reads_everything(
    fake_client: FakeCraftyClient, mock_establish_connection: AsyncMock
) -> None:
    """Whatever the schedule says, nothing is known about a new link."""
    device = _device()
    await device.async_update()
    await device.async_disconnect()
    fake_client.asked.clear()

    await device.async_update()

    assert {CHAR_CURRENT_TEMP, CHAR_BOOST, CHAR_FIRMWARE} <= set(fake_client.asked)


async def test_a_repeated_value_tells_nobody(
    fake_client: FakeCraftyClient, mock_establish_connection: AsyncMock
) -> None:
    """Ten identical notifications are no news; a different one is."""
    device = _device()
    await device.async_update()
    pushed: list[object] = []
    device.register_callback(pushed.append)

    for _ in range(10):
        fake_client.notify_callbacks[CHAR_BATTERY](None, bytearray(_u16(76)))
        fake_client.notify_callbacks[CHAR_STATUS1](None, bytearray(_u16(MASK_HEATER)))
    assert pushed == []

    fake_client.notify_callbacks[CHAR_BATTERY](None, bytearray(_u16(75)))
    assert len(pushed) == 1


async def test_a_failed_read_keeps_the_value_but_not_the_temperature(
    fake_client: FakeCraftyClient, mock_establish_connection: AsyncMock
) -> None:
    """An old battery level is close enough; an old temperature is not."""
    device = _device()
    with patch.object(fake_client, "start_notify", side_effect=BleakError("no")):
        await device.async_update()
        del fake_client.reads[CHAR_BATTERY], fake_client.reads[CHAR_CURRENT_TEMP]
        state = await device.async_update()

    assert state.battery == 76
    assert state.current_temperature is None


# -- ready ---------------------------------------------------------------------


def test_ready_uses_the_bit_that_stays() -> None:
    """Bit 2 of register 2 clears 2.4 s later; bit 8 of register 1 holds."""
    device = _device()
    device._apply(CHAR_STATUS2, _u16(MASK_TARGET_REACHED))
    # Firmware that has not shown bit 8: the vendor app's bit is all there is.
    device._apply(CHAR_STATUS1, _u16(MASK_HEATER))
    assert device.state.target_reached is True

    device._apply(CHAR_STATUS1, _u16(MASK_HEATER | MASK_READY))
    device._apply(CHAR_STATUS2, _u16(0))
    assert device.state.target_reached is True

    # From then on bit 8 alone decides.
    device._apply(CHAR_STATUS1, _u16(MASK_HEATER))
    device._apply(CHAR_STATUS2, _u16(MASK_TARGET_REACHED))
    assert device.state.target_reached is False


# -- status words, charging and battery ------------------------------------------


@pytest.mark.parametrize(
    ("words", "plugged_in", "charging"),
    [
        # Measured on a Crafty+ with firmware V04.26.
        ((0x2404, 0x0000, 0x0000), False, False),
        ((0x2405, 0x8084, 0x2000), True, True),
        ((0x2405, 0x80D4, 0x2000), True, False),
    ],
    ids=["unplugged", "charging", "full"],
)
async def test_charging_comes_from_the_status_words(
    fake_client: FakeCraftyClient,
    mock_establish_connection: AsyncMock,
    words: tuple[int, int, int],
    plugged_in: bool,
    charging: bool,
) -> None:
    """Plugged in and not full; none of the three is an error."""
    fake_client.reads |= dict(
        zip(
            (CHAR_SYSTEM_STATUS, CHAR_BATTERY_STATUS1, CHAR_BATTERY_STATUS2),
            map(_u16, words),
            strict=True,
        )
    )
    fake_client.reads[CHAR_CHARGER_STATUS] = _u16(2)

    state = await _device().async_update()

    assert state.plugged_in is plugged_in
    assert state.charging is charging
    assert state.any_fault is False
    # With the words there, the charger status nobody has confirmed is not read.
    assert CHAR_CHARGER_STATUS not in fake_client.asked


async def test_full_shows_without_waiting_for_a_poll(
    fake_client: FakeCraftyClient, mock_establish_connection: AsyncMock
) -> None:
    """The battery status word is pushed."""
    fake_client.reads |= {
        CHAR_SYSTEM_STATUS: _u16(0x2405),
        CHAR_BATTERY_STATUS1: _u16(0x8084),
        CHAR_BATTERY_STATUS2: _u16(0x2000),
    }
    device = _device()
    await device.async_update()

    fake_client.notify_callbacks[CHAR_BATTERY_STATUS1](None, bytearray(_u16(0x80D4)))

    assert device.state.charging is False


@pytest.mark.parametrize(
    ("value", "charging"), [(0, False), (1, False), (2, True), (None, None)]
)
async def test_older_firmware_uses_the_charger_status(
    fake_client: FakeCraftyClient,
    mock_establish_connection: AsyncMock,
    value: int | None,
    charging: bool | None,
) -> None:
    """Without the three words, 2 means charging; without it, unknown."""
    fake_client.reads[CHAR_FIRMWARE] = b"V02.40"
    # Served, but this firmware is not one the words are documented for.
    fake_client.reads[CHAR_SYSTEM_STATUS] = _u16(0x2405)
    if value is not None:
        fake_client.reads[CHAR_CHARGER_STATUS] = _u16(value)

    state = await _device().async_update()

    assert state.charging is charging
    assert CHAR_SYSTEM_STATUS not in fake_client.asked


def test_plugged_in_from_the_battery_when_the_system_word_is_missing() -> None:
    """Battery status 2 says so too, and full is still unknown without 1."""
    state = CraftyState(battery_status2=0x2000)
    assert state.plugged_in is True
    assert state.charging is None


@pytest.mark.parametrize(
    "state",
    [
        CraftyState(status1=0x2000),
        CraftyState(status1=0x0008),
        CraftyState(status1=0, system_status=0x0200),
        CraftyState(status1=0, system_status=0x0080),
        CraftyState(status1=0, battery_status1=0x0400),
        CraftyState(status1=0, battery_status1=0x0200),
    ],
)
def test_any_error_bit_is_an_error(state: CraftyState) -> None:
    """Each documented bit trips it on its own."""
    assert state.any_fault is True


async def test_battery_details_are_read_again_when_charging_changes(
    fake_client: FakeCraftyClient, mock_establish_connection: AsyncMock
) -> None:
    """On connect, then only when a charge starts or stops."""
    details = {
        CHAR_FULL_CAPACITY: _u16(2400),
        CHAR_DESIGN_CAPACITY: _u16(3000),
        CHAR_CHARGE_CYCLES: _u16(40),
        CHAR_DISCHARGE_CYCLES: _u16(41),
    }
    fake_client.reads |= details | {
        CHAR_SYSTEM_STATUS: _u16(0x2404),
        CHAR_BATTERY_STATUS1: _u16(0),
        CHAR_BATTERY_STATUS2: _u16(0),
    }
    device = _device()
    state = await device.async_update()
    assert state.battery_health == 80.0
    assert (state.charge_cycles, state.discharge_cycles) == (40, 41)

    fake_client.asked.clear()
    await device.async_update()
    assert not set(details) & set(fake_client.asked)

    fake_client.reads[CHAR_SYSTEM_STATUS] = _u16(0x2405)
    fake_client.reads[CHAR_CHARGE_CYCLES] = _u16(41)
    state = await device.async_update()
    assert set(details) <= set(fake_client.asked)
    assert state.charge_cycles == 41
    assert fake_client.writes == []


@pytest.mark.parametrize(("full", "design"), [(None, 3000), (2400, None), (2400, 0)])
def test_battery_health_needs_both_capacities(
    full: int | None, design: int | None
) -> None:
    """Unknown rather than a made-up percentage or a division by zero."""
    state = CraftyState(full_capacity=full, design_capacity=design)
    assert state.battery_health is None


async def test_extended_diagnostics(
    fake_client: FakeCraftyClient, mock_establish_connection: AsyncMock
) -> None:
    """Every documented battery and power value, None where it is not served."""
    fake_client.reads[CHAR_BATTERY_VOLTAGE] = _u16(3870)
    fake_client.reads[CHAR_BATTERY_CURRENT] = _u16(1200)
    device = _device()
    assert await device.async_read_extended_diagnostics() == {}
    mock_establish_connection.assert_not_called()

    await device.async_connect()
    values = await device.async_read_extended_diagnostics()

    assert values["0xb3"] == 3870
    assert values["0xe3"] == 1200
    assert values["0x13"] is None
    assert list(values)[-1] == "0x183"
