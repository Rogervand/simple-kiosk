/*
 * Simple Kiosk frontend module.
 *
 * Loaded on every page by the simple_kiosk integration. It asks the backend
 * for the logged-in user's settings (the backend works out the user from the
 * authenticated websocket) and then:
 *   - hide_sidebar:   turns on Home Assistant's built-in kiosk mode
 *                     (window event "hass-kiosk-mode"), which HA itself uses
 *                     to remove the sidebar, menu button, search and edit tools.
 *   - hide_header, hide_menu_button, hide_search, hide_assist:
 *                     adds a small stylesheet to dashboards (<hui-root>) and
 *                     marks the matching header buttons as hidden.
 * Settings are pushed live, so changes in the integration's options apply
 * without reloading the kiosk browser.
 */

const LOG_PREFIX = "[simple-kiosk]";

// Icon paths used by the dashboard header (from @mdi/js). Buttons only carry
// their icon as a JS property, so the icon is the stable way to find them.
const ICON_SEARCH =
  "M9.5,3A6.5,6.5 0 0,1 16,9.5C16,11.11 15.41,12.59 14.44,13.73L14.71,14H15.5L20.5,19L19,20.5L14,15.5V14.71L13.73,14.44C12.59,15.41 11.11,16 9.5,16A6.5,6.5 0 0,1 3,9.5A6.5,6.5 0 0,1 9.5,3M9.5,5C7,5 5,7 5,9.5C5,12 7,14 9.5,14C12,14 14,12 14,9.5C14,7 12,5 9.5,5Z";
const ICON_ASSIST =
  "M9,22A1,1 0 0,1 8,21V18H4A2,2 0 0,1 2,16V4C2,2.89 2.9,2 4,2H20A2,2 0 0,1 22,4V16A2,2 0 0,1 20,18H13.9L10.2,21.71C10,21.9 9.75,22 9.5,22V22H9M10,16V19.08L13.08,16H20V4H4V16H10M17,11H15V9H17V11M13,11H11V9H13V11M9,11H7V9H9V11Z";
// Keys of the same items when they're moved into the overflow menu (narrow screens).
const KEY_SEARCH = "ui.panel.lovelace.menu.search_home_assistant";
const KEY_ASSIST = "ui.panel.lovelace.menu.assist_tooltip";

const HIDDEN_ATTR = "data-simple-kiosk-hidden";

const settings = {
  hide_sidebar: false,
  hide_menu_button: false,
  hide_header: false,
  hide_search: false,
  hide_assist: false,
};

let kioskEnabledByUs = false;
const rootSheet = new CSSStyleSheet();
const huiRoots = new Set();

/* ---------- helpers ---------- */

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function waitFor(fn, timeoutMs = 60000, intervalMs = 100) {
  const start = Date.now();
  for (;;) {
    const value = fn();
    if (value) return value;
    if (Date.now() - start > timeoutMs) return undefined;
    await sleep(intervalMs);
  }
}

function getHaElement() {
  return document.querySelector("home-assistant");
}

/* ---------- built-in kiosk mode (sidebar) ---------- */

async function applyBuiltInKiosk() {
  const ha = getHaElement();
  if (!ha) return;
  const want = settings.hide_sidebar;

  if (!want) {
    // Only turn it off if we turned it on, so we don't fight the Companion app.
    if (kioskEnabledByUs) {
      window.dispatchEvent(
        new CustomEvent("hass-kiosk-mode", { detail: { enable: false } })
      );
      kioskEnabledByUs = false;
    }
    return;
  }

  // HA attaches its listener after its first render; retry until it sticks.
  for (let i = 0; i < 100; i++) {
    if (!settings.hide_sidebar) return;
    if (ha.hass?.kioskMode === true) {
      kioskEnabledByUs = true;
      return;
    }
    window.dispatchEvent(
      new CustomEvent("hass-kiosk-mode", { detail: { enable: true } })
    );
    await sleep(i < 10 ? 50 : 250);
  }
  console.warn(LOG_PREFIX, "could not enable built-in kiosk mode");
}

/* ---------- dashboard header (hui-root) ---------- */

function buildRootCss() {
  const rules = [`[${HIDDEN_ATTR}] { display: none !important; }`];
  if (settings.hide_header) {
    rules.push(
      `:host { --header-height: 0px !important; }`,
      `.header { display: none !important; }`
    );
  }
  if (settings.hide_menu_button) {
    rules.push(`ha-menu-button { display: none !important; }`);
  }
  return rules.join("\n");
}

function attachSheet(root) {
  const sr = root.shadowRoot;
  if (!sr) return;
  if (!sr.adoptedStyleSheets.includes(rootSheet)) {
    sr.adoptedStyleSheets = [...sr.adoptedStyleSheets, rootSheet];
  }
}

function markButtons(root) {
  const sr = root.shadowRoot;
  if (!sr) return;

  // Header buttons (wide screens).
  for (const btn of sr.querySelectorAll(".action-items ha-icon-button")) {
    const hide =
      (settings.hide_search && btn.path === ICON_SEARCH) ||
      (settings.hide_assist && btn.path === ICON_ASSIST);
    btn.toggleAttribute(HIDDEN_ATTR, hide);
  }

  // Overflow menu items (narrow screens).
  for (const dropdown of sr.querySelectorAll(".action-items ha-dropdown")) {
    const items = [...dropdown.querySelectorAll("ha-dropdown-item")];
    if (!items.length) continue;
    let visible = 0;
    for (const item of items) {
      const key = item.data?.key;
      const hide =
        (settings.hide_search && key === KEY_SEARCH) ||
        (settings.hide_assist && key === KEY_ASSIST);
      item.toggleAttribute(HIDDEN_ATTR, hide);
      if (!hide) visible++;
    }
    // Don't leave an empty "⋮" menu behind. Only applies to the overflow menu
    // (its items carry an action), not to "+ Add" style sub-menus.
    const isOverflow = dropdown.querySelector("#dashboardmenu");
    if (isOverflow) dropdown.toggleAttribute(HIDDEN_ATTR, visible === 0);
  }
}

function syncPanelHost(root) {
  // Dashboards are wrapped by a panel element (ha-panel-lovelace,
  // ha-panel-home, ...). Some panels place their own bars below the header
  // using --header-height, so zero it there as well.
  const host = root.getRootNode()?.host;
  if (!host || !host.localName?.startsWith("ha-panel-")) return;
  if (settings.hide_header) {
    host.style.setProperty("--header-height", "0px");
    host.toggleAttribute("data-simple-kiosk-header", true);
  } else if (host.hasAttribute("data-simple-kiosk-header")) {
    host.style.removeProperty("--header-height");
    host.removeAttribute("data-simple-kiosk-header");
  }
}

function refreshRoot(root) {
  attachSheet(root);
  markButtons(root);
  syncPanelHost(root);
}

function refreshAllRoots() {
  rootSheet.replaceSync(buildRootCss());
  for (const root of huiRoots) {
    if (root.isConnected) refreshRoot(root);
    else huiRoots.delete(root);
  }
}

async function hookHuiRoot() {
  // The dashboard panel is lazy-loaded; wait until its element exists.
  await customElements.whenDefined("hui-root");
  const proto = customElements.get("hui-root").prototype;
  if (proto.__simpleKioskPatched) return;
  proto.__simpleKioskPatched = true;

  // Re-apply after every render so buttons that move between the header and
  // the overflow menu (or get reused by Lit) are always marked correctly.
  const origUpdated = proto.updated;
  proto.updated = function (changed) {
    if (origUpdated) origUpdated.call(this, changed);
    huiRoots.add(this);
    try {
      refreshRoot(this);
    } catch (err) {
      console.warn(LOG_PREFIX, err);
    }
  };
  const origDisconnected = proto.disconnectedCallback;
  proto.disconnectedCallback = function () {
    huiRoots.delete(this);
    if (origDisconnected) origDisconnected.call(this);
  };

  // Catch any hui-root that rendered before the hook was installed.
  findHuiRoots(document).forEach((r) => {
    huiRoots.add(r);
    refreshRoot(r);
  });
}

function findHuiRoots(node, found = []) {
  if (!node) return found;
  if (node.localName === "hui-root") found.push(node);
  const kids = node.shadowRoot
    ? [...node.shadowRoot.children, ...node.children]
    : [...(node.children || [])];
  for (const k of kids) findHuiRoots(k, found);
  return found;
}

/* ---------- settings subscription ---------- */

function applySettings(next) {
  for (const key of Object.keys(settings)) settings[key] = next?.[key] === true;
  refreshAllRoots();
  applyBuiltInKiosk();
}

async function main() {
  rootSheet.replaceSync(buildRootCss());
  hookHuiRoot();

  await customElements.whenDefined("home-assistant");
  const ha = await waitFor(() => {
    const el = getHaElement();
    return el?.hass?.connection ? el : undefined;
  });
  if (!ha) {
    console.warn(LOG_PREFIX, "Home Assistant connection not found");
    return;
  }

  const subscribe = (conn) =>
    conn
      .subscribeMessage(applySettings, { type: "simple_kiosk/subscribe" })
      .catch((err) => console.warn(LOG_PREFIX, "subscribe failed", err));

  // home-assistant-js-websocket re-sends subscriptions after a reconnect.
  await subscribe(ha.hass.connection);
}

main();
