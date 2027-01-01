const FORMAT_HELP = {
  whatsapp: "MP4, H.264/AAC, klein genug zum direkten Senden.",
  whatsapp_hq: "Dasselbe Format, weniger stark verkleinert.",
  mp4: "Hohe Qualität ohne WhatsApp-Grössenlimit.",
  original: "Die geladene Datei ohne neue Umwandlung.",
  audio: "Nur die Tonspur als M4A."
};
const TITLES = {
  load: ["Laden", "Link einfügen, Format wählen, speichern oder teilen"],
  history: ["Verlauf", "Fertige Dateien erneut speichern, teilen oder löschen"],
  users: ["Benutzer", "Konten anlegen und verwalten"],
  settings: ["Einstellungen", "Formate, Kurzbefehl, Cookies und Pocket ID"],
  profile: ["Profil", "Eigenes Konto und Passwort"]
};
const state = { settings: null, format: "whatsapp", job: null, timer: null, session: null, section: "load" };
const $ = (id) => document.getElementById(id);
const moreSheet = $("more-sheet");
const moreBtn = $("more-btn");

function escapeHtml(value) {
  return String(value || "").replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;"
  }[ch]));
}

function isIos() {
  return /iPad|iPhone|iPod/.test(navigator.userAgent)
    || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
}

function sharedLinkFromLocation() {
  const params = new URLSearchParams(window.location.search);
  const raw = params.get("url") || params.get("text") || params.get("title") || "";
  if (!raw) return "";
  const match = raw.match(/https?:\/\/[^\s<>"']+/i);
  return (match ? match[0] : raw).replace(/[.,);\]>"']+$/, "");
}

function rememberSharedLink(link) {
  if (!link) return;
  try {
    sessionStorage.setItem("pending-share-url", link);
  } catch (err) {
    /* private mode */
  }
}

function pendingSharedLink() {
  try {
    return sessionStorage.getItem("pending-share-url") || "";
  } catch (err) {
    return "";
  }
}

function applySharedLink() {
  const link = sharedLinkFromLocation() || pendingSharedLink();
  if (!link) return;
  rememberSharedLink(link);
  $("url").value = link;
  setStatus("Link übernommen.", "ok");
  if (window.history && window.history.replaceState && sharedLinkFromLocation()) {
    window.history.replaceState({}, "", "/");
  }
}

function setupShareHelp() {
  const target = $("share-open-url");
  if (target) target.textContent = window.location.origin + "/share?text=";
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }
}

function setupShortcutDownload() {
  const link = $("ios-shortcut");
  const wait = $("shortcut-wait");
  if (!link || !wait) return;
  const reset = () => {
    link.classList.remove("waiting");
    link.removeAttribute("aria-busy");
    link.textContent = "Signierten Kurzbefehl laden";
    wait.classList.add("hidden");
  };
  link.addEventListener("click", (event) => {
    if (link.classList.contains("waiting")) {
      event.preventDefault();
      return;
    }
    link.classList.add("waiting");
    link.setAttribute("aria-busy", "true");
    link.textContent = "Bitte warten…";
    wait.classList.remove("hidden");
  });
  window.addEventListener("pageshow", reset);
}

function setStatus(text, kind) {
  const el = $("status");
  el.textContent = text || "";
  el.classList.toggle("hidden", !text);
  el.classList.toggle("ok", kind === "ok");
  el.classList.toggle("err", kind === "err");
}

function toggleMore(open) {
  if (moreSheet) moreSheet.classList.toggle("hidden", !open);
}

function openSection(name) {
  const allowed = ["load", "history", "settings", "users", "profile"];
  const section = allowed.includes(name) ? name : "load";
  const user = (state.session && state.session.user) || {};
  if ((section === "settings" || section === "users") && !user.is_admin) {
    return openSection("load");
  }
  state.section = section;
  for (const tab of allowed) {
    $("tab-" + tab).classList.toggle("hidden", tab !== section);
  }
  document.querySelectorAll("[data-section]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.section === section);
  });
  if (moreBtn) moreBtn.classList.toggle("active", ["users", "settings"].includes(section));
  const copy = TITLES[section] || TITLES.load;
  $("page-title").textContent = copy[0];
  $("page-sub").textContent = copy[1];
  toggleMore(false);
  if (section === "history") loadHistory();
  if (section === "users") loadUsers();
  window.scrollTo(0, 0);
}

function formatBytes(n) {
  if (!n) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  let i = 0;
  let v = n;
  while (v >= 1024 && i < units.length - 1) { v /= 1024; i += 1; }
  return v.toFixed(v >= 10 || i === 0 ? 0 : 1) + " " + units[i];
}

function formatDuration(sec) {
  const s = Math.round(sec || 0);
  if (!s) return "";
  const m = Math.floor(s / 60);
  const r = s % 60;
  return m + ":" + String(r).padStart(2, "0");
}

async function api(path, options) {
  const res = await fetch(path, options);
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && data.login) {
    const pending = pendingSharedLink();
    const next = pending
      ? "/?url=" + encodeURIComponent(pending)
      : window.location.pathname + window.location.search;
    window.location.href = "/login?next=" + encodeURIComponent(next || "/");
    throw new Error("Bitte anmelden");
  }
  if (!res.ok) throw new Error(data.error || "Anfrage fehlgeschlagen");
  return data;
}

function renderFormats() {
  const box = $("formats");
  box.innerHTML = "";
  const labels = (state.settings && state.settings.formats) || {};
  for (const id of (state.settings.format_ids || Object.keys(FORMAT_HELP))) {
    const label = document.createElement("label");
    label.className = "choice" + (state.format === id ? " active" : "");
    label.innerHTML = `<input type="radio" name="fmt" value="${id}" ${state.format === id ? "checked" : ""} /><div><strong>${escapeHtml(labels[id] || id)}</strong><span>${escapeHtml(FORMAT_HELP[id] || "")}</span></div>`;
    label.querySelector("input").addEventListener("change", () => {
      state.format = id;
      renderFormats();
    });
    box.appendChild(label);
  }
  const select = $("default_format");
  select.innerHTML = "";
  for (const id of state.settings.format_ids) {
    const opt = document.createElement("option");
    opt.value = id;
    opt.textContent = labels[id] || id;
    select.appendChild(opt);
  }
  select.value = state.settings.default_format;
}

async function loadSettings() {
  state.settings = await api("/api/settings");
  state.format = state.settings.default_format;
  $("whatsapp_max_mb").value = state.settings.whatsapp_max_mb;
  $("whatsapp_hq_max_mb").value = state.settings.whatsapp_hq_max_mb;
  $("keep_original").checked = !!state.settings.keep_original;
  $("cookies-state").textContent = state.settings.cookies_set ? "Cookies sind hinterlegt." : "Keine Cookies hinterlegt.";
  $("oidc_enabled").checked = !!state.settings.oidc_enabled;
  $("oidc_issuer").value = state.settings.oidc_issuer || "";
  $("oidc_client_id").value = state.settings.oidc_client_id || "";
  $("oidc_client_secret").placeholder = state.settings.oidc_client_secret_set ? "gesetzt" : "Client-Secret";
  $("public_url").value = state.settings.public_url || "";
  $("oidc-callback").textContent = (state.settings.public_url || window.location.origin) + "/oidc/callback";
  renderFormats();
}

async function loadSession() {
  state.session = await api("/api/session");
  const user = state.session.user || {};
  $("who-name").textContent = user.display_name || user.username || "";
  $("profile-lead").textContent = (user.display_name || user.username || "") + (user.email ? " · " + user.email : "");
  document.querySelectorAll(".admin-only").forEach((el) => {
    el.hidden = !user.is_admin;
    el.classList.toggle("hidden", !user.is_admin);
  });
}

async function loadUsers() {
  const data = await api("/api/users");
  const box = $("users");
  if (!data.items.length) {
    box.innerHTML = "<p class='hint'>Noch keine Benutzer.</p>";
    return;
  }
  box.innerHTML = `<table class="user-table"><thead><tr><th>Benutzer</th><th>Anmeldung</th><th></th></tr></thead><tbody>${
    data.items.map((item) => `<tr data-id="${escapeHtml(item.id)}">
      <td><strong>${escapeHtml(item.display_name || item.username)}</strong><br />${escapeHtml(item.username)}${item.email ? " · " + escapeHtml(item.email) : ""}${item.is_admin ? " · Admin" : ""}${item.enabled ? "" : " · gesperrt"}</td>
      <td>${item.allow_password ? "Passwort" : "nur Pocket ID"}${item.oidc_sub ? "<br />OIDC verbunden" : ""}</td>
      <td class="row-actions">
        <button type="button" data-pass="${escapeHtml(item.id)}">${item.allow_password ? "Passwort aus" : "Passwort an"}</button>
        <button type="button" data-reset="${escapeHtml(item.id)}">Neues Passwort</button>
        <button type="button" data-enable="${escapeHtml(item.id)}">${item.enabled ? "Sperren" : "Freigeben"}</button>
        <button type="button" class="danger" data-del="${escapeHtml(item.id)}">Löschen</button>
      </td>
    </tr>`).join("")
  }</tbody></table>`;
  box.querySelectorAll("[data-pass]").forEach((btn) => btn.addEventListener("click", async () => {
    const item = data.items.find((row) => row.id === btn.dataset.pass);
    try {
      await api("/api/users/" + item.id, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ allow_password: !item.allow_password }) });
      loadUsers();
    } catch (err) { setStatus(err.message, "err"); }
  }));
  box.querySelectorAll("[data-reset]").forEach((btn) => btn.addEventListener("click", async () => {
    const password = prompt("Neues Passwort, mindestens 8 Zeichen");
    if (!password) return;
    try {
      await api("/api/users/" + btn.dataset.reset + "/password", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ password }) });
      setStatus("Passwort neu gesetzt.", "ok");
      loadUsers();
    } catch (err) { setStatus(err.message, "err"); }
  }));
  box.querySelectorAll("[data-enable]").forEach((btn) => btn.addEventListener("click", async () => {
    const item = data.items.find((row) => row.id === btn.dataset.enable);
    try {
      await api("/api/users/" + item.id, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ enabled: !item.enabled }) });
      loadUsers();
    } catch (err) { setStatus(err.message, "err"); }
  }));
  box.querySelectorAll("[data-del]").forEach((btn) => btn.addEventListener("click", async () => {
    try {
      await api("/api/users/" + btn.dataset.del + "/delete", { method: "POST" });
      loadUsers();
    } catch (err) { setStatus(err.message, "err"); }
  }));
}

function clipboardTextFromHtml(html) {
  const box = document.createElement("div");
  box.innerHTML = html || "";
  return (box.textContent || "").trim();
}

async function readClipboardItems() {
  const items = await navigator.clipboard.read();
  for (const item of items) {
    for (const type of ["text/plain", "text/uri-list", "public.url", "text/html"]) {
      if (!item.types.includes(type)) continue;
      const raw = await (await item.getType(type)).text();
      const text = type === "text/html" ? clipboardTextFromHtml(raw) : String(raw || "").trim();
      if (text) return text;
    }
  }
  return "";
}

async function readClipboardText() {
  const clipboard = navigator.clipboard;
  if (!clipboard) throw new Error("clipboard-unavailable");
  const attempts = [];
  if (typeof clipboard.readText === "function") {
    attempts.push(clipboard.readText().then((value) => String(value || "").trim()).catch(() => ""));
  }
  if (typeof clipboard.read === "function") {
    attempts.push(readClipboardItems().catch(() => ""));
  }
  if (!attempts.length) throw new Error("clipboard-unavailable");
  return await new Promise((resolve) => {
    let left = attempts.length;
    let found = "";
    attempts.forEach((attempt) => {
      attempt.then((value) => {
        if (value && !found) {
          found = value;
          resolve(value);
        }
      }).finally(() => {
        left -= 1;
        if (!left && !found) resolve("");
      });
    });
  });
}

function pasteIntoField(text) {
  const field = $("url");
  field.value = String(text || "").trim();
  field.dispatchEvent(new Event("input", { bubbles: true }));
  field.focus();
  return !!field.value;
}

async function pasteUrl() {
  const field = $("url");
  try {
    const text = await readClipboardText();
    if (pasteIntoField(text)) {
      setStatus("Link eingefügt.", "ok");
      return;
    }
  } catch (err) {
    // Weiter mit dem Einfügen im Feld, das auf dem iPhone zuverlässig geht.
  }
  field.focus();
  field.select();
  setStatus("Tippe ins Feld und wähle Einfügen.", "err");
}

async function preview() {
  setStatus("Vorschau wird geladen…");
  try {
    const info = await api("/api/probe", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url: $("url").value })
    });
    $("preview-box").classList.remove("hidden");
    $("preview-source").textContent = info.source || "Video";
    $("preview-title").textContent = info.title || "Video";
    const bits = [info.uploader, formatDuration(info.duration)].filter(Boolean);
    $("preview-meta").textContent = bits.join(" · ");
    if (info.thumbnail) {
      $("thumb").src = info.thumbnail;
      $("thumb").classList.remove("hidden");
      $("thumb-ph").classList.add("hidden");
    } else {
      $("thumb").classList.add("hidden");
      $("thumb-ph").classList.remove("hidden");
    }
    setStatus("Vorschau bereit.", "ok");
  } catch (err) {
    setStatus(err.message, "err");
  }
}

function showResult(job) {
  $("result").classList.remove("hidden");
  $("result-title").textContent = job.title || "Video";
  $("result-meta").textContent = [job.source, formatBytes(job.size), job.filename].filter(Boolean).join(" · ");
  const src = "/api/files/" + job.id;
  const audio = (job.filename || "").endsWith(".m4a") || job.format === "audio";
  $("player").classList.toggle("hidden", audio);
  $("audio").classList.toggle("hidden", !audio);
  if (audio) {
    $("audio").src = src;
    $("player").removeAttribute("src");
  } else {
    $("player").src = src;
    $("audio").removeAttribute("src");
  }
  $("result").scrollIntoView({ behavior: "smooth", block: "start" });
}

async function poll(id) {
  const job = await api("/api/jobs/" + id);
  state.job = job;
  if (job.status === "queued" || job.status === "running") {
    setStatus(job.step || "Arbeitet…");
    $("progress").classList.remove("hidden");
    return;
  }
  clearInterval(state.timer);
  state.timer = null;
  $("progress").classList.add("hidden");
  $("start").disabled = false;
  if (job.status === "error") {
    setStatus(job.error || "Download fehlgeschlagen.", "err");
    return;
  }
  setStatus("Fertig.", "ok");
  showResult(job);
}

async function start() {
  $("result").classList.add("hidden");
  $("start").disabled = true;
  $("progress").classList.remove("hidden");
  setStatus("Auftrag startet…");
  try {
    const job = await api("/api/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url: $("url").value, format: state.format })
    });
    state.job = job;
    if (state.timer) clearInterval(state.timer);
    state.timer = setInterval(() => poll(job.id).catch((err) => setStatus(err.message, "err")), 900);
    await poll(job.id);
  } catch (err) {
    $("start").disabled = false;
    $("progress").classList.add("hidden");
    setStatus(err.message, "err");
  }
}

async function fileBlob(id) {
  const res = await fetch("/api/files/" + id);
  if (!res.ok) throw new Error("Datei nicht gefunden");
  return res.blob();
}

async function saveFile(job) {
  const url = "/api/files/" + job.id + "?download=1";
  if (isIos()) {
    window.location.href = url;
    return;
  }
  const a = document.createElement("a");
  a.href = url;
  a.download = job.filename || "video.mp4";
  document.body.appendChild(a);
  a.click();
  a.remove();
}

async function shareFile(job) {
  try {
    const blob = await fileBlob(job.id);
    const file = new File([blob], job.filename || "video.mp4", { type: blob.type || "video/mp4" });
    if (navigator.canShare && navigator.canShare({ files: [file] })) {
      await navigator.share({ files: [file], title: job.title || "Video" });
      setStatus("Teilen geöffnet.", "ok");
      return;
    }
  } catch (err) {
    if (err && err.name === "AbortError") return;
  }
  await saveFile(job);
  setStatus("Datei gespeichert. In WhatsApp als Anhang senden.", "ok");
}

async function loadHistory() {
  const data = await api("/api/history");
  const box = $("history");
  if (!data.items.length) {
    box.innerHTML = "<p class='hint'>Noch keine Videos geladen.</p>";
    return;
  }
  box.innerHTML = "";
  for (const item of data.items) {
    const row = document.createElement("div");
    row.className = "item";
    const img = item.thumbnail ? `<img src="${escapeHtml(item.thumbnail)}" alt="" />` : `<div class="ph">Video</div>`;
    row.innerHTML = `${img}<div>
      <div class="kicker">${escapeHtml(item.source || "")} · ${escapeHtml((data.formats && data.formats[item.format]) || item.format)}</div>
      <strong>${escapeHtml(item.title || "Video")}</strong>
      <p class="meta">${formatBytes(item.size)}${item.exists ? "" : " · Datei fehlt"}</p>
      <div class="row-actions">
        <button type="button" data-save="${escapeHtml(item.id)}">Speichern</button>
        <button type="button" data-share="${escapeHtml(item.id)}">Teilen</button>
        <button type="button" class="danger" data-del="${escapeHtml(item.id)}">Löschen</button>
      </div>
    </div>`;
    box.appendChild(row);
  }
  box.querySelectorAll("[data-save]").forEach((btn) => btn.addEventListener("click", () => {
    const item = data.items.find((row) => row.id === btn.dataset.save);
    saveFile(item);
  }));
  box.querySelectorAll("[data-share]").forEach((btn) => btn.addEventListener("click", () => {
    const item = data.items.find((row) => row.id === btn.dataset.share);
    shareFile(item);
  }));
  box.querySelectorAll("[data-del]").forEach((btn) => btn.addEventListener("click", async () => {
    await api("/api/history/" + btn.dataset.del, { method: "DELETE" });
    loadHistory();
  }));
}

document.querySelectorAll("[data-section]").forEach((btn) => {
  btn.addEventListener("click", () => openSection(btn.dataset.section));
});
if (moreBtn) moreBtn.addEventListener("click", () => toggleMore(true));
if ($("more-close")) $("more-close").addEventListener("click", () => toggleMore(false));
if (moreSheet) {
  moreSheet.addEventListener("click", (event) => {
    if (event.target === moreSheet) toggleMore(false);
  });
}
$("paste").addEventListener("click", pasteUrl);
$("preview-btn").addEventListener("click", preview);
$("start").addEventListener("click", start);
$("save").addEventListener("click", () => state.job && saveFile(state.job));
$("share").addEventListener("click", () => state.job && shareFile(state.job));
$("url").addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    preview();
  }
});
$("save-settings").addEventListener("click", async () => {
  try {
    state.settings = await api("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        default_format: $("default_format").value,
        whatsapp_max_mb: Number($("whatsapp_max_mb").value),
        whatsapp_hq_max_mb: Number($("whatsapp_hq_max_mb").value),
        keep_original: $("keep_original").checked
      })
    });
    state.format = state.settings.default_format;
    renderFormats();
    setStatus("Einstellungen gespeichert.", "ok");
  } catch (err) {
    setStatus(err.message, "err");
  }
});
$("save-cookies").addEventListener("click", async () => {
  const file = $("cookies-file").files[0];
  if (!file) { setStatus("Bitte eine cookies.txt wählen.", "err"); return; }
  const body = new FormData();
  body.append("file", file);
  try {
    const res = await fetch("/api/cookies", { method: "POST", body });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Cookies nicht gespeichert");
    state.settings = data;
    $("cookies-state").textContent = "Cookies sind hinterlegt.";
    setStatus("Cookies gespeichert.", "ok");
  } catch (err) {
    setStatus(err.message, "err");
  }
});
$("clear-cookies").addEventListener("click", async () => {
  state.settings = await api("/api/cookies", { method: "DELETE" });
  $("cookies-state").textContent = "Keine Cookies hinterlegt.";
  setStatus("Cookies entfernt.", "ok");
});
$("save-oidc").addEventListener("click", async () => {
  try {
    state.settings = await api("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        oidc_enabled: $("oidc_enabled").checked,
        oidc_issuer: $("oidc_issuer").value.trim(),
        oidc_client_id: $("oidc_client_id").value.trim(),
        oidc_client_secret: $("oidc_client_secret").value.trim(),
        public_url: $("public_url").value.trim()
      })
    });
    $("oidc_client_secret").value = "";
    await loadSettings();
    setStatus("Pocket ID gespeichert.", "ok");
  } catch (err) {
    setStatus(err.message, "err");
  }
});
$("test-oidc").addEventListener("click", async () => {
  try {
    const result = await api("/api/oidc/test", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ oidc_issuer: $("oidc_issuer").value.trim() })
    });
    setStatus("Pocket ID erreichbar: " + result.issuer, "ok");
  } catch (err) {
    setStatus(err.message, "err");
  }
});
$("create-user").addEventListener("click", async () => {
  try {
    await api("/api/users", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: $("new-username").value.trim(),
        display_name: $("new-display").value.trim(),
        email: $("new-email").value.trim(),
        password: $("new-password").value,
        allow_password: $("new-allow-password").checked,
        is_admin: $("new-admin").checked
      })
    });
    $("new-username").value = "";
    $("new-display").value = "";
    $("new-email").value = "";
    $("new-password").value = "";
    setStatus("Benutzer angelegt.", "ok");
    loadUsers();
  } catch (err) {
    setStatus(err.message, "err");
  }
});
$("save-own-password").addEventListener("click", async () => {
  try {
    await api("/api/profile/password", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        current_password: $("current-password").value,
        password: $("new-own-password").value
      })
    });
    $("current-password").value = "";
    $("new-own-password").value = "";
    setStatus("Passwort geändert.", "ok");
  } catch (err) {
    setStatus(err.message, "err");
  }
});

setupShareHelp();
setupShortcutDownload();
applySharedLink();
loadSession()
  .then(() => {
    try {
      sessionStorage.removeItem("pending-share-url");
    } catch (err) {
      /* private mode */
    }
    return loadSettings();
  })
  .catch((err) => setStatus(err.message, "err"));
