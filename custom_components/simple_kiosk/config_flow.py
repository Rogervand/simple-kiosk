"""Config and options flow for Simple Kiosk."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import CONF_USER, CONF_USERS, DOMAIN, ELEMENTS


class SimpleKioskConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add the integration. Per-user settings live in the options flow."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(
                title="Simple Kiosk", data={}, options={CONF_USERS: {}}
            )
        return self.async_show_form(step_id="user")

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return SimpleKioskOptionsFlow()


class SimpleKioskOptionsFlow(OptionsFlow):
    """Pick a user, then choose which elements to hide for them."""

    def __init__(self) -> None:
        self._user_id: str | None = None
        self._user_name: str = ""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        users = [
            u
            for u in await self.hass.auth.async_get_users()
            if not u.system_generated and u.is_active
        ]
        configured = self.config_entry.options.get(CONF_USERS, {})

        if user_input is not None:
            self._user_id = user_input[CONF_USER]
            self._user_name = next(
                (u.name or u.id for u in users if u.id == self._user_id),
                self._user_id,
            )
            return await self.async_step_elements()

        options = [
            SelectOptionDict(
                value=u.id,
                label=(u.name or u.id)
                + (" (kiosk settings active)" if any(configured.get(u.id, {}).values()) else ""),
            )
            for u in sorted(users, key=lambda u: (u.name or "").lower())
        ]
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_USER): SelectSelector(
                        SelectSelectorConfig(
                            options=options, mode=SelectSelectorMode.DROPDOWN
                        )
                    )
                }
            ),
        )

    async def async_step_elements(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        assert self._user_id is not None
        users: dict[str, dict[str, bool]] = dict(
            self.config_entry.options.get(CONF_USERS, {})
        )

        if user_input is not None:
            flags = {key: bool(user_input.get(key, False)) for key in ELEMENTS}
            if any(flags.values()):
                users[self._user_id] = flags
            else:
                users.pop(self._user_id, None)
            return self.async_create_entry(data={CONF_USERS: users})

        current = users.get(self._user_id, {})
        return self.async_show_form(
            step_id="elements",
            data_schema=vol.Schema(
                {
                    vol.Optional(key, default=current.get(key, False)): BooleanSelector()
                    for key in ELEMENTS
                }
            ),
            description_placeholders={"user": self._user_name},
        )
