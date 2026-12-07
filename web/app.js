/* ParcelHub web app - plain JavaScript, no build step. */
(() => {
  "use strict";

  // ---------- helpers ----------
  const $app = document.getElementById("app");
  const state = { lang: localStorage.getItem("ph_lang") || "he", packages: [], provider: null, lastRefresh: null, q: "" };

  const T = (key, vars = {}) => {
    const dict = I18N[state.lang] || I18N.en;
    let s = dict[key] ?? I18N.en[key] ?? key;
    for (const [k, v] of Object.entries(vars)) s = s.replace(`{${k}}`, v);
    return s;
  };
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const locale = () => (state.lang === "he" ? "he-IL" : "en-GB");

  function applyLang() {
    document.documentElement.lang = state.lang;
    document.documentElement.dir = T("dir");
  }

  async function api(path, opts = {}) {
    const res = await fetch(path, {
      method: opts.method || "GET",
      headers: opts.body ? { "Content-Type": "application/json" } : {},
      body: opts.body ? JSON.stringify(opts.body) : undefined,
      credentials: "same-origin",
    });
    let data = null;
    try { data = await res.json(); } catch { /* empty */ }
    if (res.status === 401 && !path.startsWith("/api/login") && !path.startsWith("/api/setup")) {
      route("#/login");
      throw new Error("Not logged in");
    }
    if (!res.ok) throw new Error((data && data.detail) || `HTTP ${res.status}`);
    return data;
  }

  let toastTimer;
  function toast(msg) {
    const el = document.getElementById("toast");
    el.textContent = msg;
    el.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove("show"), 2600);
  }

  function rel(iso) {
    if (!iso) return T("never");
    const d = new Date(iso);
    if (isNaN(d)) return iso;
    const diff = (d - Date.now()) / 1000;
    const rtf = new Intl.RelativeTimeFormat(locale(), { numeric: "auto" });
    const abs = Math.abs(diff);
    if (abs < 60) return rtf.format(Math.round(diff), "second");
    if (abs < 3600) return rtf.format(Math.round(diff / 60), "minute");
    if (abs < 86400) return rtf.format(Math.round(diff / 3600), "hour");
    if (abs < 86400 * 30) return rtf.format(Math.round(diff / 86400), "day");
    return d.toLocaleDateString(locale(), { day: "numeric", month: "short", year: "numeric" });
  }
  function fmtDateTime(iso) {
    if (!iso) return "";
    const d = new Date(iso);
    if (isNaN(d)) return iso;
    return d.toLocaleString(locale(), { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  }
  function fmtDay(iso) {
    const d = new Date(iso);
    if (isNaN(d)) return iso;
    return d.toLocaleDateString(locale(), { weekday: "short", day: "numeric", month: "short" });
  }
  function etaText(p) {
    if (!p.eta_from && !p.eta_to) return "";
    const a = p.eta_from ? fmtDay(p.eta_from) : "";
    const b = p.eta_to ? fmtDay(p.eta_to) : "";
    return a && b && a !== b ? `${a} – ${b}` : a || b;
  }
  const daysSince = (iso) => (iso ? Math.max(0, Math.floor((Date.now() - new Date(iso)) / 86400000)) : null);
  const displayName = (p) => p.title || p.store || p.tracking_number;

  const ICON = {
    refresh: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><path d="M21 4v5h-5"/></svg>',
    gear: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68 1.65 1.65 0 0 0 10 3.17V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9c.14.34.4.62.73.79.32.15.67.21 1 .21H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>',
    plus: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>',
    back: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M15 18l-6-6 6-6"/></svg>',
    box: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 8l-9-5-9 5 9 5 9-5z"/><path d="M3 8v8l9 5 9-5V8"/><path d="M12 13v8"/></svg>',
  };

  // ---------- status model ----------
  const GROUPS = [
    { key: "attention", statuses: ["ready_for_pickup", "exception"] },
    { key: "today", statuses: ["out_for_delivery"] },
    { key: "moving", statuses: ["customs", "in_transit", "info_received"] },
    { key: "waiting", statuses: ["pending", "not_found", "expired"] },
    { key: "delivered", statuses: ["delivered"] },
  ];
  // Progress steps shown on the detail page; value = index reached.
  const STEP_OF = { pending: 0, not_found: 0, info_received: 1, in_transit: 2, customs: 3, out_for_delivery: 4,
    ready_for_pickup: 4, exception: 2, expired: 2, delivered: 5 };
  const STEPS = ["step_ordered", "step_shipped", "step_transit", "step_customs", "step_near", "step_done"];

  const statusPill = (s) => `<span class="pill dot s-${esc(s)}">${esc(T("st_" + s))}</span>`;

  // ---------- router ----------
  function route(hash) {
    if (location.hash !== hash) location.hash = hash; else render();
  }
  window.addEventListener("hashchange", render);

  async function render() {
    applyLang();
    const h = location.hash || "#/";
    try {
      if (h === "#/login") return renderAuth();
      if (h.startsWith("#/p/")) return await renderDetail(parseInt(h.slice(4), 10));
      if (h === "#/add") return renderAdd();
      if (h === "#/settings") return await renderSettings();
      if (h === "#/archive") return await renderList(true);
      return await renderList(false);
    } catch (e) {
      if (e.message !== "Not logged in") toast(e.message);
    }
  }

  // ---------- auth ----------
  async function renderAuth() {
    const st = await api("/api/status");
    if (st.logged_in) return route("#/");
    const setup = st.setup_needed;
    $app.innerHTML = `
      <div class="auth">
        <img src="/icon.svg" alt="">
        <h1>${esc(setup ? T("setup_title") : T("app_name"))}</h1>
        <p>${esc(setup ? T("setup_hint") : T("tagline"))}</p>
        <form id="authForm">
          ${setup ? `<label class="field"><span>${esc(T("setup_code"))}</span>
            <input name="code" inputmode="numeric" autocomplete="one-time-code" class="mono" required></label>` : ""}
          <label class="field"><span>${esc(setup ? T("new_password") : T("password"))}</span>
            <input name="password" type="password" autocomplete="${setup ? "new-password" : "current-password"}" required minlength="${setup ? 6 : 1}"></label>
          <button class="btn primary block">${esc(setup ? T("create") : T("login"))}</button>
        </form>
        <p class="small" style="margin-top:20px"><a href="#" id="langToggle">${state.lang === "he" ? "English" : "עברית"}</a></p>
      </div>`;
    document.getElementById("langToggle").onclick = (e) => { e.preventDefault(); setLang(state.lang === "he" ? "en" : "he"); };
    document.getElementById("authForm").onsubmit = async (e) => {
      e.preventDefault();
      const f = new FormData(e.target);
      try {
        if (setup) await api("/api/setup", { method: "POST", body: { code: f.get("code"), password: f.get("password") } });
        else await api("/api/login", { method: "POST", body: { password: f.get("password") } });
        route("#/");
      } catch (err) { toast(err.message); }
    };
    $app.querySelector("input").focus();
  }

  function setLang(l) {
    state.lang = l;
    localStorage.setItem("ph_lang", l);
    render();
  }

  // ---------- list ----------
  function topBar(title, { back = false, right = "" } = {}) {
    return `
      <header class="top"><div class="top-row">
        ${back ? `<button class="icon-btn" data-back aria-label="${esc(T("back"))}" style="${T("dir") === "rtl" ? "transform:scaleX(-1)" : ""}">${ICON.back}</button>` : ""}
        <div class="brand">${back ? "" : '<img src="/icon.svg" alt="">'}<span>${esc(title)}</span></div>
        <div class="spacer"></div>${right}
      </div></header>`;
  }
  function wireBack() {
    $app.querySelectorAll("[data-back]").forEach((b) => (b.onclick = () => (history.length > 1 ? history.back() : route("#/"))));
  }

  function card(p) {
    const stuckDays = p.status !== "delivered" && p.last_event_time ? daysSince(p.last_event_time) : null;
    const eta = p.status !== "delivered" ? etaText(p) : "";
    const meta = [p.store && p.store !== displayName(p) ? p.store : null, p.carrier].filter(Boolean).join(" · ");
    return `
      <a class="card s-${esc(p.status)}" href="#/p/${p.id}">
        <div class="card-head">
          <div class="card-title">${esc(displayName(p))}
            ${meta ? `<div class="card-meta">${esc(meta)}</div>` : ""}
            <div class="card-meta mono">${esc(p.tracking_number)}</div>
          </div>
          ${statusPill(p.status)}
        </div>
        ${p.last_event ? `<div class="card-event"><span class="grow">${esc(p.last_event)}${p.last_location ? ` <span class="muted">· ${esc(p.last_location)}</span>` : ""}</span><span class="when">${esc(rel(p.last_event_time))}</span></div>` : ""}
        <div class="card-foot">
          ${p.unseen_change ? `<span class="tag new">${esc(T("new_update"))}</span>` : ""}
          ${eta ? `<span class="tag">${esc(T("expected"))}: ${esc(eta)}</span>` : ""}
          ${stuckDays !== null && stuckDays >= 7 ? `<span class="tag warn">${esc(T("stuck", { d: stuckDays }))}</span>` : ""}
          ${p.source === "gmail" ? `<span class="tag">Gmail</span>` : ""}
          ${p.last_error ? `<span class="tag warn">${esc(T("error"))}</span>` : ""}
        </div>
      </a>`;
  }

  async function renderList(archived) {
    const data = await api(`/api/packages${archived ? "?archived=true" : ""}`);
    state.packages = data.packages;
    state.provider = data.provider;
    state.lastRefresh = data.last_refresh;

    const right = archived ? "" : `
      <button class="icon-btn" id="refreshBtn" aria-label="${esc(T("refresh_all"))}">${ICON.refresh}</button>
      <a class="icon-btn" href="#/settings" aria-label="${esc(T("settings"))}">${ICON.gear}</a>`;

    $app.innerHTML = `
      <div class="wrap">
        ${topBar(archived ? T("archived") : T("app_name"), { back: archived, right })}
        ${!archived ? `<div class="sub">${esc(T("updated"))} ${esc(rel(state.lastRefresh))}</div>` : ""}
        ${state.provider === "demo" && !archived ? `<div class="banner">${esc(T("demo_banner"))} <a href="#/settings">${esc(T("settings"))}</a></div>` : ""}
        ${state.packages.length > 4 ? `<input class="search" id="q" type="search" placeholder="${esc(T("search"))}" value="${esc(state.q)}">` : ""}
        <div id="list"></div>
        ${!archived ? `<p class="small" style="text-align:center;margin-top:28px"><a href="#/archive">${esc(T("archived"))}</a></p>` : ""}
      </div>
      ${!archived ? `<a class="fab" href="#/add">${ICON.plus}<span>${esc(T("add"))}</span></a>` : ""}`;
    wireBack();
    drawList(archived);

    const q = document.getElementById("q");
    if (q) q.oninput = () => { state.q = q.value; drawList(archived); };
    const rb = document.getElementById("refreshBtn");
    if (rb) rb.onclick = async () => {
      rb.classList.add("spin"); rb.disabled = true;
      try {
        const r = await api("/api/refresh", { method: "POST" });
        if (r.ok === false) toast(r.error);
      } catch (e) { toast(e.message); }
      rb.classList.remove("spin"); rb.disabled = false;
      renderList(false);
    };
  }

  function drawList(archived) {
    const list = document.getElementById("list");
    const q = state.q.trim().toLowerCase();
    const items = state.packages.filter((p) =>
      !q || [p.title, p.store, p.tracking_number, p.carrier, p.last_event].some((v) => (v || "").toLowerCase().includes(q)));

    if (!items.length) {
      list.innerHTML = `<div class="empty"><img src="/icon.svg" alt=""><h2>${esc(T("empty_title"))}</h2><p>${esc(T("empty_hint"))}</p></div>`;
      return;
    }
    if (archived) { list.innerHTML = items.map(card).join(""); return; }
    list.innerHTML = GROUPS.map((g) => {
      const its = items.filter((p) => g.statuses.includes(p.status));
      if (!its.length) return "";
      return `<div class="group-title">${esc(T("group_" + g.key))} <span class="count">${its.length}</span></div>${its.map(card).join("")}`;
    }).join("");
  }

  // ---------- detail ----------
  async function renderDetail(id) {
    const { package: p } = await api(`/api/packages/${id}`);
    const step = STEP_OF[p.status] ?? 0;
    const eta = p.status !== "delivered" ? etaText(p) : "";
    const since = daysSince(p.order_date || p.created_at);
    const route_ = [p.origin_country, p.dest_country].filter(Boolean).join(" → ");

    $app.innerHTML = `
      <div class="wrap s-${esc(p.status)}">
        ${topBar(T("back"), { back: true })}
        <section class="panel hero">
          ${statusPill(p.status)}
          <h1>${esc(displayName(p))}</h1>
          <div class="muted mono">${esc(p.tracking_number)}</div>
          ${eta ? `<div class="eta">${esc(T("eta"))}: <b>${esc(eta)}</b></div>` : ""}
          ${p.status === "delivered" && p.delivered_at ? `<div class="eta">${esc(T("st_delivered"))}: <b>${esc(fmtDateTime(p.delivered_at))}</b></div>` : ""}
          <div class="steps">${STEPS.map((s, i) => `
            <div class="step ${i <= step ? "done" : ""} ${i === step ? "now" : ""}"><div class="bar"></div>${esc(T(s))}</div>`).join("")}
          </div>
          ${p.last_error ? `<div class="error-box">${esc(T("error"))}: ${esc(p.last_error)}</div>` : ""}
        </section>

        <section class="panel">
          <h3>${esc(T("timeline"))}</h3>
          ${p.events.length ? `<ol class="timeline">${p.events.map((e) => `
            <li class="s-${esc(e.status || p.status)}">
              <div>${esc(e.description)}</div>
              <div class="t-meta">${esc(fmtDateTime(e.time))}${e.location ? " · " + esc(e.location) : ""}${e.carrier ? " · " + esc(e.carrier) : ""}</div>
            </li>`).join("")}</ol>` : `<p class="muted">${esc(T("no_events"))}</p>`}
        </section>

        <section class="panel">
          <dl class="info">
            <dt>${esc(T("tracking_number"))}</dt><dd><span class="mono">${esc(p.tracking_number)}</span> <button class="btn small" id="copyBtn">${esc(T("copy"))}</button></dd>
            ${p.carrier ? `<dt>${esc(T("carrier"))}</dt><dd>${esc(p.carrier)}</dd>` : ""}
            ${p.store ? `<dt>${esc(T("store"))}</dt><dd>${esc(p.store)}</dd>` : ""}
            ${route_ ? `<dt>${esc(T("route"))}</dt><dd>${esc(route_)}</dd>` : ""}
            ${since !== null ? `<dt>${esc(T("days_since"))}</dt><dd>${since}</dd>` : ""}
            <dt>${esc(T("source"))}</dt><dd>${esc(T("src_" + p.source))}${p.email_subject ? ` <span class="muted small">· ${esc(p.email_subject)}</span>` : ""}</dd>
            <dt>${esc(T("last_checked"))}</dt><dd>${esc(rel(p.last_checked))}${p.provider ? ` <span class="muted small">· ${esc(p.provider)}</span>` : ""}</dd>
          </dl>
        </section>

        <section class="panel">
          <div id="editBox" hidden>
            <label class="field"><span>${esc(T("name"))}</span><input id="eTitle" type="text" value="${esc(p.title || "")}"></label>
            <label class="field"><span>${esc(T("store"))}</span><input id="eStore" type="text" value="${esc(p.store || "")}"></label>
            <div class="row"><button class="btn primary" id="eSave">${esc(T("save"))}</button><button class="btn" id="eCancel">${esc(T("cancel"))}</button></div>
            <hr>
          </div>
          <div class="actions">
            <button class="btn" id="rBtn">${ICON.refresh.replace("<svg", '<svg width="18" height="18"')} ${esc(T("refresh"))}</button>
            <button class="btn" id="editBtn">${esc(T("rename"))}</button>
            <button class="btn" id="archBtn">${esc(p.archived ? T("unarchive") : T("archive"))}</button>
            <a class="btn" href="https://t.17track.net/en#nums=${encodeURIComponent(p.tracking_number)}" target="_blank" rel="noopener noreferrer">${esc(T("open_17track"))}</a>
            <button class="btn danger" id="delBtn">${esc(T("delete"))}</button>
          </div>
        </section>
      </div>`;
    wireBack();

    document.getElementById("copyBtn").onclick = async () => {
      try { await navigator.clipboard.writeText(p.tracking_number); toast(T("copied")); }
      catch { toast(p.tracking_number); }
    };
    document.getElementById("rBtn").onclick = async (e) => {
      e.currentTarget.disabled = true;
      try {
        const r = await api(`/api/packages/${id}/refresh`, { method: "POST" });
        if (r.result && r.result.ok === false) toast(r.result.error);
      } catch (err) { toast(err.message); }
      renderDetail(id);
    };
    const box = document.getElementById("editBox");
    document.getElementById("editBtn").onclick = () => { box.hidden = false; document.getElementById("eTitle").focus(); };
    document.getElementById("eCancel").onclick = () => (box.hidden = true);
    document.getElementById("eSave").onclick = async () => {
      await api(`/api/packages/${id}`, { method: "PATCH", body: { title: document.getElementById("eTitle").value, store: document.getElementById("eStore").value } });
      toast(T("saved")); renderDetail(id);
    };
    document.getElementById("archBtn").onclick = async () => {
      await api(`/api/packages/${id}`, { method: "PATCH", body: { archived: !p.archived } });
      route(p.archived ? "#/archive" : "#/");
    };
    document.getElementById("delBtn").onclick = async () => {
      if (!confirm(T("confirm_delete"))) return;
      await api(`/api/packages/${id}`, { method: "DELETE" });
      route("#/");
    };
  }

  // ---------- add ----------
  function renderAdd() {
    $app.innerHTML = `
      <div class="wrap">
        ${topBar(T("add_title"), { back: true })}
        <form class="panel" id="addForm">
          <label class="field"><span>${esc(T("tracking_number"))}</span>
            <input name="n" type="text" class="mono" required autocomplete="off" autocapitalize="characters" spellcheck="false" placeholder="${esc(T("add_number_ph"))}"></label>
          <label class="field"><span>${esc(T("name"))}</span><input name="title" type="text" placeholder="${esc(T("name_ph"))}"></label>
          <label class="field"><span>${esc(T("store"))}</span><input name="store" type="text" placeholder="${esc(T("store_ph"))}"></label>
          <button class="btn primary block" id="addBtn">${esc(T("add_btn"))}</button>
        </form>
        <section class="panel">
          <h3>${esc(T("paste_title"))}</h3>
          <p class="muted small">${esc(T("paste_hint"))}</p>
          <textarea id="pasteText"></textarea>
          <div class="row" style="margin-top:10px"><button class="btn" id="findBtn">${esc(T("find_numbers"))}</button></div>
          <div class="chips" id="found"></div>
        </section>
      </div>`;
    wireBack();
    const form = document.getElementById("addForm");
    form.n.focus();

    async function add(number, title, store) {
      const r = await api("/api/packages", { method: "POST", body: { tracking_number: number, title, store } });
      if (!r.created) toast(T("already_tracked"));
      return r.package;
    }
    form.onsubmit = async (e) => {
      e.preventDefault();
      const btn = document.getElementById("addBtn");
      btn.disabled = true;
      try {
        const p = await add(form.n.value, form.title.value, form.store.value);
        route(`#/p/${p.id}`);
      } catch (err) { toast(err.message); btn.disabled = false; }
    };
    document.getElementById("findBtn").onclick = async () => {
      const text = document.getElementById("pasteText").value;
      const { numbers } = await api("/api/extract", { method: "POST", body: { text } });
      const box = document.getElementById("found");
      if (!numbers.length) { box.innerHTML = `<span class="muted small">${esc(T("none_found"))}</span>`; return; }
      box.innerHTML = numbers.map((n) => `<button class="chip mono" data-n="${esc(n)}">+ ${esc(n)}</button>`).join("");
      box.querySelectorAll("[data-n]").forEach((b) => (b.onclick = async () => {
        b.disabled = true;
        try { await add(b.dataset.n); b.textContent = "✓ " + b.dataset.n; } catch (err) { toast(err.message); b.disabled = false; }
      }));
    };
  }

  // ---------- settings ----------
  async function renderSettings() {
    const s = await api("/api/settings");
    const locked = new Set(s.env_locked || []);
    const secretInput = (key, setFlag, emptyPh = T("key_empty")) => `
      <div class="row">
        <input class="grow mono" type="password" id="${key}" autocomplete="off" placeholder="${esc(setFlag ? T("key_saved") : emptyPh)}" ${locked.has(key) ? "disabled" : ""}>
        ${setFlag && !locked.has(key) ? `<button class="btn small" data-clear="${key}">${esc(T("clear"))}</button>` : ""}
      </div>${locked.has(key) ? `<div class="muted small">${esc(T("env_locked"))}</div>` : ""}`;

    $app.innerHTML = `
      <div class="wrap">
        ${topBar(T("settings"), { back: true })}

        <section class="panel">
          <h3>${esc(T("language"))}</h3>
          <div class="row">
            <button class="btn ${state.lang === "he" ? "primary" : ""}" data-lang="he">עברית</button>
            <button class="btn ${state.lang === "en" ? "primary" : ""}" data-lang="en">English</button>
          </div>
        </section>

        <section class="panel">
          <h3>${esc(T("tracking_source"))}</h3>
          <p class="muted small">${esc(T("provider_help"))}</p>
          <label class="field"><span>${esc(T("provider"))}</span>
            <select id="provider" ${locked.has("provider") ? "disabled" : ""}>
              <option value="auto">${esc(T("prov_auto"))}</option>
              <option value="17track">17TRACK</option>
              <option value="ship24">Ship24</option>
              <option value="demo">${esc(T("prov_demo"))}</option>
            </select></label>
          <div class="small">${esc(T("active_now"))}: <b>${esc(s.active_provider)}</b> <span id="quota" class="muted"></span></div>
          <label class="field"><span>17TRACK API key · <a href="https://api.17track.net" target="_blank" rel="noopener noreferrer">${esc(T("get_free_key"))}</a></span>
            ${secretInput("seventeentrack_key", s.seventeentrack_key_set)}</label>
          <label class="field"><span>Ship24 API key · <a href="https://www.ship24.com/tracking-api" target="_blank" rel="noopener noreferrer">${esc(T("get_free_key"))}</a></span>
            ${secretInput("ship24_key", s.ship24_key_set)}</label>
          <label class="field"><span>${esc(T("refresh_every"))}</span>
            <input id="refresh_hours" type="number" min="1" max="48" value="${esc(s.refresh_hours)}"></label>
          <button class="btn primary" id="saveProv">${esc(T("save"))}</button>
        </section>

        <section class="panel">
          <h3>${esc(T("gmail"))}</h3>
          <p class="muted small">${esc(T("gmail_help"))} <a href="https://myaccount.google.com/apppasswords" target="_blank" rel="noopener noreferrer">${esc(T("gmail_how"))}</a></p>
          <label class="field"><span>${esc(T("gmail_address"))}</span>
            <input id="gmail_address" type="email" class="mono" value="${esc(s.gmail_address || "")}" ${locked.has("gmail_address") ? "disabled" : ""}></label>
          <label class="field"><span>${esc(T("app_password"))}</span>${secretInput("gmail_app_password", s.gmail_app_password_set, "xxxx xxxx xxxx xxxx")}</label>
          <label class="field"><span>${esc(T("scan_days"))}</span>
            <input id="gmail_scan_days" type="number" min="1" max="365" value="${esc(s.gmail_scan_days)}"></label>
          <label class="switch"><input type="checkbox" id="gmail_auto_scan" ${s.gmail_auto_scan ? "checked" : ""}> ${esc(T("auto_scan"))}</label>
          <div class="row">
            <button class="btn primary" id="saveGmail">${esc(T("save"))}</button>
            <button class="btn" id="testGmail">${esc(T("test"))}</button>
            <button class="btn" id="scanGmail">${esc(T("scan_now"))}</button>
          </div>
          <div class="muted small" style="margin-top:10px">${esc(T("last_scan"))}: ${esc(rel(s.last_gmail_scan))}</div>
        </section>

        <section class="panel">
          <h3>${esc(T("security"))}</h3>
          <label class="field"><span>${esc(T("current_password"))}</span><input id="pwCur" type="password" autocomplete="current-password"></label>
          <label class="field"><span>${esc(T("new_password"))}</span><input id="pwNew" type="password" autocomplete="new-password" minlength="6"></label>
          <div class="row">
            <button class="btn" id="pwBtn">${esc(T("change_password"))}</button>
            <span class="spacer"></span>
            <button class="btn danger" id="logoutBtn">${esc(T("logout"))}</button>
          </div>
        </section>
        <p class="muted small" style="text-align:center">ParcelHub · <a href="https://github.com/Moriel-Malinski/parcel-hub" id="ghLink" target="_blank" rel="noopener noreferrer">GitHub</a></p>
      </div>`;
    wireBack();

    document.getElementById("provider").value = s.provider || "auto";
    $app.querySelectorAll("[data-lang]").forEach((b) => (b.onclick = async () => {
      setLang(b.dataset.lang);
      api("/api/settings", { method: "PUT", body: { language: b.dataset.lang } }).catch(() => {});
    }));
    $app.querySelectorAll("[data-clear]").forEach((b) => (b.onclick = async () => {
      await api("/api/settings", { method: "PUT", body: { [b.dataset.clear]: "" } });
      toast(T("saved")); renderSettings();
    }));

    // secrets: only sent when the user typed something new
    const secret = (id) => { const v = document.getElementById(id).value.trim(); return v ? v : null; };

    document.getElementById("saveProv").onclick = async () => {
      await api("/api/settings", { method: "PUT", body: {
        provider: document.getElementById("provider").value,
        seventeentrack_key: secret("seventeentrack_key"),
        ship24_key: secret("ship24_key"),
        refresh_hours: +document.getElementById("refresh_hours").value || 6,
      } });
      toast(T("saved")); renderSettings();
    };
    const saveGmail = () => api("/api/settings", { method: "PUT", body: {
      gmail_address: document.getElementById("gmail_address").value,
      gmail_app_password: secret("gmail_app_password"),
      gmail_scan_days: +document.getElementById("gmail_scan_days").value || 30,
      gmail_auto_scan: document.getElementById("gmail_auto_scan").checked,
    } });
    document.getElementById("saveGmail").onclick = async () => { try { await saveGmail(); toast(T("saved")); renderSettings(); } catch (e) { toast(e.message); } };
    document.getElementById("testGmail").onclick = async () => {
      try { await saveGmail(); await api("/api/gmail/test", { method: "POST" }); toast(T("gmail_ok")); } catch (e) { toast(e.message); }
    };
    document.getElementById("scanGmail").onclick = async (e) => {
      const b = e.currentTarget; b.disabled = true; b.textContent = T("scanning");
      try {
        await saveGmail();
        const r = await api("/api/gmail/scan", { method: "POST" });
        toast(T("scan_result", { e: r.emails_checked, a: r.added }));
      } catch (err) { toast(err.message); }
      b.disabled = false; b.textContent = T("scan_now");
    };
    document.getElementById("pwBtn").onclick = async () => {
      try {
        await api("/api/password", { method: "POST", body: { current: document.getElementById("pwCur").value, new: document.getElementById("pwNew").value } });
        toast(T("saved"));
      } catch (e) { toast(e.message); }
    };
    document.getElementById("logoutBtn").onclick = async () => { await api("/api/logout", { method: "POST" }); route("#/login"); };

    api("/api/provider").then((r) => {
      if (r.quota && r.quota.remaining != null) document.getElementById("quota").textContent = `· ${T("quota")}: ${r.quota.remaining}/${r.quota.total}`;
    }).catch(() => {});
  }

  // ---------- boot ----------
  async function boot() {
    applyLang();
    try {
      const st = await api("/api/status");
      if (!localStorage.getItem("ph_lang") && st.language) state.lang = st.language;
      if (!st.logged_in) return route("#/login");
    } catch (e) { toast(e.message); }
    render();
    // Refresh the list when the app comes back to the foreground.
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "visible" && (location.hash === "" || location.hash === "#/")) render();
    });
  }
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
  boot();
})();
