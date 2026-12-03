# Simple Kiosk

Hide Home Assistant's sidebar, header bar, menu button, search icon and Assist icon **per user**, configured entirely from the UI. Built for wall-mounted touchscreens.

- No YAML, no dashboard resources, no `?kiosk` URL parameters.
- Settings follow the **logged-in Home Assistant user**. The server resolves the user from the authenticated connection.
- Changes apply **live** to open browsers, so you don't need to reload the kiosk.
- The sidebar is hidden with **Home Assistant's own built-in kiosk mode** (the same one the Companion apps use), so it holds up across HA updates.

> Hiding UI elements is not access control. Give the kiosk its own **non-admin** user.

## What each option does

| Option | Effect |
|---|---|
| Hide sidebar | Turns on HA's built-in kiosk mode. Removes the sidebar and also the menu button, search icon, and edit/add buttons. |
| Hide menu button | Hides the hamburger button only. Use this if you keep the sidebar. |
| Hide header bar | Removes the whole dashboard top bar, including view tabs and all icons. Content moves up to fill the space. |
| Hide search icon | Hides search in the header or the ⋮ menu. |
| Hide Assist icon | Hides Assist in the header or the ⋮ menu. |

When the header is hidden, the view tabs go with it. To switch views, put navigation buttons on the dashboard (for example a button card with `tap_action: navigate`).

## Install (HACS)

1. HACS → ⋮ → **Custom repositories** → add `https://github.com/OWNER/simple-kiosk`, category **Integration**.
2. Download **Simple Kiosk** and restart Home Assistant.
3. **Settings → Devices & services → Add integration → Simple Kiosk**.
4. Open the integration → **Configure** → pick a user → turn on the elements to hide.

To change settings later, use **Configure** again. Turning every option off removes kiosk settings for that user.

## Dashboard control card

The integration also adds a **Simple Kiosk** card, so you can switch kiosk settings from a dashboard. It loads automatically; there's no resource to add. Find it in the card picker, or use YAML:

```yaml
type: custom:simple-kiosk-card
title: Wall panel      # optional
user: Kiosk            # optional: user name or id. Omit to get a user picker on the card.
```

- Each switch applies live to that user's open browsers. Tapping anywhere on a row toggles it.
- **Show all / Hide all** buttons flip everything at once.
- Only administrators can see or change settings. Other users see a short message, and the backend refuses their changes too.
- Menu button and search are shown greyed out when the sidebar is hidden, because HA's built-in kiosk mode already removes them.

## Getting back to the full UI on the kiosk

Log out and log in as a different user. To do maintenance on the kiosk device itself, tap **Show all** on the control card from your phone or another device; the kiosk updates immediately.

## Manual install

Copy `custom_components/simple_kiosk` into your `config/custom_components/` folder and restart.

## How it works

The integration serves `simple-kiosk.js` and registers it as a frontend module for every page. The module subscribes to `simple_kiosk/subscribe` over the existing websocket. For the sidebar it fires HA's `hass-kiosk-mode` event. For header elements it adds a small stylesheet to the dashboard (`hui-root`) and marks the search/Assist buttons as hidden after each render.

Tested against Home Assistant 2026.2 with the real frontend in headless Chrome.
