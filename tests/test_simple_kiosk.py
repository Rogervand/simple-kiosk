"""Tests for Simple Kiosk."""

from __future__ import annotations

import pytest

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.simple_kiosk.const import DOMAIN, JS_URL

ALL_OFF = {
    "hide_sidebar": False,
    "hide_menu_button": False,
    "hide_header": False,
    "hide_search": False,
    "hide_assist": False,
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


async def test_config_flow_single_instance(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT


async def test_options_and_websocket(hass: HomeAssistant, hass_ws_client, hass_admin_user, hass_read_only_user) -> None:
    assert await async_setup_component(hass, "http", {})
    entry = MockConfigEntry(domain=DOMAIN, options={"users": {}})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # Module is registered for every page.
    assert JS_URL in hass.data["frontend_extra_module_url"].urls

    # Configure the read-only user as a kiosk user via the options flow.
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"user": hass_read_only_user.id}
    )
    assert result["step_id"] == "elements"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"hide_sidebar": True, "hide_header": True}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options["users"][hass_read_only_user.id]["hide_header"] is True

    # Admin connection (the default ws client user) gets nothing hidden.
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/subscribe"})
    msg = await client.receive_json()
    assert msg["success"]
    msg = await client.receive_json()
    assert msg["event"] == ALL_OFF

    # Kiosk user's connection gets its own settings, resolved server-side.
    token = hass.auth.async_create_access_token(
        await hass.auth.async_create_refresh_token(hass_read_only_user, "https://example.com/")
    )
    kiosk = await hass_ws_client(hass, access_token=token)
    await kiosk.send_json({"id": 1, "type": f"{DOMAIN}/subscribe"})
    assert (await kiosk.receive_json())["success"]
    event = (await kiosk.receive_json())["event"]
    assert event == {**ALL_OFF, "hide_sidebar": True, "hide_header": True}

    # Changing options pushes an update live.
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"user": hass_read_only_user.id}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"hide_assist": True}
    )
    await hass.async_block_till_done()
    event = (await kiosk.receive_json())["event"]
    # Form defaults carry the existing values, so sidebar/header stay on.
    assert event == {
        **ALL_OFF, "hide_sidebar": True, "hide_header": True, "hide_assist": True
    }

    # Turning everything off removes the user.
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"user": hass_read_only_user.id}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], dict(ALL_OFF)
    )
    await hass.async_block_till_done()
    assert hass_read_only_user.id not in entry.options["users"]
    assert (await kiosk.receive_json())["event"] == ALL_OFF

    # Unloading removes the module and releases browsers.
    await hass.config_entries.options.async_init(entry.entry_id)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert JS_URL not in hass.data["frontend_extra_module_url"].urls


async def test_static_file_served(hass: HomeAssistant, hass_client) -> None:
    entry = MockConfigEntry(domain=DOMAIN, options={"users": {}})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_client()
    resp = await client.get(JS_URL)
    assert resp.status == 200
    assert "hass-kiosk-mode" in await resp.text()


async def test_admin_commands(hass: HomeAssistant, hass_ws_client, hass_admin_user, hass_read_only_user) -> None:
    assert await async_setup_component(hass, "http", {})
    entry = MockConfigEntry(domain=DOMAIN, options={"users": {}})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    admin = await hass_ws_client(hass)
    await admin.send_json({"id": 1, "type": f"{DOMAIN}/subscribe_all"})
    assert (await admin.receive_json())["success"]
    snap = (await admin.receive_json())["event"]
    assert snap["loaded"] is True
    ids = {u["id"] for u in snap["users"]}
    assert hass_read_only_user.id in ids

    # Partial update: only hide_header.
    await admin.send_json(
        {"id": 2, "type": f"{DOMAIN}/set", "user_id": hass_read_only_user.id, "hide_header": True}
    )
    got_result = got_event = False
    for _ in range(10):
        m = await admin.receive_json()
        if m.get("id") == 2:
            assert m["success"] and m["result"] == {**ALL_OFF, "hide_header": True}
            got_result = True
        elif m.get("id") == 1:
            user = next(u for u in m["event"]["users"] if u["id"] == hass_read_only_user.id)
            got_event = got_event or user["settings"]["hide_header"]
        if got_result and got_event:
            break
    assert got_result and got_event
    await hass.async_block_till_done()
    assert entry.options["users"][hass_read_only_user.id]["hide_header"] is True

    # Unknown user is rejected.
    await admin.send_json({"id": 3, "type": f"{DOMAIN}/set", "user_id": "nope", "hide_header": True})
    res = await admin.receive_json()
    while res.get("id") != 3:
        res = await admin.receive_json()  # skip any trailing events
    assert res["error"]["code"] == "not_found"

    # Non-admin cannot read or change settings.
    token = hass.auth.async_create_access_token(
        await hass.auth.async_create_refresh_token(hass_read_only_user, "https://example.com/")
    )
    kiosk = await hass_ws_client(hass, access_token=token)
    await kiosk.send_json({"id": 1, "type": f"{DOMAIN}/set", "user_id": hass_read_only_user.id, "hide_header": False})
    assert (await kiosk.receive_json())["error"]["code"] == "unauthorized"
    await kiosk.send_json({"id": 2, "type": f"{DOMAIN}/subscribe_all"})
    assert (await kiosk.receive_json())["error"]["code"] == "unauthorized"
