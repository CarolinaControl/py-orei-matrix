"""Shared entity code."""

from homeassistant.const import CONF_MODEL
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import OreiCoordinator


class OreiEntity(CoordinatorEntity[OreiCoordinator]):
    """An entity on the matrix device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: OreiCoordinator, key: str) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            manufacturer="OREI",
            model=coordinator.config_entry.data.get(CONF_MODEL) or None,
            name="HDMI Matrix",
        )
