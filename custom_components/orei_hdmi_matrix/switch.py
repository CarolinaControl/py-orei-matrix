"""Matrix power switch."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchDeviceClass, SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import OreiConfigEntry, OreiCoordinator
from .entity import OreiEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OreiConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the power switch."""
    async_add_entities([OreiPowerSwitch(entry.runtime_data)])


class OreiPowerSwitch(OreiEntity, SwitchEntity):
    """Turns the matrix on and off."""

    _attr_device_class = SwitchDeviceClass.SWITCH
    _attr_translation_key = "power"

    def __init__(self, coordinator: OreiCoordinator) -> None:
        """Initialize the switch."""
        super().__init__(coordinator, "power")
        self.entity_id = "switch.orei_hdmi_matrix_power"

    @property
    def is_on(self) -> bool | None:
        """Return whether the matrix is on."""
        return self.coordinator.data.power

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the matrix on."""
        await self.coordinator.async_set_power(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the matrix off."""
        await self.coordinator.async_set_power(False)
