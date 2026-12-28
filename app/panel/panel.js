'use strict';
const $ = i => document.getElementById(i), token = location.hash.slice(1), cards = new Map();
const TEXT = {
  en: { pause: 'Pause everything', addTitle: 'Websites', add: 'Add a website', module: 'What this PC will do', name: 'Name (optional)', url: 'Website address', key: 'Key (the website gives it to you)',
    connect: 'Connect', recent: 'Recent jobs', today: 'Today', month: 'Last 30 days', total: 'Total', failed: 'Failed', none: 'No jobs yet.', fail: 'failed. ', remove: 'Remove', sure: 'Remove this website from the app?',
    enable: 'Enable ', version: 'Version ', gone: 'Lendpaw was closed or restarted. Open the panel again from the icon next to the clock.' },
  es: { pause: 'Pausar todo', addTitle: 'Páginas', add: 'Agregar una página', module: 'Qué va a hacer esta PC', name: 'Nombre (opcional)', url: 'Dirección de la página', key: 'Clave (te la da la página)',
    connect: 'Conectar', recent: 'Últimos trabajos', today: 'Hoy', month: 'Últimos 30 días', total: 'Total', failed: 'Fallaron', none: 'Todavía no hizo ninguno.', fail: 'falló. ', remove: 'Quitar', sure: '¿Quitar esta página de la app?',
    enable: 'Activar ', version: 'Versión ', gone: 'Lendpaw se cerró o se reinició. Abrí el panel de nuevo desde el ícono al lado del reloj.' }
};
let T = null, modules = [];
function el(t, c, x) { const e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; }
async function call(path, body) {
  const r = await fetch('/api/' + path, { method: body ? 'POST' : 'GET', headers: { 'X-Token': token }, body: body && JSON.stringify(body) });
  const d = await r.json();
  if (!r.ok) throw Object.assign(new Error(d.error || 'error ' + r.status), { answered: r.status !== 403 });
  draw(d);
}
const lost = e => { $('error').textContent = e.answered ? e.message : (T || TEXT.en).gone; };
const send = (p, b) => call(p, b).catch(lost);
function card(c) {
  const box = el('section', 't'), top = el('div', 'top'), l = el('label', 'sw'), i = el('input'), a = el('a', '', c.url.replace('https://', '')), p = el('p'), n = el('div', 'n'), s = el('p', 's'), q = el('button', 'q', T.remove);
  i.type = 'checkbox'; i.setAttribute('aria-label', T.enable + c.name); i.onchange = () => send('enable', { id: c.id, value: i.checked });
  a.href = c.url; a.target = '_blank'; a.rel = 'noreferrer';
  q.type = 'button'; q.onclick = () => { if (confirm(T.sure)) send('remove', { id: c.id }); };
  l.append(i); top.append(el('h2', '', c.name), l); p.append(a);
  const nums = ['today', 'month', 'total', 'failed'].map(k => { const d = el('div'), b = el('b'); d.append(b, el('span', '', T[k])); n.append(d); return b; });
  const foot = el('div', 'top'); foot.append(el('p', 'm', c.module), q);
  box.append(top, s, p, foot, n); $('list').append(box);
  return { box, i, s, nums };
}
function about() { $('about').textContent = (modules.find(m => m.id === $('module').value) || {}).description || ''; }
function draw(d) {
  if (!T) {
    T = TEXT[d.spanish ? 'es' : 'en']; document.documentElement.lang = d.spanish ? 'es' : 'en';
    document.querySelectorAll('[data-t]').forEach(e => { e.textContent = T[e.dataset.t]; });
    modules = d.modules; $('module').replaceChildren(...modules.map(m => new Option(m.title, m.id))); about();
  }
  $('error').textContent = ''; $('paused').checked = d.paused; $('version').textContent = T.version + d.version;
  const names = {};
  for (const c of d.connections) {
    names[c.id] = c.name;
    if (!cards.has(c.id)) cards.set(c.id, card(c));
    const k = cards.get(c.id);
    k.i.checked = c.enabled; k.s.textContent = c.status; k.s.className = 's ' + c.color;
    c.usage.forEach((v, j) => { k.nums[j].textContent = v; });
  }
  for (const [id, k] of cards) if (!(id in names)) { k.box.remove(); cards.delete(id); }
  $('recent').replaceChildren(...d.recent.map(u => {
    const li = el('li');
    li.append(el('span', '', (names[u.connection] ? names[u.connection] + ': ' : '') + (u.ok ? '' : T.fail) + u.detail),
      el('span', '', new Date(u.at * 1000).toLocaleString([], { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })));
    return li;
  }));
  if (!d.recent.length) $('recent').append(el('li', '', T.none));
}
$('paused').onchange = () => send('pause', { value: $('paused').checked });
$('module').onchange = about;
$('show-add').onclick = () => { $('add').hidden = !$('add').hidden; };
$('add').onsubmit = e => {
  e.preventDefault(); $('add-error').textContent = '';
  call('add', { module: $('module').value, name: $('name').value, url: $('url').value, key: $('key').value })
    .then(() => { $('add').reset(); about(); $('add').hidden = true; }).catch(x => { $('add-error').textContent = x.message; });
};
const look = () => { if (!document.hidden) call('status').catch(lost); };
look(); setInterval(look, 2000);
