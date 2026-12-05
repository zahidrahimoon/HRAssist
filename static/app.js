/* HRAssist v2 front end — vanilla JS, no build step.
 * All user/server text is inserted with textContent; the only innerHTML is the escaped
 * markdown renderer and constant SVG icons. */
"use strict";

// ---------------------------------------------------------------- icons (constant SVG paths)
const ICONS = {
  mark: '<path d="M20 12a8 8 0 1 1-3-6.2"/><circle class="dot" cx="19" cy="5.5" r="2.2"/>',
  panel: '<rect x="3" y="4" width="18" height="16" rx="3"/><path d="M9 4v16"/>',
  chat: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  briefcase: '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M3 13h18"/>',
  inbox: '<path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.5 5.1 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.5-6.9A2 2 0 0 0 16.8 4H7.2a2 2 0 0 0-1.7 1.1z"/>',
  chart: '<path d="M3 3v18h18"/><path d="m7 15 4-4 3 3 5-6"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  send: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  copy: '<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1"/>',
  up: '<path d="M7 10v11H3V10z"/><path d="m7 10 4-8a3 3 0 0 1 3 3v4h5a2 2 0 0 1 2 2.3l-1.4 8a2 2 0 0 1-2 1.7H7"/>',
  down: '<path d="M17 14V3h4v11z"/><path d="m17 14-4 8a3 3 0 0 1-3-3v-4H5a2 2 0 0 1-2-2.3l1.4-8A2 2 0 0 1 6.4 3H17"/>',
  headset: '<path d="M3 14v-2a9 9 0 0 1 18 0v2"/><rect x="2" y="14" width="5" height="7" rx="2"/><rect x="17" y="14" width="5" height="7" rx="2"/>',
  menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
  x: '<path d="M18 6 6 18M6 6l12 12"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  moon: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
  chevron: '<path d="m9 6 6 6-6 6"/>',
  file: '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6"/>',
  check: '<path d="M20 6 9 17l-5-5"/>',
  survey: '<rect x="8" y="2" width="8" height="4" rx="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2M9 13l2 2 4-4"/>',
  calendar: '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
  alert: '<circle cx="12" cy="12" r="9"/><path d="M12 8v4M12 16h.01"/>',
  swap: '<path d="m16 3 4 4-4 4M20 7H4M8 21l-4-4 4-4M4 17h16"/>',
  bell: '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/>',
  shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/>',
  wallet: '<rect x="2" y="6" width="20" height="14" rx="2"/><path d="M2 10h20M16 15h2"/>',
  book: '<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20V3H6.5A2.5 2.5 0 0 0 4 5.5z"/><path d="M4 19.5A2.5 2.5 0 0 0 6.5 22H20v-5"/>',
  heart: '<path d="M19 14c1.5-1.5 3-3.2 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.8 0-3 .5-4.5 2-1.5-1.5-2.7-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4 3 5.5l7 7z"/>',
};

function icon(name, cls = "icon") {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("class", cls);
  svg.setAttribute("aria-hidden", "true");
  svg.innerHTML = ICONS[name] || "";
  return svg;
}

// ---------------------------------------------------------------- DOM helper
function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2).toLowerCase(), v);
    else if (v === true) el.setAttribute(k, "");
    else el.setAttribute(k, v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}
const $ = (sel) => document.querySelector(sel);

// ---------------------------------------------------------------- state
function store(key, value) {
  try {
    if (value === undefined) return localStorage.getItem(key);
    if (value === null) localStorage.removeItem(key); else localStorage.setItem(key, value);
  } catch (e) { return null; }
}
function newSessionId() { return "sess_" + Math.random().toString(36).slice(2, 11) + Date.now().toString(36); }

const S = {
  persona: store("hrassist-persona") ?? "E001",
  person: null,
  personas: [],
  starters: [],
  session: sessionStorage.getItem("hrassist-session") || newSessionId(),
  busy: false,
  unread: 0,
  notifications: [],
  jobs: null,
  lastQuestion: "",
};
sessionStorage.setItem("hrassist-session", S.session);

const ROLE_LABEL = { employee: "Employee", new_hire: "New hire", applicant: "Job applicant", hr: "HR team" };
const TOPIC_LABEL = { leave: "Leave", policy: "Workplace policies", recruitment: "Recruitment",
  application: "Applications", onboarding: "Onboarding", general: "Benefits & other", out_of_scope: "Not covered",
  self_service: "Self-service actions" };
const ACTION_LABEL = { leave_balance: "Leave balance", apply_leave: "Leave requests", payslip: "Payslips",
  application_status: "Application status", onboarding_checklist: "Onboarding checklist", case_status: "Case status",
  talk_to_hr: "Talk to HR", letter: "Letters", open_positions: "Open positions" };
const topicLabel = (k) => k.startsWith("action:") ? `${ACTION_LABEL[k.slice(7)] || k.slice(7)} (self-service)`
  : k === "sensitive" ? "Confidential topics" : TOPIC_LABEL[k] || k;
const STATUS_PILL = { pending: "warn", approved: "ok", rejected: "danger", cancelled: "", open: "warn",
  in_progress: "info", resolved: "ok", active: "info", hired: "ok" };

// ---------------------------------------------------------------- utilities
async function api(path, { method = "GET", body } = {}) {
  const headers = { "Content-Type": "application/json" };
  if (S.persona) headers["X-Persona"] = S.persona;
  const res = await fetch(path, { method, headers, body: body ? JSON.stringify(body) : undefined });
  let data = null;
  try { data = await res.json(); } catch (e) { /* empty body */ }
  if (!res.ok) {
    let detail = data && data.detail;
    if (Array.isArray(detail)) detail = detail.map((d) => (typeof d === "string" ? d : d.msg)).join(" ");
    const err = new Error(detail || `Request failed (${res.status})`);
    err.status = res.status;
    throw err;
  }
  return data;
}

function toast(text) {
  const t = $("#toast");
  t.textContent = text;
  t.hidden = false;
  clearTimeout(toast._t);
  toast._t = setTimeout(() => { t.hidden = true; }, 2800);
}

function fmtDate(iso) {
  if (!iso) return "";
  const d = new Date(iso.length === 10 ? iso + "T00:00:00" : iso);
  return d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}
function fmtRange(a, b) { return a === b ? fmtDate(a) : `${fmtDate(a)} – ${fmtDate(b)}`; }
function initials(name) { return name.split(" ").map((p) => p[0]).slice(0, 2).join("").toUpperCase(); }
function pill(status, label) { return h("span", { class: `pill ${STATUS_PILL[status] || ""}` }, label || status.replace("_", " ")); }
function isoDate(d) { return d.toISOString().slice(0, 10); }
function addDays(n) { const d = new Date(); d.setDate(d.getDate() + n); return isoDate(d); }
// First weekday on or after today + n (so the default leave dates never start on a weekend).
function weekdayFrom(n) {
  const d = new Date(); d.setDate(d.getDate() + n);
  while (d.getDay() === 0 || d.getDay() === 6) d.setDate(d.getDate() + 1);
  return isoDate(d);
}

function errorNotice(err) {
  return h("div", { class: "notice danger", role: "alert" }, icon("alert"), h("div", {}, err.message || String(err)));
}

// Safe markdown: escape first, then bold, lists and [n] citations.
function escapeHtml(s) {
  return s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function renderMarkdown(text, sourceCount) {
  const inline = (s) => s
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/\[(\d{1,2})\]/g, (m, n) => (Number(n) >= 1 && Number(n) <= sourceCount
      ? `<button type="button" class="cite" data-n="${n}" aria-label="Source ${n}">${n}</button>` : ""));
  const lines = escapeHtml(text.trim()).split("\n");
  let html = "", list = null, para = [];
  const flushPara = () => { if (para.length) { html += `<p>${inline(para.join(" "))}</p>`; para = []; } };
  const closeList = () => { if (list) { html += `</${list}>`; list = null; } };
  for (const raw of lines) {
    const line = raw.trim();
    const bullet = line.match(/^(?:[-*•])\s+(.*)$/);
    const num = line.match(/^\d+[.)]\s+(.*)$/);
    if (bullet || num) {
      flushPara();
      const tag = bullet ? "ul" : "ol";
      if (list !== tag) { closeList(); html += `<${tag}>`; list = tag; }
      html += `<li>${inline((bullet || num)[1])}</li>`;
    } else if (!line) {
      flushPara(); closeList();
    } else {
      closeList(); para.push(line);
    }
  }
  flushPara(); closeList();
  return html;
}

// ---------------------------------------------------------------- panel & sidebar
let panelReturnFocus = null;
function openPanel(title, content) {
  panelReturnFocus = document.activeElement;
  $("#panel-title").textContent = title;
  $("#panel-body").replaceChildren(content);
  $("#panel").classList.add("open");
  $("#backdrop").hidden = false;
  $("#panel-close").focus();
}
function closePanel() {
  if (!$("#panel").classList.contains("open")) return;
  $("#panel").classList.remove("open");
  if (!$("#sidebar").classList.contains("open")) $("#backdrop").hidden = true;
  if (panelReturnFocus) panelReturnFocus.focus();
}
function toggleSidebar(open) {
  $("#sidebar").classList.toggle("open", open);
  $("#menu-btn").setAttribute("aria-expanded", String(open));
  $("#backdrop").hidden = !open && !$("#panel").classList.contains("open");
}

function openSource(src, n) {
  const heading = src.heading.replace(/^\d+\.\s*/, "");
  const passage = h("blockquote", {});
  passage.innerHTML = renderMarkdown(src.text, 0);   // policy text is Markdown; renderMarkdown escapes it
  openPanel(`Source ${n}`, h("div", {},
    h("div", { class: "doc" }, src.title || src.file),
    h("h3", {}, heading),
    passage,
    h("p", { class: "small muted", style: "margin-top:12px" },
      `From ${src.file}. Sample policy written for academic demonstration.`)));
}

// ---------------------------------------------------------------- navigation
const VIEWS = {
  chat: { label: "Chat", icon: "chat", roles: null },
  myhr: { label: "My HR", icon: "user", roles: ["employee", "new_hire", "applicant", "hr"] },
  jobs: { label: "Open positions", icon: "briefcase", roles: null },
  cases: { label: "My cases", icon: "inbox", roles: ["employee", "new_hire", "applicant", "hr"] },
  console: { label: "HR console", icon: "chart", roles: ["hr"] },
};

function allowed(view) {
  const roles = VIEWS[view].roles;
  return !roles || (S.person && roles.includes(S.person.role));
}

function renderNav() {
  const nav = $("#nav");
  nav.replaceChildren();
  const current = currentView();
  for (const [key, v] of Object.entries(VIEWS)) {
    if (!allowed(key)) continue;
    if (key === "console") nav.append(h("div", { class: "nav-label" }, "HR team"));
    nav.append(h("button", { type: "button", title: v.label, "aria-current": key === current ? "page" : null,
      onclick: () => { togglePersonaMenu(false); location.hash = key; } }, icon(v.icon), h("span", { class: "lbl" }, v.label)));
  }
  if (S.person) {
    nav.append(h("button", { type: "button", id: "notif-btn", onclick: () => { togglePersonaMenu(false); openNotifications(); },
      title: "Notifications", "aria-label": `Notifications${S.unread ? `, ${S.unread} unread` : ""}` },
      icon("bell"), h("span", { class: "lbl" }, "Notifications"), S.unread ? h("span", { class: "count unread" }, String(S.unread)) : null));
  }
}

// ---------------------------------------------------------------- notifications (proactive updates)
async function refreshNotifications() {
  if (!S.person) { S.unread = 0; return; }
  try {
    const n = await api("/api/me/notifications");
    S.notifications = n.items;
    if (n.unread !== S.unread) { S.unread = n.unread; renderNav(); renderPersonaButton(); }
  } catch (e) { /* offline: keep the last count */ }
}

async function openNotifications() {
  await refreshNotifications();
  const items = S.notifications || [];
  const list = items.length ? h("ul", { class: "list" }, items.map((n) => h("li", {},
    icon(n.kind === "leave" ? "calendar" : n.kind === "reminder" ? "check" : "inbox"),
    h("div", { class: "grow" }, h("div", { style: n.read ? "" : "font-weight:600" }, n.text),
      h("div", { class: "small muted" }, fmtDate(n.created_at))),
    n.link ? h("a", { class: "btn sm", href: n.link, onclick: closePanel }, "View") : null)))
    : h("p", { class: "empty" }, "You're all caught up.");
  openPanel("Notifications", list);
  try { await api("/api/me/notifications/read", { method: "POST" }); } catch (e) { /* ignore */ }
  S.unread = items.filter((n) => !n.read && n.id === null).length;
  renderNav();
}

function currentView() {
  const v = location.hash.replace("#", "") || "chat";
  return VIEWS[v] && allowed(v) ? v : "chat";
}

function showView() {
  const view = currentView();
  for (const key of Object.keys(VIEWS)) $(`#view-${key}`).hidden = key !== view;
  $("#topbar-title").textContent = VIEWS[view].label === "Chat" ? "HRAssist" : VIEWS[view].label;
  renderNav();
  toggleSidebar(false);
  closePanel();
  if (view === "myhr") renderMyHR();
  if (view === "jobs") renderJobs();
  if (view === "cases") renderCases();
  if (view === "console") renderConsole();
  if (view === "chat") $("#input").focus({ preventScroll: true });
}

// ---------------------------------------------------------------- persona
function renderPersonaButton() {
  const p = S.person;
  $("#persona-btn").replaceChildren(
    h("span", { class: "persona-av" }, p ? initials(p.name) : "?", S.unread ? h("i", { class: "unread-dot" }) : null),
    h("span", { class: "persona-meta" },
      h("div", { class: "n" }, p ? p.name : "Guest"),
      h("div", { class: "r" }, p ? `${ROLE_LABEL[p.role]} · menu` : "Menu")),
    icon("chevron", "icon swap"));
  $("#persona-btn").setAttribute("aria-label", `Menu for ${p ? p.name : "Guest"}: pages, settings and profiles` +
    (S.unread ? `, ${S.unread} unread notifications` : ""));
}

function renderPersonaMenu() {
  const menu = $("#persona-list");
  menu.replaceChildren(h("div", { class: "hint" }, "Switch demo profile (fictional data)"));
  const options = [...S.personas, { id: "", name: "Guest", role: null, title: "Policy questions only" }];
  for (const p of options) {
    menu.append(h("button", { type: "button", role: "menuitemradio", "aria-checked": String((S.persona || "") === p.id),
      onclick: () => switchPersona(p.id) },
      h("span", { class: "persona-av" }, p.id ? initials(p.name) : "?"),
      h("span", { class: "persona-meta" }, h("div", { class: "n" }, p.name),
        h("div", { class: "r" }, p.role ? `${ROLE_LABEL[p.role]}${p.title ? " · " + p.title : ""}` : p.title))));
  }
}

function togglePersonaMenu(open) {
  const menu = $("#persona-menu");
  const btn = $("#persona-btn");
  open = open ?? menu.hidden;
  menu.hidden = !open;
  btn.setAttribute("aria-expanded", String(open));
  if (open) {
    menu.style.bottom = "calc(100% + 6px)";
    menu.style.left = "0";
    const first = menu.querySelector("button");
    if (first) first.focus();
  }
}

async function switchPersona(id) {
  togglePersonaMenu(false);
  S.persona = id;
  store("hrassist-persona", id);
  await loadMe();
  resetChat();
  toast(S.person ? `Now using ${S.person.name}'s demo profile` : "Browsing as a guest");
  if (!allowed(location.hash.replace("#", "") || "chat")) location.hash = "chat";
  else showView();
}

async function loadMe() {
  const me = await api("/api/me");
  S.person = me.person;
  S.starters = me.starters;
  renderPersonaButton();
  renderPersonaMenu();
  S.unread = 0;
  await refreshNotifications();
  S.history = [];
  loadHistory(true);
  renderNav();
  renderWelcome();
}

// ---------------------------------------------------------------- chat
function greeting() {
  const hr = new Date().getHours();
  const part = hr < 12 ? "Good morning" : hr < 18 ? "Good afternoon" : "Good evening";
  return S.person ? `${part}, ${callName(S.person.name)}` : `${part}`;
}

const ROLE_INTRO = {
  employee: "Ask about any HR policy, check your leave, request time off or get a letter.",
  new_hire: "Welcome to Nexora. Track your onboarding checklist and ask anything about your first weeks.",
  applicant: "Track your application and ask about our hiring process.",
  hr: "Answer policy questions here, and use the HR console to see what the bot couldn't answer.",
};

function setEmpty(empty) {
  const chat = $("#view-chat .chat");
  if (chat) chat.classList.toggle("is-empty", empty);
  $("#starters").hidden = !empty;
}

function renderWelcome() {
  const w = $("#welcome");
  if ($("#messages").children.length) { w.hidden = true; setEmpty(false); return; }
  w.hidden = false;
  setEmpty(true);
  w.replaceChildren(
    icon("mark", "icon mark"),
    h("h1", {}, greeting()),
    h("p", {}, S.person ? ROLE_INTRO[S.person.role]
      : "Ask about leave, workplace policies, recruitment, job applications or onboarding at Nexora Technologies."));
  $("#starters").replaceChildren(...S.starters.map((s) =>
    h("button", { type: "button", class: "starter", title: s.prompt, onclick: () => send(s.prompt) }, s.title)));
}

// ---------------------------------------------------------------- chat history (sidebar)
const HISTORY_FIRST = 3, HISTORY_PAGE = 5;
S.history = [];

// "Muhammad Zahid" -> "Zahid", "Abdul Basit" -> "Basit": greet people by the name they go by.
const NAME_PREFIXES = new Set(["muhammad", "mohammad", "muhammed", "mohammed", "m.", "abdul", "syed", "mian", "malik"]);
function callName(full) {
  const parts = full.trim().split(/\s+/);
  return (parts.length > 1 && NAME_PREFIXES.has(parts[0].toLowerCase()) ? parts[1] : parts[0]);
}

function relDay(iso) {
  const d = new Date(iso.replace(" ", "T") + (iso.includes("Z") || iso.includes("+") ? "" : "Z"));
  const days = Math.floor((Date.now() - d.getTime()) / 86400000);
  return days <= 0 ? "Today" : days === 1 ? "Yesterday" : days < 7 ? `${days} days ago` : fmtDate(iso.slice(0, 10));
}

async function loadHistory(reset = true) {
  try {
    const offset = reset ? 0 : S.history.length;
    const data = await api(`/api/me/chats?offset=${offset}&limit=${reset ? Math.max(HISTORY_FIRST, S.history.length || 0) : HISTORY_PAGE}`);
    S.history = reset ? data.chats : S.history.concat(data.chats);
    S.historyTotal = data.total;
    renderHistory();
  } catch (e) { /* history is a convenience: the chat works without it */ }
}

function renderHistory() {
  $("#history-count").textContent = S.historyTotal ? String(S.historyTotal) : "";
  $("#history-list").replaceChildren(...(S.history.length ? S.history.map((c) => h("li", {},
    h("button", { type: "button", class: "history-item", "aria-current": c.session_id === S.session ? "true" : null,
      title: c.title, onclick: () => openChat(c.session_id) },
      h("span", { class: "t" }, c.title), h("span", { class: "d" }, relDay(c.updated_at))))) :
    [h("li", { class: "history-empty" }, "No chats yet")]));
  const more = $("#history-more");
  more.hidden = S.history.length >= S.historyTotal;
  more.textContent = `Load more (${S.historyTotal - S.history.length})`;
}

async function openChat(sessionId) {
  try {
    const data = await api(`/api/me/chats/${encodeURIComponent(sessionId)}`);
    S.session = sessionId;
    sessionStorage.setItem("hrassist-session", sessionId);
    $("#welcome").hidden = true;
    setEmpty(false);
    $("#messages").replaceChildren();
    data.turns.forEach((t) => {
      addUserMessage(t.user_msg);
      document.querySelectorAll(".msg.bot.last").forEach((m) => m.classList.remove("last"));
      $("#messages").append(renderBotMessage({ answer: t.bot_msg, sources: t.sources || [], intent: t.intent,
        conversation_id: t.id, grounding: null, card: null, suggestions: [] }, t.user_msg));
    });
    renderHistory();
    if (location.hash && location.hash !== "#chat") location.hash = "chat";
    closeDrawerIfMobile();
    scrollChat();
  } catch (err) { toast(err.message); }
}

function closeDrawerIfMobile() {
  if ($("#sidebar").classList.contains("open")) toggleSidebar(false);
}

function resetChat() {
  S.session = newSessionId();
  sessionStorage.setItem("hrassist-session", S.session);
  $("#messages").replaceChildren();
  renderWelcome();
  location.hash = "chat";
  $("#input").focus();
  renderHistory();
}

function scrollChat() {
  const sc = $("#chat-scroll");
  sc.scrollTop = sc.scrollHeight;
}

function addUserMessage(text) {
  $("#messages").append(h("div", { class: "msg user" }, h("div", { class: "bubble" }, text)));
}

async function send(text) {
  text = (text || "").trim();
  if (!text || S.busy) return;
  S.busy = true;
  S.lastQuestion = text;
  $("#welcome").hidden = true;
  setEmpty(false);
  document.querySelectorAll(".followups").forEach((f) => f.remove());
  document.querySelectorAll(".msg.bot.last").forEach((m) => m.classList.remove("last"));
  addUserMessage(text);
  const typing = h("div", { class: "msg bot", "aria-label": "HRAssist is typing" },
    h("div", { class: "typing" }, h("span"), h("span"), h("span")));
  $("#messages").append(typing);
  scrollChat();
  $("#input").value = "";
  autosize();
  try {
    const data = await api("/api/chat", { method: "POST", body: { session_id: S.session, message: text } });
    typing.replaceWith(renderBotMessage(data, text));
    loadHistory(true);
  } catch (err) {
    typing.replaceWith(h("div", { class: "msg bot last" },
      h("div", { class: "answer" }, errorNotice(err),
        h("button", { class: "btn sm", type: "button", style: "margin-top:8px",
          onclick: (e) => { e.target.closest(".msg").remove(); document.querySelector(".msg.user:last-child")?.remove(); send(text); } },
          "Try again"))));
  } finally {
    S.busy = false;
    updateSend();
    scrollChat();
  }
}

function renderBotMessage(data, question) {
  const body = h("div", { class: "answer" });
  const text = h("div");
  text.innerHTML = renderMarkdown(data.answer, data.sources.length);
  text.addEventListener("click", (e) => {
    const b = e.target.closest(".cite");
    if (b) openSource(data.sources[Number(b.dataset.n) - 1], b.dataset.n);
  });
  body.append(text);

  if (data.card) {
    const card = renderCard(data.card, { question });
    if (card) body.append(h("div", { class: "msg-card" }, card));
  }

  const meta = h("div", { class: "msg-meta" });
  if (data.sources.length) {
    // Show the passages the answer actually cites; fall back to all retrieved passages.
    const cited = new Set([...data.answer.matchAll(/\[(\d{1,2})\]/g)].map((m) => Number(m[1])));
    const seen = new Set();
    data.sources.forEach((s, i) => {
      const key = s.file + s.heading;
      if (seen.has(key) || (cited.size && !cited.has(i + 1))) return;
      seen.add(key);
      meta.append(h("button", { type: "button", class: "source-chip", title: `${s.title} · ${s.heading.replace(/^\d+\.\s*/, "")}`,
        onclick: () => openSource(s, i + 1) },
        h("span", { class: "n" }, String(i + 1)), h("span", { class: "t" }, s.heading.replace(/^\d+\.\s*/, ""))));
    });
  }

  if (data.grounding && data.grounding.checked) {
    const g = data.grounding;
    meta.append(g.verified
      ? h("div", { class: "grounding ok", title: "Every number, time, amount and email in this answer appears in the cited policy text." },
          icon("check"), `${g.checked} figure${g.checked > 1 ? "s" : ""} checked`)
      : h("div", { class: "grounding warn", role: "note" }, icon("alert"),
          `Couldn't match ${g.unsupported.join(", ")} to the policy text. Check the source or ask HR.`));
  }
  if (meta.children.length) body.append(meta);

  body.append(renderActions(data, question, body));

  const offersHR = data.card && ["escalate", "sensitive"].includes(data.card.type);
  const followups = (data.suggestions || []).filter((s) => !(offersHR && /talk to hr/i.test(s)));
  if (followups.length) {
    body.append(h("div", { class: "followups", "aria-label": "Suggested follow-ups" },
      followups.map((s) => h("button", { type: "button", class: "chip", onclick: () => send(s) }, s))));
  }
  return h("div", { class: "msg bot last" }, body);
}

function renderActions(data, question, body) {
  const row = h("div", { class: "msg-actions" });
  const copy = h("button", { type: "button", class: "icon-btn", "aria-label": "Copy answer", title: "Copy",
    onclick: async () => {
      try { await navigator.clipboard.writeText(data.answer); toast("Copied"); } catch (e) { toast("Copy failed"); }
    } }, icon("copy"));
  const up = h("button", { type: "button", class: "icon-btn", "aria-label": "Helpful", title: "Helpful", "aria-pressed": "false" }, icon("up"));
  const down = h("button", { type: "button", class: "icon-btn", "aria-label": "Not helpful", title: "Not helpful", "aria-pressed": "false" }, icon("down"));
  const rate = async (rating, reason = "") => {
    try {
      await api("/api/feedback", { method: "POST", body: { conversation_id: data.conversation_id, rating, reason } });
      up.setAttribute("aria-pressed", String(rating === 1));
      down.setAttribute("aria-pressed", String(rating === -1));
      up.disabled = down.disabled = true;
      toast(rating === 1 ? "Thanks for the feedback" : "Thanks. HR reviews every unhelpful answer.");
    } catch (err) { toast(err.message); }
  };
  up.addEventListener("click", () => rate(1));
  down.addEventListener("click", () => {
    if (body.querySelector(".reason-box")) return;
    const box = h("div", { class: "reason-box" }, h("span", { class: "muted" }, "What was wrong?"),
      ["Incorrect", "Not relevant", "Incomplete", "Hard to understand"].map((r) =>
        h("button", { type: "button", class: "chip", onclick: () => { box.remove(); rate(-1, r); } }, r)));
    row.after(box);
    box.querySelector("button").focus();
  });
  row.append(copy);
  if (data.intent !== "greeting") row.append(up, down);
  if (!(data.card && ["case_form", "escalate"].includes(data.card.type))) {
    row.append(h("button", { type: "button", class: "icon-btn", "aria-label": "Talk to HR about this", title: "Talk to HR",
      onclick: () => {
        if (body.querySelector(".case-form")) return;
        row.before(h("div", { class: "msg-card" }, caseForm({ subject: question })));
      } }, icon("headset")));
  }
  return row;
}

// ---------------------------------------------------------------- cards
function renderCard(card, ctx = {}) {
  switch (card.type) {
    case "leave_balance": return leaveBalanceCard(card);
    case "leave_form": return leaveForm({ prefill: card.prefill || {} });
    case "payslip": return payslipCard(card);
    case "sensitive": return sensitiveCard(card.topic, ctx.question);
    case "case_form": return caseForm({ subject: ctx.question });
    case "escalate": return escalateCard(ctx.question);
    case "cases": return casesCard(card.cases);
    case "applications": return applicationsCard(card.applications);
    case "jobs": return h("div", { class: "grid two top" }, card.jobs.map(jobCard));
    case "application_lookup": return applicationLookup(card.ref);
    case "letter": return letterCard();
    case "onboarding": return onboardingCard(card.tasks);
    default: return null;
  }
}

function meters(balances) {
  return h("div", { class: "meters" }, balances.map((b) => {
    const pct = (n) => `${b.entitled ? (n / b.entitled) * 100 : 0}%`;
    return h("div", { class: "meter" },
      h("div", { class: "meter-top" }, h("span", { class: "muted small" }, `${b.label} leave`),
        h("span", {}, h("strong", {}, String(b.available)), h("span", { class: "muted small" }, ` / ${b.entitled}`))),
      h("div", { class: "meter-bar", role: "img",
        "aria-label": `${b.label}: ${b.used} used, ${b.pending} pending, ${b.available} available of ${b.entitled}` },
        h("span", { class: "used", style: `width:${pct(b.used)}` }), h("span", { class: "pending", style: `width:${pct(b.pending)}` })),
      h("span", { class: "small muted" }, `${b.used} used${b.pending ? ` · ${b.pending} pending` : ""}`));
  }));
}

function leaveRequestsList(requests, { cancellable = false, onChange } = {}) {
  if (!requests.length) return h("p", { class: "muted small" }, "No leave requests yet.");
  return h("ul", { class: "list" }, requests.map((r) => h("li", {},
    icon("calendar"),
    h("div", { class: "grow" },
      h("div", { class: "title" }, `${r.leave_type[0].toUpperCase() + r.leave_type.slice(1)} · ${r.days} day${r.days > 1 ? "s" : ""}`),
      h("div", { class: "small muted" }, fmtRange(r.start_date, r.end_date), r.reason ? ` · ${r.reason}` : "",
        r.decision_note ? ` · HR: ${r.decision_note}` : "")),
    pill(r.status),
    cancellable && r.status === "pending" ? h("button", { type: "button", class: "btn sm ghost danger",
      onclick: async () => {
        try { await api(`/api/me/leave/${r.id}/cancel`, { method: "POST" }); toast("Request cancelled"); onChange && onChange(); }
        catch (err) { toast(err.message); }
      } }, "Cancel") : null)));
}

function leaveBalanceCard(data) {
  const wrap = h("div", { class: "card" },
    h("div", { class: "card-head" }, h("h3", {}, `Your leave in ${data.year}`),
      h("button", { type: "button", class: "btn sm primary", onclick: () => wrap.after(leaveForm()) }, icon("plus"), "Apply")),
    meters(data.balances));
  const recent = data.requests.slice(0, 3);
  if (recent.length) wrap.append(h("div", { style: "margin-top:14px" }, leaveRequestsList(recent)));
  return wrap;
}

function leaveForm({ onDone, prefill = {} } = {}) {
  const type = h("select", { class: "input", name: "leave_type" },
    [["annual", "Annual"], ["sick", "Sick"], ["casual", "Casual"], ["paternity", "Paternity"],
      ["maternity", "Maternity"], ["bereavement", "Bereavement"]].map(([v, l]) =>
      h("option", { value: v, selected: v === prefill.leave_type ? true : null }, l)));
  const start = h("input", { class: "input", type: "date", name: "start", required: true, value: prefill.start_date || weekdayFrom(14) });
  const end = h("input", { class: "input", type: "date", name: "end", required: true, value: prefill.end_date || prefill.start_date || weekdayFrom(14) });
  const reason = h("input", { class: "input", name: "reason", maxlength: "300", placeholder: "Optional" });
  const status = h("div", { "aria-live": "polite" });
  const submit = h("button", { type: "submit", class: "btn primary" }, "Send request");
  const form = h("form", { class: "card" },
    h("h3", {}, "Request leave"),
    h("div", { class: "form-grid" },
      h("label", { class: "field full" }, "Type", type),
      h("label", { class: "field" }, "From", start),
      h("label", { class: "field" }, "To", end),
      h("label", { class: "field full" }, "Reason", reason),
      h("div", { class: "full" }, status)),
    h("div", { class: "form-actions" }, submit));

  const payload = () => ({ leave_type: type.value, start_date: start.value, end_date: end.value, reason: reason.value });
  let timer = null;
  const check = () => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      if (!start.value || !end.value) return;
      try {
        const r = await api("/api/me/leave/check", { method: "POST", body: payload() });
        const parts = [];
        if (r.errors.length) parts.push(h("div", { class: "notice danger" }, icon("alert"), h("ul", {}, r.errors.map((e) => h("li", {}, e)))));
        if (r.warnings.length) parts.push(h("div", { class: "notice warn" }, icon("alert"), h("ul", {}, r.warnings.map((e) => h("li", {}, e)))));
        if (!r.errors.length) parts.push(h("div", { class: "notice ok" }, icon("check"),
          h("div", {}, `${r.days} day${r.days === 1 ? "" : "s"}. This request meets the leave policy.`)));
        status.replaceChildren(...parts);
        submit.disabled = r.errors.length > 0;
      } catch (err) { status.replaceChildren(errorNotice(err)); }
    }, 250);
  };
  [type, start, end].forEach((el) => el.addEventListener("change", check));
  check();

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    submit.disabled = true;
    try {
      const r = await api("/api/me/leave", { method: "POST", body: payload() });
      form.replaceChildren(h("div", { class: "notice ok" }, icon("check"),
        h("div", {}, h("strong", {}, "Request sent. "),
          `${r.days} day${r.days === 1 ? "" : "s"} of ${type.value} leave, ${fmtRange(start.value, end.value)}. `,
          "Your manager reviews requests within 48 hours.")));
      onDone && onDone();
    } catch (err) { status.replaceChildren(errorNotice(err)); submit.disabled = false; }
  });
  return form;
}

const money = (n) => `$${Number(n).toLocaleString()}`;

function payslipCard(slip) {
  const rows = (items) => items.map((x) => h("tr", {}, h("td", {}, x.label), h("td", { style: "text-align:right" }, money(x.amount))));
  const changes = (slip.changes || []).map((c) => {
    const up = c.delta > 0;
    const what = c.kind === "earnings"
      ? (up ? "more paid" : "less paid")
      : (up ? "more deducted" : "less deducted");
    const note = c.new ? " (new this month)" : c.removed ? " (not this month)" : "";
    return h("li", {}, h("strong", {}, `${c.label}: `), `${money(Math.abs(c.delta))} ${what}${note}.`);
  });
  return h("div", { class: "card" },
    h("div", { class: "card-head" }, h("div", { style: "display:flex;gap:10px;align-items:center" }, icon("wallet"),
      h("div", {}, h("h3", {}, `Payslip · ${slip.month}`), h("div", { class: "small muted" }, `Paid ${fmtDate(slip.pay_date)} · demo data`))),
      h("div", { style: "text-align:right" }, h("div", { class: "small muted" }, "Net pay"), h("strong", { style: "font-size:20px" }, money(slip.net)))),
    changes.length ? h("div", { class: "notice info-soft", style: "margin-bottom:12px;background:var(--info-soft);color:var(--text)" },
      h("div", {}, h("div", { style: "font-weight:600;margin-bottom:4px" },
        `What changed since ${slip.previous_month} (${slip.net_change >= 0 ? "+" : "−"}${money(Math.abs(slip.net_change))} net)`),
        h("ul", {}, changes))) : null,
    h("div", { class: "grid two top" },
      h("table", { class: "table" }, h("thead", {}, h("tr", {}, h("th", {}, "Earnings"), h("th", { style: "text-align:right" }, money(slip.gross)))),
        h("tbody", {}, rows(slip.earnings))),
      h("table", { class: "table" }, h("thead", {}, h("tr", {}, h("th", {}, "Deductions"), h("th", { style: "text-align:right" }, money(slip.total_deductions)))),
        h("tbody", {}, rows(slip.deductions)))));
}

function sensitiveCard(topic, question) {
  const wrap = h("div", { class: "card sensitive" },
    h("div", { style: "display:flex;gap:10px;align-items:flex-start" }, icon("heart"),
      h("div", {}, h("div", { style: "font-weight:600" }, "Talk to someone in confidence"),
        h("p", { class: "small muted", style: "margin:2px 0 10px" },
          "Only the HR team can see a confidential case. You can also email ethics@nexora.example or call ext. 200."),
        h("button", { type: "button", class: "btn primary", onclick: () =>
          wrap.replaceWith(caseForm({ subject: topic === "crisis" ? "Urgent: I need support" : `Confidential: ${topic}`, category: "Workplace concern" })) },
          icon("headset"), "Start a confidential case"))));
  return wrap;
}

function caseForm({ subject = "", onDone, category = "" } = {}) {
  if (!S.person) {
    return h("div", { class: "notice warn" }, icon("alert"),
      h("div", {}, "Choose a profile to open a tracked case, or contact HR at hr@nexora.example / ext. 200."));
  }
  const subj = h("input", { class: "input", required: true, minlength: "3", maxlength: "150", value: subject.slice(0, 150) });
  const cat = h("select", { class: "input" }, ["General", "Leave", "Payroll", "Benefits", "Policy", "Recruitment",
    "Onboarding", "Workplace concern"].map((c) => h("option", { selected: c === category ? true : null }, c)));
  const msg = h("textarea", { class: "input", required: true, minlength: "3", maxlength: "3000",
    placeholder: "Describe what you need. Our conversation will be attached." });
  const status = h("div");
  const submit = h("button", { type: "submit", class: "btn primary" }, "Send to HR");
  const form = h("form", { class: "card case-form" },
    h("h3", {}, "Talk to HR"),
    h("div", { class: "form-grid" },
      h("label", { class: "field" }, "Subject", subj),
      h("label", { class: "field" }, "Category", cat),
      h("label", { class: "field full" }, "Message", msg),
      h("div", { class: "full" }, status)),
    h("div", { class: "form-actions" }, submit));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    submit.disabled = true;
    try {
      const c = await api("/api/cases", { method: "POST", body: {
        subject: subj.value, message: msg.value || subj.value, category: cat.value, session_id: S.session, source: "chat" } });
      form.replaceChildren(h("div", { class: "notice ok" }, icon("check"),
        h("div", {}, h("strong", {}, `Case ${c.ref} created. `), "HR usually replies within 1 working day. ",
          h("a", { href: "#cases" }, "Track it in My cases"))));
      onDone && onDone(c);
    } catch (err) { status.replaceChildren(errorNotice(err)); submit.disabled = false; }
  });
  setTimeout(() => (subject ? msg : subj).focus(), 0);
  return form;
}

function escalateCard(question) {
  const wrap = h("div", { class: "card inline-card" },
    h("div", { class: "grow" }, h("div", { style: "font-weight:600" }, "Ask a person in HR"),
      h("div", { class: "small muted" }, "Your question and this conversation go with the case.")),
    h("button", { type: "button", class: "btn primary", onclick: () => wrap.replaceWith(caseForm({ subject: question })) },
      icon("headset"), "Talk to HR"));
  return wrap;
}

function casesCard(cases) {
  return h("div", { class: "card" }, h("ul", { class: "list" }, cases.map((c) => h("li", {},
    h("div", { class: "grow" }, h("div", { class: "title" }, `${c.ref} · ${c.subject}`),
      h("div", { class: "small muted" }, `Updated ${fmtDate(c.updated_at)}`)),
    pill(c.status),
    h("button", { type: "button", class: "btn sm", onclick: () => openCase(c.id, false) }, "Open")))));
}

async function jobsById() {
  if (!S.jobs) S.jobs = await api("/api/jobs");
  return Object.fromEntries(S.jobs.map((j) => [j.id, j]));
}

function applicationView(a, jobs) {
  const job = jobs[a.job_id];
  return h("div", { class: "card" },
    h("div", { class: "card-head" },
      h("div", {}, h("h3", {}, job ? job.title : a.job_id), h("div", { class: "small muted" }, `${a.ref} · applied ${fmtDate(a.created_at)}`)),
      pill(a.status)),
    h("ol", { class: "stepper", "aria-label": `Stage ${a.stage + 1} of ${a.stages.length}: ${a.stage_name}` },
      a.stages.map((s, i) => h("li", { class: i < a.stage ? "done" : i === a.stage ? "current" : "" }, s))),
    a.note ? h("p", { class: "small muted", style: "margin:12px 0 0" }, a.note) : null);
}

function applicationsCard(apps) {
  const wrap = h("div", { class: "grid" });
  jobsById().then((jobs) => wrap.replaceChildren(...apps.map((a) => applicationView(a, jobs))));
  return wrap;
}

function applicationLookup(ref = "") {
  const refIn = h("input", { class: "input", placeholder: "APP-1042", value: ref, required: true });
  const email = h("input", { class: "input", type: "email", placeholder: "you@example.com", required: true });
  const out = h("div");
  const form = h("form", { class: "card" }, h("h3", {}, "Find your application"),
    h("div", { class: "form-grid" }, h("label", { class: "field" }, "Reference", refIn), h("label", { class: "field" }, "Email", email)),
    h("div", { class: "form-actions" }, h("button", { type: "submit", class: "btn primary" }, "Check status")), out);
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const a = await api(`/api/applications/${encodeURIComponent(refIn.value.trim())}?email=${encodeURIComponent(email.value.trim())}`);
      out.replaceChildren(h("div", { style: "margin-top:12px" }, applicationView(a, await jobsById())));
    } catch (err) { out.replaceChildren(h("div", { style: "margin-top:12px" }, errorNotice(err))); }
  });
  return form;
}

function letterCard() {
  return h("div", { class: "card" }, h("div", { class: "card-head" },
    h("div", { style: "display:flex;gap:10px;align-items:center" }, icon("file"),
      h("div", {}, h("div", { class: "title", style: "font-weight:600" }, "Employment verification letter"),
        h("div", { class: "small muted" }, "Role, department and joining date. No salary."))),
    h("a", { class: "btn primary sm", href: `/letter?persona=${encodeURIComponent(S.persona)}`, target: "_blank", rel: "noopener" }, "Open")));
}

function onboardingCard(tasks, { onChange } = {}) {
  const done = () => tasks.filter((t) => t.done).length;
  const bar = h("span", { style: `width:${(done() / tasks.length) * 100}%` });
  const label = h("span", { class: "small muted" }, `${done()} of ${tasks.length} done`);
  const items = tasks.map((t) => {
    const box = h("input", { type: "checkbox", checked: t.done ? true : null });
    const row = h("label", { class: `check${t.done ? " done" : ""}` }, box,
      h("div", {}, h("div", { class: "t" }, t.title), h("div", { class: "small muted" }, `${t.detail} · due ${fmtDate(t.due_date)}`)));
    box.addEventListener("change", async () => {
      try {
        await api(`/api/me/onboarding/${t.id}`, { method: "POST", body: { done: box.checked } });
        t.done = box.checked ? 1 : 0;
        row.classList.toggle("done", box.checked);
        bar.style.width = `${(done() / tasks.length) * 100}%`;
        label.textContent = `${done()} of ${tasks.length} done`;
        onChange && onChange();
      } catch (err) { box.checked = !box.checked; toast(err.message); }
    });
    return row;
  });
  return h("div", { class: "card" }, h("div", { class: "card-head" }, h("h3", {}, "Onboarding checklist"), label),
    h("div", { class: "progress", style: "margin-bottom:8px" }, bar), items);
}

// ---------------------------------------------------------------- My HR
async function renderMyHR() {
  const view = $("#view-myhr");
  const p = S.person;
  const page = h("div", { class: "page" }, h("div", { class: "page-head" },
    h("div", {}, h("h1", {}, "My HR"), h("p", {}, "Your demo profile and requests"))));
  view.replaceChildren(page);
  if (!p) return;
  const profile = h("div", { class: "card" }, h("div", { style: "display:flex;gap:14px;align-items:center" },
    h("span", { class: "persona-av", style: "width:48px;height:48px;font-size:17px" }, initials(p.name)),
    h("div", {}, h("div", { style: "font-weight:700;font-size:17px" }, p.name),
      h("div", { class: "muted" }, [p.title, p.department].filter(Boolean).join(" · ") || ROLE_LABEL[p.role]))),
    h("ul", { class: "list", style: "margin-top:12px" },
      p.manager ? h("li", {}, h("span", { class: "grow muted" }, "Manager"), p.manager) : null,
      p.join_date ? h("li", {}, h("span", { class: "grow muted" }, p.role === "new_hire" ? "Start date" : "Joined"), fmtDate(p.join_date)) : null,
      h("li", {}, h("span", { class: "grow muted" }, "Email"), p.email)));

  try {
    if (p.role === "employee" || p.role === "hr") {
      const [data, pay] = await Promise.all([api("/api/me/leave"), api("/api/me/payslips")]);
      const reload = () => renderMyHR();
      page.append(h("div", { class: "grid two top" },
        h("div", { class: "grid" }, profile, letterCard()),
        h("div", { class: "card" }, h("h2", {}, `Leave balance ${data.year}`), meters(data.balances))),
        h("div", { class: "grid two top", style: "margin-top:16px" },
          leaveForm({ onDone: () => setTimeout(reload, 1200) }),
          h("div", { class: "card" }, h("h2", {}, "Requests"), leaveRequestsList(data.requests, { cancellable: true, onChange: reload }))),
        pay.explained ? h("div", { style: "margin-top:16px" }, payslipCard(pay.explained)) : null);
    } else if (p.role === "new_hire") {
      const tasks = await api("/api/me/onboarding");
      page.append(h("div", { class: "grid two top" }, profile, onboardingCard(tasks)));
    } else if (p.role === "applicant") {
      const apps = await api("/api/me/applications");
      const jobs = await jobsById();
      page.append(h("div", { class: "grid two top" }, profile,
        h("div", { class: "grid" }, apps.length ? apps.map((a) => applicationView(a, jobs))
          : h("div", { class: "card empty" }, "No applications yet. ", h("a", { href: "#jobs" }, "See open positions")))));
    }
  } catch (err) { page.append(errorNotice(err)); }
}

// ---------------------------------------------------------------- Jobs
async function renderJobs() {
  const view = $("#view-jobs");
  const page = h("div", { class: "page" }, h("div", { class: "page-head" },
    h("div", {}, h("h1", {}, "Open positions"), h("p", {}, "Apply directly. You'll get a reference to track your application."))));
  view.replaceChildren(page);
  try {
    if (!S.jobs) S.jobs = await api("/api/jobs");
    page.append(h("div", { class: "grid two" }, S.jobs.map(jobCard)));
  } catch (err) { page.append(errorNotice(err)); }
}

function jobCard(job) {
  const card = h("article", { class: "card job" },
    h("h3", {}, job.title),
    h("div", { class: "meta" }, h("span", { class: "pill" }, job.department), h("span", { class: "pill" }, job.location),
      h("span", { class: "pill" }, job.type)),
    h("p", { class: "muted", style: "margin:0;font-size:14px" }, job.description),
    h("ul", {}, job.requirements.slice(0, 3).map((r) => h("li", {}, r))));
  const foot = h("div", { class: "foot" }, h("span", { class: "small muted" }, `Apply by ${fmtDate(job.deadline)}`),
    h("button", { type: "button", class: "btn primary sm", onclick: () => foot.replaceWith(applyForm(job)) }, "Apply"));
  card.append(foot);
  return card;
}

function applyForm(job) {
  const p = S.person && S.person.role === "applicant" ? S.person : null;
  const name = h("input", { class: "input", required: true, minlength: "2", value: p ? p.name : "" });
  const email = h("input", { class: "input", type: "email", required: true, value: p ? p.email : "" });
  const status = h("div");
  const form = h("form", { class: "grid", style: "gap:10px" },
    h("label", { class: "field" }, "Full name", name), h("label", { class: "field" }, "Email", email),
    h("p", { class: "small muted", style: "margin:0" }, "Demo only: no CV upload. Nothing is sent outside this app."),
    status, h("button", { type: "submit", class: "btn primary" }, "Submit application"));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const a = await api("/api/applications", { method: "POST", body: { job_id: job.id, name: name.value, email: email.value } });
      form.replaceWith(h("div", { class: "grid", style: "gap:10px" },
        h("div", { class: "notice ok" }, icon("check"), h("div", {}, h("strong", {}, `Application ${a.ref} received. `),
          "Keep this reference. We review applications within 10 working days.")),
        applicationView(a, await jobsById())));
    } catch (err) { status.replaceChildren(errorNotice(err)); }
  });
  setTimeout(() => (p ? email : name).focus(), 0);
  return form;
}

// ---------------------------------------------------------------- Cases
async function renderCases() {
  const view = $("#view-cases");
  const page = h("div", { class: "page" }, h("div", { class: "page-head" },
    h("div", {}, h("h1", {}, "My cases"), h("p", {}, "Questions you've sent to the HR team")),
    h("button", { type: "button", class: "btn primary", onclick: () => openPanel("New case", caseForm({ onDone: () => renderCases() })) },
      icon("plus"), "New case")));
  view.replaceChildren(page);
  try {
    const cases = await api("/api/me/cases");
    page.append(cases.length ? casesCard(cases) : h("div", { class: "card empty" },
      "No cases yet. When the bot can't help, choose ", h("strong", {}, "Talk to HR"), "."));
  } catch (err) { page.append(errorNotice(err)); }
}

async function openCase(id, asHR) {
  try {
    const list = asHR ? await api("/api/hr/cases") : await api("/api/me/cases");
    const c = list.find((x) => x.id === id);
    if (!c) throw new Error("Case not found.");
    const thread = h("div", { class: "thread" }, c.messages.map((m) => h("div", { class: `m ${m.author}` },
      h("div", { class: "who" }, `${m.author === "hr" ? "HR team" : c.employee_name} · ${fmtDate(m.created_at)}`), m.body)));
    const reply = h("textarea", { class: "input", required: true, placeholder: asHR ? "Reply to the employee…" : "Add a message…" });
    const statusSel = asHR ? h("select", { class: "input" }, ["in_progress", "resolved", "open"].map((s) =>
      h("option", { value: s, selected: s === (c.status === "open" ? "in_progress" : c.status) ? true : null }, s.replace("_", " ")))) : null;
    const form = h("form", { class: "grid", style: "gap:10px;margin-top:16px" }, h("label", { class: "field" }, "Reply", reply),
      statusSel ? h("label", { class: "field" }, "Status", statusSel) : null,
      h("button", { type: "submit", class: "btn primary" }, "Send"));
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const url = asHR ? `/api/hr/cases/${id}/reply` : `/api/me/cases/${id}/reply`;
        await api(url, { method: "POST", body: { message: reply.value, status: statusSel ? statusSel.value : null } });
        toast("Reply sent");
        openCase(id, asHR);
        if (asHR) renderConsole(); else if (currentView() === "cases") renderCases();
      } catch (err) { toast(err.message); }
    });
    const content = h("div", {},
      h("div", { style: "display:flex;gap:8px;align-items:center;margin-bottom:6px" }, pill(c.status), h("span", { class: "small muted" }, c.category)),
      h("h3", { style: "margin:0 0 4px" }, c.subject),
      h("p", { class: "small muted", style: "margin:0 0 14px" }, `${c.employee_name}${c.employee_title ? " · " + c.employee_title : ""} · opened ${fmtDate(c.created_at)}`),
      thread,
      c.transcript.length ? h("details", { style: "margin-top:14px" }, h("summary", { class: "small" }, "Chat transcript attached"),
        h("div", { class: "transcript", style: "margin-top:8px" }, c.transcript.map((t) =>
          h("div", {}, h("p", {}, h("strong", {}, "Q: "), t.user), h("p", {}, h("strong", {}, "A: "), t.bot.slice(0, 400)))))) : null,
      form);
    openPanel(c.ref, content);
  } catch (err) { toast(err.message); }
}

// ---------------------------------------------------------------- HR console
function kpi(label, value, hint) {
  return h("div", { class: "card kpi" }, h("div", { class: "label" }, label), h("div", { class: "value" }, value),
    hint ? h("div", { class: "hint" }, hint) : null);
}

// The chart is drawn at the width of its card (half the page on desktop), so it fills the card
// instead of being scaled and centred, and labels keep their real size.
function chartWidth() {
  const side = innerWidth > 640 ? ($(".sidebar")?.offsetWidth || 244) : 0;
  const page = Math.min(1560, innerWidth - side) - Math.min(96, innerWidth * 0.06);
  const col = innerWidth > 960 ? (page - 16) / 2 : page;
  return Math.max(300, Math.round(col - 42));
}

function trendChart(trend) {
  const W = chartWidth(), H = 260, pad = { l: 26, r: 6, t: 10, b: 22 };
  const max = Math.max(4, ...trend.map((d) => d.questions));
  const bw = (W - pad.l - pad.r) / trend.length;
  const y = (v) => pad.t + (H - pad.t - pad.b) * (1 - v / max);
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.setAttribute("class", "chart");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", `Questions per ${trend[0] && trend[0].bucket_days > 1 ? "week" : "day"}: ` +
    trend.map((d) => `${d.date} ${d.questions} (${d.escalated} escalated)`).join(", "));
  const add = (tag, attrs, text) => {
    const el = document.createElementNS(ns, tag);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
    if (text !== undefined) el.textContent = text;
    svg.append(el);
  };
  [0, Math.round(max / 2), max].forEach((v) => {
    add("line", { x1: pad.l, x2: W - pad.r, y1: y(v), y2: y(v), stroke: "var(--border)" });
    add("text", { x: pad.l - 6, y: y(v) + 3, "text-anchor": "end" }, String(v));
  });
  trend.forEach((d, i) => {
    const x = pad.l + i * bw + bw * 0.18, w = bw * 0.64;
    add("rect", { x, y: y(d.questions), width: w, height: Math.max(0, y(0) - y(d.questions)), rx: 3, fill: "var(--muted)" });
    if (d.escalated) add("rect", { x, y: y(d.escalated), width: w, height: y(0) - y(d.escalated), rx: 3, fill: "var(--accent)" });
    const every = Math.ceil(trend.length / 8);   // at most about eight labels
    if ((trend.length - 1 - i) % every === 0)
      add("text", { x: x + w / 2, y: H - 6, "text-anchor": "middle" }, d.date.slice(8, 10) + "/" + d.date.slice(5, 7));
  });
  return svg;
}

function topicBars(topics) {
  const grouped = {};
  topics.forEach((t) => {
    const key = t.topic.startsWith("action:") ? "self_service" : t.topic;
    grouped[key] = (grouped[key] || 0) + t.count;
  });
  const rows = Object.entries(grouped).sort((a, b) => b[1] - a[1]);
  if (!rows.length) return h("p", { class: "muted small" }, "No questions yet.");
  const max = rows[0][1];
  return h("div", { class: "bars" }, rows.map(([k, v]) => h("div", { class: "bar-row" },
    h("span", {}, topicLabel(k)), h("div", { class: "track" }, h("div", { class: "fill", style: `width:${(v / max) * 100}%` })),
    h("span", { class: "muted", style: "text-align:right" }, String(v)))));
}

const PERIODS = [[14, "2 weeks"], [30, "30 days"], [90, "90 days"], [180, "6 months"]];
async function renderConsole() {
  const view = $("#view-console");
  const days = S.consoleDays || 14;
  const periods = h("div", { class: "segmented", role: "group", "aria-label": "Period" },
    PERIODS.map(([d, label]) => h("button", { type: "button", "aria-pressed": d === days ? "true" : "false",
      onclick: () => { S.consoleDays = d; renderConsole(); } }, label)));
  const page = h("div", { class: "page" }, h("div", { class: "page-head" },
    h("div", {}, h("h1", {}, "HR console"), h("p", {}, "What employees ask, what the bot can't answer, and what needs a person")),
    h("div", { class: "head-actions" }, periods, h("button", { type: "button", class: "btn", onclick: renderConsole }, "Refresh"))));
  view.replaceChildren(page);
  try {
    const [o, cases, leave, kb] = await Promise.all([api(`/api/hr/overview?days=${days}`), api("/api/hr/cases"), api("/api/hr/leave"), api("/api/hr/kb")]);
    page.append(h("div", { class: "grid four" },
      kpi("Self-service rate", o.questions ? `${o.self_service_rate}%` : "–", "Answered without escalation or 👎"),
      kpi("Questions", String(o.questions), `${o.escalation_rate}% not covered by policies`),
      kpi("Open cases", String(o.open_cases), `${o.pending_leave} leave request${o.pending_leave === 1 ? "" : "s"} to approve`),
      kpi("Satisfaction", o.satisfaction === null ? "–" : `${o.satisfaction}%`, `${o.ratings} rating${o.ratings === 1 ? "" : "s"}`)),
      h("div", { class: "grid three", style: "margin-top:16px" },
        kpi("Figure-checked AI answers", o.generated_checked ? `${o.generated_checked - o.generated_unverified}/${o.generated_checked}` : "–",
          o.generated_unverified ? `${o.generated_unverified} with figures not found in the policy` : "Numbers in AI answers are matched to the sources"),
        kpi("Gaps closed by HR", String(o.gaps_closed), `${o.hr_answers} HR answer${o.hr_answers === 1 ? "" : "s"} in the knowledge base`),
        kpi("Confidential topics", String(o.sensitive_conversations), "Conversations offered a confidential hand-off")));

    page.append(h("div", { class: "grid two", style: "margin-top:16px" },
      h("div", { class: "card" }, h("div", { class: "card-head" }, h("h2", {}, days > 31 ? "Questions per week" : "Questions per day"),
        h("div", { class: "legend" }, h("span", {}, h("i", { style: "background:var(--muted)" }), "Answered"),
          h("span", {}, h("i", { style: "background:var(--accent)" }), "Not covered"))), trendChart(o.trend)),
      h("div", { class: "card" }, h("h2", {}, "Top topics"), topicBars(o.topics))));

    page.append(h("div", { class: "card", style: "margin-top:16px" },
      h("div", { class: "card-head" }, h("div", {}, h("h2", {}, "Knowledge gaps"),
        h("p", { class: "small muted", style: "margin:2px 0 0" }, "Questions the policies don't cover and answers rated unhelpful. Add these to the knowledge base.")),
        h("span", { class: "pill" }, String(o.knowledge_gaps.length))),
      o.knowledge_gaps.length ? h("div", { class: "table-wrap" }, h("table", { class: "table" },
        h("thead", {}, h("tr", {}, h("th", {}, "Question"), h("th", {}, "Type"), h("th", {}, "Reason"), h("th", {}, "Date"), h("th", {}, ""))),
        h("tbody", {}, o.knowledge_gaps.map((g) => h("tr", {}, h("td", {}, g.question),
          h("td", {}, pill(g.kind === "Not in policies" ? "pending" : "rejected", g.kind)),
          h("td", { class: "muted" }, g.reason || "–"), h("td", { class: "muted", style: "white-space:nowrap" }, fmtDate(g.created_at)),
          h("td", {}, h("button", { type: "button", class: "btn sm primary", onclick: () => answerGap(g) }, "Answer")))))))
        : h("p", { class: "empty" }, "No gaps yet. Questions the bot can't answer will appear here.")));

    page.append(h("div", { class: "grid two", style: "margin-top:16px" },
      h("div", { class: "card" }, h("div", { class: "card-head" }, h("h2", {}, "Case inbox"), h("span", { class: "pill" }, `${o.open_cases} open`)),
        cases.length ? h("ul", { class: "list" }, cases.slice(0, 12).map((c) => h("li", {},
          h("div", { class: "grow" }, h("div", { class: "title" }, `${c.ref} · ${c.subject}`),
            h("div", { class: "small muted" }, `${c.employee_name} · ${c.source === "chat" ? "from chat" : c.source} · ${fmtDate(c.updated_at)}`)),
          pill(c.status), h("button", { type: "button", class: "btn sm", onclick: () => openCase(c.id, true) }, "Open"))))
          : h("p", { class: "empty" }, "No cases.")),
      h("div", { class: "card" }, h("div", { class: "card-head" }, h("h2", {}, "Leave approvals"), h("span", { class: "pill" }, String(leave.length))),
        leave.length ? h("ul", { class: "list" }, leave.map((r) => h("li", {},
          h("div", { class: "grow" }, h("div", { class: "title" }, `${r.name} · ${r.leave_type}, ${r.days} day${r.days > 1 ? "s" : ""}`),
            h("div", { class: "small muted" }, fmtRange(r.start_date, r.end_date), r.reason ? ` · ${r.reason}` : "")),
          h("button", { type: "button", class: "btn sm", onclick: () => decide(r.id, false) }, "Reject"),
          h("button", { type: "button", class: "btn sm primary", onclick: () => decide(r.id, true) }, "Approve"))))
          : h("p", { class: "empty" }, "Nothing waiting."))));

    page.append(h("div", { class: "card", style: "margin-top:16px" },
      h("div", { class: "card-head" }, h("div", {}, h("h2", {}, "Answers from HR"),
        h("p", { class: "small muted", style: "margin:2px 0 0" }, "Added to the knowledge base immediately and cited as “Answers from HR”.")),
        h("button", { type: "button", class: "btn sm", onclick: () => answerGap({ question: "" }) }, icon("plus"), "Add")),
      kb.length ? h("ul", { class: "list" }, kb.map((e) => h("li", {}, icon("book"),
        h("div", { class: "grow" }, h("div", { class: "title" }, e.question),
          h("div", { class: "small muted" }, `${e.answer.slice(0, 140)}${e.answer.length > 140 ? "…" : ""} · ${e.author}, ${fmtDate(e.created_at)}`)),
        h("button", { type: "button", class: "btn sm ghost danger", onclick: async () => {
          try { await api(`/api/hr/kb/${e.id}`, { method: "DELETE" }); toast("Removed from the knowledge base"); renderConsole(); }
          catch (err) { toast(err.message); }
        } }, "Remove"))))
        : h("p", { class: "empty" }, "None yet. Answer a knowledge gap to teach the bot.")));

    const sus = o.sus;
    page.append(h("div", { class: "card", style: "margin-top:16px" }, h("div", { class: "card-head" },
      h("div", {}, h("h2", {}, "Usability (SUS)"), h("p", { class: "small muted", style: "margin:2px 0 0" },
        sus.count ? `Mean ${sus.mean} (SD ${sus.std}, range ${sus.min}–${sus.max}) from ${sus.count} response${sus.count === 1 ? "" : "s"}. 68 is the usual benchmark.`
          : "No survey responses yet. Share the survey link with test users.")),
      h("a", { class: "btn sm", href: "/survey", target: "_blank", rel: "noopener" }, "Open survey"))));
  } catch (err) { page.append(errorNotice(err)); }
}

function answerGap(gap) {
  const q = h("input", { class: "input", required: true, minlength: "5", maxlength: "300", value: gap.question || "" });
  const a = h("textarea", { class: "input", required: true, minlength: "10", maxlength: "3000", style: "min-height:140px",
    placeholder: "Write the official answer. Include exact numbers, contacts and steps." });
  const topic = h("select", { class: "input" }, Object.entries(TOPIC_LABEL).filter(([k]) => !["out_of_scope", "self_service"].includes(k))
    .map(([k, v]) => h("option", { value: k, selected: k === gap.topic ? true : null }, v)));
  const status = h("div");
  const form = h("form", { class: "grid", style: "gap:12px" },
    h("p", { class: "small muted", style: "margin:0" }, "The bot will use this answer for this and similar questions, with “Answers from HR” as the source."),
    h("label", { class: "field" }, "Question", q), h("label", { class: "field" }, "Answer", a), h("label", { class: "field" }, "Topic", topic),
    status, h("button", { type: "submit", class: "btn primary" }, "Add to knowledge base"));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api("/api/hr/kb", { method: "POST", body: { question: q.value, answer: a.value, topic: topic.value,
        conversation_id: gap.conversation_id || null } });
      closePanel();
      toast("Added. The bot can answer this now.");
      renderConsole();
    } catch (err) { status.replaceChildren(errorNotice(err)); }
  });
  openPanel(gap.question ? "Answer a knowledge gap" : "Add an HR answer", form);
  setTimeout(() => (gap.question ? a : q).focus(), 50);
}

async function decide(id, approve) {
  try {
    await api(`/api/hr/leave/${id}`, { method: "POST", body: { approve, note: approve ? "" : "Please discuss dates with your manager." } });
    toast(approve ? "Leave approved" : "Leave rejected");
    renderConsole();
  } catch (err) { toast(err.message); }
}

// ---------------------------------------------------------------- composer & wiring
function autosize() {
  const ta = $("#input");
  ta.style.height = "auto";
  ta.style.height = Math.min(ta.scrollHeight, 160) + "px";
  updateSend();
}
function updateSend() { $("#send").disabled = S.busy || !$("#input").value.trim(); }

function setTheme(t) {
  document.documentElement.dataset.theme = t;
  store("hrassist-theme", t);
  $("#theme-btn").replaceChildren(icon(t === "dark" ? "sun" : "moon"), h("span", { class: "lbl" }, t === "dark" ? "Light theme" : "Dark theme"));
  $("#theme-btn").setAttribute("aria-label", t === "dark" ? "Switch to light theme" : "Switch to dark theme");
}

async function init() {
  $("#new-chat").append(icon("plus"), h("span", { class: "lbl" }, "New chat"));
  const collapse = (on) => {
    $("#app").classList.toggle("collapsed", on);
    $("#collapse-btn").setAttribute("aria-expanded", String(!on));
    $("#collapse-btn").setAttribute("aria-label", on ? "Expand sidebar" : "Collapse sidebar");
    store("hrassist-collapsed", on ? "1" : "0");
  };
  $("#collapse-btn").append(icon("panel"));
  $("#collapse-btn").addEventListener("click", () => collapse(!$("#app").classList.contains("collapsed")));
  collapse(store("hrassist-collapsed") === "1");
  $("#topbar-new").append(icon("plus"));
  $("#menu-btn").append(icon("menu"));
  $("#panel-close").append(icon("x"));
  $("#send").append(icon("send"));
  $("#survey-link").append(icon("survey"), h("span", { class: "lbl" }, "Usability survey"));
  $("#survey-link").title = "Usability survey";
  setTheme(document.documentElement.dataset.theme || "dark");

  $("#new-chat").addEventListener("click", resetChat);
  $("#topbar-new").addEventListener("click", resetChat);
  $("#menu-btn").addEventListener("click", () => toggleSidebar(!$("#sidebar").classList.contains("open")));
  $("#panel-close").addEventListener("click", closePanel);
  $("#backdrop").addEventListener("click", () => { closePanel(); toggleSidebar(false); });
  $("#theme-btn").addEventListener("click", () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));
  $("#persona-btn").addEventListener("click", (e) => { e.stopPropagation(); togglePersonaMenu(); });
  document.addEventListener("click", (e) => { if (!e.target.closest("#persona-menu")) togglePersonaMenu(false); });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { togglePersonaMenu(false); closePanel(); toggleSidebar(false); }
  });
  $("#input").addEventListener("input", autosize);
  $("#input").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); send($("#input").value); }
  });
  $("#composer").addEventListener("submit", (e) => { e.preventDefault(); send($("#input").value); });
  window.addEventListener("hashchange", showView);
  $("#history-more").addEventListener("click", () => loadHistory(false));

  try {
    S.personas = await api("/api/personas");
    if (S.persona && !S.personas.some((p) => p.id === S.persona)) S.persona = "E001";
    await loadMe();
  } catch (err) {
    $("#welcome").replaceChildren(errorNotice(new Error("Can't reach the HRAssist server. Is it running?")));
  }
  showView();
  setInterval(refreshNotifications, 30000);
}

init();
