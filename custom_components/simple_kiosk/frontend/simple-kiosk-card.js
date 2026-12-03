/*
 * Simple Kiosk control card: custom:simple-kiosk-card
 *
 * Loaded automatically by the simple_kiosk integration (no dashboard
 * resource needed). Lets an administrator turn kiosk elements on and off
 * for any Home Assistant user. Changes apply live to that user's browsers.
 *
 * Config:
 *   type: custom:simple-kiosk-card
 *   title: Kiosk            # optional
 *   user: Wall Panel        # optional: user name or id; omit to show a user picker
 */

const ELEMENTS = [
  {
    key: "hide_sidebar",
    label: "Hide sidebar",
    icon: "mdi:page-layout-sidebar-left",
    hint: "Also hides menu button, search and edit",
  },
  { key: "hide_header", label: "Hide header bar", icon: "mdi:page-layout-header" },
  { key: "hide_menu_button", label: "Hide menu button", icon: "mdi:menu" },
  { key: "hide_search", label: "Hide search icon", icon: "mdi:magnify" },
  { key: "hide_assist", label: "Hide Assist icon", icon: "mdi:comment-processing-outline" },
];

const STYLE = `
  ha-card { padding-bottom: 8px; }
  .header {
    display: flex; align-items: center; justify-content: space-between;
    gap: 12px; padding: 16px 16px 8px;
  }
  .title { font-size: var(--ha-card-header-font-size, 20px); line-height: 1.3; }
  .status {
    font-size: 12px; padding: 2px 10px; border-radius: 12px; white-space: nowrap;
    background: var(--secondary-background-color); color: var(--secondary-text-color);
  }
  .status.on { background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .picker { padding: 0 16px 8px; }
  select {
    width: 100%; box-sizing: border-box; padding: 10px 12px; font: inherit;
    color: var(--primary-text-color); background: var(--card-background-color);
    border: 1px solid var(--divider-color); border-radius: 8px;
  }
  .row {
    display: flex; align-items: center; gap: 16px; padding: 6px 16px; min-height: 48px;
    cursor: pointer;
  }
  .row ha-icon { color: var(--state-icon-color, var(--paper-item-icon-color)); flex: none; }
  .text { flex: 1; min-width: 0; }
  .label { color: var(--primary-text-color); }
  .hint { color: var(--secondary-text-color); font-size: 12px; }
  .row.disabled { opacity: .5; cursor: default; }
  .footer { display: flex; flex-wrap: wrap; justify-content: flex-end; padding: 4px 8px 0; }
  button.link:disabled { color: var(--disabled-text-color); cursor: default; }
  button.link {
    background: none; border: none; color: var(--primary-color); font: inherit;
    font-size: 14px; padding: 8px; cursor: pointer; border-radius: 6px; white-space: nowrap;
  }
  .message { padding: 8px 16px 16px; color: var(--secondary-text-color); }
  .error { padding: 0 16px 8px; color: var(--error-color); font-size: 13px; }
`;

const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

class SimpleKioskCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._data = null; // {loaded, users:[{id,name,is_admin,settings}]}
    this._selected = null;
    this._error = "";
    this._unsub = null;
  }

  static getStubConfig() {
    return { title: "Kiosk" };
  }

  static async getConfigElement() {
    return document.createElement("simple-kiosk-card-editor");
  }

  setConfig(config) {
    this._config = { title: "Kiosk", ...config };
    this._render();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first || !this._unsub) this._subscribe();
  }

  getCardSize() {
    return 6;
  }

  getGridOptions() {
    return { columns: 6, min_columns: 6, rows: "auto" };
  }

  connectedCallback() {
    if (this._hass && !this._unsub) this._subscribe();
  }

  disconnectedCallback() {
    if (this._unsub) {
      this._unsub.then((u) => u && u()).catch(() => {});
      this._unsub = null;
    }
  }

  _subscribe() {
    if (!this._hass || this._unsub || !this.isConnected) return;
    if (!this._hass.user?.is_admin) {
      this._render();
      return;
    }
    this._unsub = this._hass.connection
      .subscribeMessage(
        (data) => {
          this._data = data;
          this._render();
        },
        { type: "simple_kiosk/subscribe_all" }
      )
      .catch((err) => {
        this._error = err?.message || "Could not load kiosk settings";
        this._unsub = null;
        this._render();
      });
  }

  _targetUser() {
    const users = this._data?.users || [];
    const want = this._config?.user;
    if (want) {
      const w = String(want).toLowerCase();
      return users.find((u) => u.id === want || u.name.toLowerCase() === w) || null;
    }
    if (this._selected) {
      const u = users.find((x) => x.id === this._selected);
      if (u) return u;
    }
    // Default: first user with kiosk settings, else first non-admin, else first.
    return (
      users.find((u) => Object.values(u.settings).some(Boolean)) ||
      users.find((u) => !u.is_admin) ||
      users[0] ||
      null
    );
  }

  async _set(user, changes) {
    this._error = "";
    // Optimistic update so the switch responds immediately.
    Object.assign(user.settings, changes);
    this._render();
    try {
      await this._hass.callWS({ type: "simple_kiosk/set", user_id: user.id, ...changes });
    } catch (err) {
      this._error = err?.message || "Could not save";
      this._render();
    }
  }

  _render() {
    if (!this._config) return;
    const root = this.shadowRoot;
    const title = esc(this._config.title);
    let body = "";
    this._currentUser = null;

    if (this._hass && !this._hass.user?.is_admin) {
      body = `<div class="message">Only administrators can change kiosk settings.</div>`;
    } else if (!this._data) {
      body = this._error
        ? `<div class="error">${esc(this._error)}</div>`
        : `<div class="message">Loading…</div>`;
    } else if (!this._data.loaded) {
      body = `<div class="message">Simple Kiosk isn't set up. Add it under Settings → Devices &amp; services.</div>`;
    } else {
      const user = this._targetUser();
      if (!user) {
        body = `<div class="message">${
          this._config.user ? `User “${esc(this._config.user)}” not found.` : "No users found."
        }</div>`;
      } else {
        const active = Object.values(user.settings).some(Boolean);
        const picker = this._config.user
          ? ""
          : `<div class="picker"><select aria-label="User">${this._data.users
              .map(
                (u) =>
                  `<option value="${esc(u.id)}" ${u.id === user.id ? "selected" : ""}>${esc(u.name)}${
                    u.is_admin ? " (admin)" : ""
                  }${Object.values(u.settings).some(Boolean) ? " — kiosk on" : ""}</option>`
              )
              .join("")}</select></div>`;
        const sidebarOn = user.settings.hide_sidebar;
        const rows = ELEMENTS.map((el) => {
          // HA's built-in kiosk mode already removes these when the sidebar is hidden.
          const implied = sidebarOn && (el.key === "hide_menu_button" || el.key === "hide_search");
          const checked = user.settings[el.key] || implied;
          return `<div class="row ${implied ? "disabled" : ""}" data-key="${el.key}">
              <ha-icon icon="${el.icon}"></ha-icon>
              <div class="text"><div class="label">${esc(el.label)}</div>${
                el.hint ? `<div class="hint">${esc(el.hint)}</div>` : implied ? `<div class="hint">Hidden with sidebar</div>` : ""
              }</div>
              ${this._switchHtml(el.key, checked, implied)}
            </div>`;
        }).join("");
        body = `${picker}
          ${rows}
          ${this._error ? `<div class="error">${esc(this._error)}</div>` : ""}
          <div class="footer">
            <button class="link" data-action="all-off" ${active ? "" : "disabled"}>Show all</button>
            <button class="link" data-action="all-on">Hide all</button>
          </div>`;
        this._statusHtml = `<span class="status ${active ? "on" : ""}">${active ? "Kiosk on" : "Kiosk off"}</span>`;
        this._currentUser = user;
      }
    }

    root.innerHTML = `<style>${STYLE}</style>
      <ha-card>
        <div class="header"><div class="title">${title}${
          this._config.user && this._currentUser ? ` · ${esc(this._currentUser.name)}` : ""
        }</div>${this._data?.loaded && this._currentUser ? this._statusHtml : ""}</div>
        ${body}
      </ha-card>`;
    this._wire();
  }

  _switchHtml(key, checked, disabled) {
    const hasHaSwitch = !!customElements.get("ha-switch");
    if (!hasHaSwitch) {
      customElements.whenDefined("ha-switch").then(() => this._render());
      return `<input type="checkbox" data-key="${key}" ${checked ? "checked" : ""} ${disabled ? "disabled" : ""}>`;
    }
    return `<ha-switch data-key="${key}" ${disabled ? "disabled" : ""}></ha-switch>`;
  }

  _wire() {
    const root = this.shadowRoot;
    const user = this._currentUser;
    if (!user) return;

    root.querySelectorAll("ha-switch[data-key]").forEach((sw) => {
      const key = sw.dataset.key;
      const implied = user.settings.hide_sidebar && (key === "hide_menu_button" || key === "hide_search");
      sw.checked = user.settings[key] || implied;
      sw.addEventListener("change", (ev) => {
        ev.stopPropagation();
        this._set(user, { [key]: sw.checked });
      });
      sw.addEventListener("click", (ev) => ev.stopPropagation());
    });
    root.querySelectorAll("input[type=checkbox][data-key]").forEach((cb) => {
      cb.addEventListener("change", () => this._set(user, { [cb.dataset.key]: cb.checked }));
      cb.addEventListener("click", (ev) => ev.stopPropagation());
    });
    // Tapping anywhere on a row toggles it (bigger touch target).
    root.querySelectorAll(".row[data-key]").forEach((row) => {
      row.addEventListener("click", () => {
        if (row.classList.contains("disabled")) return;
        const key = row.dataset.key;
        this._set(user, { [key]: !user.settings[key] });
      });
    });
    root.querySelector("select")?.addEventListener("change", (ev) => {
      this._selected = ev.target.value;
      this._error = "";
      this._render();
    });
    root.querySelector('[data-action="all-off"]')?.addEventListener("click", () =>
      this._set(user, Object.fromEntries(ELEMENTS.map((e) => [e.key, false])))
    );
    root.querySelector('[data-action="all-on"]')?.addEventListener("click", () =>
      this._set(user, Object.fromEntries(ELEMENTS.map((e) => [e.key, true])))
    );
  }
}

/* ---------- visual editor ---------- */

class SimpleKioskCardEditor extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._users = null;
  }

  setConfig(config) {
    this._config = { ...config };
    this._render();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first && hass.user?.is_admin) {
      // Read the user list once.
      hass.connection
        .subscribeMessage(
          (data) => {
            this._users = data.users || [];
            this._render();
          },
          { type: "simple_kiosk/subscribe_all" }
        )
        .then((unsub) => setTimeout(unsub, 0))
        .catch(() => {});
    }
  }

  _changed(patch) {
    const config = { ...this._config, ...patch };
    for (const k of Object.keys(patch)) if (patch[k] === "" || patch[k] == null) delete config[k];
    this._config = config;
    this.dispatchEvent(new CustomEvent("config-changed", { detail: { config }, bubbles: true, composed: true }));
  }

  _render() {
    if (!this._config) return;
    const users = this._users || [];
    this.shadowRoot.innerHTML = `
      <style>
        label { display: block; margin: 12px 0 4px; color: var(--secondary-text-color); font-size: 13px; }
        input, select { width: 100%; box-sizing: border-box; padding: 10px 12px; font: inherit;
          color: var(--primary-text-color); background: var(--card-background-color);
          border: 1px solid var(--divider-color); border-radius: 8px; }
        .hint { color: var(--secondary-text-color); font-size: 12px; margin-top: 4px; }
      </style>
      <label for="title">Title</label>
      <input id="title" value="${esc(this._config.title ?? "")}">
      <label for="user">User</label>
      <select id="user">
        <option value="">Let me pick on the card</option>
        ${users
          .map((u) => `<option value="${esc(u.name)}" ${this._config.user === u.name || this._config.user === u.id ? "selected" : ""}>${esc(u.name)}</option>`)
          .join("")}
      </select>
      <div class="hint">Pick a user to make this card control only that user.</div>`;
    this.shadowRoot.getElementById("title").addEventListener("change", (e) => this._changed({ title: e.target.value }));
    this.shadowRoot.getElementById("user").addEventListener("change", (e) => this._changed({ user: e.target.value }));
  }
}

if (!customElements.get("simple-kiosk-card")) {
  customElements.define("simple-kiosk-card", SimpleKioskCard);
  customElements.define("simple-kiosk-card-editor", SimpleKioskCardEditor);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "simple-kiosk-card",
    name: "Simple Kiosk",
    description: "Turn kiosk mode on or off for a Home Assistant user.",
    preview: false,
    documentationURL: "https://github.com/OWNER/simple-kiosk",
  });
}
