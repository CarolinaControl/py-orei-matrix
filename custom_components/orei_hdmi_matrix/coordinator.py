"""Polls the matrix and shares its state with the entities."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import MatrixState, OreiClient, OreiError
from .const import (
    CONF_INPUTS,
    CONF_OUTPUTS,
    CONF_PROTOCOL,
    DOMAIN,
    SCAN_INTERVAL,
)
from .protocol import PROTOCOLS

_LOGGER = logging.getLogger(__name__)

type OreiConfigEntry = ConfigEntry[OreiCoordinator]


class OreiCoordinator(DataUpdateCoordinator[MatrixState]):
    """Keeps the matrix state up to date."""

    config_entry: OreiConfigEntry

    def __init__(self, hass: HomeAssistant, entry: OreiConfigEntry) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=SCAN_INTERVAL,
        )
        self.inputs = range(1, entry.data[CONF_INPUTS] + 1)
        self.outputs = range(1, entry.data[CONF_OUTPUTS] + 1)
        self.client = OreiClient(
            entry.data[CONF_HOST],
            entry.data[CONF_PORT],
            PROTOCOLS[entry.data[CONF_PROTOCOL]],
            entry.data[CONF_OUTPUTS],
        )

    async def _async_update_data(self) -> MatrixState:
        try:
            state = await self.client.get_state()
        except OreiError as err:
            raise UpdateFailed(str(err)) from err
        if self.data and len(state.routes) < len(self.data.routes):
            # In standby: keep showing the last known routes
            state = replace(state, routes=self.data.routes | state.routes)
        return state

    async def async_set_route(self, input_id: int, outputs: Iterable[int]) -> None:
        """Switch outputs to an input. Shows only what the matrix confirms."""
        try:
            state = await self.client.set_route(input_id, outputs)
        except OreiError as err:
            await self.async_request_refresh()
            raise HomeAssistantError(f"OREI matrix: {err}") from err
        self.async_set_updated_data(state)

    async def async_set_power(self, on: bool) -> None:
        """Turn the matrix on or off."""
        try:
            await self.client.set_power(on)
        except OreiError as err:
            await self.async_request_refresh()
            raise HomeAssistantError(f"OREI matrix: {err}") from err
        self.async_set_updated_data(replace(self.data, power=on))
