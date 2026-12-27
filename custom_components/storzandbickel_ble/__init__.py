"""The Storz & Bickel BLE integration."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.bluetooth import (
    BluetoothCallbackMatcher,
    BluetoothChange,
    BluetoothScanningMode,
    BluetoothServiceInfoBleak,
    async_ble_device_from_address,
    async_register_callback,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_ADDRESS, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.typing import ConfigType

from .const import (
    CONF_AUTO_CONNECT,
    CONF_FAN_ON_CONNECT,
    CONF_INITIAL_TEMP,
    CONF_MODEL,
    DOMAIN,
    MANUFACTURER_ID,
)
from .coordinator import StorzBickelConfigEntry, StorzBickelCoordinator
from .dashboard import async_register_card
from .deprecation import async_setup_deprecations
from .families import Family, create_device
from .migration import async_adopt_legacy, async_import_legacy_entries
from .other_integrations import async_finish_move, async_offer_moves
from .services import async_setup_services

_LOGGER = logging.getLogger(__name__)

# The integration is config-entry only. This rejects a stray `storzandbickel_ble:`
# block in configuration.yaml rather than silently ignoring it.
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.CLIMATE,
    Platform.LIGHT,
    Platform.NUMBER,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.UPDATE,
]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Watch for a device coming back while an entry is stuck retrying setup.

    An entry sets up without its vaporizer in range, but one that is in range
    and fails its first poll leaves the entry in ``SETUP_RETRY``, waiting out
    an exponential backoff -- observed at 29 minutes on a real instance.
    Nothing else notices the device return: the per-entry advertisement
    callback below is torn down along with the failed setup, so the watcher
    has to live at component scope, above any individual entry.
    """

    @callback
    def _async_device_seen(
        service_info: BluetoothServiceInfoBleak, change: BluetoothChange
    ) -> None:
        """Retry any entry for this address the moment it advertises again."""
        seen = dr.format_mac(service_info.address)
        for entry in hass.config_entries.async_entries(DOMAIN):
            if entry.state is not ConfigEntryState.SETUP_RETRY:
                continue
            address = entry.data.get(CONF_ADDRESS)
            if address and dr.format_mac(address) == seen:
                hass.config_entries.async_schedule_reload(entry.entry_id)

    async_register_callback(
        hass,
        _async_device_seen,
        BluetoothCallbackMatcher(manufacturer_id=MANUFACTURER_ID, connectable=True),
        BluetoothScanningMode.PASSIVE,
    )

    async_setup_services(hass)
    await async_register_card(hass)

    # Entries left under the pre-rename domain are brought across before
    # anything else, so their entity_ids survive.
    await async_import_legacy_entries(hass)
    # Devices another Storz & Bickel integration has are offered, never
    # taken: a repair asks first.
    async_offer_moves(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: StorzBickelConfigEntry) -> bool:
    """Set up a Storz & Bickel device from a config entry."""
    address: str = entry.data[CONF_ADDRESS]

    # Before anything can fail or register an entity: adoption has to land on
    # an entry with no entities of its own yet.
    await async_adopt_legacy(hass, entry)
    await async_finish_move(hass, entry)

    family = Family(entry.data.get(CONF_MODEL, Family.VOLCANO_HYBRID))
    device = create_device(family, address)

    ble_device = async_ble_device_from_address(hass, address, connectable=True)
    device.set_ble_device(ble_device)

    # The first refresh below connects through _ensure_client, so connecting
    # here as well was a second round trip and a second, differently worded
    # failure path for the same problem.
    coordinator = StorzBickelCoordinator(hass, entry, device, family)
    # Registered before anything connects, not left to async_unload_entry:
    # Home Assistant runs these when setup fails as well, and a link opened by
    # a setup that then failed would otherwise stay up with no owner, holding
    # the only connection the device allows.
    entry.async_on_unload(coordinator.async_shutdown_device)
    if device.sleeps or ble_device is None:
        # Unplugged, out of range or asleep: set up with whatever is known.
        # The advertisement callback below connects once it is heard.
        # Retrying setup instead left every entity unavailable meanwhile,
        # the ones that say why included.
        coordinator.data = device.state
        await coordinator.async_refresh()
    else:
        await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    # Follow the device around the mesh: whichever adapter or ESPHome proxy
    # hears it most recently is the one reconnects should go through.
    entry.async_on_unload(
        async_register_callback(
            hass,
            coordinator.async_set_ble_device,
            BluetoothCallbackMatcher(address=address, connectable=True),
            BluetoothScanningMode.PASSIVE,
        )
    )

    coordinator.reload_options = _reload_relevant(entry)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))

    if device.connected or not coordinator.auto_connect:
        await _async_apply_startup_options(entry, coordinator)
    else:
        _async_apply_on_first_link(hass, entry, coordinator)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # After the platforms: the repairs look the sensors up in the registry.
    async_setup_deprecations(hass, entry)
    return True


async def _async_apply_startup_options(
    entry: StorzBickelConfigEntry, coordinator: StorzBickelCoordinator
) -> None:
    """Start the fan and set the temperature, where the options ask for it.

    Applied once per entry setup rather than per BLE reconnect: a dropped
    link used to silently restart the fan and reset the target temperature.
    """
    try:
        if entry.options.get(CONF_FAN_ON_CONNECT):
            await coordinator.async_turn_fan_on()
        if (initial_temp := entry.options.get(CONF_INITIAL_TEMP)) is not None:
            await coordinator.async_set_temperature(initial_temp)
    except HomeAssistantError as err:
        # A convenience, not a condition of setup. Letting this through fails
        # the entry for good -- Home Assistant does not retry it -- over a
        # write that did not land.
        _LOGGER.warning(
            "Could not apply the startup options to %s: %s", entry.title, err
        )


@callback
def _async_apply_on_first_link(
    hass: HomeAssistant,
    entry: StorzBickelConfigEntry,
    coordinator: StorzBickelCoordinator,
) -> None:
    """Apply the startup options once a device that was away is connected."""

    @callback
    def _async_check() -> None:
        # Not on a push that arrives while the first poll is still running.
        if not (coordinator.device.connected and coordinator.last_update_success):
            return
        stop()
        entry.async_create_task(hass, _async_apply_startup_options(entry, coordinator))

    stop = coordinator.async_add_listener(_async_check)
    entry.async_on_unload(stop)


def _reload_relevant(entry: StorzBickelConfigEntry) -> dict[str, Any]:
    """Return the options whose change needs a reload to take effect.

    Auto-connect is applied live by its switch; reloading for it would drop
    and rebuild every entity just to flip one flag.
    """
    return {k: v for k, v in entry.options.items() if k != CONF_AUTO_CONNECT}


async def _async_options_updated(
    hass: HomeAssistant, entry: StorzBickelConfigEntry
) -> None:
    """Reload so changed startup behavior takes effect immediately."""
    if entry.runtime_data.reload_options == _reload_relevant(entry):
        return
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(
    hass: HomeAssistant, entry: StorzBickelConfigEntry
) -> bool:
    """Unload a config entry.

    The link is dropped by the callback async_setup_entry registered, which
    runs once this has succeeded.
    """
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
