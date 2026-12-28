"use strict";
const token = location.hash.slice(1), $ = id => document.getElementById(id), main = $("main"), dialog = $("dialog");
let S = null, view = history.state || {page: "list"}, draw = null, sort = {key: "", dir: 1};
const t = (en, es) => S && S.language === "es" ? es : en, lang = () => t("en", "es-AR");

// ---- small helpers: text always goes in as text, never as HTML ----
function el(tag, props = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) k in e ? e[k] = v : e.setAttribute(k, v);
  e.append(...kids.filter(k => k != null)); return e;
}
const put = (e, text) => { if (e.textContent !== String(text)) e.textContent = text; };
const has = (e, p, v) => { if (e[p] !== v) e[p] = v; };
async function api(path, body, raw) {
  const r = await fetch("/api/" + path, body === undefined ? {headers: {"X-Token": token}} :
    {method: "POST", headers: {"X-Token": token}, body: raw ? body : JSON.stringify(body)});
  const d = await r.json();
  if (!r.ok) throw Error(d.error || (r.status === 403 ? t("Open Lendpaw again from its icon next to the clock.", "Abrí Lendpaw de nuevo desde su ícono al lado del reloj.") : "Error " + r.status));
  return d;
}
let noticeTimer;
function notice(text, stay) {
  $("notice").textContent = text; $("notice").hidden = !text; clearTimeout(noticeTimer);
  if (!stay) noticeTimer = setTimeout(() => $("notice").hidden = true, 7000);
}
const act = async f => { try { await f(); await refresh(); } catch (e) { notice(e.message); } };
const num = n => Number(n).toLocaleString(lang());
const bytes = n => { let i = 0; while (n >= 1024 && i < 3) { n /= 1024; i++; } return n.toLocaleString(lang(), {maximumFractionDigits: i ? 1 : 0}) + " " + ["B", "KB", "MB", "GB"][i]; };
function span(s) {
  s = Math.max(0, Math.floor(s));
  if (s < 60) return s + " s";
  if (s < 3600) return Math.floor(s / 60) + " min";
  if (s < 86400) return Math.floor(s / 3600) + " h " + Math.floor(s % 3600 / 60) + " min";
  return Math.floor(s / 86400) + " d " + Math.floor(s % 86400 / 3600) + " h";
}
const ago = at => at ? (S.now - at < 60 ? t("just now", "recién") : t(span(S.now - at) + " ago", "hace " + span(S.now - at))) : "—";
const since = at => at ? span(S.now - at) : "—";
const when = at => at ? new Date(at * 1000).toLocaleString(lang(), {dateStyle: "medium", timeStyle: "short"}) : "—";
const host = u => { try { return new URL(u).host; } catch { return u; } };
const link = (url, text) => /^https?:\/\//.test(url) ? el("a", {href: url, target: "_blank", rel: "noopener noreferrer", onclick: e => e.stopPropagation()}, text || url) : el("span", {}, text || url);
const state = () => el("span", {className: "state"}, el("i"), el("span"));
function putState(e, c) { has(e, "className", "state " + c.color); put(e.lastChild, c.status); }
const toggle = c => el("input", {type: "checkbox", className: "switch", title: t("On / off", "Prender / apagar"), "aria-label": c.name, onclick: e => e.stopPropagation(),
  onchange: e => act(() => api("enable", {id: c.id, value: e.target.checked}))});

function go(page, id, replace) {
  view = {page, id}; history[replace ? "replaceState" : "pushState"](view, ""); show();
}
window.onpopstate = e => { view = e.state || {page: "list"}; show(); };
function show() {
  main.replaceChildren(); draw = null; scrollTo(0, 0);
  for (const [id, on] of [["tab-list", view.page !== "ext"], ["tab-ext", view.page === "ext"]]) on ? $(id).setAttribute("aria-current", "page") : $(id).removeAttribute("aria-current");
  ({list: listPage, ext: extPage, one: onePage}[view.page] || listPage)();
}

// ---- list of connections, like the details view of a file explorer ----
function listPage() {
  const cols = [["name", t("Name", "Nombre"), c => c.name.toLowerCase()], ["status", t("Status", "Estado"), c => c.status], ["url", t("Website", "Página"), c => host(c.url)], ["ip", "IP", c => c.ip],
    ["ext", t("Extension", "Extensión"), c => c.extension], ["since", t("Connected for", "Conectada hace"), c => c.since ? S.now - c.since : -1, 1], ["today", t("Uses today", "Usos hoy"), c => c.usage.today, 1],
    ["total", t("Total uses", "Usos totales"), c => c.usage.total, 1], ["last", t("Last used", "Último uso"), c => c.usage.last || 0, 1]];
  const heads = cols.map(([k, label, , n]) => el("th", {className: n ? "n" : "", scope: "col"}, el("button", {onclick: () => { sort = {key: k, dir: sort.key === k ? -sort.dir : 1}; draw(); }}, label)));
  const body = el("tbody"), rows = new Map(), empty = el("div", {className: "empty"});
  const table = el("table", {}, el("thead", {}, el("tr", {}, ...heads, el("th", {scope: "col"}, el("span", {}, t("On", "Prendida"))))), body);
  main.append(el("div", {className: "bar"}, el("h1", {}, t("Connections", "Conexiones")), el("button", {className: "main", onclick: () => S.extensions.length ? form() : go("ext")}, t("Connect a website", "Conectar una página"))),
    el("div", {className: "box"}, table, empty));
  empty.append(el("img", {src: "/logo.svg", width: 72, height: 72, alt: ""}), el("p", {}, S.extensions.length ? t("No website is connected yet.", "Todavía no hay ninguna página conectada.")
    : t("Start by loading an extension: it is what teaches this PC a job.", "Empezá cargando una extensión: es la que le enseña un trabajo a esta PC.")), S.extensions.length ? null : el("button", {className: "main", onclick: () => go("ext")}, t("Go to extensions", "Ir a extensiones")));
  draw = () => {
    table.hidden = !S.connections.length; empty.hidden = !!S.connections.length;
    cols.forEach(([k, label], i) => { put(heads[i].firstChild, label + (sort.key === k ? sort.dir > 0 ? " ▲" : " ▼" : "")); heads[i].setAttribute("aria-sort", sort.key !== k ? "none" : sort.dir > 0 ? "ascending" : "descending"); });
    const list = [...S.connections], by = cols.find(c => c[0] === sort.key);
    if (by) list.sort((a, b) => { const x = by[2](a), y = by[2](b); return (x < y ? -1 : x > y ? 1 : 0) * sort.dir; });
    for (const [id, r] of rows) if (!list.some(c => c.id === id)) { r.tr.remove(); rows.delete(id); }
    list.forEach((c, i) => {
      let r = rows.get(c.id);
      if (!r) {
        r = {name: el("button", {className: "open", onclick: e => { e.stopPropagation(); go("one", c.id); }}), state: state(), url: el("td"), ip: el("td"), ext: el("td"), since: el("td", {className: "n"}), today: el("td", {className: "n"}),
          total: el("td", {className: "n"}), last: el("td", {className: "n"}), on: toggle(c)};
        r.tr = el("tr", {className: "go", onclick: () => go("one", c.id)}, el("td", {}, r.name), el("td", {}, r.state), r.url, r.ip, r.ext, r.since, r.today, r.total, r.last, el("td", {}, r.on)); rows.set(c.id, r);
      }
      put(r.name, c.name); putState(r.state, c); if (r.url.dataset.u !== c.url) { r.url.dataset.u = c.url; r.url.replaceChildren(link(c.url, host(c.url))); }
      put(r.ip, c.ip || "—"); put(r.ext, c.extension + (c.version ? " " + c.version : "")); put(r.since, since(c.since)); put(r.today, num(c.usage.today)); put(r.total, num(c.usage.total)); put(r.last, ago(c.usage.last)); has(r.on, "checked", c.enabled);
      if (body.children[i] !== r.tr) body.insertBefore(r.tr, body.children[i] || null);
    });
  };
  draw();
}

// ---- one connection ----
async function onePage() {
  const id = view.id, mine = view;
  let c; try { c = await api("connection?" + id); } catch { return view === mine && go("list", undefined, true); }
  if (view !== mine) return;
  const title = el("span"), st = state(), on = toggle(c), dd = {}, tiles = {}, chart = el("div", {className: "chart"}), hist = el("tbody"), job = el("div", {className: "box pad", hidden: true}), bar = el("progress", {max: 1}), jobText = el("span");
  const dl = items => el("dl", {}, ...items.flatMap(([k, label]) => [el("dt", {}, label), dd[k] = el("dd")]));
  const tile = (k, label) => el("div", {className: "tile"}, el("span", {}, label), tiles[k] = el("b"));
  job.append(jobText, bar);
  main.append(
    el("div", {className: "bar"}, el("button", {onclick: () => go("list")}, "← " + t("Connections", "Conexiones")), el("h1", {}, title, on), el("button", {onclick: () => form(c)}, t("Edit", "Editar")),
      el("button", {className: "danger", onclick: () => ask(t("Remove this connection?", "¿Quitar esta conexión?"), t(`"${c.name}" will stop using this PC. Its key and usage history are deleted.`, `"${c.name}" deja de usar esta PC. Se borran su clave y su historial de usos.`),
        t("Remove", "Quitar"), async () => { await api("remove", {id}); go("list", undefined, true); })}, t("Remove", "Quitar"))),
    el("div", {className: "tiles"}, tile("today", t("Uses today", "Usos hoy")), tile("month", t("Last 30 days", "Últimos 30 días")), tile("total", t("Total uses", "Usos totales")), tile("failed", t("Failed", "Fallados")), tile("time", t("Time worked", "Tiempo trabajado"))),
    job,
    el("div", {className: "two"},
      el("section", {className: "box pad"}, el("h2", {}, t("Connection", "Conexión")), dl([["state", t("Status", "Estado")], ["url", t("Website", "Página")], ["ip", "IP"], ["since", t("Connected for", "Conectada hace")], ["contact", t("Last contact", "Último contacto")],
        ["data", t("Data since Lendpaw started", "Datos desde que abrió Lendpaw")], ["added", t("Added", "Agregada")], ["id", "ID"]])),
      el("section", {className: "box pad"}, el("h2", {}, t("Extension", "Extensión")), dl([["ext", t("Name", "Nombre")], ["version", t("Version", "Versión")], ["about", t("What it does", "Qué hace")], ["author", t("Author", "Autor")], ["home", t("Project page", "Página del proyecto")], ["installed", t("Installed", "Instalada")]]))),
    el("section", {className: "box pad"}, el("h2", {}, t("Uses per day, last 30 days", "Usos por día, últimos 30 días")), chart),
    el("p"),
    el("section", {className: "box scroll"}, el("table", {}, el("thead", {}, el("tr", {}, ...[t("When", "Cuándo"), t("Result", "Resultado"), t("Detail", "Detalle"), t("Took", "Tardó")].map((x, i) => el("th", {scope: "col", className: i === 3 ? "n" : ""}, el("span", {}, x))))), hist)));
  dd.state.append(st);
  let drawn = "", past = "";
  const paint = () => {
    const a = c.about || {};
    put(title, c.name); putState(st, c); has(on, "checked", c.enabled);
    for (const k of ["today", "month", "total", "failed"]) put(tiles[k], num(c.usage[k])); put(tiles.time, span(c.usage.seconds));
    if (dd.url.dataset.u !== c.url) { dd.url.dataset.u = c.url; dd.url.replaceChildren(link(c.url)); }
    put(dd.ip, c.ip || "—"); put(dd.since, c.since ? since(c.since) + " (" + t("since ", "desde ") + when(c.since) + ")" : "—"); put(dd.contact, ago(c.contact)); put(dd.data, "↑ " + bytes(c.sent) + "   ↓ " + bytes(c.received)); put(dd.added, when(c.added)); put(dd.id, c.id);
    put(dd.ext, c.extension); put(dd.version, c.version || "—"); put(dd.about, a.description || "—"); put(dd.author, a.author || "—"); put(dd.installed, when(a.installed));
    if (dd.home.dataset.u !== (a.homepage || "")) { dd.home.dataset.u = a.homepage || ""; dd.home.replaceChildren(a.homepage ? link(a.homepage) : "—"); } else if (!dd.home.childNodes.length) dd.home.append("—");
    job.hidden = !c.job_since; put(jobText, t("Working for ", "Trabajando hace ") + since(c.job_since) + (c.activity ? " · " + c.activity : ""));
    if (c.fraction == null) bar.removeAttribute("value"); else bar.value = c.fraction;
    const d = JSON.stringify(c.days), h = JSON.stringify(c.history);
    if (d !== drawn) { drawn = d; bars(chart, c.days); }
    if (h !== past) { past = h; hist.replaceChildren(...(c.history.length ? c.history.map(x => el("tr", {}, el("td", {}, when(x.at)), el("td", {}, x.ok ? "✓ " + t("Done", "Listo") : el("span", {className: "bad"}, "✕ " + t("Failed", "Falló"))), el("td", {className: "wrap"}, x.detail || "—"), el("td", {className: "n"}, x.seconds.toLocaleString(lang(), {maximumFractionDigits: 1}) + " s")))
      : [el("tr", {}, el("td", {className: "soft", colSpan: 4}, t("No uses yet.", "Todavía no se usó.")))])); }
  };
  paint();
  draw = async () => { let n; try { n = await api("connection?" + id); } catch { return; } if (view === mine) { c = n; paint(); } };
}

function bars(box, days) {
  const ns = "http://www.w3.org/2000/svg", W = Math.max(300, box.clientWidth), H = 170, L = 34, B = 146, T = 14, top = Math.max(...days.map(d => d[1]), 1), w = (W - L) / days.length, bw = Math.min(24, w - 2);
  const s = (tag, a, text) => { const e = document.createElementNS(ns, tag); for (const k in a) e.setAttribute(k, a[k]); if (text != null) e.textContent = text; return e; };
  const svg = s("svg", {viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": t("Uses per day", "Usos por día")}), tip = el("div", {className: "tip", hidden: true});
  const date = d => new Date(d + "T12:00").toLocaleDateString(lang(), {day: "numeric", month: "short"});
  for (const v of [...new Set([0, top])]) { const y = B - (B - T) * v / top; svg.append(s("line", {x1: L, x2: W, y1: y, y2: y}), s("text", {x: L - 8, y: y + 4, "text-anchor": "end"}, num(v))); }
  days.forEach(([d, n], i) => {
    const x = L + i * w + (w - bw) / 2, h = (B - T) * n / top, r = Math.min(4, h, bw / 2), g = s("g", {tabindex: n ? 0 : -1, "aria-label": `${date(d)}: ${n}`});
    if (n) g.append(s("path", {class: "mark", d: `M${x} ${B}v${r - h}q0 ${-r} ${r} ${-r}h${bw - 2 * r}q${r} 0 ${r} ${r}v${h - r}z`}));
    g.append(s("rect", {class: "hit", x: L + i * w, y: 0, width: w, height: B}));
    g.onpointerenter = g.onfocus = () => { tip.textContent = `${date(d)}: ${num(n)} ${n === 1 ? t("use", "uso") : t("uses", "usos")}`; tip.style.left = Math.min(Math.max((x + bw / 2) / W * 100, 8), 92) + "%"; tip.hidden = false; };
    g.onpointerleave = g.onblur = () => tip.hidden = true;
    svg.append(g);
    if (i % 7 === 1) svg.append(s("text", {x: x + bw / 2, y: H - 6, "text-anchor": "middle"}, date(d)));
  });
  box.replaceChildren(svg, tip);
}

// ---- extensions ----
function extPage() {
  const file = el("input", {type: "file", accept: ".paw,.zip", hidden: true, onchange: () => { if (file.files[0]) load(file.files[0]); file.value = ""; }}), body = el("tbody"), box = el("div", {className: "box"}), empty = el("p", {className: "soft"}, t("No extensions yet.", "Todavía no hay extensiones."));
  const drop = el("div", {className: "drop"}, t("Drop a .paw file here", "Soltá acá un archivo .paw"));
  drop.ondragover = e => { e.preventDefault(); drop.classList.add("over"); }; drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = e => { e.preventDefault(); drop.classList.remove("over"); if (e.dataTransfer.files[0]) load(e.dataTransfer.files[0]); };
  box.append(el("table", {}, el("thead", {}, el("tr", {}, ...[t("Name", "Nombre"), t("Version", "Versión"), t("What it does", "Qué hace"), t("Author", "Autor"), t("Connections", "Conexiones"), ""].map(x => el("th", {scope: "col"}, el("span", {}, x))))), body));
  main.append(el("div", {className: "bar"}, el("h1", {}, t("Extensions", "Extensiones")), link("https://github.com/Galahad555/lendpaw/blob/main/docs/EXTENSIONS.md", t("How to make one", "Cómo hacer una")),
    el("button", {className: "main", onclick: () => file.click()}, t("Load extension", "Cargar extensión")), file), drop, box, empty);
  let last = "";
  draw = () => {
    const now = JSON.stringify(S.extensions); if (now === last) return; last = now;
    box.hidden = !S.extensions.length; empty.hidden = !!S.extensions.length;
    body.replaceChildren(...S.extensions.map(x => el("tr", {}, el("td", {}, x.homepage ? link(x.homepage, x.name) : x.name), el("td", {}, x.version), el("td", {className: "wrap"}, x.description, x.error ? el("div", {className: "bad"}, t("It does not load: ", "No carga: ") + x.error) : null), el("td", {}, x.author || "—"), el("td", {}, num(x.connections)),
      el("td", {}, el("button", {disabled: !x.loaded, onclick: () => form(null, x.id)}, t("Connect", "Conectar")), " ", el("button", {className: "danger", onclick: () => ask(t("Remove this extension?", "¿Quitar esta extensión?"),
        x.connections ? t("Its connections stay in the list, but stop working until you load it again.", "Sus conexiones quedan en la lista, pero no funcionan hasta que la cargues de nuevo.") : x.name, t("Remove", "Quitar"), () => api("uninstall", {id: x.id}))}, t("Remove", "Quitar"))))));
  };
  draw();
}
async function load(f) {
  notice(t("Checking ", "Revisando ") + f.name + "…", true);
  let r; try { r = await api("stage", f, true); } catch (e) { return notice(f.name + ": " + e.message, true); }
  $("notice").hidden = true;
  const m = r.manifest;
  ask((r.current ? t("Update ", "Actualizar ") : t("Install ", "Instalar ")) + m.name + "?", el("div", {}, el("p", {}, m.description), el("p", {className: "soft"}, (r.current ? `${r.current} → ${m.version}` : t("Version ", "Versión ") + m.version) + (m.author ? " · " + m.author : "")),
    el("p", {}, t("An extension is a program: it can do anything you can do on this PC. Only load it if you trust who made it.", "Una extensión es un programa: puede hacer todo lo que vos podés hacer en esta PC. Cargala solo si confiás en quien la hizo."))), r.current ? t("Update", "Actualizar") : t("Install", "Instalar"), async () => {
    const d = await api("install", {ticket: r.ticket});
    if (d.error) notice(t("Installed, but it does not load: ", "Se instaló, pero no carga: ") + d.error, true);
    else if (d.restart) notice(t("Updated. Close Lendpaw and open it again to finish.", "Actualizada. Cerrá Lendpaw y abrilo de nuevo para terminar."), true);
    else { notice(t("Extension ready.", "Extensión lista.")); if (!r.current) setTimeout(() => form(null, d.id)); }
  });
}

// ---- dialogs ----
function ask(title, content, label, yes, first) {
  const error = el("p", {className: "bad", role: "alert"}), ok = el("button", {type: "submit", className: label === t("Remove", "Quitar") ? "danger" : "main"}, label);
  dialog.replaceChildren(el("form", {onsubmit: async e => {
    e.preventDefault(); ok.disabled = true; error.textContent = "";
    try { await yes(); dialog.close(); await refresh(); } catch (x) { error.textContent = x.message; } finally { ok.disabled = false; }
  }}, el("h2", {}, title), typeof content === "string" ? el("p", {}, content) : content, error, el("div", {className: "end"}, el("button", {type: "button", onclick: () => dialog.close()}, t("Cancel", "Cancelar")), ok)));
  if (!dialog.open) dialog.showModal(); if (first) first.focus();
}
function form(c, ext) {
  const usable = S.extensions.filter(x => x.loaded), pick = el("select", {}, ...usable.map(x => el("option", {value: x.id}, x.name))), name = el("input", {maxLength: 60}), url = el("input", {type: "url", required: true, placeholder: "https://"}),
    key = el("input", {type: "password", autocomplete: "off", required: !c, placeholder: c ? t("Leave empty to keep it", "Vacía: queda la misma") : ""});
  const site = () => { const x = usable.find(x => x.id === pick.value); if (!c && x) { url.value = x.website; name.value = x.name; } };
  if (ext) pick.value = ext; pick.onchange = site; site();
  if (c) { name.value = c.name; url.value = c.url; }
  ask(c ? t("Edit connection", "Editar conexión") : t("Connect a website", "Conectar una página"), el("div", {}, c ? null : el("p", {className: "soft"}, t("So that another website of yours can give work to this PC. The ones already in the list do not need it.", "Para que otra página tuya le pueda dar trabajo a esta PC. Las que ya están en la lista no lo necesitan.")),
    c ? null : el("label", {}, t("What it will do (extension)", "Qué va a hacer (extensión)"), pick), el("label", {}, t("Name", "Nombre"), name), el("label", {}, t("Website address, for example https://tools.example.com", "Dirección de la página, por ejemplo https://toolbox.ejemplo.com"), url),
    el("label", {}, t("Key: the password that website expects from this PC", "Clave: la contraseña que esa página le pide a esta PC"), key)), c ? t("Save", "Guardar") : t("Connect", "Conectar"), async () => { const r = await api("put", {id: c ? c.id : "", module: pick.value, name: name.value, url: url.value, key: key.value}); if (!c) go("one", r.id); }, c ? name : key);
}

// ---- updates ----
function notes(text) {      // the few marks a changelog uses: titles and lists
  const out = []; let list = null;
  for (const line of text.split(/\r?\n/)) {
    const clean = line.replace(/^\s*(#+|[-*])\s+/, "").replace(/\*\*|`/g, "").trim();
    if (!clean) { list = null; continue; }
    if (/^\s*[-*]\s/.test(line)) { if (!list) out.push(list = el("ul")); list.append(el("li", {}, clean)); }
    else { list = null; out.push(el(/^#/.test(line) ? "h3" : "p", {}, clean)); }
  }
  return out;
}
function changes() {
  const all = S.update.versions;
  ask(t("Update to ", "Actualizar a ") + all[0].version + "?", el("div", {}, el("p", {className: "soft"}, t(`You have ${S.version}. Lendpaw closes for a few seconds; connections, extensions and history are kept.`, `Tenés la ${S.version}. Lendpaw se cierra unos segundos; quedan tus conexiones, extensiones e historial.`)),
    el("div", {className: "notes"}, ...all.flatMap(v => [el("h3", {}, v.version + (v.date ? " · " + new Date(v.date + "T12:00").toLocaleDateString(lang(), {dateStyle: "medium"}) : "")), ...notes(v.notes)]))), t("Update now", "Actualizar ahora"), () => api("update", {}));
  const later = dialog.querySelector("button[type=button]");
  later.textContent = t("Remind me tomorrow", "Recordarme mañana"); later.onclick = () => { dialog.close(); act(() => api("later", {})); };
}
let shownUpdate = "";
function paintUpdate() {
  const u = S.update, box = $("update"), key = JSON.stringify([S.language, u.stage, u.quiet, u.error, u.versions.map(v => v.version)]);
  if (key !== shownUpdate) {
    shownUpdate = key; box.hidden = !u.stage && (!u.versions.length || u.quiet);
    if (u.stage) box.replaceChildren(el("span", {}, u.stage + "…"), el("progress", {max: 1}));
    else if (u.versions.length) box.replaceChildren(el("span", {}, (u.error ? u.error + ". " : "") + t(`Lendpaw ${u.versions[0].version} is available.`, `Hay una versión nueva: Lendpaw ${u.versions[0].version}.`)),
      el("button", {onclick: changes}, t("See changes and update", "Ver cambios y actualizar")), el("button", {onclick: () => act(() => api("later", {}))}, t("Remind me tomorrow", "Recordarme mañana")));
  }
  const bar = box.querySelector("progress"); if (bar) u.fraction == null ? bar.removeAttribute("value") : bar.value = u.fraction;
}
async function check() {
  notice(t("Looking for updates…", "Buscando actualizaciones…"), true);
  try {
    const r = await api("check", {}); await refresh();
    if (!r.ok) return notice(S.update.error); $("notice").hidden = true;
    S.update.versions.length ? changes() : notice(t("You have the latest version.", "Tenés la última versión."));
  } catch (e) { notice(e.message); }
}

// ---- refresh ----
async function refresh() {
  let fresh; try { fresh = await api("status"); } catch (e) { return notice(e instanceof TypeError && S && S.update.stage ? t("Installing… this window comes back by itself.", "Instalando… esta ventana vuelve sola.") : e instanceof TypeError ? t("Lendpaw is closed.", "Lendpaw está cerrado.") : e.message, true); }
  if (S && S.version !== fresh.version) { sessionStorage.updated = fresh.version; return location.reload(); }
  const first = !S || S.language !== fresh.language; S = fresh;
  if (first) {
    $("language").value = S.language; $("language").onchange = e => act(() => api("language", {value: e.target.value}));
    $("version").title = t("Look for updates", "Buscar actualizaciones"); $("version").onclick = check;
    if (sessionStorage.updated) { notice(t("Updated to ", "Actualizado a ") + sessionStorage.updated); delete sessionStorage.updated; }
    document.documentElement.lang = t("en", "es"); $("tab-list").textContent = t("Connections", "Conexiones"); $("tab-ext").textContent = t("Extensions", "Extensiones");
    $("tab-list").onclick = () => go("list"); $("tab-ext").onclick = () => go("ext"); $("pause").onclick = () => act(() => api("pause", {value: !S.paused}));
  }
  put($("version"), `${S.version} · ${t("open for", "abierto hace")} ${since(S.started)}`); put($("pause"), S.paused ? t("Resume", "Reanudar") : t("Pause everything", "Pausar todo"));
  paintUpdate();
  if (first) show(); else if (draw) await draw();
}
(async function loop() { if (!document.hidden || !S) await refresh(); setTimeout(loop, 2000); })();
