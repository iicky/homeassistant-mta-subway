"""Diagnostics support for the MTA Subway integration."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.helpers import entity_registry as er

from .const import CONF_LINE

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.update_coordinator import (
        TimestampDataUpdateCoordinator,
    )

    from . import MTASubwayConfigEntry

# The entry stores only the tracked line codes, which are public route names
# and the main thing a bug report needs, so the config is exported as is.
# Errors are reported by type only: pydantic messages embed upstream payload
# values. Entities are keyed by unique_id, since users can rename entity_ids.


def _feed_health(coordinator: TimestampDataUpdateCoordinator[Any]) -> dict[str, Any]:
    err = coordinator.last_exception
    cause = (err.__cause__ or err) if err else None
    last_success = coordinator.last_update_success_time
    interval = coordinator.update_interval
    return {
        "last_update_success": coordinator.last_update_success,
        "last_update_success_time": last_success.isoformat() if last_success else None,
        "update_interval_seconds": interval.total_seconds() if interval else None,
        "last_error_type": type(cause).__name__ if cause else None,
    }


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: MTASubwayConfigEntry,
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    data = entry.runtime_data
    routes = data.routes.data or {}
    alerts = data.alerts.data or []
    tracked: list[str] = entry.options.get(CONF_LINE) or entry.data[CONF_LINE]

    entities: list[dict[str, Any]] = []
    for reg in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id):
        state = hass.states.get(reg.entity_id)
        entities.append(
            {
                "unique_id": reg.unique_id,
                "platform": reg.domain,
                "disabled_by": reg.disabled_by,
                "state": state.state if state else None,
                "available": state is not None and state.state != STATE_UNAVAILABLE,
            }
        )

    return {
        "config_entry": {
            "data": dict(entry.data),
            "options": dict(entry.options),
        },
        "tracked_lines": {
            line: {
                "in_feed": line in routes,
                "has_direction_statuses": line in routes
                and routes[line].direction_statuses is not None,
                "alert_count": sum(1 for a in alerts if a.alert.affects_route(line)),
            }
            for line in tracked
        },
        "routes": {
            **_feed_health(data.routes),
            "count": len(routes),
            "lines": sorted(routes),
            "sample": (routes[next(iter(routes))].model_dump() if routes else None),
        },
        "alerts": {
            **_feed_health(data.alerts),
            "count": len(alerts),
            "alert_types": sorted(
                {a.alert.alert_type for a in alerts if a.alert.alert_type}
            ),
        },
        "entities": sorted(entities, key=lambda e: e["unique_id"]),
    }
