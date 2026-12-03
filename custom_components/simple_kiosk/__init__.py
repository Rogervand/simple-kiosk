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
    CARD_URL,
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
    websocket_api.async_register_command(hass, ws_subscribe_all)
    websocket_api.async_register_command(hass, ws_set)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Load the frontend module for every browser."""
    hass.data[DOMAIN] = entry
    add_extra_js_url(hass, JS_URL)
    add_extra_js_url(hass, CARD_URL)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    async_dispatcher_send(hass, SIGNAL_SETTINGS_UPDATED)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Stop loading the module and release any kiosk browsers."""
    remove_extra_js_url(hass, JS_URL)
    remove_extra_js_url(hass, CARD_URL)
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


async def _async_all_users(hass: HomeAssistant) -> dict[str, Any]:
    """Every real user with their settings, for the admin control card."""
    users = [
        u
        for u in await hass.auth.async_get_users()
        if not u.system_generated and u.is_active
    ]
    users.sort(key=lambda u: (u.name or "").lower())
    return {
        "loaded": DOMAIN in hass.data,
        "users": [
            {
                "id": u.id,
                "name": u.name or u.id,
                "is_admin": u.is_admin,
                "settings": settings_for_user(hass, u.id),
            }
            for u in users
        ],
    }


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/subscribe_all"})
@websocket_api.async_response
async def ws_subscribe_all(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Send all users' settings now and whenever they change (admin only)."""

    async def _send() -> None:
        connection.send_message(
            websocket_api.event_message(msg["id"], await _async_all_users(hass))
        )

    @callback
    def _changed() -> None:
        hass.async_create_task(_send())

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(
        hass, SIGNAL_SETTINGS_UPDATED, _changed
    )
    connection.send_result(msg["id"])
    await _send()


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/set",
        vol.Required("user_id"): str,
        **{vol.Optional(key): bool for key in ELEMENTS},
    }
)
@websocket_api.async_response
async def ws_set(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Change one user's settings (admin only). Omitted keys stay as they are."""
    entry: ConfigEntry | None = hass.data.get(DOMAIN)
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "Simple Kiosk is not set up")
        return
    user_id: str = msg["user_id"]
    if await hass.auth.async_get_user(user_id) is None:
        connection.send_error(msg["id"], "not_found", "User not found")
        return

    flags = settings_for_user(hass, user_id)
    flags.update({key: msg[key] for key in ELEMENTS if key in msg})
    users: dict[str, Any] = dict(entry.options.get(CONF_USERS, {}))
    if any(flags.values()):
        users[user_id] = flags
    else:
        users.pop(user_id, None)
    # Triggers the update listener, which pushes to every open browser.
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, CONF_USERS: users}
    )
    connection.send_result(msg["id"], flags)
