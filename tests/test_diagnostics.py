"""Tests for the diagnostics platform."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import aiohttp
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)

from custom_components.mta_subway.const import (
    ALERTS_API_URL,
    API_URL,
    CONF_LINE,
    DOMAIN,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from pytest_homeassistant_custom_component.test_util.aiohttp import (
        AiohttpClientMocker,
    )
    from pytest_homeassistant_custom_component.typing import ClientSessionGenerator


ROUTES_PAYLOAD: dict[str, object] = {
    "routes": {
        "1": {
            "id": "1",
            "name": "1",
            "color": "#ee352e",
            "status": "Delays",
            "scheduled": True,
            "direction_statuses": {"north": "Delays", "south": "Good Service"},
        },
        "L": {
            "id": "L",
            "name": "L",
            "color": "#a7a9ac",
            "status": "Good Service",
            "scheduled": True,
        },
    }
}

ALERTS_PAYLOAD: dict[str, object] = {
    "header": {},
    "entity": [
        {
            "id": "alert:1",
            "alert": {
                "active_period": [{"start": 1000000000}],
                "informed_entity": [{"agency_id": "MTASBWY", "route_id": "1"}],
                "header_text": {
                    "translation": [{"text": "Delay on 1", "language": "en"}]
                },
                "transit_realtime.mercury_alert": {"alert_type": "Delays"},
            },
        }
    ],
}


async def _setup(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, lines: list[str]
) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_LINE: lines}, unique_id=DOMAIN)
    entry.add_to_hass(hass)
    assert await async_setup_component(hass, "http", {})
    aioclient_mock.get(API_URL, json=ROUTES_PAYLOAD)
    aioclient_mock.get(ALERTS_API_URL, json=ALERTS_PAYLOAD)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _entity(diag: dict[str, Any], unique_id: str) -> dict[str, Any]:
    return next(e for e in diag["entities"] if e["unique_id"] == unique_id)


async def test_diagnostics_download(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """The UI download endpoint serializes a full, healthy dump."""
    entry = await _setup(hass, aioclient_mock, ["1", "L"])

    diag: dict[str, Any] = await get_diagnostics_for_config_entry(
        hass, hass_client, entry
    )

    assert diag["config_entry"]["data"] == {CONF_LINE: ["1", "L"]}
    for feed in ("routes", "alerts"):
        assert diag[feed]["last_update_success"] is True
        assert diag[feed]["last_update_success_time"] is not None
        assert diag[feed]["update_interval_seconds"] == 60
        assert diag[feed]["last_error_type"] is None
    assert diag["routes"]["lines"] == ["1", "L"]
    assert diag["routes"]["sample"]["id"] == "1"
    assert diag["alerts"]["count"] == 1
    assert diag["alerts"]["alert_types"] == ["Delays"]
    assert diag["tracked_lines"] == {
        "1": {"in_feed": True, "has_direction_statuses": True, "alert_count": 1},
        "L": {"in_feed": True, "has_direction_statuses": False, "alert_count": 0},
    }
    # Three status sensors and three alert binary sensors per line.
    assert len(diag["entities"]) == 12
    assert all("entity_id" not in e for e in diag["entities"])
    assert _entity(diag, "mta_subway_1_north")["state"] == "Delays"
    assert _entity(diag, "mta_subway_l_north")["available"] is False


async def test_diagnostics_explain_unavailable_line(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """A tracked line missing from the feed shows up as such, with its entities."""
    entry = await _setup(hass, aioclient_mock, ["1", "G"])

    diag: dict[str, Any] = await get_diagnostics_for_config_entry(
        hass, hass_client, entry
    )

    assert diag["tracked_lines"]["G"]["in_feed"] is False
    assert _entity(diag, "mta_subway_g")["available"] is False
    assert _entity(diag, "mta_subway_1")["available"] is True


async def test_diagnostics_report_feed_failure(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """After a failed poll the dump keeps the last good time and the error type."""
    entry = await _setup(hass, aioclient_mock, ["1"])
    routes = entry.runtime_data.routes
    last_good = routes.last_update_success_time

    aioclient_mock.clear_requests()
    aioclient_mock.get(API_URL, exc=aiohttp.ClientError("connection reset"))
    aioclient_mock.get(ALERTS_API_URL, json=ALERTS_PAYLOAD)
    await routes.async_refresh()
    await hass.async_block_till_done()

    diag: dict[str, Any] = await get_diagnostics_for_config_entry(
        hass, hass_client, entry
    )

    assert last_good is not None
    assert diag["routes"]["last_update_success"] is False
    assert diag["routes"]["last_update_success_time"] == last_good.isoformat()
    assert diag["routes"]["last_error_type"] == "ClientError"
    assert "connection reset" not in str(diag)
    assert diag["alerts"]["last_update_success"] is True
    assert _entity(diag, "mta_subway_1")["available"] is False
