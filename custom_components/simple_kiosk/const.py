"""Constants for Simple Kiosk."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "simple_kiosk"
VERSION: Final = "1.1.0"

# URL the frontend module is served from.
URL_BASE: Final = "/simple_kiosk_static"
JS_FILENAME: Final = "simple-kiosk.js"
JS_URL: Final = f"{URL_BASE}/{JS_FILENAME}?v={VERSION}"
CARD_URL: Final = f"{URL_BASE}/simple-kiosk-card.js?v={VERSION}"

# Dispatcher signal fired when settings change so open browsers update live.
SIGNAL_SETTINGS_UPDATED: Final = f"{DOMAIN}_settings_updated"

# Options layout: {"users": {"<user_id>": {"hide_sidebar": bool, ...}}}
CONF_USERS: Final = "users"
CONF_USER: Final = "user"

HIDE_SIDEBAR: Final = "hide_sidebar"
HIDE_MENU_BUTTON: Final = "hide_menu_button"
HIDE_HEADER: Final = "hide_header"
HIDE_SEARCH: Final = "hide_search"
HIDE_ASSIST: Final = "hide_assist"

ELEMENTS: Final = (
    HIDE_SIDEBAR,
    HIDE_MENU_BUTTON,
    HIDE_HEADER,
    HIDE_SEARCH,
    HIDE_ASSIST,
)
