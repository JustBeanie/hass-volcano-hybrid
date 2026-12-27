"""Actions for the Storz & Bickel BLE integration.

Entity services cover the simple commands; these are the ones a script needs
that entities cannot give it: set a temperature and wait until the vaporizer
says it is there, with or without turning the heater on; connect and wait for
the link; and hand the vaporizer back with heat and air confirmed off. Each
fails loudly, so a script stops instead of carrying on past a step that did
not happen.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from homeassistant.components.climate.const import DOMAIN as CLIMATE_DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_DEVICE_ID, ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.service import (
    async_register_platform_entity_service,
    verify_domain_control,
)
from homeassistant.helpers.typing import VolDictType
from homeassistant.util.unit_conversion import (
    TemperatureConverter,
    TemperatureDeltaConverter,
)
import probatio as vol

from .const import DOMAIN, MAX_TEMP, MIN_TEMP
from .coordinator import StorzBickelConfigEntry, StorzBickelCoordinator
from .entity import StorzBickelEntity
from .heat_wait import (
    WAIT_DISCONNECTED,
    WAIT_HEATER_OFF,
    WAIT_TARGET_CHANGED,
    WAIT_TIMEOUT,
)

SERVICE_SET_TEMPERATURE = "set_temperature"
SERVICE_HEAT_TO = "heat_to"
SERVICE_CONNECT = "connect"
SERVICE_DISCONNECT = "disconnect"

ATTR_WAIT_UNTIL_REACHED = "wait_until_reached"
ATTR_WAIT = "wait"
ATTR_TIMEOUT = "timeout"
ATTR_TURN_ON = "turn_on"
ATTR_TOLERANCE = "tolerance"

# What the heat_to response gives as the reason, by the error it stands for.
REASON_REACHED = "reached"
REASONS = {
    WAIT_TIMEOUT: "timeout",
    WAIT_HEATER_OFF: "heater_off",
    WAIT_TARGET_CHANGED: "target_changed",
    WAIT_DISCONNECTED: "disconnected",
}

# A cold block takes several minutes to reach the top of the range.
HEAT_TIMEOUT: VolDictType = {
    vol.Optional(ATTR_TIMEOUT, default=600): vol.All(
        vol.Coerce(float), vol.Range(min=1, max=3600)
    )
}

DEVICE_SCHEMA = vol.Schema({vol.Optional(ATTR_DEVICE_ID): cv.string})

SET_TEMPERATURE_SCHEMA = DEVICE_SCHEMA.extend(
    {
        vol.Required(ATTR_TEMPERATURE): vol.All(
            vol.Coerce(float), vol.Range(min=MIN_TEMP, max=MAX_TEMP)
        ),
        vol.Optional(ATTR_WAIT_UNTIL_REACHED, default=False): cv.boolean,
        **HEAT_TIMEOUT,
    }
)

HEAT_TO_FIELDS: VolDictType = {
    vol.Optional(ATTR_TEMPERATURE): vol.Coerce(float),
    vol.Optional(ATTR_TURN_ON, default=True): cv.boolean,
    vol.Optional(ATTR_TOLERANCE, default=0): vol.All(
        vol.Coerce(float), vol.Range(min=0, max=50)
    ),
    **HEAT_TIMEOUT,
}

CONNECT_SCHEMA = DEVICE_SCHEMA.extend(
    {
        vol.Optional(ATTR_WAIT, default=True): cv.boolean,
        vol.Optional(ATTR_TIMEOUT, default=60): vol.All(
            vol.Coerce(float), vol.Range(min=1, max=900)
        ),
    }
)


def _coordinator(hass: HomeAssistant, call: ServiceCall) -> StorzBickelCoordinator:
    """Return the coordinator the call is for.

    With a single vaporizer the device can be left out; with more, the call
    has to say which, rather than guess.
    """
    loaded: list[StorzBickelConfigEntry] = [
        entry
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.state is ConfigEntryState.LOADED
    ]

    if (device_id := call.data.get(ATTR_DEVICE_ID)) is None:
        if len(loaded) == 1:
            return loaded[0].runtime_data
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="no_device" if not loaded else "ambiguous_device",
        )

    device = dr.async_get(hass).async_get(device_id)
    for entry in loaded:
        if device is not None and device.config_entry_id == entry.entry_id:
            return entry.runtime_data
    raise ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key="invalid_device",
        translation_placeholders={"device_id": device_id},
    )


def _in_range(coordinator: StorzBickelCoordinator, asked: float, unit: str) -> float:
    """Return a target in °C, refusing one the device cannot be set to."""
    celsius = TemperatureConverter.convert(asked, unit, UnitOfTemperature.CELSIUS)
    limits = (MIN_TEMP, coordinator.device.max_temp)
    if not limits[0] <= round(celsius, 1) <= limits[1]:
        low, high = (
            TemperatureConverter.convert(limit, UnitOfTemperature.CELSIUS, unit)
            for limit in limits
        )
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="target_out_of_range",
            translation_placeholders={
                "temperature": f"{asked:g}",
                "min_temp": f"{low:g}",
                "max_temp": f"{high:g}",
                "unit": unit,
            },
        )
    return celsius


async def _heat_to(entity: StorzBickelEntity, call: ServiceCall) -> ServiceResponse:
    """Heat to a temperature and wait for it.

    With a response asked for, a target that is not reached is an answer.
    Without one it is an error, so a script does not carry on. A command that
    cannot be sent is an error either way.
    """
    coordinator = entity.coordinator
    unit = entity.hass.config.units.temperature_unit
    asked: float | None = call.data.get(ATTR_TEMPERATURE)
    try:
        await coordinator.async_heat_to(
            None if asked is None else _in_range(coordinator, asked, unit),
            turn_on=call.data[ATTR_TURN_ON],
            seconds=call.data[ATTR_TIMEOUT],
            tolerance=TemperatureDeltaConverter.convert(
                call.data[ATTR_TOLERANCE], unit, UnitOfTemperature.CELSIUS
            ),
        )
    except HomeAssistantError as err:
        reason = REASONS.get(err.translation_key or "")
        if reason is None or not call.return_response:
            raise
        return {"reached": False, "reason": reason}
    return {"reached": True, "reason": REASON_REACHED}


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions. Called once, from async_setup."""

    async def _set_temperature(call: ServiceCall) -> None:
        coordinator = _coordinator(hass, call)
        temperature = call.data[ATTR_TEMPERATURE]
        # The schema allows the Volcano's range; a portable stops lower, and
        # would otherwise clamp without saying so.
        if temperature > (max_temp := coordinator.device.max_temp):
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="above_max_temp",
                translation_placeholders={
                    "temperature": f"{temperature:g}",
                    "max_temp": str(max_temp),
                },
            )
        await coordinator.async_set_temperature(temperature)
        if call.data[ATTR_WAIT_UNTIL_REACHED]:
            await coordinator.async_wait_until_reached(call.data[ATTR_TIMEOUT])

    async def _connect(call: ServiceCall) -> None:
        coordinator = _coordinator(hass, call)
        await coordinator.async_set_auto_connect(True)
        if call.data[ATTR_WAIT]:
            await coordinator.async_wait_connected(call.data[ATTR_TIMEOUT])

    async def _disconnect(call: ServiceCall) -> None:
        await _coordinator(hass, call).async_release()

    handlers: tuple[
        tuple[str, Callable[[ServiceCall], Awaitable[None]], vol.Schema], ...
    ] = (
        (SERVICE_SET_TEMPERATURE, _set_temperature, SET_TEMPERATURE_SCHEMA),
        (SERVICE_CONNECT, _connect, CONNECT_SCHEMA),
        (SERVICE_DISCONNECT, _disconnect, DEVICE_SCHEMA),
    )
    for name, handler, schema in handlers:
        # Read-only users may not drive the vaporizer, the same as its
        # entities: a user needs control of this integration's entities.
        guarded: Callable[[ServiceCall], Any] = verify_domain_control(DOMAIN)(handler)
        hass.services.async_register(DOMAIN, name, guarded, schema=schema)

    async_register_platform_entity_service(
        hass,
        DOMAIN,
        SERVICE_HEAT_TO,
        entity_domain=CLIMATE_DOMAIN,
        func=_heat_to,
        schema=HEAT_TO_FIELDS,
        supports_response=SupportsResponse.OPTIONAL,
    )
