"""Setup screens."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import callback
from homeassistant.helpers import config_validation as cv

from .client import OreiClient, OreiError
from .const import DEFAULT_PORT, DOMAIN, INPUT_KEY, OUTPUT_KEY, PORTS
from .coordinator import OreiConfigEntry


def _connection_schema(defaults: Mapping[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(
                CONF_HOST, default=defaults.get(CONF_HOST, vol.UNDEFINED)
            ): cv.string,
            vol.Required(
                CONF_PORT, default=defaults.get(CONF_PORT, DEFAULT_PORT)
            ): cv.port,
        }
    )


def _names_schema(names: Mapping[str, Any]) -> vol.Schema:
    fields = {}
    for key, label in ((INPUT_KEY, "Input {}"), (OUTPUT_KEY, "Output {}")):
        for port in PORTS:
            name = key.format(port)
            default = names.get(name, label.format(port))
            fields[vol.Required(name, default=default)] = cv.string
    return vol.Schema(fields)


def _clean_names(user_input: dict[str, str]) -> tuple[dict[str, str], dict[str, str]]:
    """Trim the names and check them. Returns (names, errors)."""
    names = {key: value.strip() for key, value in user_input.items()}
    errors = {key: "empty_name" for key, value in names.items() if not value}
    seen: set[str] = set()
    for port in PORTS:
        # Source names are the picker's options, so each must be different
        key = INPUT_KEY.format(port)
        if names[key] and names[key].casefold() in seen:
            errors[key] = "duplicate_name"
        seen.add(names[key].casefold())
    return names, errors


async def _can_connect(user_input: dict[str, Any]) -> bool:
    try:
        await OreiClient(user_input[CONF_HOST], user_input[CONF_PORT]).get_state()
    except OreiError:
        return False
    return True


class OreiConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add or reconfigure a matrix."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the flow."""
        self._connection: dict[str, Any] = {}

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: OreiConfigEntry) -> OreiOptionsFlow:
        """Return the flow behind the Configure button."""
        return OreiOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the address."""
        errors = {}
        if user_input is not None:
            user_input[CONF_HOST] = user_input[CONF_HOST].strip()
            self._async_abort_entries_match({CONF_HOST: user_input[CONF_HOST]})
            if await _can_connect(user_input):
                self._connection = user_input
                return await self.async_step_names()
            errors["base"] = "cannot_connect"
        return self.async_show_form(
            step_id="user",
            data_schema=_connection_schema(user_input or {}),
            errors=errors,
        )

    async def async_step_names(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the source and TV names."""
        errors = {}
        if user_input is not None:
            names, errors = _clean_names(user_input)
            if not errors:
                return self.async_create_entry(
                    title="OREI HDS-808", data=self._connection, options=names
                )
        return self.async_show_form(
            step_id="names", data_schema=_names_schema(user_input or {}), errors=errors
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the address."""
        entry = self._get_reconfigure_entry()
        errors = {}
        if user_input is not None:
            user_input[CONF_HOST] = user_input[CONF_HOST].strip()
            if user_input[CONF_HOST] != entry.data[CONF_HOST]:
                self._async_abort_entries_match({CONF_HOST: user_input[CONF_HOST]})
            if await _can_connect(user_input):
                return self.async_update_reload_and_abort(entry, data=user_input)
            errors["base"] = "cannot_connect"
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_connection_schema(user_input or entry.data),
            errors=errors,
        )


class OreiOptionsFlow(OptionsFlowWithReload):
    """Rename sources and TVs."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the names."""
        errors = {}
        if user_input is not None:
            names, errors = _clean_names(user_input)
            if not errors:
                return self.async_create_entry(data=names)
        return self.async_show_form(
            step_id="init",
            data_schema=_names_schema(user_input or self.config_entry.options),
            errors=errors,
        )
