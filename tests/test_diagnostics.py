"""Tests for the diagnostics dump."""

from __future__ import annotations

from unittest.mock import PropertyMock, patch

from bleak.exc import BleakError
from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry

from custom_components.storzandbickel_ble.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.storzandbickel_ble.volcano import CHAR_CURRENT_TEMP

from .conftest import ADDRESS, SERVICE_INFO, make_service_info


async def test_diagnostics_include_the_raw_wire_values(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """The raw bytes are the point of the dump.

    Every decoding bug found so far was diagnosed from these, not from states.
    """
    result = await async_get_config_entry_diagnostics(hass, loaded_entry)

    assert result["entry"]["version"] == 1
    assert result["state"]["raw"]["current_temperature"] == "4cffffff"
    assert result["state"]["raw"]["target_temperature"] == "02080000"
    assert result["state"]["target_temperature"] == 205.0
    assert result["coordinator"]["last_update_success"] is True
    assert result["coordinator"]["consecutive_failures"] == 0
    assert result["connection"]["connected"] is True


async def test_diagnostics_redact_hardware_identifiers(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """Diagnostics get pasted into public issues, so the MAC must not survive."""
    # Populate the connection block, otherwise its identifiers are None and
    # redaction has nothing to prove.
    with patch(
        "custom_components.storzandbickel_ble.diagnostics.async_last_service_info",
        return_value=SERVICE_INFO,
    ):
        result = await async_get_config_entry_diagnostics(hass, loaded_entry)

    assert result["entry"]["data"]["address"] == "**REDACTED**"
    assert result["state"]["serial_number"] == "**REDACTED**"
    assert result["connection"]["source"] == "**REDACTED**"
    assert result["connection"]["rssi"] == -60

    assert ADDRESS not in str(result)
    assert "VH38NHG700" not in str(result)


async def test_diagnostics_never_leak_a_nameless_advertisement(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """A device advertising without a local name must not leak its MAC.

    habluetooth reports the address as the name in that case, which slipped
    past redaction on real hardware because the test fixture always had a name.
    """
    nameless = make_service_info(name=ADDRESS)

    with patch(
        "custom_components.storzandbickel_ble.diagnostics.async_last_service_info",
        return_value=nameless,
    ):
        result = await async_get_config_entry_diagnostics(hass, loaded_entry)

    assert result["connection"]["advertised_name"] is None
    assert ADDRESS not in str(result)
    assert ADDRESS.lower() not in str(result).lower()


async def test_diagnostics_keep_a_real_advertised_name(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """A genuine name is kept, since it is useful and is not an identifier."""
    with patch(
        "custom_components.storzandbickel_ble.diagnostics.async_last_service_info",
        return_value=SERVICE_INFO,
    ):
        result = await async_get_config_entry_diagnostics(hass, loaded_entry)

    assert result["connection"]["advertised_name"] == "S&B VOLCANO H"


async def test_diagnostics_list_what_the_device_serves(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """From the table found when connecting, and empty without a link."""
    result = await async_get_config_entry_diagnostics(hass, loaded_entry)
    assert result["gatt"]["service"][CHAR_CURRENT_TEMP] == ["read", "write"]
    # Only the Crafty has more to read.
    assert result["extended"] == {}

    device = loaded_entry.runtime_data.device
    with patch.object(
        type(device._client), "services", PropertyMock(side_effect=BleakError("none"))
    ):
        assert device.gatt_table() == {}

    await device.async_disconnect()
    result = await async_get_config_entry_diagnostics(hass, loaded_entry)
    assert result["gatt"] == {}
