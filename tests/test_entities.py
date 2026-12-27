"""Tests for the entity platforms."""

from __future__ import annotations

from unittest.mock import AsyncMock

from homeassistant.components.climate import (
    ATTR_FAN_MODE,
    ATTR_HVAC_ACTION,
    DOMAIN as CLIMATE_DOMAIN,
    SERVICE_SET_FAN_MODE,
    SERVICE_SET_TEMPERATURE,
    HVACMode,
)
from homeassistant.components.light import ATTR_BRIGHTNESS, DOMAIN as LIGHT_DOMAIN
from homeassistant.components.number import (
    ATTR_VALUE,
    DOMAIN as NUMBER_DOMAIN,
    SERVICE_SET_VALUE,
)
from homeassistant.const import (
    ATTR_ENTITY_ID,
    ATTR_TEMPERATURE,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    Platform,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.storzandbickel_ble.sensor import (
    LAST_FAULT_NONE,
    LAST_FAULT_UNRECOGNIZED,
    _last_fault,
)
from custom_components.storzandbickel_ble.volcano import (
    CHAR_AUTO_OFF_SETTING,
    CHAR_BRIGHTNESS,
    CHAR_CURRENT_TEMP,
    CHAR_FAN_OFF,
    CHAR_FAN_ON,
    CHAR_HEAT_OFF,
    CHAR_HEAT_ON,
    CHAR_HISTORY1,
    CHAR_REGISTER2,
    CHAR_REGISTER3,
    CHAR_STATUS_REGISTER,
    CHAR_TARGET_TEMP,
    MASK_HEATER,
    MASK_TARGET_REACHED,
    VolcanoState,
)

from .conftest import RAW_CURRENT_TEMP_HOT, FakeBleakClient

CLIMATE = "climate.s_b_volcano_h"
SCREEN = "light.s_b_volcano_h_screen"


async def test_all_entities_are_created(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """Every platform contributes its entities to one device."""
    registry = er.async_get(hass)
    entities = er.async_entries_for_config_entry(registry, loaded_entry.entry_id)
    by_platform: dict[str, int] = {}
    for entity in entities:
        by_platform[entity.domain] = by_platform.get(entity.domain, 0) + 1

    assert by_platform == {
        Platform.BINARY_SENSOR: 4,
        Platform.BUTTON: 2,
        Platform.CLIMATE: 1,
        Platform.LIGHT: 1,
        Platform.NUMBER: 2,
        Platform.SENSOR: 22,
        Platform.SWITCH: 6,
        Platform.UPDATE: 1,
    }
    assert len({entity.device_id for entity in entities}) == 1


async def test_unique_ids_are_mac_based(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """Unique ids survive the entry being removed and re-added."""
    registry = er.async_get(hass)
    entities = er.async_entries_for_config_entry(registry, loaded_entry.entry_id)
    assert entities
    assert all(entity.unique_id.startswith("aa:bb:cc:dd:ee:ff_") for entity in entities)


async def test_climate_reports_idle_temperature_as_unknown(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """The -18 C sentinel is not surfaced as a temperature."""
    state = hass.states.get(CLIMATE)
    assert state is not None
    assert state.attributes["current_temperature"] is None
    assert state.attributes["temperature"] == 205.0
    assert state.state == HVACMode.OFF
    assert state.attributes[ATTR_HVAC_ACTION] == "off"


async def test_climate_heating_action(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """Turning the heater on below setpoint reports the heating action."""
    fake_client.reads[CHAR_CURRENT_TEMP] = (1500).to_bytes(4, "little")

    await hass.services.async_call(
        CLIMATE_DOMAIN,
        "set_hvac_mode",
        {ATTR_ENTITY_ID: CLIMATE, "hvac_mode": HVACMode.HEAT},
        blocking=True,
    )
    await hass.async_block_till_done()

    assert (CHAR_HEAT_ON, b"\x00") in fake_client.writes
    state = hass.states.get(CLIMATE)
    assert state.state == HVACMode.HEAT
    assert state.attributes["current_temperature"] == 150.0
    assert state.attributes[ATTR_HVAC_ACTION] == "heating"

    # Holding is the device's own call: its "target reached" bit, not a
    # comparison of the two temperatures.
    fake_client.reads[CHAR_CURRENT_TEMP] = RAW_CURRENT_TEMP_HOT
    fake_client.reads[CHAR_STATUS_REGISTER] = (
        MASK_HEATER | MASK_TARGET_REACHED
    ).to_bytes(2, "little")
    await loaded_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(CLIMATE).attributes[ATTR_HVAC_ACTION] == "idle"


async def test_climate_turn_off_and_fan_mode(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """The climate entity drives the heater and the fan."""
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        "set_hvac_mode",
        {ATTR_ENTITY_ID: CLIMATE, "hvac_mode": HVACMode.OFF},
        blocking=True,
    )
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_FAN_MODE,
        {ATTR_ENTITY_ID: CLIMATE, ATTR_FAN_MODE: "on"},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert (CHAR_HEAT_OFF, b"\x00") in fake_client.writes
    assert (CHAR_FAN_ON, b"\x00") in fake_client.writes
    assert hass.states.get(CLIMATE).attributes[ATTR_FAN_MODE] == "on"

    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_FAN_MODE,
        {ATTR_ENTITY_ID: CLIMATE, ATTR_FAN_MODE: "off"},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert (CHAR_FAN_OFF, b"\x00") in fake_client.writes


async def test_climate_set_temperature(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """Setting a temperature writes tenths of a degree as a 32-bit value."""
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_TEMPERATURE,
        {ATTR_ENTITY_ID: CLIMATE, ATTR_TEMPERATURE: 190},
        blocking=True,
    )
    await hass.async_block_till_done()

    assert (CHAR_TARGET_TEMP, (1900).to_bytes(4, "little")) in fake_client.writes
    assert hass.states.get(CLIMATE).attributes["temperature"] == 190.0


async def test_light_brightness_round_trips(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """Brightness survives the 0-255 to 0-100 conversion and is read back."""
    state = hass.states.get(SCREEN)
    assert state.state == "on"
    assert state.attributes[ATTR_BRIGHTNESS] == 178  # 70 %

    await hass.services.async_call(
        LIGHT_DOMAIN,
        SERVICE_TURN_ON,
        {ATTR_ENTITY_ID: SCREEN, ATTR_BRIGHTNESS: 255},
        blocking=True,
    )
    await hass.async_block_till_done()

    assert (CHAR_BRIGHTNESS, (100).to_bytes(2, "little")) in fake_client.writes
    assert hass.states.get(SCREEN).attributes[ATTR_BRIGHTNESS] == 255


async def test_light_turn_on_without_brightness_keeps_the_current_level(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """Turning the screen back on restores the level it was last set to."""
    await hass.services.async_call(
        LIGHT_DOMAIN, SERVICE_TURN_OFF, {ATTR_ENTITY_ID: SCREEN}, blocking=True
    )
    await hass.async_block_till_done()
    assert hass.states.get(SCREEN).state == "off"

    await hass.services.async_call(
        LIGHT_DOMAIN, SERVICE_TURN_ON, {ATTR_ENTITY_ID: SCREEN}, blocking=True
    )
    await hass.async_block_till_done()
    assert hass.states.get(SCREEN).state == "on"
    assert (CHAR_BRIGHTNESS, (70).to_bytes(2, "little")) in fake_client.writes


async def test_switches_drive_the_device(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """Each switch writes its characteristic."""
    registry = er.async_get(hass)
    for entity_id in (
        "switch.s_b_volcano_h_vibration",
        "switch.s_b_volcano_h_display_while_cooling",
        "switch.s_b_volcano_h_display_fahrenheit",
    ):
        registry.async_update_entity(entity_id, disabled_by=None)
    await hass.config_entries.async_reload(loaded_entry.entry_id)
    await hass.async_block_till_done()

    for entity_id, service in (
        ("switch.s_b_volcano_h_heater", SERVICE_TURN_ON),
        ("switch.s_b_volcano_h_fan", SERVICE_TURN_ON),
        ("switch.s_b_volcano_h_vibration", SERVICE_TURN_OFF),
        ("switch.s_b_volcano_h_display_while_cooling", SERVICE_TURN_OFF),
        ("switch.s_b_volcano_h_display_fahrenheit", SERVICE_TURN_ON),
    ):
        await hass.services.async_call(
            "switch", service, {ATTR_ENTITY_ID: entity_id}, blocking=True
        )
    await hass.async_block_till_done()

    written = {uuid for uuid, _ in fake_client.writes}
    assert CHAR_HEAT_ON in written
    assert CHAR_FAN_ON in written
    assert hass.states.get("switch.s_b_volcano_h_vibration").state == "off"
    # Both settings are inverted bits, so "off" SETS them (0x10000 flag).
    assert (CHAR_REGISTER3, (0x10400).to_bytes(4, "little")) in fake_client.writes
    assert (CHAR_REGISTER2, (0x11000).to_bytes(4, "little")) in fake_client.writes
    assert hass.states.get("switch.s_b_volcano_h_display_while_cooling").state == "off"
    # Fahrenheit is a plain bit: "on" sets it.
    assert (CHAR_REGISTER2, (0x10200).to_bytes(4, "little")) in fake_client.writes
    assert hass.states.get("switch.s_b_volcano_h_display_fahrenheit").state == "on"


async def test_numbers_write_to_the_device(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """The number entities set the target temperature and auto-off delay."""
    await hass.services.async_call(
        NUMBER_DOMAIN,
        SERVICE_SET_VALUE,
        {ATTR_ENTITY_ID: "number.s_b_volcano_h_target_temperature", ATTR_VALUE: 180},
        blocking=True,
    )
    await hass.services.async_call(
        NUMBER_DOMAIN,
        SERVICE_SET_VALUE,
        {ATTR_ENTITY_ID: "number.s_b_volcano_h_auto_off_time", ATTR_VALUE: 45},
        blocking=True,
    )
    await hass.async_block_till_done()

    assert (CHAR_TARGET_TEMP, (1800).to_bytes(4, "little")) in fake_client.writes
    assert (CHAR_AUTO_OFF_SETTING, (2700).to_bytes(2, "little")) in fake_client.writes
    assert hass.states.get("number.s_b_volcano_h_auto_off_time").state == "45"


async def test_diagnostic_sensors(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """Device information sensors report the decoded values."""
    registry = er.async_get(hass)
    for entity_id in (
        "sensor.s_b_volcano_h_status_register_1",
        "sensor.s_b_volcano_h_connection_status",
        "sensor.s_b_volcano_h_serial_number",
        "sensor.s_b_volcano_h_firmware_version",
    ):
        registry.async_update_entity(entity_id, disabled_by=None)
    await hass.config_entries.async_reload(loaded_entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get("sensor.s_b_volcano_h_serial_number").state == "VH38NHG700"
    assert (
        hass.states.get("sensor.s_b_volcano_h_firmware_version").state == "V01.03.00.00"
    )
    assert hass.states.get("sensor.s_b_volcano_h_hours_of_operation").state == "2721"
    assert hass.states.get("sensor.s_b_volcano_h_brightness").state == "70"
    assert (
        hass.states.get("sensor.s_b_volcano_h_connection_status").state == "Connected"
    )

    # The raw register sensor used to be stuck on "unknown" forever because its
    # work sat in async_update, which a CoordinatorEntity never calls.
    raw = hass.states.get("sensor.s_b_volcano_h_status_register_1")
    assert raw.state not in (None, "unknown")
    assert raw.attributes["current_temperature"] == "4cffffff"


async def test_light_before_the_first_brightness_read(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """Brightness and on/off are unknown, not guessed, until the device answers."""
    coordinator = loaded_entry.runtime_data
    coordinator.data.brightness = None
    coordinator.async_set_updated_data(coordinator.data)
    await hass.async_block_till_done()

    state = hass.states.get(SCREEN)
    assert state.state == "unknown"
    assert state.attributes.get(ATTR_BRIGHTNESS) is None


async def test_fault_and_service_mode_sensors(
    hass: HomeAssistant,
    mock_bluetooth: AsyncMock,
    config_entry: MockConfigEntry,
    fake_client: FakeBleakClient,
) -> None:
    """The status register bits drive the fault and service mode sensors."""
    # Fault 61 (heater and pump stopped) plus the pump interlock bit.
    fake_client.reads[CHAR_STATUS_REGISTER] = (0x4010).to_bytes(4, "little")
    # Service mode plus a heartbeat timeout.
    fake_client.reads[CHAR_REGISTER2] = (0x0048).to_bytes(4, "little")
    fake_client.reads[CHAR_HISTORY1] = b"6165000000000000"
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    fault = hass.states.get("binary_sensor.s_b_volcano_h_heater_pump_fault")
    assert fault.state == "on"
    assert fault.attributes["heater_fault"] is False
    assert fault.attributes["pump_interlock_fault"] is True
    assert fault.attributes["regulation_faults"] == ["heartbeat_timeout"]
    assert hass.states.get("binary_sensor.s_b_volcano_h_service_mode").state == "on"

    last = hass.states.get("sensor.s_b_volcano_h_last_fault")
    assert last.state == "heater_pump_timing_fault"
    assert last.attributes["code"] == 61
    assert [entry["code"] for entry in last.attributes["log"]] == [61, 65]
    assert last.attributes["log"][1]["hex"] == "0x41"
    assert last.attributes["error_history_1"] == b"6165000000000000".hex()


async def test_a_clean_device_reports_no_fault(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """An idle device with an empty log reports nothing wrong."""
    assert (
        hass.states.get("binary_sensor.s_b_volcano_h_heater_pump_fault").state == "off"
    )
    assert hass.states.get("binary_sensor.s_b_volcano_h_service_mode").state == "off"
    assert hass.states.get("sensor.s_b_volcano_h_last_fault").state == "none"


async def test_raw_register_sensors(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """Registers 2-5 and both logs are exposed as hex; a missing one is unknown."""
    registry = er.async_get(hass)
    sensors = {
        "status_register_2": "00000000",
        "status_register_4": "00000000",
        "status_register_5": "unknown",
        "error_history_1": b"0000000000000000".hex(),
    }
    for key in sensors:
        registry.async_update_entity(f"sensor.s_b_volcano_h_{key}", disabled_by=None)
    await hass.config_entries.async_reload(loaded_entry.entry_id)
    await hass.async_block_till_done()

    for key, expected in sensors.items():
        assert hass.states.get(f"sensor.s_b_volcano_h_{key}").state == expected


async def test_renamed_switches_keep_their_entity_ids(
    hass: HomeAssistant, mock_bluetooth: AsyncMock, config_entry: MockConfigEntry
) -> None:
    """The decoded switches keep the entity_ids they had as "Register 2/3"."""
    config_entry.add_to_hass(hass)
    registry = er.async_get(hass)
    for number in (2, 3):
        registry.async_get_or_create(
            "switch",
            "storzandbickel_ble",
            f"aa:bb:cc:dd:ee:ff_register{number}",
            suggested_object_id=f"s_b_volcano_h_register_{number}",
            config_entry=config_entry,
        )
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    for number in (2, 3):
        assert (
            registry.async_get_entity_id(
                "switch", "storzandbickel_ble", f"aa:bb:cc:dd:ee:ff_register{number}"
            )
            == f"switch.s_b_volcano_h_register_{number}"
        )


async def test_light_brightness_is_none_without_a_reading(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """The brightness property never invents a level the device did not report."""
    coordinator = loaded_entry.runtime_data
    coordinator.data.brightness = None

    light = hass.data["entity_components"][LIGHT_DOMAIN].get_entity(SCREEN)

    assert light.brightness is None


@pytest.mark.parametrize(
    ("history", "expected"),
    [
        (None, None),
        ("0000000000000000", LAST_FAULT_NONE),
        ("6100000000000000", "heater_pump_timing_fault"),
        ("9900000000000000", LAST_FAULT_UNRECOGNIZED),
    ],
)
def test_last_fault_names_the_newest_code(
    history: str | None, expected: str | None
) -> None:
    """Unknown codes are flagged, not guessed; an unread log is unknown."""
    assert _last_fault(VolcanoState(history1=history)) == expected


async def test_a_fahrenheit_step_always_moves_the_target(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, fake_client: FakeBleakClient
) -> None:
    """One °F is 0.56 °C, and the device stores whole °C."""
    hass.config.units = US_CUSTOMARY_SYSTEM
    coordinator = loaded_entry.runtime_data
    fake_client.reads[CHAR_TARGET_TEMP] = (1860).to_bytes(4, "little")
    await coordinator.async_refresh()
    climate_state = hass.states.get("climate.s_b_volcano_h")
    assert climate_state.attributes["temperature"] == 367
    assert climate_state.attributes["target_temp_step"] == 1

    async def _set(fahrenheit: float) -> float:
        await hass.services.async_call(
            "climate",
            "set_temperature",
            {ATTR_ENTITY_ID: "climate.s_b_volcano_h", "temperature": fahrenheit},
            blocking=True,
        )
        target: float = coordinator.device.state.target_temperature
        return target

    # What is shown already: no change.
    assert await _set(367) == 186
    # 185.56 °C would round back to 186.
    assert await _set(366) == 185
    # And 185.56 is up from here.
    assert await _set(366) == 186
    # An ordinary change is only rounded.
    assert await _set(379) == 193


@pytest.mark.parametrize("unit", ["°C", "°F"])
async def test_the_target_number_steps_by_one(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, unit: str
) -> None:
    """In the unit it is shown in."""
    entity_id = "number.s_b_volcano_h_target_temperature"
    er.async_get(hass).async_update_entity_options(
        entity_id, "number", {"unit_of_measurement": unit}
    )
    await hass.async_block_till_done()
    state = hass.states.get(entity_id)
    assert state.attributes["unit_of_measurement"] == unit
    assert state.attributes["step"] == 1

    value = {"°C": 192, "°F": 378}[unit]
    await hass.services.async_call(
        "number",
        "set_value",
        {ATTR_ENTITY_ID: entity_id, "value": value},
        blocking=True,
    )
    assert loaded_entry.runtime_data.device.state.target_temperature == 192
    assert float(hass.states.get(entity_id).state) == pytest.approx(value, abs=0.5)
