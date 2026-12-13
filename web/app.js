/* ParcelHub web app - plain JavaScript, no build step. */
(() => {
  "use strict";

  // ---------- helpers ----------
  const $app = document.getElementById("app");
  const state = { vtPkg: null, lang: localStorage.getItem("ph_lang") || "en", packages: [], provider: null, lastRefresh: null, q: "",
    installPrompt: null, guideStep: parseInt(localStorage.getItem("ph_guide_step") || "1", 10) };

  const T = (key, vars = {}) => {
    const dict = I18N.dicts[state.lang] || {};
    let s = dict[key] ?? (I18N.dicts.en || {})[key] ?? key;
    for (const [k, v] of Object.entries(vars)) s = s.replace(`{${k}}`, v);
    return s;
  };
  const isRTL = () => I18N.meta(state.lang).dir === "rtl";
  const isStandalone = () => matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;

  // Chrome / Edge / Android offer "install" through this event.
  // Chrome / Edge / Android: keep the install prompt and show our own "Install" banner on the main screen.
  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    state.installPrompt = e;
    showInstallBanner();
  });
  const isIOS = () => /iphone|ipad|ipod/i.test(navigator.userAgent) && !window.MSStream;
  function showInstallBanner() {
    const anchor = document.querySelector(".wrap .sub");
    if (!anchor || document.getElementById("installBanner") || isStandalone()) return;
    const until = +localStorage.getItem("ph_install_dismissed_until") || 0;
    if (Date.now() < until) return;
    const canPrompt = !!state.installPrompt;
    if (!canPrompt && !isIOS()) return;
    const b = document.createElement("div");
    b.id = "installBanner";
    b.className = "banner install";
    b.innerHTML = `<img src="/icon.svg" alt="" width="34" height="34">
      <span class="grow">${esc(canPrompt ? T("install_banner") : T("install_ios"))}</span>
      ${canPrompt ? `<button class="btn primary small" id="ibInstall">${esc(T("install_app"))}</button>` : ""}
      <button class="btn small" id="ibClose" aria-label="${esc(T("not_now"))}">✕</button>`;
    anchor.after(b);
    const close = () => { b.remove(); localStorage.setItem("ph_install_dismissed_until", String(Date.now() + 7 * 86400000)); };
    b.querySelector("#ibClose").onclick = close;
    const ib = b.querySelector("#ibInstall");
    if (ib) ib.onclick = async () => { await promptInstall(); b.remove(); };
  }
  window.addEventListener("appinstalled", () => { state.installPrompt = null; toast(T("installed")); });
  async function promptInstall() {
    if (!state.installPrompt) return false;
    state.installPrompt.prompt();
    await state.installPrompt.userChoice.catch(() => null);
    state.installPrompt = null;
    return true;
  }
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const locale = () => I18N.meta(state.lang).locale;

  function applyLang() {
    document.documentElement.lang = state.lang;
    document.documentElement.dir = I18N.meta(state.lang).dir;
  }
  // ---------- looks & motion ----------
  const THEMES = ["glassneon", "neon", "glass", "mission", "classic"];
  const THEME_BAR = { glassneon: "#05060d", neon: "#040407", glass: "#eef2ff", mission: "#040a14", classic: "#f6f3ee" };
  const LIGHT = ["glass", "classic"];
  const getTheme = () => { const t = localStorage.getItem("ph_theme"); return THEMES.includes(t) ? t : "glassneon"; };
  function applyTheme(t) {
    document.documentElement.setAttribute("data-theme", t);
    const m = document.querySelector('meta[name="theme-color"]');
    if (m) m.setAttribute("content", THEME_BAR[t] || "#05060d");
  }
  const motionOn = () => localStorage.getItem("ph_motion") !== "off" && !matchMedia("(prefers-reduced-motion: reduce)").matches;
  function applyMotion() { document.documentElement.classList.toggle("no-motion", !motionOn()); }

  // Day and night: a light look by day and a dark one at night, by the clock of the device the app
  // is open on. Every device keeps its own choice. index.html has the same rules, to set the look
  // before the first paint: keep the two alike (tests/test_looks.py compares what it can).
  const clockOf = (key, fallback) => { const v = localStorage.getItem(key) || ""; return /^([01]\d|2[0-3]):[0-5]\d$/.test(v) ? v : fallback; };
  const minutesOf = (hhmm) => +hhmm.slice(0, 2) * 60 + +hhmm.slice(3);
  function look(now = new Date()) {
    const saved = localStorage.getItem("ph_theme");
    // A look chosen before day and night existed stays, for the half of the day it suits.
    const slotTheme = (key, light, fallback) => {
      const t = localStorage.getItem(key);
      if (THEMES.includes(t)) return t;
      return THEMES.includes(saved) && LIGHT.includes(saved) === light ? saved : fallback;
    };
    const day = slotTheme("ph_theme_day", true, "glass"), night = slotTheme("ph_theme_night", false, "glassneon");
    const dayFrom = clockOf("ph_day_from", "07:00"), nightFrom = clockOf("ph_night_from", "19:00");
    const a = minutesOf(dayFrom), b = minutesOf(nightFrom), m = now.getHours() * 60 + now.getMinutes();
    const slot = (a <= b ? m >= a && m < b : !(m >= b && m < a)) ? "day" : "night";
    const auto = localStorage.getItem("ph_auto") !== "off";
    return { auto, slot, day, night, dayFrom, nightFrom, theme: auto ? (slot === "day" ? day : night) : getTheme() };
  }
  let peekSlot = null;       // in Settings: the half of the day whose look is on the screen and being chosen
  let onLookTick = null;     // Settings asks to hear when the clock is checked
  const shownTheme = () => { const L = look(); return L.auto && peekSlot ? L[peekSlot] : L.theme; };
  function syncTheme(animate = false) {
    const t = shownTheme();
    if (document.documentElement.getAttribute("data-theme") !== t) {
      if (animate && motionOn() && document.startViewTransition) document.startViewTransition(() => applyTheme(t));
      else applyTheme(t);
    }
    if (onLookTick) onLookTick();
  }
  applyTheme(shownTheme());
  applyMotion();
  // Morning or evening arrives while the app is open, or the app comes back after hours in the background.
  setInterval(() => syncTheme(true), 30000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) syncTheme(); });
  window.addEventListener("pageshow", () => syncTheme());

  // Run a screen change with an animated transition (View Transitions API when the browser has it).
  async function transition(update) {
    if (motionOn() && document.startViewTransition) {
      const vt = document.startViewTransition(async () => { await update(); });
      try { await vt.updateCallbackDone; } catch { /* ignore */ }
      enhance();
      return;
    }
    await update();
    if (motionOn()) { $app.classList.remove("page-in"); void $app.offsetWidth; $app.classList.add("page-in"); }
    enhance();
  }

  // The top bar shrinks once the page is scrolled a little, and grows back only near the very top. The space
  // between the two marks keeps a page that rests at the edge from switching the bar back and forth.
  // (The page's height does not change when the bar shrinks: see ".top-gap" in style.css.)
  const SHRINK_AT = 14, GROW_AT = 4;
  const sizeTop = (top) => top.classList.toggle("scrolled", window.scrollY > (top.classList.contains("scrolled") ? GROW_AT : SHRINK_AT));

  // After each screen is drawn: shrinking top bar, scroll reveal (fallback), 3D tilt.
  let revealObs = null, topObs = null;
  function enhance() {
    const top = $app.querySelector(".top");
    if (top) {
      sizeTop(top);
      topObs?.disconnect();
      if ("ResizeObserver" in window) {
        topObs = new ResizeObserver(() => document.documentElement.style.setProperty("--top-h", `${top.offsetHeight}px`));
        topObs.observe(top, { box: "border-box" });  // the bar shrinks by padding
      }
    }
    if (!CSS.supports("animation-timeline: view()") && "IntersectionObserver" in window) {
      revealObs?.disconnect();
      revealObs = new IntersectionObserver((entries) => entries.forEach((e) => {
        if (e.isIntersecting) { e.target.classList.add("in"); revealObs.unobserve(e.target); }
      }), { rootMargin: "0px 0px -8% 0px" });
      $app.querySelectorAll(".card-wrap, .panel").forEach((el) => { el.classList.add("reveal"); revealObs.observe(el); });
    }
    if (matchMedia("(hover: hover) and (pointer: fine)").matches) {
      // The tilt follows the mouse over the card's place (its wrapper, which stays put), not over the card. A
      // tilted card's far edge moves away from under the mouse: a card that listened for itself lost the mouse
      // there, straightened, and tilted again, at every small movement near its left or right edge.
      $app.querySelectorAll(".card-wrap > .card").forEach((c) => {
        const place = c.parentElement;
        if (c.dataset.tilt) return;
        c.dataset.tilt = "1";
        place.addEventListener("pointermove", (e) => {
          if (e.pointerType !== "mouse" || !motionOn() || place.classList.contains("swiping")) return;
          const r = place.getBoundingClientRect();
          const half = (v) => Math.max(-0.5, Math.min(0.5, v - 0.5));
          const x = half((e.clientX - r.left) / r.width), y = half((e.clientY - r.top) / r.height);
          c.style.transform = `perspective(900px) rotateX(${(-y * 5).toFixed(2)}deg) rotateY(${(x * 6).toFixed(2)}deg)`;
        });
        place.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse") c.style.transform = ""; });
      });
    }
  }
  // The station names under a package's line stand side by side. On a narrow screen, or with large letters, the
  // long names of some languages need more room than the row has, and the last one was cut off at the edge. The
  // row then gets smaller letters: as much smaller as it needs and no more. Below a size that can still be read
  // the letters stop shrinking and long names may break instead (".steps.tight" in style.css).
  // It follows the row's width only, and asks nothing of the row's own state, so it cannot go back and forth.
  const SMALLEST_STEP = 0.8;
  let stepsObs = null;
  function fitSteps() {
    stepsObs?.disconnect();
    const row = $app.querySelector(".steps");
    if (!row) return;
    let width = -1;
    const fit = () => {
      if (row.clientWidth === width) return;
      width = row.clientWidth;
      row.classList.remove("tight");
      row.style.removeProperty("--fit");
      // The room the names take is the columns and the gaps between them. (Not the row's scroll width: the dot of
      // the station a parcel is at sticks out past the end of the row when that station is the last one, and a
      // delivered parcel would count as one whose names do not fit.)
      const style = getComputedStyle(row);
      const room = parseFloat(style.width), gaps = (parseFloat(style.columnGap) || 0) * (row.children.length - 1);
      const need = () => gaps + getComputedStyle(row).gridTemplateColumns.split(" ").reduce((sum, column) => sum + (parseFloat(column) || 0), 0);
      const full = need();
      if (!(full > room + 0.5)) return;
      const scale = Math.floor(((room - gaps) / (full - gaps)) * 100) / 100;
      row.style.setProperty("--fit", Math.max(scale, SMALLEST_STEP));
      if (scale < SMALLEST_STEP || need() > room + 0.5) row.classList.add("tight");
    };
    fit();
    if ("ResizeObserver" in window) { stepsObs = new ResizeObserver(fit); stepsObs.observe(row); }
  }
  window.addEventListener("scroll", () => {
    const top = $app.querySelector(".top");
    if (top) sizeTop(top);
  }, { passive: true });
  // Light ripple where you press a button.
  document.addEventListener("pointerdown", (e) => {
    const b = e.target.closest(".btn, .fab, .icon-btn, .sheet-item, .chip, .theme-opt");
    if (!b || !motionOn()) return;
    const r = b.getBoundingClientRect();
    const dot = document.createElement("span");
    dot.className = "ripple";
    dot.style.left = `${e.clientX - r.left}px`;
    dot.style.top = `${e.clientY - r.top}px`;
    b.appendChild(dot);
    setTimeout(() => dot.remove(), 650);
  });

  // A country's name in the language of the screen, from the browser's own list.
  const regionName = (code) => { try { return new Intl.DisplayNames([state.lang], { type: "region" }).of(code) || code; } catch { return code; } };
  // Where parcels are received (Settings and the first steps). "" leaves it to each package's own destination and to
  // the country the app's language belongs to, which the server names as its guess.
  const countrySelect = (id, s) => `<label class="field" style="margin-top:14px"><span>${esc(T("my_country"))}</span>
    <select id="${id}">
      <option value="">${esc(T("country_auto") + (s.country_guess ? ` (${regionName(s.country_guess)})` : ""))}</option>
      ${(s.countries || []).map((c) => [regionName(c), c]).sort((a, b) => a[0].localeCompare(b[0], state.lang))
        .map(([name, c]) => `<option value="${esc(c)}" ${s.country === c ? "selected" : ""}>${esc(name)}</option>`).join("")}
    </select></label>
    <p class="muted small">${esc(T("my_country_hint"))}</p>`;
  const saveCountry = (e) => api("/api/settings", { method: "PUT", body: { country: e.target.value } })
    .then(() => toast(T("saved")), (err) => toast(err.message));
  const langSelect = (id) => `<select id="${id}" aria-label="Language">${LANGS.map((l) =>
    `<option value="${l.code}" ${l.code === state.lang ? "selected" : ""}>${esc(l.name)}</option>`).join("")}</select>`;

  // `timeout` (ms) gives up on a server that does not answer. A request that gets no answer at all throws an
  // error marked `offline`, with words for the reader in place of the browser's "Failed to fetch".
  async function api(path, opts = {}) {
    const stop = opts.timeout ? new AbortController() : null;
    const timer = stop && setTimeout(() => stop.abort(), opts.timeout);
    let res;
    try {
      res = await fetch(path, {
        method: opts.method || "GET",
        headers: opts.body ? { "Content-Type": "application/json" } : {},
        body: opts.body ? JSON.stringify(opts.body) : undefined,
        credentials: "same-origin",
        signal: stop ? stop.signal : undefined,
      });
    } catch {
      throw Object.assign(new Error(T("unreachable_title")), { offline: true });
    } finally {
      clearTimeout(timer);
    }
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
  function toast(msg, action) {
    const el = document.getElementById("toast");
    el.textContent = msg;
    el.dir = "auto";   // the server's own words are English: their full stop belongs at their end
    el.classList.toggle("has-action", !!action);
    if (action) {
      const b = document.createElement("button");
      b.className = "toast-action";
      b.textContent = action.label;
      b.onclick = () => { el.classList.remove("show"); action.fn(); };
      el.appendChild(b);
    }
    el.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove("show"), action ? 5000 : 2600);
  }

  // How long ago, or in how long, in the browser's own words for the language. Two repairs: the Hebrew wording
  // says the count again in brackets ("לפני שעתיים (2)"), which is taken out; and a time is rounded once, so that
  // the last half minute before the hour reads "1 hour ago" and not "60 minutes ago".
  function rel(iso) {
    if (!iso) return T("never");
    const d = new Date(iso);
    if (isNaN(d)) return iso;
    const diff = (d - Date.now()) / 1000;
    const rtf = new Intl.RelativeTimeFormat(locale(), { numeric: "auto" });
    const say = (n, unit) => rtf.format(n, unit).replace(/\s*\(\d+\)/, "");
    const abs = Math.abs(diff), sign = diff < 0 ? -1 : 1;
    const minutes = Math.round(abs / 60), hours = Math.round(abs / 3600), days = Math.round(abs / 86400);
    if (abs < 59.5) return say(Math.round(diff), "second");
    if (minutes < 60) return say(sign * minutes, "minute");
    if (hours < 24) return say(sign * hours, "hour");
    if (days < 30) return say(sign * days, "day");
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
  // A shorter form of a long email subject or message, for the list: without the parcel's own number, order
  // numbers and other long numbers, and without brackets that hold one. A short number stays (it may be the
  // code for picking the parcel up), and so does a date.
  const NUM_LABEL = String.raw`(?:(?:\b(?:[Nn]umber|[Nn]o\.?|[Nn]r\.?|ID)|#|№|מספר|מס'|номер|رقم)[\s:]*)?`;
  const NUMBERISH = new RegExp(NUM_LABEL + String.raw`(#?\b(?:[A-Z]{1,4}-?)?\d+(?:-\d+)*[A-Z]{0,2}\b` +
    String.raw`|\b(?=[A-Z0-9]*[A-Z])(?=[A-Z0-9]*\d)[A-Z0-9]{10,}\b)`, "g");
  const longNumber = (n) => !/^\d{1,4}-\d{1,2}-\d{1,4}$/.test(n) && n.replace(/\D/g, "").length >= 8;
  const hasLongNumber = (text) => [...text.matchAll(NUMBERISH)].some((m) => longNumber(m[1]));
  const reEsc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const tidy = (s, ownNumber) => {
    let text = (s || "").replace(/[(\[（]([^)\]）]*)[)\]）]/g, (all, inner) =>
      (hasLongNumber(inner) || (ownNumber && inner.includes(ownNumber)) ? " " : all));
    if (ownNumber) text = text.replace(new RegExp(NUM_LABEL + reEsc(ownNumber), "g"), " ");
    return text.replace(NUMBERISH, (all, n) => (longNumber(n) ? " " : all))
      .replace(/\s{2,}/g, " ").replace(/\s+([.,:;!?])/g, "$1").replace(/[\s:,;–-]+$/, "").trim();
  };
  // A package that came from an email is first named after the email's subject. That is long, so the
  // app shows "Order from <shop>" until you give the package a name of your own.
  const namedByEmail = (p) => !!(p.title && p.email_subject && p.email_subject.startsWith(p.title));
  const displayName = (p) => {
    if (p.title && !namedByEmail(p)) return p.title;
    if (p.store && (p.title || p.source === "gmail" || p.order_ref)) return T("order_from", { s: p.store });
    return p.store || tidy(p.title || p.email_subject, p.tracking_number) || numberOf(p);
  };

  // The name of a step in the reader's language, from its kind (server/phases.py). "" when a kind has no name.
  const KIND_KEY = { order: "step_ordered", label: "st_info_received", customs: "st_customs", out_for_delivery: "st_out_for_delivery",
    transit: "st_in_transit", pickup_point: "st_ready_for_pickup", home: "st_delivered", problem: "st_exception" };
  const kindName = (kind) => (!kind || kind === "other" ? "" : T(KIND_KEY[kind] || "ev_" + kind));
  // Is the wording already in the reader's language? Told by its letters; for English, by having only Latin letters.
  const SCRIPT = { he: /[\u0590-\u05FF]/, ar: /[\u0600-\u06FF]/, ru: /[\u0400-\u04FF]/, uk: /[\u0400-\u04FF]/,
    hi: /[\u0900-\u097F]/, zh: /[\u4E00-\u9FFF]/, ja: /[\u3040-\u30FF\u4E00-\u9FFF]/, ko: /[\uAC00-\uD7AF]/ };
  const inMyLanguage = (text) => (state.lang === "en" ? !/[\u0250-\u1FFF\u2C00-\uD7FF\uF900-\uFDFF]/.test(text)
    : SCRIPT[state.lang] ? SCRIPT[state.lang].test(text) : false);
  const PAID_MARK = "\u2714";
  const fromMessage = (text) => /^(?:\u{1F4AC}|\u2709)/u.test(text);   // a text message (speech balloon) or an email (envelope)
  const wordy = (text) => text.length > 40 || text.trim().split(/\s+/).length > 5;
  // What to show for a step. On a package's page: the carrier's own words when they are in the reader's
  // language, otherwise the step's name in the reader's language with those words under it; a message or an
  // email always goes under the step's name. In the list (brief) only one line fits, so a long sentence gives
  // way to the step's name too. Two kinds of words stay even there: a message that a parcel is waiting for
  // you (it holds the place and the code) and what went wrong.
  function stepText(description, kind, brief = false) {
    const text = description === PAID_MARK ? "" : description || "";  // "I've paid" is a step that is only a mark
    const name = kindName(kind), mine = inMyLanguage(text), told = fromMessage(text);
    let asIs;
    if (!name) asIs = true;
    else if (!text.trim()) asIs = false;
    else if (kind === "message" || kind === "email") asIs = brief || mine;
    else if (brief && kind === "pickup_point" && told) asIs = true;
    else if (brief && kind === "problem" && mine) asIs = true;
    else asIs = mine && !told && !(brief && wordy(text));
    return asIs ? { main: text, sub: "" } : { main: name, sub: text };
  }

  const ICON = {
    refresh: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><path d="M21 4v5h-5"/></svg>',
    gear: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68 1.65 1.65 0 0 0 10 3.17V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9c.14.34.4.62.73.79.32.15.67.21 1 .21H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>',
    menu: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M4 7h16M4 12h16M4 17h16"/></svg>',
    help: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6v.6"/><circle cx="12" cy="17" r=".6" fill="currentColor"/></svg>',
    check: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12l5 5 9-10"/></svg>',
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
  // How far along the six stages a package is. The server says it (server/phases.py): a parcel that has left
  // the customs of the country it is going to is "on the way" again by its status, and near by its stage.
  // A parcel that was told of without its number is kept under a made-up handle, which is never shown.
  // An order that has no parcel number yet goes by its order number.
  const numberOf = (p) => (!p.handle_only ? p.tracking_number : p.order_ref ? T("order_no", { n: p.order_ref }) : T("no_number"));
  // The number as it is shown. A parcel number is written left to right in every language, but its line stands
  // where the other lines of the card or page stand: so the number is marked, not its line (a line that is itself
  // left to right lands on the left of a Hebrew or Arabic screen, away from the title).
  const numberHtml = (p) => (p.handle_only ? esc(numberOf(p)) : `<span class="mono">${esc(numberOf(p))}</span>`);
  // The shop confirmed the order and nothing has been said since: "Ordered", not "Checking…" (nobody is being asked).
  const justOrdered = (p) => !!(p && p.handle_only && p.status === "pending");
  const stageOf = (p) => p.stage ?? (p.status === "in_transit" && p.past_customs ? 3 : STEP_OF[p.status] ?? 0);
  const STEPS = ["step_ordered", "step_shipped", "step_transit", "step_customs", "step_near", "step_done"];
  // The stages on a package's line. A delivery inside one country meets no customs, so its line has five
  // stages and not six. The server says which packages those are (tracker.is_domestic).
  const lineOf = (p) => (p.domestic && stageOf(p) !== 3 ? [0, 1, 2, 4, 5] : [0, 1, 2, 3, 4, 5]);
  const pastCustoms = (p) => p.status === "in_transit" && p.past_customs && stageOf(p) === 4;

  // The status in a word. For a parcel that is on the way again after customs the word alone would hide the news:
  // its page says both, and its card, where there is less room, says the news.
  const statusPill = (s, p, brief) => `<span class="pill dot s-${esc(s)}">${esc(
    justOrdered(p) ? T("step_ordered")
      : !p || !pastCustoms(p) ? T("st_" + s) : brief ? T("ev_customs_done") : `${T("st_" + s)} · ${T("ev_customs_done")}`)}</span>`;

  // ---------- router ----------
  function route(hash) {
    if (location.hash !== hash) location.hash = hash; else transition(render);
  }
  window.addEventListener("hashchange", () => transition(render));
  try { history.scrollRestoration = "manual"; } catch { /* old browser */ }

  // A newly opened screen starts at the top; the two lists come back where you left them.
  const scrollPos = {};
  let shownHash = null;
  let arrivedFrom = null;  // the screen we just left; null when the same screen is only drawn again
  let gearFrom = null;     // where the gear button was on the screen when Settings was opened from it
  async function render() {
    applyLang();
    const h = location.hash || "#/";
    const moved = shownHash !== h;
    if (moved && shownHash !== null) scrollPos[shownHash] = window.scrollY;
    arrivedFrom = moved ? shownHash : null;
    gearFrom = null;
    if (moved && h === "#/settings") {
      const r = $app.querySelector(".gear-ico")?.getBoundingClientRect();
      if (r && r.width) gearFrom = { x: r.left + r.width / 2, y: r.top + r.height / 2 };
    }
    shownHash = h;
    document.documentElement.classList.toggle("on-package", h.startsWith("#/p/"));  // see wirePullToClose
    // Leaving Settings ends the preview of the other half of the day. This runs inside the screen
    // change's animation, so the look changes together with the screen.
    onLookTick = null;
    if (h !== "#/settings") peekSlot = null;
    syncTheme();
    try {
      await renderScreen(h);
    } catch (e) {
      // The server did not answer: say so in place of the screen that could not be drawn. A screen that is
      // already there stays, with a short note.
      if (e.offline && (moved || !$app.firstElementChild)) renderUnreachable();
      else if (e.message !== "Not logged in") toast(e.message);
    }
    if (moved && shownHash === h) window.scrollTo(0, h === "#/" || h === "#/archive" ? scrollPos[h] || 0 : 0);
  }
  async function renderScreen(h) {
    if (h === "#/login") return renderAuth();
    if (h.startsWith("#/p/")) return renderDetail(parseInt(h.slice(4), 10));
    if (h === "#/guide") return renderGuide();
    if (h === "#/help") return renderHelp();
    if (h === "#/add") return renderAdd();
    if (h === "#/settings") return renderSettings();
    if (h === "#/archive") return renderList(true);
    return renderList(false);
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
        <div style="margin-top:20px;max-width:200px;margin-inline:auto">${langSelect("authLang")}</div>
      </div>`;
    document.getElementById("authLang").onchange = (e) => setLang(e.target.value);
    document.getElementById("authForm").onsubmit = async (e) => {
      e.preventDefault();
      const f = new FormData(e.target);
      try {
        if (setup) {
          await api("/api/setup", { method: "POST", body: { code: f.get("code"), password: f.get("password") } });
          api("/api/settings", { method: "PUT", body: { language: state.lang } }).catch(() => {});
          state.guideStep = 1;
          return route("#/guide");
        }
        await api("/api/login", { method: "POST", body: { password: f.get("password") } });
        route("#/");
      } catch (err) { toast(err.message); }
    };
    $app.querySelector("input").focus();
  }

  async function setLang(l, { rerender = true } = {}) {
    try { await I18N.load(l); } catch (e) { toast(e.message); return; }
    state.lang = l;
    localStorage.setItem("ph_lang", l);
    if (rerender) render();
  }

  // ---------- list ----------
  function topBar(title, { back = false, right = "" } = {}) {
    return `
      <header class="top"><div class="top-row">
        ${back ? `<button class="icon-btn" data-back aria-label="${esc(T("back"))}" style="${isRTL() ? "transform:scaleX(-1)" : ""}">${ICON.back}</button>` : ""}
        <div class="brand">${back ? "" : '<img src="/icon.svg" alt="">'}<span>${esc(title)}</span></div>
        <div class="spacer"></div>${right}
      </div></header><div class="top-gap" aria-hidden="true"></div>`;
  }
  const goBack = () => (history.length > 1 ? history.back() : route("#/"));
  function wireBack() {
    $app.querySelectorAll("[data-back]").forEach((b) => (b.onclick = goBack));
  }

  // Pull down to close. At the top of a package's page, a finger dragged down takes the page with
  // it. Let go far enough, or flick, and the page goes back into its card on the list; let go
  // sooner and it springs back. Anywhere else the same drag is an ordinary scroll.
  const PULL_CLOSE = 120;  // how far the finger travels before letting go closes the page (px)
  function wirePullToClose(page) {
    const mark = document.createElement("div");
    mark.className = "pull-mark";
    mark.setAttribute("aria-hidden", "true");
    mark.innerHTML = CHEVRON;
    $app.appendChild(mark);
    let finger = null, x0 = 0, y0 = 0, dy = 0, pulling = false, armed = false, speed = 0, lastY = 0, lastT = 0;

    page.addEventListener("touchstart", (e) => {
      finger = null;
      if (e.touches.length !== 1 || window.scrollY > 0 || e.target.closest("input, textarea, select")) return;
      const t = e.touches[0];
      finger = t.identifier; x0 = t.clientX; y0 = lastY = t.clientY; lastT = e.timeStamp;
      dy = 0; speed = 0; pulling = false; armed = false;
    }, { passive: true });

    page.addEventListener("touchmove", (e) => {
      if (finger === null) return;
      const t = [...e.touches].find((x) => x.identifier === finger);
      if (!t || e.touches.length > 1) return end(true);
      const mx = t.clientX - x0, my = t.clientY - y0;
      if (!pulling) {
        // The first move decides, because the browser has to be told at once that this drag is taken:
        // downwards, and more down than sideways, is a pull. Anything else stays the browser's.
        if (my <= 0 || my < Math.abs(mx) * 0.6 || window.scrollY > 0) { finger = null; return; }
        pulling = true;
        page.classList.remove("settling");
        page.classList.add("pulling");
      }
      if (e.cancelable) e.preventDefault();
      dy = Math.max(0, my);
      const dt = Math.max(1, e.timeStamp - lastT);
      speed = 0.6 * ((t.clientY - lastY) / dt) + 0.4 * speed;  // px per millisecond, downwards
      lastY = t.clientY; lastT = e.timeStamp;
      const near = Math.min(1, dy / PULL_CLOSE);
      page.style.transform = `translate3d(0, ${Math.round(dy * 0.6)}px, 0) scale(${(1 - Math.min(1, dy / 360) * 0.1).toFixed(3)})`;
      mark.style.opacity = near.toFixed(2);
      mark.style.transform = `translate(-50%, ${Math.round(Math.min(dy, 220) * 0.22)}px) scale(${(0.6 + 0.4 * near).toFixed(2)})`;
      if ((dy >= PULL_CLOSE) !== armed) {
        armed = !armed;
        mark.classList.toggle("armed", armed);
        if (armed && navigator.vibrate) try { navigator.vibrate(8); } catch { /* not allowed: no matter */ }
      }
    }, { passive: false });

    function end(cancelled) {
      if (finger === null) return;
      finger = null;
      if (!pulling) return;
      pulling = false;
      if (!cancelled && (dy >= PULL_CLOSE || (speed > 0.55 && dy > 36))) {
        mark.remove();
        goBack();  // the page stays where it was let go; the screen change takes it from there into its card
        return;
      }
      page.classList.remove("pulling");
      page.classList.add("settling");
      page.style.transform = "";
      mark.style.opacity = 0;
      mark.classList.remove("armed");
      setTimeout(() => page.classList.remove("settling"), 340);
    }
    page.addEventListener("touchend", () => end(false));
    page.addEventListener("touchcancel", () => end(true));
  }

  // Small animated icon per status.
  const ST_ICON = (() => {
    const svg = (d) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${d}</svg>`;
    const truck = svg('<path d="M3 6h11v9H3z"/><path d="M14 9h4l3 3v3h-7z"/><circle cx="7" cy="17" r="1.8"/><circle cx="17" cy="17" r="1.8"/>');
    const wait = svg('<path d="M6 3h12M6 21h12M7 3c0 5 10 5 10 9s-10 4-10 9M17 3c0 5-10 5-10 9"/>');
    return {
      pending: wait, not_found: wait, expired: wait,
      info_received: svg('<path d="M20.6 13.4 13.4 20.6a2 2 0 0 1-2.8 0L3 13V3h10l7.6 7.6a2 2 0 0 1 0 2.8z"/><circle cx="8" cy="8" r="1.5"/>'),
      in_transit: truck, out_for_delivery: truck,
      customs: svg('<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="M9 12l2 2 4-4"/>'),
      ready_for_pickup: svg('<path d="M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/>'),
      delivered: svg('<circle cx="12" cy="12" r="9"/><path d="M8 12.5l2.8 2.8L16.5 9.5"/>'),
      exception: svg('<path d="M12 3l10 18H2z"/><path d="M12 10v4M12 17.5v.5"/>'),
    };
  })();
  // An icon for the phase of each step in a package's journey: warehouse, plane, customs, van, home...
  // The server says which phase a step is (server/phases.py).
  const PHASE_ICON = (() => {
    const svg = (d) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">${d}</svg>`;
    return {
      label: ST_ICON.info_received,
      pickup: svg('<path d="M4 8.5 12 4.5l8 4v8l-8 4-8-4z"/><path d="M4 8.5l8 4 8-4M12 12.5v8"/>'),
      warehouse: svg('<path d="M3 20.5V9l9-5 9 5v11.5"/><path d="M7.5 20.5v-8h9v8M7.5 16.5h9"/>'),
      plane: svg('<path transform="rotate(45 12 12)" d="M12 2.5c.9 0 1.5 1.3 1.5 3v3.8l7 4.2v2l-7-2.2v4l2 1.5v1.5L12 19.5l-3.5.8v-1.5l2-1.5v-4l-7 2.2v-2l7-4.2V5.5c0-1.7.6-3 1.5-3z"/>'),
      ship: svg('<path d="M3 15.5h18l-2 4.5H5z"/><path d="M6 15.5v-4h12v4M9.5 11.5v-4h5v4M12 7.5v-3"/>'),
      customs: ST_ICON.customs,
      truck: ST_ICON.in_transit,
      pickup_point: ST_ICON.ready_for_pickup,
      home: svg('<path d="M3.5 11.5 12 4.5l8.5 7"/><path d="M5.5 10.5V20h13v-9.5"/><path d="M10 20v-5.5h4V20"/>'),
      problem: ST_ICON.exception,
      payment: svg('<path d="M6 3.5h12v17l-3-1.8-3 1.8-3-1.8-3 1.8z"/><path d="M9.5 8.5h5M9.5 12.5h5"/>'),
      message: svg('<path d="M4 5h16v11H10l-4.5 4v-4H4z"/>'),
      email: svg('<path d="M3.5 6h17v12h-17z"/><path d="M3.5 7l8.5 6 8.5-6"/>'),
      other: svg('<circle cx="12" cy="12" r="3.2"/>'),
    };
  })();
  const PARCEL = '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 2 3 6.5v11L12 22l9-4.5v-11zM12 4.2l6.4 3.2L12 10.6 5.6 7.4z" opacity=".95"/></svg>';
  const CHEVRON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M6 9l6 6 6-6"/></svg>';

  function card(p, i = 0) {
    const stuckDays = p.status !== "delivered" && p.last_event_time ? daysSince(p.last_event_time) : null;
    const eta = p.status !== "delivered" ? etaText(p) : "";
    const name = displayName(p);
    const meta = [p.store && !name.includes(p.store) ? p.store : null, p.carrier].filter(Boolean).join(" · ");
    const last = p.last_event ? stepText(tidy(p.last_event, p.tracking_number), p.last_kind, true).main : "";
    const line = lineOf(p);
    const pct = Math.round((Math.max(line.indexOf(stageOf(p)), 0) / (line.length - 1)) * 100);
    return `
      <div class="card-wrap" style="--dir:${i % 2 ? -1 : 1}" data-id="${p.id}">
      <div class="swipe-bg s-${esc(p.status)}"><span class="sw sw-refresh">${ICON.refresh} ${esc(T("refresh"))}</span><span class="sw sw-archive">${esc(p.archived ? T("unarchive") : T("archive"))} 🗄</span></div>
      <a class="card s-${esc(p.status)}" href="#/p/${p.id}" data-pid="${p.id}" style="${p.id === state.vtPkg ? `view-transition-name:pkg-${p.id}` : ""}">
        <div class="card-head">
          <span class="st-ico ico-${esc(p.status)}" aria-hidden="true">${ST_ICON[p.status] || ST_ICON.pending}</span>
          <div class="card-title"><span class="card-name">${esc(name)}</span>
            ${meta ? `<div class="card-meta">${esc(meta)}</div>` : ""}
          </div>
          ${statusPill(p.status, p, true)}
        </div>
        <div class="card-num${p.handle_only ? " muted" : ""}">${numberHtml(p)}</div>
        ${last ? `<div class="card-event"><span class="grow own-dir">${esc(last)}${p.last_location ? ` <span class="muted">· ${esc(p.last_location)}</span>` : ""}</span><span class="when">${esc(rel(p.last_event_time))}</span></div>` : ""}
        <div class="card-foot">
          ${p.payment && p.payment.state === "due" ? (p.payment.verdict === "scam"
            ? `<span class="tag scam">${ST_ICON.exception}${esc(T("ev_scam"))}</span>`
            : `<span class="tag pay">${PHASE_ICON.payment}${esc(T("pay_chip"))}${p.payment.amount ? ` <bdi>${esc(p.payment.amount)}</bdi>` : ""}</span>`) : ""}
          ${p.unseen_change ? `<span class="tag new">${esc(T("new_update"))}</span>` : ""}
          ${eta ? `<span class="tag">${esc(T("expected"))}: ${esc(eta)}</span>` : ""}
          ${stuckDays !== null && stuckDays >= 7 ? `<span class="tag warn">${esc(T("stuck", { d: stuckDays }))}</span>` : ""}
          ${p.source === "gmail" ? `<span class="tag">Gmail</span>` : ""}
          ${p.source === "sms" ? `<span class="tag">${esc(T("src_sms"))}</span>` : ""}
          ${p.last_error ? `<span class="tag warn">${esc(T("error"))}</span>` : ""}
          <span class="spacer"></span>
          <button class="peek-btn" data-peek="${p.id}" aria-label="${esc(T("timeline"))}" aria-expanded="false">${CHEVRON}</button>
        </div>
        <div class="track${line.length === 5 ? " five" : ""}" style="--p:${pct}" aria-hidden="true"><div class="track-line"><i class="track-fill"></i></div><span class="track-dot">${PARCEL}</span></div>
        <div class="peek" hidden></div>
      </a>
      </div>`;
  }

  async function renderList(archived) {
    const data = await api(`/api/packages${archived ? "?archived=true" : ""}`);
    state.packages = data.packages;
    state.provider = data.provider;
    state.lastRefresh = data.last_refresh;

    const right = archived ? "" : `
      <button class="icon-btn" id="refreshBtn" aria-label="${esc(T("refresh_all"))}">${ICON.refresh}</button>
      <a class="icon-btn" href="#/settings" aria-label="${esc(T("settings"))}"><span class="gear-ico${arrivedFrom === "#/settings" ? " back" : ""}">${ICON.gear}</span></a>
      <button class="icon-btn" id="menuBtn" aria-label="${esc(T("menu"))}">${ICON.menu}</button>`;

    $app.innerHTML = `
      <div class="wrap">
        ${topBar(archived ? T("archived") : T("app_name"), { back: archived, right })}
        ${!archived ? `<div class="sub">${esc(T("updated"))} ${esc(rel(state.lastRefresh))}</div>` : ""}
        ${state.provider === "demo" && !archived ? `<div class="banner">${esc(T("demo_banner"))} <a href="#/guide" data-guide="2">${esc(T("getting_started"))}</a></div>` : ""}
        ${state.packages.length > 4 ? `<input class="search" id="q" type="search" placeholder="${esc(T("search"))}" value="${esc(state.q)}">` : ""}
        <div id="list"></div>
        ${!archived ? `<p class="small" style="text-align:center;margin-top:28px"><a href="#/archive">${esc(T("archived"))}</a></p>` : ""}
      </div>
      ${!archived ? `<a class="fab" href="#/add">${ICON.plus}<span>${esc(T("add"))}</span></a>` : ""}`;
    wireBack();
    setTimeout(enhance, 0);
    $app.querySelectorAll("[data-guide]").forEach((a) => (a.onclick = () => { state.guideStep = +a.dataset.guide; }));
    drawList(archived);

    if (!archived) showInstallBanner();
    // A message asked for money for a package that is not here (server/payments.py). Said once, until the next one.
    const asked = data.asked_elsewhere;
    if (!archived && asked && localStorage.getItem("ph_asked_seen") !== asked.latest) {
      const b = document.createElement("div");
      b.className = "banner install asked";
      b.innerHTML = `<span class="grow">${esc(T("asked_elsewhere"))}</span>
        <a class="btn small" href="#/settings">${esc(T("asked_show"))}</a>
        <button class="btn small" aria-label="${esc(T("not_now"))}">✕</button>`;
      const seen = () => localStorage.setItem("ph_asked_seen", asked.latest);
      b.querySelector("a").onclick = () => { seen(); sessionStorage.setItem("ph_show", "helperRecent"); };
      b.querySelector("button").onclick = () => { seen(); b.remove(); };
      document.querySelector(".wrap .sub")?.after(b);
    }
    // An update that is waiting, and a tracking quota that is running out. The server is asked each time the list
    // is drawn, and its answer comes a moment after the list: a banner added then pushes the whole list down
    // under the reader's finger. So what the server said the last time is shown at once, with the list, and a
    // new answer changes the banner only if it says something else.
    const showUpdate = (u) => {
      document.getElementById("updateBanner")?.remove();
      if (!u || !u.available || localStorage.getItem("ph_update_hidden") === u.latest) return;
      const b = document.createElement("div");
      b.id = "updateBanner";
      b.className = "banner install";
      b.innerHTML = `<span class="grow">🔄 ${esc(T("update_available", { v: u.latest }))}</span>
        <a class="btn primary small" href="#/settings">${esc(T("update_now"))}</a>
        <button class="btn small" aria-label="${esc(T("not_now"))}">✕</button>`;
      b.querySelector("button").onclick = () => { localStorage.setItem("ph_update_hidden", u.latest); b.remove(); };
      document.querySelector(".wrap .sub")?.after(b);
    };
    const showQuota = (left) => {
      document.getElementById("quotaBanner")?.remove();
      if (left == null || left > 10) return;
      const b = document.createElement("div");
      b.id = "quotaBanner";
      b.className = "banner warn";
      b.textContent = T("quota_low", { n: left });
      document.querySelector(".wrap .sub")?.after(b);
    };
    if (!archived) {
      showUpdate(state.update);
      api("/api/update").then((u) => {
        const was = state.update;
        state.update = u;
        if (!was || was.available !== u.available || was.latest !== u.latest) showUpdate(u);
      }).catch(() => {});
    }
    if (!archived && state.provider === "17track") {
      showQuota(state.quotaLeft);
      api("/api/provider").then((r) => {
        const left = r.quota && r.quota.remaining != null ? r.quota.remaining : null, was = state.quotaLeft;
        state.quotaLeft = left;
        if (was !== left) showQuota(left);
      }).catch(() => {});
    }
    const mb = document.getElementById("menuBtn");
    if (mb) mb.onclick = openMenu;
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
      !q || [displayName(p), p.title, p.store, p.tracking_number, p.carrier, p.last_event].some((v) => (v || "").toLowerCase().includes(q)));

    if (!items.length) {
      list.innerHTML = `<div class="empty"><img src="/icon.svg" alt=""><h2>${esc(T("empty_title"))}</h2><p>${esc(T("empty_hint"))}</p>
        ${archived ? "" : `<a class="btn" href="#/guide">${esc(T("getting_started"))}</a>`}</div>`;
      return;
    }
    let n = 0;
    if (archived) list.innerHTML = items.map((p) => card(p, n++)).join("");
    else list.innerHTML = GROUPS.map((g) => {
      const its = items.filter((p) => g.statuses.includes(p.status));
      if (!its.length) return "";
      return `<div class="group-title"><span>${esc(T("group_" + g.key))}</span> <span class="count">${its.length}</span></div>${its.map((p) => card(p, n++)).join("")}`;
    }).join("");
    wireCards(list, archived);
    celebrate(items);
  }

  // ---------- card interactions: peek, swipe, journey track, celebration ----------
  const peekCache = {};
  function wireCards(root, archived) {
    // Journey track fills when the card comes into view.
    const io = "IntersectionObserver" in window ? new IntersectionObserver((es) => es.forEach((e) => {
      if (e.isIntersecting) { e.target.classList.add("go"); io.unobserve(e.target); }
    }), { threshold: 0.35 }) : null;
    root.querySelectorAll(".card-wrap").forEach((w) => (io ? io.observe(w) : w.classList.add("go")));

    // Peek: show the last steps inside the card.
    root.querySelectorAll("[data-peek]").forEach((b) => (b.onclick = async (e) => {
      e.preventDefault(); e.stopPropagation();
      const box = b.closest(".card").querySelector(".peek");
      const open = box.hidden;
      b.setAttribute("aria-expanded", String(open));
      b.classList.toggle("open", open);
      if (!open) { box.classList.remove("open"); setTimeout(() => (box.hidden = true), 250); return; }
      const id = b.dataset.peek;
      if (!peekCache[id]) {
        try { const pkg = (await api(`/api/packages/${id}`)).package; peekCache[id] = pkg.events.slice(0, 4).map((x) => ({ ...x, number: pkg.tracking_number })); } catch { peekCache[id] = []; }
      }
      const ev = peekCache[id];
      box.innerHTML = ev.length ? `<ol class="peek-list">${ev.map((x, k) => `
        <li class="s-${esc(x.status || "pending")}" style="--k:${k}"><span class="own-dir">${esc(stepText(tidy(x.description, x.number), x.kind, true).main)}</span>
          <small>${esc(fmtDateTime(x.time))}${x.location ? " · " + esc(x.location) : ""}</small></li>`).join("")}</ol>`
        : `<p class="muted small">${esc(T("no_events"))}</p>`;
      box.hidden = false;
      requestAnimationFrame(() => box.classList.add("open"));
    }));

    // Opening a package: only that card is animated into the package page.
    root.querySelectorAll(".card").forEach((c) => c.addEventListener("click", (e) => {
      if (e.defaultPrevented || e.target.closest("[data-peek]")) return;
      root.querySelectorAll(".card").forEach((x) => (x.style.viewTransitionName = ""));
      state.vtPkg = +c.dataset.pid;
      c.style.viewTransitionName = `pkg-${c.dataset.pid}`;
    }));

    // Swipe (touch): left = archive / move back (with undo), right = refresh.
    root.querySelectorAll(".card-wrap").forEach((w) => {
      const c = w.querySelector(".card"), bg = w.querySelector(".swipe-bg");
      let x0 = 0, y0 = 0, dx = 0, active = false, horiz = null, moved = false;
      const reset = () => {
        c.style.transition = ""; c.style.transform = ""; bg.style.opacity = 0;
        w.classList.remove("swiping");
      };
      c.addEventListener("pointerdown", (e) => {
        if (e.pointerType !== "touch") return;
        x0 = e.clientX; y0 = e.clientY; dx = 0; active = true; horiz = null; moved = false;
      });
      c.addEventListener("pointermove", (e) => {
        if (!active) return;
        const mx = e.clientX - x0, my = e.clientY - y0;
        if (horiz === null && Math.hypot(mx, my) > 10) horiz = Math.abs(mx) > Math.abs(my) * 1.3;
        if (!horiz) return;
        moved = true;
        dx = mx;
        w.classList.add("swiping");
        c.style.transition = "none";
        c.style.transform = `translateX(${dx}px) rotate(${dx / 60}deg)`;
        bg.style.opacity = Math.min(1, Math.abs(dx) / 90);
        bg.classList.toggle("left", dx < 0);
        bg.classList.toggle("armed", Math.abs(dx) > 90);
      });
      c.addEventListener("pointerup", async () => {
        if (!active) return;
        active = false;
        if (!moved) return;
        c.style.transition = "";
        const id = w.dataset.id;
        if (dx < -90) {
          const toArchive = !archived;
          c.style.transform = "translateX(-120%) rotate(-6deg)";
          w.classList.add("leaving");
          try {
            await api(`/api/packages/${id}`, { method: "PATCH", body: { archived: toArchive } });
            state.packages = state.packages.filter((p) => String(p.id) !== String(id));
            let title = w.previousElementSibling;
            while (title && !title.classList.contains("group-title")) title = title.previousElementSibling;
            setTimeout(() => {
              w.remove();
              const cnt = title?.querySelector(".count");
              if (cnt) { const n = (parseInt(cnt.textContent, 10) || 1) - 1; if (n <= 0) title.remove(); else cnt.textContent = n; }
              if (!state.packages.length) drawList(archived);
            }, 350);
            toast(toArchive ? T("archived") : T("saved"), { label: T("undo"), fn: async () => {
              await api(`/api/packages/${id}`, { method: "PATCH", body: { archived: !toArchive } });
              renderList(archived);
            } });
          } catch (err) { toast(err.message); w.classList.remove("leaving"); reset(); }
        } else if (dx > 90) {
          reset();
          w.classList.add("refreshing");
          try { await api(`/api/packages/${id}/refresh`, { method: "POST" }); } catch (err) { toast(err.message); }
          renderList(archived);
        } else {
          reset();
        }
      });
      // The browser took the gesture over (e.g. it became a scroll): put the card back, do nothing.
      c.addEventListener("pointercancel", () => { if (active) { active = false; reset(); } });
      // A swipe must not also open the package.
      c.addEventListener("click", (e) => { if (moved) { e.preventDefault(); moved = false; } }, true);
    });
  }

  // Confetti the first time you see that a package was delivered.
  function celebrate(items) {
    if (!motionOn()) return;
    let seen = [];
    try { seen = JSON.parse(localStorage.getItem("ph_celebrated") || "[]"); } catch { /* empty */ }
    const fresh = items.filter((p) => p.status === "delivered" && p.unseen_change && !seen.includes(p.id));
    if (!fresh.length) return;
    localStorage.setItem("ph_celebrated", JSON.stringify([...seen, ...fresh.map((p) => p.id)].slice(-200)));
    setTimeout(() => {
      const el = $app.querySelector(`.card-wrap[data-id="${fresh[0].id}"]`);
      const r = el?.getBoundingClientRect();
      const visible = r && r.top > 60 && r.bottom < innerHeight;
      if (visible) burst(r.left + r.width / 2, r.top + r.height / 2);
      else burst(innerWidth / 2, innerHeight * 0.4);  // card is off-screen: celebrate in the middle
    }, 700);
  }
  function burst(x, y) {
    const colors = ["#22e6ff", "#a855f7", "#ff3dbb", "#2bffa3", "#ffc73a", "#ffffff"];
    const box = document.createElement("div");
    box.className = "confetti";
    for (let i = 0; i < 70; i++) {
      const s = document.createElement("span");
      const a = Math.random() * Math.PI * 2, d = 80 + Math.random() * 220;
      s.style.left = `${x}px`; s.style.top = `${y}px`;
      s.style.background = colors[i % colors.length];
      s.style.setProperty("--x", `${Math.cos(a) * d}px`);
      s.style.setProperty("--y", `${Math.sin(a) * d - 120 + Math.random() * 260}px`);
      s.style.setProperty("--r", `${Math.random() * 720 - 360}deg`);
      s.style.animationDelay = `${Math.random() * 120}ms`;
      box.appendChild(s);
    }
    document.body.appendChild(box);
    setTimeout(() => box.remove(), 1800);
  }

  // ---------- detail ----------
  // Tax or a fee that was asked for (server/payments.py). The only addresses ParcelHub opens are the
  // ones the server lists as official, and they are checked once more here. A link that came in the
  // message is shown as text and is never made into a link.
  const officialUrl = (url, who) => {
    try {
      const u = new URL(url);
      const own = (who.domains || [who.site]).some((d) => d && (u.hostname === d || u.hostname.endsWith("." + d)));
      return u.protocol === "https:" && own && !u.username && !u.password ? u.href : "";
    } catch { return ""; }
  };
  const payeeName = (who) => (who.names && (who.names[state.lang] || who.names.en)) || who.site;
  const VERDICT_ICON = (() => {
    const svg = (d) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">${d}</svg>`;
    const icons = { official: svg('<circle cx="12" cy="12" r="9"/><path d="M8 12.5l2.8 2.8L16.5 9.5"/>'),
      unknown: svg('<circle cx="12" cy="12" r="9"/><path d="M9.6 9.5a2.5 2.5 0 1 1 3.6 2.3c-.8.4-1.2 1-1.2 1.9M12 16.8v.2"/>'),
      fake: svg('<circle cx="12" cy="12" r="9"/><path d="M9 9l6 6M15 9l-6 6"/>') };
    icons.listed = icons.unknown;   // a site the UPU lists and ParcelHub has not checked: known of, not vouched for
    return icons;
  })();
  function payPanel(p) {
    const pay = p.payment;
    if (!pay) return "";
    if (pay.state === "paid") {
      const byMe = p.events.some((e) => e.description === PAID_MARK);
      return `
        <section class="panel pay paid">
          <div class="pay-head"><span class="pay-ico" aria-hidden="true">${VERDICT_ICON.official}</span>
            <div class="pay-title">${esc(T("ev_paid"))}${pay.amount ? ` · <bdi>${esc(pay.amount)}</bdi>` : ""}</div></div>
          ${byMe ? `<button class="btn small" data-paid="0">${esc(T("pay_unmark"))}</button>` : ""}
        </section>`;
    }
    const scam = pay.verdict === "scam";
    const told = pay.source !== "carrier";   // it came in a message or an email, not as a step of the carrier's own tracking
    // An address inside a sentence in another script keeps its own direction (and the full stop stays at the end).
    const apart = (host) => "\u2068" + host + "\u2069";
    const checks = pay.links.map((l) => `<li class="v-${esc(l.verdict)}">${VERDICT_ICON[l.verdict] || ""}<span>${
      esc(T("link_" + l.verdict, { h: apart(l.host), real: apart(l.real || "") }))}</span></li>`);
    if (pay.after_delivery) checks.unshift(`<li class="v-${scam ? "fake" : "unknown"}">${VERDICT_ICON[scam ? "fake" : "unknown"]}<span>${esc(T("pay_after_delivery"))}</span></li>`);
    // Where to go: the page that takes the payment when ParcelHub knows one, else the payee's own site.
    const goUrl = pay.payee ? officialUrl(pay.payee.pay_url || pay.payee.site_url, pay.payee) : "";
    const checkUrl = pay.checker ? officialUrl(pay.checker.check_url, pay.checker) : "";
    const out = (url, label, primary) => `<a class="btn ${primary ? "primary" : ""}" data-official href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(label)} ↗</a>`;
    const buttons = [
      goUrl ? out(goUrl, T(scam ? "pay_check" : pay.payee.pay_url ? "pay_btn" : "pay_site", { s: payeeName(pay.payee) }), !scam) : "",
      checkUrl && checkUrl !== goUrl ? out(checkUrl, T("pay_check", { s: payeeName(pay.checker) }), false) : "",
    ].join("");
    const forget = `<button class="btn small" data-pay-delete>${esc(T("pay_delete"))}</button>`;
    return `
      <section class="panel pay ${scam ? "scam" : esc(pay.verdict)}">
        <div class="pay-head">
          <span class="pay-ico" aria-hidden="true">${scam ? ST_ICON.exception : PHASE_ICON.payment}</span>
          <div class="grow">
            <div class="pay-title">${esc(T(scam ? "pay_scam_title" : pay.tax ? "pay_title" : "ev_payment"))}</div>
            ${pay.amount && !scam ? `<div class="pay-sum"><bdi>${esc(pay.amount)}</bdi><span class="pay-said">${esc(T(told ? "pay_as_said" : "pay_as_tracked"))}</span></div>` : ""}
          </div>
        </div>
        ${checks.length ? `<ul class="pay-checks">${checks.join("")}</ul>` : ""}
        ${buttons ? `<div class="pay-actions">${buttons}</div><p class="muted small pay-note">${esc(T(scam ? "pay_scam_note" : "pay_copy_note"))}</p>`
          : `<p class="muted small pay-note">${esc(T("pay_no_site"))}</p>`}
        ${told ? `<details class="pay-msg"><summary>${esc(T("pay_message"))}${pay.sender ? ` · ${esc(pay.sender)}` : ""}</summary>
          <p class="own-dir">${esc(pay.text)}</p>${scam ? "" : forget}</details>` : ""}
        <div class="pay-foot">
          ${scam ? forget : `<button class="btn small" data-paid="1">${esc(T("pay_mark"))}</button>`}
          <span class="muted small grow">${esc(T("pay_rule"))}</span>
        </div>
      </section>`;
  }

  // ---------- the journey, in chapters ----------
  // A package's steps, newest first, gathered by the stage of the progress line each belongs to (the server
  // says which: server/phases.py). Every stage the parcel went through is a chapter: it is named once, with
  // the same word as on the line above, and what happened there is listed under it with its time.
  const STAGE_LOOK = ["pending", "info_received", "in_transit", "customs", "in_transit", "delivered"];   // a chapter's colour, by a status
  const WITH_NAME = ["payment", "paid", "scam", "problem", "out_for_delivery", "pickup_point"];           // kinds whose name is news in itself
  const MARK = /^(?:\u{1F4AC}|\u2709)\uFE0F?\s*/u;
  const dayOf = (iso) => { const d = new Date(iso); return isNaN(d) ? "" : `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`; };
  const fmtDate = (iso) => new Date(iso).toLocaleDateString(locale(), { day: "numeric", month: "short" });
  // The days a chapter covers: "9 Dec", or "10 – 11 Dec" the way the reader's language writes a range.
  function fmtSpan(from, to) {
    if (dayOf(from) === dayOf(to)) return fmtDate(to);
    try { return new Intl.DateTimeFormat(locale(), { day: "numeric", month: "short" }).formatRange(new Date(from), new Date(to)); }
    catch { return `${fmtDate(from)} – ${fmtDate(to)}`; }
  }
  const fmtTime = (iso) => { const d = new Date(iso); return isNaN(d) ? "" : d.toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit" }); };
  // Who told a step, as it is shown: an email is an envelope and the shop's name, and a message of an app that
  // has no name here is a speech bubble and its sender (the server's word for it, "Message", is English).
  const teller = (carrier) => (carrier || "").replace(/^Email(?: · )?/, "\u2709 ").replace(/^Message(?: · )?/, "\u{1F4AC} ").trim();

  function chapters(events) {
    const out = [];
    for (const e of events) {
      const stage = e.stage ?? 2, last = out[out.length - 1];
      if (last && last.stage === stage) last.steps.push(e);
      else out.push({ stage, steps: [e] });
    }
    return out;
  }

  function chapterIcon(ch) {
    const has = (phase) => ch.steps.some((e) => e.phase === phase);
    if (ch.stage === 5) return PHASE_ICON.home;
    if (ch.stage === 4) return has("pickup_point") ? PHASE_ICON.pickup_point : PHASE_ICON.truck;
    if (ch.stage === 3) return PHASE_ICON.customs;
    if (ch.stage === 2) return has("plane") ? PHASE_ICON.plane : has("ship") ? PHASE_ICON.ship : PHASE_ICON.truck;
    return ch.stage === 1 ? PHASE_ICON.pickup : PHASE_ICON.label;
  }

  // One step inside a chapter: the words that told it, without the mark of where they came from and without
  // an order's long number. The step's name in the reader's language goes above them when the words are in
  // another language, and always for a step whose name is the news (a request to pay, a scam, a problem).
  function chapterStep(e, p, title) {
    const raw = e.description === PAID_MARK ? "" : e.description || "";
    const words = fromMessage(raw) && !["payment", "paid", "scam"].includes(e.kind)
      ? tidy(raw.replace(MARK, ""), p.tracking_number).replace(/([^.])\.$/, "$1") : raw.replace(MARK, "");
    const name = ["email", "message", "other"].includes(e.kind) ? "" : kindName(e.kind);
    const alike = (a, b) => a.trim().toLocaleLowerCase() === b.trim().toLocaleLowerCase();
    if (!words.trim()) return { main: name || T("st_" + (e.status || p.status)), sub: "" };
    if (name && alike(name, words)) return { main: name, sub: "" };
    if (name && WITH_NAME.includes(e.kind)) return { main: name, sub: words };
    return !name || name === title || inMyLanguage(words) ? { main: words, sub: "" } : { main: name, sub: words };
  }

  function journey(p) {
    if (!p.events.length) return `<h3>${esc(T("timeline"))}</h3><p class="muted">${esc(T("no_events"))}</p>`;
    const all = chapters(p.events);
    const same = (steps) => steps.every((e) => (e.carrier || "") === (steps[0].carrier || ""));
    const oneTeller = same(p.events) ? teller(p.events[0].carrier) : "";      // told by one source all along: it is named once, at the top
    return `
      <h3 class="j-head">${esc(T("timeline"))}${oneTeller ? ` <span class="j-by">${esc(oneTeller)}</span>` : ""}</h3>
      <ol class="journey">${all.map((ch, n) => {
        const title = T(STEPS[ch.stage]);
        const times = ch.steps.map((e) => e.time).filter(Boolean);
        const days = new Set(times.map(dayOf)).size;
        const span = times.length ? fmtSpan(times[times.length - 1], times[0]) : "";
        const by = !oneTeller && same(ch.steps) ? teller(ch.steps[0].carrier) : "";
        const look = ch.stage === 4 && ["out_for_delivery", "ready_for_pickup"].includes(ch.steps[0].status) ? ch.steps[0].status : STAGE_LOOK[ch.stage];
        const now = n === 0 && p.status !== "delivered";
        let day = "";
        return `
        <li class="chapter s-${esc(look)}${n === 0 ? " latest" : ""}">
          <span class="t-ico" aria-hidden="true">${chapterIcon(ch)}</span>
          <div class="ch-head">
            <span class="ch-title">${esc(title)}</span>
            ${now ? `<span class="ch-now">${esc(T("now"))}</span>` : ""}
            <span class="ch-span">${esc([span, by].filter(Boolean).join(" · "))}</span>
          </div>
          <ul class="ch-steps">${ch.steps.map((e) => {
            const st = chapterStep(e, p, title);
            const newDay = days > 1 && e.time && dayOf(e.time) !== day;
            if (e.time) day = dayOf(e.time);
            const meta = [e.location, oneTeller || by ? "" : teller(e.carrier)].filter(Boolean).join(" · ");
            return `${newDay ? `<li class="ch-day">${esc(fmtDay(e.time))}</li>` : ""}
            <li class="ch-step${["payment", "paid", "scam"].includes(e.kind) ? ` k-${e.kind}` : ""}${e.status === "exception" ? " s-exception" : ""}">
              <time class="ch-time"${e.time ? ` datetime="${esc(e.time)}"` : ""}>${esc(e.time ? fmtTime(e.time) : "")}</time>
              <div class="ch-body">
                <div class="ch-main own-dir">${esc(st.main)}</div>
                ${st.sub ? `<div class="t-orig own-dir">${esc(st.sub)}</div>` : ""}
                ${meta ? `<div class="t-meta own-dir">${esc(meta)}</div>` : ""}
              </div>
            </li>`; }).join("")}
          </ul>
        </li>`; }).join("")}
      </ol>`;
  }

  // ---------- photos of a package ----------
  // The reader keeps pictures with a package: the courier's photo of the delivery, a receipt, the label. He adds
  // them himself. ParcelHub never takes a picture from a link in a message (server/photos.py says why).
  const PHOTO_SIDE = 2000;      // the longest side of a picture as it is sent, in pixels

  // A phone's photo is several megabytes and carries where it was taken. Before it is sent it is drawn smaller and
  // saved again as a JPEG: a few hundred kilobytes, with none of the camera's notes. A kind that this browser
  // cannot draw is sent as it is, and the server decides whether it keeps it.
  async function shrink(file) {
    try {
      const bmp = await createImageBitmap(file, { imageOrientation: "from-image" });
      const k = Math.min(1, PHOTO_SIDE / Math.max(bmp.width, bmp.height));
      const c = document.createElement("canvas");
      c.width = Math.max(1, Math.round(bmp.width * k));
      c.height = Math.max(1, Math.round(bmp.height * k));
      const g = c.getContext("2d");
      g.fillStyle = "#fff";       // a see-through picture gets a white ground, as paper has
      g.fillRect(0, 0, c.width, c.height);
      g.drawImage(bmp, 0, 0, c.width, c.height);
      if (bmp.close) bmp.close();
      const blob = await new Promise((done) => c.toBlob(done, "image/jpeg", 0.86));
      if (blob) return blob;
    } catch { /* not a picture this browser draws */ }
    return file;
  }

  // Sends one picture. Returns the package's pictures as they are now, or null when it was not kept.
  async function sendPhoto(id, file) {
    let res;
    try {
      const body = await shrink(file);
      res = await fetch(`/api/packages/${id}/photos`, {
        method: "POST", body, credentials: "same-origin",
        headers: { "Content-Type": body.type || "application/octet-stream" },
      });
    } catch { toast(T("unreachable_title")); return null; }
    if (res.status === 401) { route("#/login"); return null; }
    if (!res.ok) { toast(T(res.status === 413 ? "photo_big" : res.status === 409 ? "photo_many" : "photo_bad")); return null; }
    try { return (await res.json()).photos; } catch { return null; }
  }

  function drawPhotos(p) {
    const box = document.getElementById("photosBox");
    if (!box) return;
    const list = p.photos || [];
    const src = (ph) => `/api/packages/${Number(p.id)}/photos/${Number(ph.id)}`;
    box.innerHTML = `
      <div class="photos-head">
        <h3>${esc(T("photos"))}</h3>
        <button class="btn small" id="photoAdd">+ ${esc(T("photo_add"))}</button>
      </div>
      ${list.length ? `<div class="photos">${list.map((ph, i) => `
        <button class="photo" data-photo="${Number(ph.id)}" aria-label="${esc(T("photos"))} ${i + 1}"><img src="${src(ph)}" alt="" loading="lazy" decoding="async"></button>`).join("")}
      </div>` : `<p class="muted small photos-hint">${esc(T("photos_hint"))}</p>`}
      <input type="file" id="photoFile" accept="image/*" multiple hidden>`;
    const file = box.querySelector("#photoFile"), add = box.querySelector("#photoAdd");
    add.onclick = () => file.click();
    file.onchange = async () => {
      add.disabled = true;
      for (const f of Array.from(file.files || [])) {
        const now = await sendPhoto(p.id, f);
        if (!now) break;
        p.photos = now;
      }
      if (document.getElementById("photosBox") === box) drawPhotos(p);     // still on this package's page
    };
    box.querySelectorAll("[data-photo]").forEach((b) => (b.onclick = () => openPhoto(p, Number(b.dataset.photo))));
  }

  // One picture, as large as the screen lets it be. "Back" closes it and stays on the package's page: the open
  // picture is a step of its own in the browser's history, taken out again when it is closed another way.
  function openPhoto(p, photoId) {
    const el = document.createElement("div");
    el.className = "viewer";
    el.setAttribute("role", "dialog");
    el.setAttribute("aria-modal", "true");
    el.setAttribute("aria-label", T("photos"));
    el.innerHTML = `
      <img src="/api/packages/${Number(p.id)}/photos/${photoId}" alt="">
      <div class="viewer-bar">
        <button class="btn danger" data-del>${esc(T("delete"))}</button>
        <button class="btn" data-close>${esc(T("close"))}</button>
      </div>`;
    let shown = true, stepped = false;
    const shut = () => {
      if (!shown) return;
      shown = false;
      el.remove();
      document.removeEventListener("keydown", onKey);
      window.removeEventListener("popstate", shut);
      window.removeEventListener("hashchange", shut);
    };
    const close = () => { if (stepped && shown) history.back(); else shut(); };     // "back" comes round to shut()
    const onKey = (e) => { if (e.key === "Escape") close(); };
    el.onclick = (e) => { if (e.target === el || e.target.closest("[data-close]")) close(); };
    el.querySelector("[data-del]").onclick = async () => {
      if (!confirm(T("photo_delete_q"))) return;
      try { p.photos = (await api(`/api/packages/${p.id}/photos/${photoId}`, { method: "DELETE" })).photos; }
      catch (err) { toast(err.message); return; }
      close();
      drawPhotos(p);
    };
    document.addEventListener("keydown", onKey);
    document.body.appendChild(el);
    try { history.pushState({ photo: photoId }, ""); stepped = true; } catch { /* no history here: the buttons close it */ }
    window.addEventListener("popstate", shut);
    window.addEventListener("hashchange", shut);
    el.querySelector("[data-close]").focus();
  }

  async function renderDetail(id) {
    state.vtPkg = id;  // so the card grows into this page, and shrinks back on return
    const { package: p } = await api(`/api/packages/${id}`);
    const step = stageOf(p);
    const eta = p.status !== "delivered" ? etaText(p) : "";
    const since = daysSince(p.order_date || p.created_at);
    const line = lineOf(p);
    // A route is between two countries. A delivery inside one has none to show.
    const route_ = p.origin_country && p.origin_country === p.dest_country ? "" : [p.origin_country, p.dest_country].filter(Boolean).join(" → ");

    $app.innerHTML = `
      <div class="wrap s-${esc(p.status)}">
        ${topBar(T("back"), { back: true })}
        <section class="panel hero" style="view-transition-name:pkg-${p.id}">
          <span class="grab" aria-hidden="true"></span>
          ${statusPill(p.status, p)}
          <h1>${esc(displayName(p))}</h1>
          <div class="muted">${numberHtml(p)}</div>
          ${eta ? `<div class="eta">${esc(T("eta"))}: <b>${esc(eta)}</b></div>` : ""}
          ${p.status === "delivered" && p.delivered_at ? `<div class="eta">${esc(T("st_delivered"))}: <b>${esc(fmtDateTime(p.delivered_at))}</b></div>` : ""}
          <div class="steps${line.length === 5 ? " five" : ""}">${line.map((i) => `
            <div class="step ${i <= step ? "done" : ""} ${i === step ? "now" : ""}"><div class="bar"></div>${esc(T(STEPS[i]))}</div>`).join("")}
          </div>
          ${p.last_error ? `<div class="error-box">${esc(T("error"))}: ${esc(p.last_error)}</div>` : ""}
        </section>
        ${payPanel(p)}

        <section class="panel">
          ${journey(p)}
        </section>

        <section class="panel" id="photosBox"></section>

        <section class="panel">
          <dl class="info">
            <dt>${esc(T("tracking_number"))}</dt><dd>${p.handle_only ? `<span class="muted">${esc(T("no_number"))}</span>`
              : `<span class="mono">${esc(p.tracking_number)}</span> <button class="btn small" id="copyBtn">${esc(T("copy"))}</button>`}</dd>
            ${p.order_ref ? `<dt>${esc(T("order_number"))}</dt><dd><span class="mono">${esc(p.order_ref)}</span></dd>` : ""}
            ${p.carrier ? `<dt>${esc(T("carrier"))}</dt><dd>${esc(p.carrier)}</dd>` : ""}
            ${p.store ? `<dt>${esc(T("store"))}</dt><dd>${esc(p.store)}</dd>` : ""}
            ${route_ ? `<dt>${esc(T("route"))}</dt><dd>${esc(route_)}</dd>` : ""}
            ${since !== null ? `<dt>${esc(T("days_since"))}</dt><dd>${since}</dd>` : ""}
            <dt>${esc(T("source"))}</dt><dd>${esc(T("src_" + p.source))}${p.email_subject ? ` <span class="muted small">· ${esc(p.email_subject)}</span>` : ""}</dd>
            ${p.told_by_messages ? "" : `<dt>${esc(T("last_checked"))}</dt><dd>${esc(rel(p.last_checked))}${p.provider ? ` <span class="muted small">· ${esc(p.provider)}</span>` : ""}</dd>`}
          </dl>
          ${p.told_by_messages ? `<p class="muted small told-note">${esc(T(p.handle_only ? "no_number_note" : "told_by_messages"))}</p>` : ""}
        </section>

        <section class="panel">
          <div id="editBox" hidden>
            <label class="field"><span>${esc(T("name"))}</span><input id="eTitle" type="text" value="${esc(namedByEmail(p) ? "" : p.title || "")}" placeholder="${esc(displayName(p))}"></label>
            <label class="field"><span>${esc(T("store"))}</span><input id="eStore" type="text" value="${esc(p.store || "")}"></label>
            <div class="row"><button class="btn primary" id="eSave">${esc(T("save"))}</button><button class="btn" id="eCancel">${esc(T("cancel"))}</button></div>
            <hr>
          </div>
          <div class="actions">
            <button class="btn" id="rBtn">${ICON.refresh.replace("<svg", '<svg width="18" height="18"')} ${esc(T("refresh"))}</button>
            <button class="btn" id="editBtn">${esc(T("rename"))}</button>
            <button class="btn" id="archBtn">${esc(p.archived ? T("unarchive") : T("archive"))}</button>
            ${p.told_by_messages ? "" : `<a class="btn" href="https://t.17track.net/en#nums=${encodeURIComponent(p.tracking_number)}" target="_blank" rel="noopener noreferrer">${esc(T("open_17track"))}</a>`}
            <button class="btn danger" id="delBtn">${esc(T("delete"))}</button>
          </div>
        </section>
      </div>`;
    wireBack();
    wirePullToClose($app.querySelector(".wrap"));
    fitSteps();
    drawPhotos(p);

    // Going to an official site to pay or to check: the number goes along in the clipboard, to be pasted there.
    $app.querySelectorAll("[data-official]").forEach((a) => a.addEventListener("click", () => {
      if (!p.handle_only) navigator.clipboard?.writeText(p.tracking_number).then(() => toast(T("pay_copied")), () => {});
    }));
    $app.querySelectorAll("[data-paid]").forEach((b) => (b.onclick = async () => {
      try { await api(`/api/packages/${id}/paid`, { method: "POST", body: { paid: b.dataset.paid === "1" } }); } catch (e) { toast(e.message); return; }
      transition(() => renderDetail(id));
    }));
    $app.querySelectorAll("[data-pay-delete]").forEach((b) => (b.onclick = async () => {
      try { await api(`/api/packages/${id}/payment`, { method: "DELETE" }); } catch (e) { toast(e.message); return; }
      transition(() => renderDetail(id));
    }));

    const copyBtn = document.getElementById("copyBtn");       // not there for a parcel that has no number yet
    if (copyBtn) copyBtn.onclick = async () => {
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
      await api(`/api/packages/${id}`, { method: "PATCH", body: { title: document.getElementById("eTitle").value.trim() || (namedByEmail(p) ? p.title : ""), store: document.getElementById("eStore").value } });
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
      <div class="wrap settings-wrap">
        <div class="big-gear" aria-hidden="true">${ICON.gear}</div>
        ${topBar(T("settings"), { back: true })}
        <div class="row settings-top">
          <div class="version-chip">ParcelHub v${esc(state.version || "?")}</div>
          <button class="btn small" id="updCheck">🔄 ${esc(T("check_updates"))}</button>
        </div>
        <div id="updBody"></div>

        <section class="panel">
          <h3>✨ ${esc(T("appearance"))}</h3>
          <div id="looks"></div>
          <label class="switch"><input type="checkbox" id="motionToggle" ${localStorage.getItem("ph_motion") !== "off" ? "checked" : ""}> ${esc(T("animations"))}</label>
        </section>

        <section class="panel">
          <h3>${esc(T("language"))}</h3>
          ${langSelect("setLang")}
          ${countrySelect("setCountry", s)}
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
          <h3>🚚 ${esc(T("carriers"))}</h3>
          <p class="muted small">${esc(T("carriers_help"))} <a href="https://github.com/Moriel-Malinski/parcel-hub/blob/main/docs/CARRIERS.md" target="_blank" rel="noopener noreferrer">${esc(T("add_carrier"))}</a></p>
          <div id="carrierList" class="small"></div>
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
          <label class="switch"><input type="checkbox" id="gmail_photos" ${s.gmail_photos ? "checked" : ""}> ${esc(T("gmail_photos"))}</label>
          <p class="muted small switch-note">${esc(T("gmail_photos_hint"))}</p>
          <div class="row">
            <button class="btn primary" id="saveGmail">${esc(T("save"))}</button>
            <button class="btn" id="testGmail">${esc(T("test"))}</button>
            <button class="btn" id="scanGmail">${esc(T("scan_now"))}</button>
          </div>
          <div class="muted small" style="margin-top:10px">${esc(T("last_scan"))}: ${esc(rel(s.last_gmail_scan))}</div>
        </section>

        <section class="panel">
          <h3>💬 ${esc(T("phone_msgs"))}</h3>
          <p class="muted small">${esc(T("phone_msgs_help"))} <a href="https://github.com/Moriel-Malinski/parcel-hub/blob/main/docs/HELPER.md" target="_blank" rel="noopener noreferrer">${esc(T("setup_guide"))}</a></p>
          <div id="helperPhones" class="small"></div>
          <div class="row" style="margin-top:10px">
            <button class="btn primary" id="helperConnect">${esc(T("helper_connect"))}</button>
          </div>
          <div id="helperNote" class="muted small" style="margin-top:8px"></div>
          <div id="helperRecent" class="small" style="margin-top:14px"></div>
        </section>

        <section class="panel">
          <h3>🤖 ${esc(T("ai_agents"))}</h3>
          <p class="muted small">${esc(T("ai_help"))} <a href="https://github.com/Moriel-Malinski/parcel-hub/blob/main/docs/AI_AGENTS.md" target="_blank" rel="noopener noreferrer">${esc(T("setup_guide"))}</a></p>
          <div id="tokenList" class="small"></div>
          <div class="row" style="margin-top:10px">
            <input class="grow" type="text" id="tokName" placeholder="${esc(T("token_name"))}" value="Claude Desktop">
            <button class="btn" id="tokCreate">${esc(T("create_token"))}</button>
          </div>
          <div id="tokNew"></div>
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
        <p class="muted small" style="text-align:center"><a href="#/guide">${esc(T("getting_started"))}</a> · <a href="#/help">${esc(T("help"))}</a> · <a href="https://github.com/Moriel-Malinski/parcel-hub" id="ghLink" target="_blank" rel="noopener noreferrer">GitHub</a></p>
      </div>`;
    wireBack();

    // Opened from the gear button: the big gear grows out of that spot and spins into place.
    // It is an ordinary part of the page, so it stays behind the panels the whole time.
    const bigGear = $app.querySelector(".big-gear");
    if (bigGear && gearFrom && motionOn()) {
      const r = bigGear.getBoundingClientRect();
      bigGear.style.setProperty("--gx", `${Math.round(gearFrom.x - (r.left + r.width / 2))}px`);
      bigGear.style.setProperty("--gy", `${Math.round(gearFrom.y - (r.top + window.scrollY + r.height / 2))}px`);
      bigGear.classList.add("arrive");
    }

    document.getElementById("provider").value = s.provider || "auto";
    // Looks. With day and night on, the day has two halves, each with a look of its own and the hour
    // it starts. The half that is picked here is the one on the screen, whatever the hour: that is
    // how the night look can be chosen at noon. Leaving Settings goes back to the clock.
    const looksBox = document.getElementById("looks");
    if (look().auto && !peekSlot) peekSlot = look().slot;
    const markNow = () => {
      const now = look().slot;
      looksBox.querySelectorAll(".slot").forEach((el) => el.classList.toggle("now", el.dataset.slot === now));
    };
    const changeLook = (spin = false) => {
      const swap = () => {
        applyTheme(shownTheme());
        drawLooks();
        const g = $app.querySelector(".big-gear");  // one fast turn; it stays behind the panels
        if (spin && g && motionOn()) { g.classList.remove("arrive", "boost"); void g.offsetWidth; g.classList.add("boost"); }
      };
      if (motionOn() && document.startViewTransition) document.startViewTransition(swap); else swap();
    };
    function drawLooks() {
      const L = look(), slot = L.auto ? peekSlot || L.slot : null, chosen = L.auto ? L[slot] : L.theme;
      looksBox.innerHTML = `
        <label class="switch"><input type="checkbox" id="autoLook" ${L.auto ? "checked" : ""}> ${esc(T("auto_theme"))}</label>
        <p class="muted small look-hint">${esc(T("auto_theme_hint"))}</p>
        ${L.auto ? `<div class="slots">${["day", "night"].map((k) => `
          <div class="slot ${k === slot ? "sel" : ""}" data-slot="${k}">
            <button type="button" class="slot-pick" data-slot-pick="${k}" aria-pressed="${k === slot}">
              <span aria-hidden="true">${k === "day" ? "☀️" : "🌙"}</span>
              <span>${esc(T("slot_" + k))}</span>
              <span class="slot-now">${esc(T("slot_now"))}</span>
            </button>
            <label class="slot-time"><span>${esc(T("starts_at"))}</span>
              <input type="time" data-slot-from="${k}" value="${L[k + "From"]}" aria-label="${esc(T("slot_" + k) + ": " + T("starts_at"))}"></label>
          </div>`).join("")}</div>
        <p class="muted small look-hint">${esc(T("slot_hint"))}</p>` : ""}
        <div class="themes">${THEMES.map((t) => `
          <button type="button" class="theme-opt ${t === chosen ? "sel" : ""}" data-theme-pick="${t}">
            <div class="tp tp-${t}"></div>
            <span class="theme-name"><span>${esc(T("theme_" + t))}</span>${L.auto && (t === L.day || t === L.night)
              ? `<span class="slot-marks" aria-hidden="true">${t === L.day ? "☀️" : ""}${t === L.night ? "🌙" : ""}</span>` : ""}</span>
          </button>`).join("")}
        </div>`;
      markNow();
      onLookTick = L.auto ? markNow : null;
      looksBox.querySelector("#autoLook").onchange = (e) => {
        if (!e.target.checked) localStorage.setItem("ph_theme", shownTheme());  // the look on the screen stays
        localStorage.setItem("ph_auto", e.target.checked ? "on" : "off");
        peekSlot = e.target.checked ? look().slot : null;
        changeLook();
      };
      looksBox.querySelectorAll("[data-slot-pick]").forEach((b) => (b.onclick = () => { peekSlot = b.dataset.slotPick; changeLook(); }));
      looksBox.querySelectorAll("[data-slot-from]").forEach((i) => (i.onchange = () => {
        if (!/^\d\d:\d\d/.test(i.value)) return;  // emptied: the hour stays as it was
        localStorage.setItem(i.dataset.slotFrom === "day" ? "ph_day_from" : "ph_night_from", i.value.slice(0, 5));
        markNow();  // the box is not drawn again here: the hour may still be being typed
      }));
      looksBox.querySelectorAll("[data-theme-pick]").forEach((b) => (b.onclick = () => {
        const now = look(), t = b.dataset.themePick;
        if (now.auto) localStorage.setItem((peekSlot || now.slot) === "day" ? "ph_theme_day" : "ph_theme_night", t);
        else localStorage.setItem("ph_theme", t);
        changeLook(true);
      }));
    }
    drawLooks();
    document.getElementById("motionToggle").onchange = (e) => {
      localStorage.setItem("ph_motion", e.target.checked ? "on" : "off");
      applyMotion();
    };
    document.getElementById("setLang").onchange = (e) => {
      setLang(e.target.value);
      api("/api/settings", { method: "PUT", body: { language: e.target.value } }).catch(() => {});
    };
    document.getElementById("setCountry").onchange = saveCountry;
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
      gmail_photos: document.getElementById("gmail_photos").checked,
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

    drawTokens();
    drawHelper();
    drawCarriers();
    drawUpdate(false);
    document.getElementById("helperConnect").onclick = connectHelper;
    document.getElementById("updCheck").onclick = () => drawUpdate(true);
    document.getElementById("tokCreate").onclick = async () => {
      try {
        const r = await api("/api/tokens", { method: "POST", body: { name: document.getElementById("tokName").value } });
        const info = await api("/api/info");
        const cfg = JSON.stringify({ mcpServers: { parcelhub: {
          command: info.python, args: [info.mcp_script],
          env: { PARCELHUB_URL: info.local_url, PARCELHUB_TOKEN: r.token } } } }, null, 2);
        document.getElementById("tokNew").innerHTML = `
          <div class="ok-box">${ICON.check}<span>${esc(T("token_once"))}</span></div>
          <p class="small">${esc(T("claude_desktop_hint"))}</p>
          <textarea class="mono small" readonly id="tokCfg" style="min-height:190px">${esc(cfg)}</textarea>
          <div class="row"><button class="btn small" id="tokCopy">${esc(T("copy"))}</button></div>`;
        document.getElementById("tokCopy").onclick = async () => {
          try { await navigator.clipboard.writeText(cfg); toast(T("copied")); }
          catch { document.getElementById("tokCfg").select(); }
        };
        drawTokens();
      } catch (e) { toast(e.message); }
    };

    api("/api/provider").then((r) => {
      if (r.quota && r.quota.remaining != null) document.getElementById("quota").textContent = `· ${T("quota")}: ${r.quota.remaining}/${r.quota.total}`;
    }).catch(() => {});
  }

  // The top of Settings shows only the version and a button. A panel appears when there is an update;
  // pressing the button when there is none answers with a short note at the bottom of the screen.
  async function drawUpdate(force) {
    const box = document.getElementById("updBody"), btn = document.getElementById("updCheck");
    if (!box) return;
    let u;
    if (force && btn) btn.disabled = true;
    try { u = await api(`/api/update${force ? "?force=true" : ""}`); }
    catch (e) { if (force) toast(e.message); return; }
    finally { if (btn) btn.disabled = false; }
    if (u.error && !u.latest) { box.innerHTML = ""; if (force) toast(u.error); return; }
    if (!u.available) { box.innerHTML = ""; if (force) toast(`✓ ${T("up_to_date")} (v${u.current})`); return; }
    box.innerHTML = `<section class="panel small">
      <div class="ok-box" style="color:var(--accent);background:var(--accent-soft)">${esc(T("update_available", { v: u.latest }))}</div>
      ${u.notes && u.notes.length ? `<b>${esc(T("whats_new"))}</b>${u.notes.map((n) => `
        <div style="margin-top:6px"><span class="mono">v${esc(n.version)}</span> ${esc(n.title)}
          <ul class="howto" style="margin:4px 0">${n.items.map((i) => `<li>${esc(i)}</li>`).join("")}</ul></div>`).join("")}` : ""}
      ${u.allowed ? `<button class="btn primary" id="updApply">⬇ ${esc(T("update_now"))}</button>`
                  : `<p class="muted">${esc(T("update_off"))}</p>`}
    </section>`;
    const b = document.getElementById("updApply");
    if (b) b.onclick = () => runUpdate(u.latest);
  }

  async function runUpdate(target) {
    try { await api("/api/update", { method: "POST" }); } catch (e) { toast(e.message); return; }
    const overlay = document.createElement("div");
    overlay.className = "sheet-backdrop";
    overlay.innerHTML = `<div class="sheet" style="text-align:center;padding:28px">
      <img src="/icon.svg" alt="" width="64"><p style="margin:14px 0 0">${esc(T("updating"))}</p></div>`;
    document.body.appendChild(overlay);
    const started = Date.now();
    const poll = async () => {
      try {
        const st = await fetch("/api/status", { cache: "no-store" }).then((r) => r.json());
        if (st.version && st.version !== state.version) {
          localStorage.setItem("ph_updated_to", st.version);
          location.reload();
          return;
        }
      } catch { /* restarting */ }
      if (Date.now() - started < 180000) setTimeout(poll, 2000);
      else { overlay.remove(); toast("Update is taking long. Check the ParcelHub window on the computer."); }
    };
    setTimeout(poll, 4000);
  }

  async function drawCarriers() {
    const box = document.getElementById("carrierList");
    if (!box) return;
    const { carriers, errors } = await api("/api/carriers");
    box.innerHTML = carriers.map((c) => `
      <div class="carrier-row">
        <div class="row" style="justify-content:space-between">
          <b>${esc(c.name)}</b>
          <span class="tag">${c.custom ? esc(T("custom_carrier")) : ""}${c.needs_key ? (c.key_set ? "🔑 " + esc(T("key_saved")) : esc(T("key_needed"))) : esc(T("no_key"))}</span>
        </div>
        ${c.notes ? `<div class="muted own-dir">${esc(c.notes)}</div>` : ""}
        ${c.needs_key ? `<div class="row" style="margin-top:6px">
          <input class="grow mono" type="password" autocomplete="off" data-ckey="${esc(c.id)}" placeholder="${esc(c.key_set ? T("key_saved") : T("key_empty"))}">
          <button class="btn small" data-csave="${esc(c.id)}">${esc(T("save"))}</button>
          ${c.key_url ? `<a class="btn small" href="${esc(c.key_url)}" target="_blank" rel="noopener noreferrer">${esc(T("get_free_key"))} ↗</a>` : ""}
        </div>` : ""}
      </div>`).join("") + (errors.length ? `<div class="error-box">${errors.map(esc).join("<br>")}</div>` : "");
    box.querySelectorAll("[data-csave]").forEach((b) => (b.onclick = async () => {
      const id = b.dataset.csave;
      const v = box.querySelector(`[data-ckey="${id}"]`).value.trim();
      await api(`/api/carriers/${id}/key`, { method: "PUT", body: { key: v } });
      toast(T("saved")); drawCarriers();
    }));
  }

  // ---------- messages from the phone (the ParcelHub Helper app) ----------
  let helperPending = null;  // the phone whose connect link was just made and is still waiting for its helper app
  async function drawHelper() {
    const phones = document.getElementById("helperPhones"), list = document.getElementById("helperRecent");
    if (!phones || !list) return;
    let data;
    try { data = await api("/api/helper"); } catch { return; }
    if (helperPending && data.phones.some((p) => p.id === helperPending)) {
      helperPending = null;
      const note = document.getElementById("helperNote");
      if (note) note.textContent = "";
    }
    phones.innerHTML = data.phones.length ? data.phones.map((p) => `
      <div class="row" style="justify-content:space-between;border-bottom:1px solid var(--line);padding:6px 0">
        <span>📱 ${esc(p.name)} <span class="muted">· ${esc(T("helper_connected", { t: rel(p.created_at) }))} · ${esc(T("helper_last", { t: rel(p.last_seen) }))}</span></span>
        <button class="btn small danger" data-unlink="${esc(p.id)}">${esc(T("helper_disconnect"))}</button>
      </div>`).join("") : `<span class="muted">${esc(T("helper_none"))}</span>`;
    phones.querySelectorAll("[data-unlink]").forEach((b) => (b.onclick = async () => {
      await api(`/api/helper/key/${b.dataset.unlink}`, { method: "DELETE" });
      drawHelper();
    }));

    const outcome = (m) => m.result === "step" ? T("msg_step", { p: m.package || "" })
      : m.result === "added" ? T("msg_added", { p: m.package || "" })
      : m.result === "pay_unknown" ? T("msg_pay_unknown")
      : m.result === "scam_unknown" ? T("msg_scam_unknown")
      : m.result === "email" ? T("msg_email") : T("msg_ignored");
    list.innerHTML = data.recent.length ? `
      <div class="row" style="justify-content:space-between"><b>${esc(T("helper_recent"))}</b>
        <button class="btn small" id="helperClear">${esc(T("helper_clear"))}</button></div>
      ${data.recent.filter((m, i) => i < 10 || m.result === "pay_unknown").map((m) => `
        <div style="border-bottom:1px solid var(--line);padding:7px 0">
          <div class="muted">${esc(rel(m.when))}${m.sender ? " · " + esc(m.sender) : ""}</div>
          <div class="own-dir">${esc(m.preview)}</div>
          <div>${m.package_id ? `<a href="#/p/${Number(m.package_id)}">${esc(outcome(m))}</a>` : `<span class="muted">${esc(outcome(m))}</span>`}</div>
          ${m.result === "pay_unknown" && m.number ? `<button class="btn small" style="margin-top:6px" data-add-number="${esc(m.number)}">${esc(T("msg_add_package", { n: m.number }))}</button>` : ""}
        </div>`).join("")}` : "";
    // "This parcel is mine": the reader adds the package, and the request that waited for it joins it.
    list.querySelectorAll("[data-add-number]").forEach((b) => (b.onclick = async () => {
      b.disabled = true;
      try {
        const r = await api("/api/packages", { method: "POST", body: { tracking_number: b.dataset.addNumber } });
        location.hash = `#/p/${r.package.id}`;
      } catch (e) { b.disabled = false; toast(e.message); }
    }));
    const clear = document.getElementById("helperClear");
    if (clear) clear.onclick = async () => { await api("/api/helper/recent", { method: "DELETE" }); drawHelper(); };
    if (sessionStorage.getItem("ph_show") === "helperRecent") {   // came here from the notice on the main screen
      sessionStorage.removeItem("ph_show");
      list.scrollIntoView({ block: "start" });
      window.scrollBy(0, -80);
    }
  }

  // Makes a key for the helper app and hands it over through a link that only that app opens.
  // The key goes straight from ParcelHub to the app: nobody has to see, copy or type it.
  async function connectHelper() {
    const note = document.getElementById("helperNote");
    if (!/Android/i.test(navigator.userAgent)) { note.textContent = T("helper_on_phone"); return; }
    try {
      const r = await api("/api/helper/key", { method: "POST", body: { name: "Android" } });
      const link = `parcelhub-helper://connect?url=${encodeURIComponent(location.origin)}&key=${encodeURIComponent(r.key)}`;
      helperPending = r.id;
      // The link normally opens the helper by itself. The button is for a browser that waits for a tap.
      note.innerHTML = `${esc(T("helper_opening"))}
        <div style="margin-top:8px"><a class="btn small" href="${esc(link)}">${esc(T("helper_open"))}</a></div>`;
      location.href = link;
      setTimeout(drawHelper, 4000);
    } catch (e) { toast(e.message); }
  }

  async function drawTokens() {
    const box = document.getElementById("tokenList");
    if (!box) return;
    const { tokens } = await api("/api/tokens");
    box.innerHTML = tokens.length ? tokens.map((t) => `
      <div class="row" style="justify-content:space-between;border-bottom:1px solid var(--line);padding:6px 0">
        <span>🔑 ${esc(t.name)} <span class="muted mono">…${esc(t.hint)}</span> <span class="muted">· ${esc(rel(t.created_at))}</span></span>
        <button class="btn small danger" data-revoke="${esc(t.id)}">${esc(T("revoke"))}</button>
      </div>`).join("") : `<span class="muted">${esc(T("no_tokens"))}</span>`;
    box.querySelectorAll("[data-revoke]").forEach((b) => (b.onclick = async () => {
      await api(`/api/tokens/${b.dataset.revoke}`, { method: "DELETE" });
      drawTokens();
    }));
  }

  // ---------- menu ----------
  function openMenu() {
    const canInstall = !!state.installPrompt && !isStandalone();
    const el = document.createElement("div");
    el.className = "sheet-backdrop";
    el.innerHTML = `
      <div class="sheet" role="dialog" aria-modal="true" aria-label="${esc(T("menu"))}">
        <div class="sheet-head"><b>${esc(T("menu"))} <span class="muted small" style="font-weight:400">v${esc(state.version || "?")}</span></b><button class="icon-btn" data-close aria-label="${esc(T("close"))}">✕</button></div>
        <a class="sheet-item" href="#/guide" data-go>🧭 <span>${esc(T("getting_started"))}</span></a>
        <a class="sheet-item" href="#/add" data-go>➕ <span>${esc(T("add_title"))}</span></a>
        ${canInstall ? `<button class="sheet-item" id="mInstall">📲 <span>${esc(T("install_app"))}</span></button>` : ""}
        <a class="sheet-item" href="#/settings" data-go>⚙️ <span>${esc(T("settings"))}</span></a>
        <a class="sheet-item" href="#/archive" data-go>🗄️ <span>${esc(T("archived"))}</span></a>
        <a class="sheet-item" href="#/help" data-go>❓ <span>${esc(T("help"))}</span></a>
        <label class="sheet-item">🌐 <span class="grow">${esc(T("language"))}</span>${langSelect("mLang")}</label>
        <button class="sheet-item danger" id="mLogout">↩ <span>${esc(T("logout"))}</span></button>
      </div>`;
    const close = () => { el.remove(); document.removeEventListener("keydown", onKey); };
    const onKey = (e) => { if (e.key === "Escape") close(); };
    document.addEventListener("keydown", onKey);
    el.onclick = (e) => { if (e.target === el || e.target.closest("[data-close]") || e.target.closest("[data-go]")) close(); };
    document.body.appendChild(el);
    el.querySelector("[data-go]").onclick = () => { state.guideStep = 1; };
    el.querySelector("#mLang").onchange = (e) => {
      close(); setLang(e.target.value);
      api("/api/settings", { method: "PUT", body: { language: e.target.value } }).catch(() => {});
    };
    el.querySelector("#mLogout").onclick = async () => { close(); await api("/api/logout", { method: "POST" }); route("#/login"); };
    const mi = el.querySelector("#mInstall");
    if (mi) mi.onclick = async () => { close(); await promptInstall(); };
    el.querySelector(".sheet-item").focus();
  }

  // ---------- getting started guide ----------
  const GUIDE_STEPS = 5;

  async function renderGuide() {
    const step = Math.min(Math.max(state.guideStep || 1, 1), GUIDE_STEPS + 1);
    state.guideStep = step;
    localStorage.setItem("ph_guide_step", String(step));
    const [s, pk, info] = await Promise.all([api("/api/settings"), api("/api/packages"), api("/api/info")]);
    const done = {
      1: true,
      2: s.active_provider !== "demo",
      3: !!(s.gmail_address && s.gmail_app_password_set),
      4: pk.packages.length > 0,
      5: isStandalone(),
    };
    const go = (n) => { state.guideStep = n; renderGuide(); window.scrollTo(0, 0); };
    const ok = (text) => `<div class="ok-box">${ICON.check}<span>${esc(text)}</span></div>`;
    const steps = (...keys) => `<ol class="howto">${keys.map((k) => `<li>${esc(T(k))}</li>`).join("")}</ol>`;
    const ext = (href, label) => `<a class="btn" href="${href}" target="_blank" rel="noopener noreferrer">${esc(label)} ↗</a>`;

    let body = "";
    if (step === 1) {
      body = `<p>${esc(T("g1_text"))}</p>${langSelect("gLang")}${countrySelect("gCountry", s)}`;
    } else if (step === 2) {
      body = `<p>${esc(T("g2_text"))}</p>
        ${done[2] ? ok(T("g2_done", { p: s.active_provider })) : ""}
        ${steps("g2_s1", "g2_s2", "g2_s3")}
        <div class="row">${ext("https://api.17track.net", T("g2_open"))}</div>
        <label class="field"><span>17TRACK API key</span>
          <input id="gKey" type="password" class="mono" autocomplete="off" placeholder="${esc(s.seventeentrack_key_set ? T("key_saved") : T("key_empty"))}"></label>
        <button class="btn primary" id="gKeySave">${esc(T("save"))}</button>`;
    } else if (step === 3) {
      body = `<p>${esc(T("g3_text"))}</p>
        ${done[3] ? ok(T("g3_done")) : ""}
        ${steps("g3_s1", "g3_s2", "g3_s3")}
        <div class="row">${ext("https://myaccount.google.com/apppasswords", T("g3_open"))}</div>
        <label class="field"><span>${esc(T("gmail_address"))}</span>
          <input id="gMail" type="email" class="mono" value="${esc(s.gmail_address || "")}" placeholder="you@gmail.com"></label>
        <label class="field"><span>${esc(T("app_password"))}</span>
          <input id="gPass" type="password" class="mono" autocomplete="off" placeholder="${esc(s.gmail_app_password_set ? T("key_saved") : "xxxx xxxx xxxx xxxx")}"></label>
        <button class="btn primary" id="gMailSave">${esc(T("save"))} + ${esc(T("test"))}</button>`;
    } else if (step === 4) {
      body = `<p>${esc(T("g4_text"))}</p>
        ${done[4] ? ok(T("g4_done", { n: pk.packages.length })) : ""}
        <div class="row">
          <a class="btn primary" href="#/add">＋ ${esc(T("add_title"))}</a>
          ${done[3] ? `<button class="btn" id="gScan">${esc(T("scan_now"))}</button>` : ""}
        </div>`;
    } else if (step === 5) {
      const phone = info.wifi[0];
      const away = info.tailscale[0];
      body = `
        <h3>💻 ${esc(T("g5_pc"))}</h3>
        ${isStandalone() ? ok(T("using_installed")) : `
          <p>${esc(T("g5_pc_text"))}</p>
          ${state.installPrompt ? `<button class="btn primary" id="gInstall">📲 ${esc(T("install_app"))}</button>` : ""}
          <p class="muted small">${esc(T("g5_pc_manual"))}</p>`}
        <hr>
        <h3>📱 ${esc(T("g5_phone"))}</h3>
        <p>${esc(T("g5_phone_text"))}</p>
        ${phone ? `<div class="qr"><img src="/api/qr?text=${encodeURIComponent(phone)}" alt="QR" width="180" height="180"><div class="mono">${esc(phone)}</div></div>` : ""}
        <ul class="howto"><li>${esc(T("g5_android"))}</li><li>${esc(T("g5_iphone"))}</li></ul>
        <hr>
        <h3>🌍 ${esc(T("g5_away"))}</h3>
        <p>${esc(T("g5_away_text"))}</p>
        ${away ? `<div class="qr"><img src="/api/qr?text=${encodeURIComponent(away)}" alt="QR" width="180" height="180"><div class="mono">${esc(away)}</div><div class="mono muted small">${esc(info.tailscale_name)}</div></div>`
               : `<p class="muted">${esc(T("g5_no_ts"))}</p>`}
        <div class="row">${ext("https://tailscale.com/download", "Tailscale")} ${ext("https://github.com/Moriel-Malinski/parcel-hub/blob/main/docs/TAILSCALE.md", T("g5_more"))}</div>`;
    }

    const dots = Array.from({ length: GUIDE_STEPS }, (_, i) => i + 1).map((n) =>
      `<button class="gdot ${n === step ? "now" : ""} ${done[n] && n < 6 ? "done" : ""}" data-step="${n}" aria-label="${esc(T("step_n", { n, t: GUIDE_STEPS }))}">${done[n] && n !== step ? ICON.check : n}</button>`).join("");

    $app.innerHTML = `
      <div class="wrap">
        ${topBar(T("getting_started"), { back: true })}
        ${step <= GUIDE_STEPS ? `
          <p class="muted small">${esc(T("guide_intro"))}</p>
          <div class="gdots">${dots}</div>
          <section class="panel guide">
            <div class="muted small">${esc(T("step_n", { n: step, t: GUIDE_STEPS }))}</div>
            <h2>${esc(T(`g${step}_title`))}</h2>
            ${body}
          </section>
          <div class="row guide-nav">
            ${step > 1 ? `<button class="btn" id="gPrev">${esc(T("back"))}</button>` : ""}
            <span class="spacer"></span>
            ${step < GUIDE_STEPS && !done[step] && step > 1 ? `<button class="btn" id="gSkip">${esc(T("skip"))}</button>` : ""}
            <button class="btn primary" id="gNext">${esc(step === GUIDE_STEPS ? T("finish") : T("next"))}</button>
          </div>` : `
          <section class="panel guide" style="text-align:center">
            <img src="/icon.svg" alt="" width="84">
            <h2>${esc(T("guide_done_title"))}</h2>
            <p>${esc(T("guide_done_text"))}</p>
            <a class="btn primary" href="#/">${esc(T("app_name"))}</a>
          </section>`}
      </div>`;
    wireBack();

    $app.querySelectorAll("[data-step]").forEach((b) => (b.onclick = () => go(+b.dataset.step)));
    const bind = (id, fn) => { const el = document.getElementById(id); if (el) el.onclick = fn; };
    bind("gPrev", () => go(step - 1));
    bind("gSkip", () => go(step + 1));
    bind("gNext", () => go(step + 1));
    const gc = document.getElementById("gCountry");
    if (gc) gc.onchange = saveCountry;
    const gl = document.getElementById("gLang");
    if (gl) gl.onchange = async (e) => {
      await setLang(e.target.value, { rerender: false });
      api("/api/settings", { method: "PUT", body: { language: e.target.value } }).catch(() => {});
      applyLang(); renderGuide();
    };
    bind("gKeySave", async () => {
      const v = document.getElementById("gKey").value.trim();
      if (!v) return;
      try {
        await api("/api/settings", { method: "PUT", body: { seventeentrack_key: v, provider: "auto" } });
        api("/api/refresh", { method: "POST" }).catch(() => {});
        toast(T("saved")); renderGuide();
      } catch (e) { toast(e.message); }
    });
    bind("gMailSave", async () => {
      const pass = document.getElementById("gPass").value.trim();
      try {
        await api("/api/settings", { method: "PUT", body: { gmail_address: document.getElementById("gMail").value, gmail_app_password: pass || null } });
        await api("/api/gmail/test", { method: "POST" });
        toast(T("gmail_ok")); renderGuide();
      } catch (e) { toast(e.message); }
    });
    bind("gScan", async (e) => {
      const b = e.currentTarget; b.disabled = true; b.textContent = T("scanning");
      try {
        const r = await api("/api/gmail/scan", { method: "POST" });
        toast(T("scan_result", { e: r.emails_checked, a: r.added }));
      } catch (err) { toast(err.message); }
      renderGuide();
    });
    bind("gInstall", async () => { await promptInstall(); renderGuide(); });
  }

  // ---------- help ----------
  function renderHelp() {
    const statuses = ["ready_for_pickup", "out_for_delivery", "customs", "in_transit", "info_received", "not_found", "pending", "exception", "expired", "delivered"];
    $app.innerHTML = `
      <div class="wrap">
        ${topBar(T("help"), { back: true })}
        <section class="panel">
          <div class="row"><a class="btn primary" href="#/guide">🧭 ${esc(T("getting_started"))}</a></div>
        </section>
        <section class="panel">
          <h3>${esc(T("help_statuses"))}</h3>
          <dl class="legend">${statuses.map((st) => `<dt>${statusPill(st)}</dt><dd>${esc(T("h_" + st))}</dd>`).join("")}</dl>
        </section>
        <section class="panel">
          <h3>${esc(T("help_faq"))}</h3>
          ${[1, 2, 3, 4, 5].map((n) => `<details class="faq"><summary>${esc(T("q" + n))}</summary><p>${esc(T("a" + n))}</p></details>`).join("")}
        </section>
      </div>`;
    wireBack();
    $app.querySelector('a[href="#/guide"]').onclick = () => { state.guideStep = 1; };
  }

  // ---------- the server cannot be reached ----------
  // Drawn in place of a screen that could not be loaded. It says what to check, going by how this device
  // reaches ParcelHub, shows the address it is trying, keeps trying quietly, and loads the app again as soon
  // as the server answers.
  let awayTimer = null;
  let awayWatching = false;
  async function backOnline() {
    try { await api("/api/status", { timeout: 6000 }); } catch { return false; }
    location.reload();
    return true;
  }
  function renderUnreachable() {
    const host = location.hostname;
    const how = !navigator.onLine ? "offline"
      : /\.ts\.net$|^100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\./.test(host) ? "tailscale"   // a Tailscale name or address
      : /^(localhost$|127\.)/.test(host) ? "server"
      : /^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)|\.local$|^[^.]+$/.test(host) ? "home" : "server";
    $app.innerHTML = `
      <div class="auth away" role="status">
        <img src="/icon.svg" alt="">
        <h1>${esc(T("unreachable_title"))}</h1>
        <p>${esc(T("unreachable_" + how))}</p>
        <button class="btn primary block" id="awayRetry">${esc(T("unreachable_retry"))}</button>
        <p class="muted small away-host">${esc(T("unreachable_address", { h: "\u2068" + location.host + "\u2069" }))}</p>
      </div>`;
    const btn = document.getElementById("awayRetry");
    btn.onclick = async () => {
      btn.disabled = true;
      if (await backOnline()) return;
      renderUnreachable();   // the reason may have changed meanwhile
      const again = $app.querySelector(".away");
      if (again) { again.classList.add("still"); setTimeout(() => again.classList.remove("still"), 500); }
    };
    clearInterval(awayTimer);
    awayTimer = setInterval(() => {
      if (!$app.querySelector(".away")) clearInterval(awayTimer);
      else if (!document.hidden) backOnline();
    }, 5000);
    if (!awayWatching) {
      awayWatching = true;
      const look = () => { if (!document.hidden && $app.querySelector(".away")) backOnline(); };
      window.addEventListener("online", look);
      document.addEventListener("visibilitychange", look);
    }
  }

  // Some emails give times without a time zone ("10 December, 0:31"): they mean the reader's own clock. So the
  // server is told this device's zone, once, and again when it changes or the server asks.
  function tellTimeZone(asked) {
    let zone = "";
    try { zone = Intl.DateTimeFormat().resolvedOptions().timeZone || ""; } catch { /* old browser */ }
    const offset = -new Date().getTimezoneOffset();
    const mark = `${zone}|${offset}`;
    if (!asked && localStorage.getItem("ph_tz") === mark) return;
    api("/api/settings", { method: "PUT", body: { timezone: zone, utc_offset: offset } })
      .then(() => localStorage.setItem("ph_tz", mark), () => { /* next time */ });
  }

  // ---------- boot ----------
  async function boot() {
    try { await I18N.load("en"); } catch { /* offline: keys show */ }
    // The language chosen on this device comes first, before anything is asked of the server: its file is
    // kept on the device, so even "can't reach ParcelHub" is said in it.
    if (state.lang !== "en" && LANGS.some((l) => l.code === state.lang)) {
      try { await I18N.load(state.lang); applyLang(); } catch { /* not kept yet: English */ }
    }
    // A server that is slow to answer: show that the app is alive meanwhile.
    const waiting = setTimeout(() => {
      if (!$app.firstElementChild) $app.innerHTML = '<div class="auth away" aria-busy="true"><img src="/icon.svg" alt=""></div>';
    }, 1200);
    try {
      const st = await api("/api/status", { timeout: 8000 });
      state.version = st.version;
      if (!localStorage.getItem("ph_lang") && st.language) state.lang = st.language;
      if (!LANGS.some((l) => l.code === state.lang)) state.lang = "en";
      await setLang(state.lang, { rerender: false });
      applyLang();
      if (!st.logged_in) return route("#/login");
      tellTimeZone(st.needs_timezone);
    } catch (e) {
      if (e.offline) return renderUnreachable();
      toast(e.message);
    } finally {
      clearTimeout(waiting);
    }
    await transition(render);
    const upd = localStorage.getItem("ph_updated_to");
    if (upd) { localStorage.removeItem("ph_updated_to"); setTimeout(() => toast(T("update_done", { v: upd })), 600); }
    // When the app comes back to the foreground: if ParcelHub was updated meanwhile (from another
    // device), load the new version; otherwise just refresh the list.
    document.addEventListener("visibilitychange", async () => {
      if (document.visibilityState !== "visible") return;
      const busy = location.hash === "#/add" || document.querySelector(".sheet-backdrop");  // don't interrupt typing or an open sheet
      if (!busy && state.version) {
        try {
          const st = await fetch("/api/status", { cache: "no-store" }).then((r) => r.json());
          if (st.version && st.version !== state.version) { location.reload(); return; }
        } catch { /* server not reachable right now */ }
      }
      if (location.hash === "" || location.hash === "#/") render();
      if (location.hash === "#/settings") drawHelper();  // back from the helper app: show the connected phone
    });
  }
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
  boot();
})();
