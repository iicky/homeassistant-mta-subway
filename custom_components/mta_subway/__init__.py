"""The MTA Subway integration."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

# Imported from the package root, not homeassistant.components.http.server, so the
# integration keeps working on HA versions predating the http package split. The
# package root re-exports this symbol but omits it from __all__, hence the ignore.
from homeassistant.components.http import (
    StaticPathConfig,  # pyright: ignore[reportPrivateImportUsage]
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.helpers import config_validation as cv

from .const import DOMAIN, ICONS_BASE
from .coordinator import MTAAlertsCoordinator, MTASubwayCoordinator, MTASubwayData

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.typing import ConfigType

type MTASubwayConfigEntry = ConfigEntry[MTASubwayData]

PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.BINARY_SENSOR]

# Set up from the UI only; legacy YAML is imported through the sensor platform.
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]

_ICONS_DIR = Path(__file__).parent / "icons"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the bundled subway-bullet icons as static assets."""
    await hass.http.async_register_static_paths(
        [StaticPathConfig(ICONS_BASE, str(_ICONS_DIR), True)]
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: MTASubwayConfigEntry) -> bool:
    """Set up MTA Subway from a config entry."""
    routes = MTASubwayCoordinator(hass)
    alerts = MTAAlertsCoordinator(hass)
    await routes.async_config_entry_first_refresh()
    await alerts.async_config_entry_first_refresh()

    entry.runtime_data = MTASubwayData(routes=routes, alerts=alerts)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: MTASubwayConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_update_listener(
    hass: HomeAssistant, entry: MTASubwayConfigEntry
) -> None:
    """Reload the entry when options change."""
    await hass.config_entries.async_reload(entry.entry_id)
