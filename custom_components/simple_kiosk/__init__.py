"""Simple Kiosk: hide Home Assistant UI elements per user.

The integration does three things:
1. Serves a small frontend module and loads it on every page (no YAML or
   dashboard resource needed).
2. Stores, per Home Assistant user, which UI elements to hide.
3. Exposes a websocket subscription that returns the settings for the user
   who owns the connection. The user is resolved server-side from the
   authenticated connection, so a browser can't ask for someone else's
   settings.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.components.frontend import add_extra_js_url, remove_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import (
    async_dispatcher_connect,
    async_dispatcher_send,
)
from homeassistant.helpers.typing import ConfigType

from .const import (
    CONF_USERS,
    DOMAIN,
    ELEMENTS,
    JS_URL,
    SIGNAL_SETTINGS_UPDATED,
    URL_BASE,
)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the static path and websocket command once."""
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(
                URL_BASE,
                str(Path(__file__).parent / "frontend"),
                cache_headers=False,
            )
        ]
    )
    websocket_api.async_register_command(hass, ws_subscribe)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Load the frontend module for every browser."""
    hass.data[DOMAIN] = entry
    add_extra_js_url(hass, JS_URL)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    async_dispatcher_send(hass, SIGNAL_SETTINGS_UPDATED)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Stop loading the module and release any kiosk browsers."""
    remove_extra_js_url(hass, JS_URL)
    hass.data.pop(DOMAIN, None)
    # Open browsers keep the module until reload; tell them nothing is hidden.
    async_dispatcher_send(hass, SIGNAL_SETTINGS_UPDATED)
    return True


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Push new settings to every connected browser."""
    async_dispatcher_send(hass, SIGNAL_SETTINGS_UPDATED)


@callback
def settings_for_user(hass: HomeAssistant, user_id: str | None) -> dict[str, bool]:
    """Return the hide flags for a user (all False if not configured)."""
    result = dict.fromkeys(ELEMENTS, False)
    entry: ConfigEntry | None = hass.data.get(DOMAIN)
    if entry is None or user_id is None:
        return result
    stored: dict[str, Any] = entry.options.get(CONF_USERS, {}).get(user_id, {})
    for key in ELEMENTS:
        result[key] = bool(stored.get(key, False))
    return result


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/subscribe"})
@callback
def ws_subscribe(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Send this user's settings now and whenever they change."""
    user_id = connection.user.id if connection.user else None

    @callback
    def _send() -> None:
        connection.send_message(
            websocket_api.event_message(msg["id"], settings_for_user(hass, user_id))
        )

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(
        hass, SIGNAL_SETTINGS_UPDATED, _send
    )
    connection.send_result(msg["id"])
    _send()
