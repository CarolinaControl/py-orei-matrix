"""OREI HDMI matrix integration."""

from __future__ import annotations

import voluptuous as vol

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import (
    ATTR_INPUT_ID,
    ATTR_OUTPUT_ID,
    DOMAIN,
    MAX_PORTS,
    SERVICE_SET_ROUTE,
)
from .coordinator import OreiConfigEntry, OreiCoordinator

PLATFORMS = [Platform.SELECT, Platform.SWITCH]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

ATTR_CONFIG_ENTRY_ID = "config_entry_id"
SET_ROUTE_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_INPUT_ID): vol.All(vol.Coerce(int), vol.Range(1, MAX_PORTS)),
        vol.Required(ATTR_OUTPUT_ID): vol.All(
            cv.ensure_list,
            vol.Length(min=1),
            [vol.All(vol.Coerce(int), vol.Range(0, MAX_PORTS))],
        ),
        vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
    }
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the set_route action."""

    async def set_route(call: ServiceCall) -> None:
        entries: list[OreiConfigEntry] = hass.config_entries.async_loaded_entries(
            DOMAIN
        )
        if entry_id := call.data.get(ATTR_CONFIG_ENTRY_ID):
            entries = [entry for entry in entries if entry.entry_id == entry_id]
        if not entries:
            raise ServiceValidationError(
                "The OREI matrix is not set up or not connected"
            )
        if len(entries) > 1:
            raise ServiceValidationError(
                "There is more than one OREI matrix: set config_entry_id"
            )
        outputs = call.data[ATTR_OUTPUT_ID]
        coordinator = entries[0].runtime_data
        if 0 in outputs:
            outputs = coordinator.outputs
        input_id = call.data[ATTR_INPUT_ID]
        if input_id not in coordinator.inputs:
            raise ServiceValidationError(f"This matrix has no input {input_id}")
        if missing := set(outputs) - set(coordinator.outputs):
            raise ServiceValidationError(f"This matrix has no output {min(missing)}")
        await coordinator.async_set_route(input_id, outputs)

    hass.services.async_register(
        DOMAIN, SERVICE_SET_ROUTE, set_route, schema=SET_ROUTE_SCHEMA
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: OreiConfigEntry) -> bool:
    """Set up a matrix."""
    coordinator = OreiCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: OreiConfigEntry) -> bool:
    """Unload a matrix."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
