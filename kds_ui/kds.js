'use strict';
// KDS de barra por destino (bebidas / tapas). Lee el mismo /api/state que el resto de
// pantallas y recoge con /api/pick y /api/pick-ticket (con destino): idempotente,
// con control de versión y deshacer de 120 s, igual que la barra existente.
const DEST = location.pathname.split('/')[2];
const TITLES = {bebidas: '🍺 Barra · Bebidas', tapas: '🥘 Barra · Tapas'};
const OTHER = {bebidas: 'tapas', tapas: 'bebidas'};
const $ = s => document.querySelector(s);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const uuid = () => (crypto.randomUUID ? crypto.randomUUID() : Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2, '0')).join('')).replaceAll('-', '');
const device = localStorage.getItem('kds_device') || (() => { const d = 'kds-' + DEST + '-' + uuid().slice(0, 12); localStorage.setItem('kds_device', d); return d; })();

let identity = null, S = null, revision = -1, online = false, firstLoad = true, soundOn = false, audio = null, wakeLock = null;
let pendingAction = JSON.parse(sessionStorage.getItem('kds_pending_' + DEST) || 'null');
let lastAction = JSON.parse(sessionStorage.getItem('kds_last_' + DEST) || 'null');
const known = new Set();
const savePending = () => pendingAction ? sessionStorage.setItem('kds_pending_' + DEST, JSON.stringify(pendingAction)) : sessionStorage.removeItem('kds_pending_' + DEST);
const saveLast = () => lastAction ? sessionStorage.setItem('kds_last_' + DEST, JSON.stringify(lastAction)) : sessionStorage.removeItem('kds_last_' + DEST);

document.title = 'El Guiti · ' + (TITLES[DEST] || 'Barra');
$('#title').textContent = TITLES[DEST] || 'Destino desconocido';

function toast(text) { const t = $('#toast'); t.textContent = text; t.hidden = false; clearTimeout(toast.timer); toast.timer = setTimeout(() => t.hidden = true, 3200); }
async function post(path, body, requestId) {
  const response = await fetch(path, {method: 'POST', cache: 'no-store', headers: {'Content-Type': 'application/json', 'X-CSRF-Token': identity.csrf, 'X-Request-ID': requestId}, body: JSON.stringify(body)});
  return {ok: response.ok, status: response.status, result: await response.json()};
}

// ---------------------------------------------------------------- estado compartido
async function poll(force = false) {
  try {
    const response = await fetch('/api/state', {cache: 'no-store'});
    if (response.status === 401) { identity = null; showLogin(); return; }
    const data = await response.json();
    setOnline(true);
    if (force || data.revision !== revision || !S) { S = data; revision = data.revision; render(); }
    if (pendingAction) send(pendingAction);   // reconexión: reintenta con el mismo identificador
  } catch (_) { setOnline(false); }
}
function setOnline(value) { online = value; $('#net').classList.toggle('off', !value); $('#net').title = value ? 'Conectado' : 'Sin conexión: reintentando'; }

function render() {
  const lines = S.orders.filter(o => o.station === 'barra' && (o.destination || 'bebidas') === DEST && o.picked == null && o.cancelled == null);
  const ids = [...new Set(lines.map(o => o.command_id))].sort((a, b) => a - b);
  $('#count').textContent = ids.length + (ids.length === 1 ? ' ticket' : ' tickets');
  const fresh = ids.filter(id => !known.has(id));
  if (!firstLoad && fresh.length) alertNew();
  fresh.forEach(id => known.add(id));
  $('#board').innerHTML = ids.map(id => {
    const ls = lines.filter(o => o.command_id === id), first = ls[0];
    const created = Math.min(...ls.map(o => o.created));
    const other = S.orders.filter(o => o.command_id === id && o.station === 'barra' && (o.destination || 'bebidas') === OTHER[DEST]).length;
    const busy = pendingAction && (pendingAction.body.command_id === id || ls.some(o => o.id === pendingAction.body.id));
    return `<article class="ticket ${!firstLoad && fresh.includes(id) ? 'fresh' : ''}" data-created="${created}">
      ${(() => { const T = (S.takeaway || {})[first.table_no]; return T
        ? `<header class="take${T.late ? ' late' : ''}"><div class="tk1"><span class="tkpill">🥡 PARA LLEVAR${T.late ? ' ⚠' : ''}</span><span class="tkcode">${esc(T.code)}</span></div>
           <div class="tk2"><b class="tkname" title="${esc(T.name)}">${esc(T.name)}</b></div>
           <div class="tk3"><span class="tkhour">Recogida ${new Date(T.pickup_at * 1000).toLocaleTimeString('es-ES', {hour: '2-digit', minute: '2-digit'})}</span><div class="meta">Ticket #${id}<span class="age"></span></div></div></header>`
        : `<header><h2>MESA ${esc((S.table_labels || {})[first.table_no] || first.table_no)}</h2><div class="meta">Ticket #${id}<span class="age"></span></div></header>`; })()}
      <ul>${ls.map(o => `<li><button class="line ${busy ? 'busy' : ''}" data-line="${o.id}" ${busy ? 'disabled' : ''} aria-label="Recoger ${esc(o.product)}, cantidad ${o.qty}"><b>${o.qty}</b><span>${esc(o.product)}${o.note ? `<span class="note">💬 ${esc(o.note)}</span>` : ''}</span></button></li>`).join('')}</ul>
      ${other ? `<p class="other">+ ${other} producto(s) en ${OTHER[DEST]}</p>` : ''}
      <button class="done" data-ticket="${id}" ${busy ? 'disabled' : ''}>✓ Listo · recoger ${ls.length > 1 ? 'todo' : ''}</button></article>`;
  }).join('') || `<p class="empty">Sin tickets de ${DEST} pendientes</p>`;
  firstLoad = false;
  document.querySelectorAll('[data-line]').forEach(b => b.onclick = () => {
    const o = lines.find(x => x.id === +b.dataset.line);
    act('pick', '/api/pick', {id: o.id, version: o.version});
  });
  document.querySelectorAll('[data-ticket]').forEach(b => b.onclick = () => {
    const id = +b.dataset.ticket;
    act('ticket', '/api/pick-ticket', {command_id: id, destination: DEST, lines: lines.filter(o => o.command_id === id).map(o => ({id: o.id, version: o.version}))});
  });
  tick();
}

// ---------------------------------------------------------------- acciones
function act(kind, path, body) {
  if (pendingAction) { toast('Esperando la confirmación anterior…'); return; }
  pendingAction = {kind, path, body, id: uuid()}; savePending(); render(); send(pendingAction);
}
let sending = false;
async function send(operation) {
  if (sending || !identity) return;
  sending = true;
  try {
    const r = await post(operation.path, operation.body, operation.id);
    pendingAction = null; savePending();
    if (r.ok) { lastAction = {kind: operation.kind, result: r.result, at: Date.now()}; saveLast(); }
    else toast(r.status === 409 ? 'Ya se recogió en otra pantalla o ha cambiado' : (r.result.error || 'No se pudo recoger'));
    await poll(true);
  } catch (_) {
    setOnline(false); toast('Sin conexión: se reintentará sin duplicar');
  } finally { sending = false; }
}
$('#undo').onclick = async () => {
  if (!lastAction || pendingAction) return;
  const op = lastAction.kind === 'ticket'
    ? {path: '/api/undo-ticket', body: {command_id: lastAction.result.command_id, lines: lastAction.result.lines}}
    : {path: '/api/undo', body: {id: lastAction.result.id, version: lastAction.result.version}};
  try {
    const r = await post(op.path, op.body, uuid());
    toast(r.ok ? 'Recogida deshecha' : (r.result.error || 'No se pudo deshacer'));
    lastAction = null; saveLast(); await poll(true);
  } catch (_) { toast('Sin conexión'); }
};

// ---------------------------------------------------------------- tablet
function tick() {
  const now = Date.now() / 1000;
  $('#clock').textContent = new Date().toLocaleTimeString('es-ES', {hour: '2-digit', minute: '2-digit'});
  document.querySelectorAll('.ticket').forEach(t => {
    const age = Math.max(0, now - Number(t.dataset.created));
    t.querySelector('.age').textContent = Math.floor(age / 60) + ':' + String(Math.floor(age % 60)).padStart(2, '0');
    t.classList.toggle('warn', age >= 300 && age < 600); t.classList.toggle('late', age >= 600);
  });
  $('#undo').disabled = !lastAction || Date.now() - lastAction.at > 115000;
}
function alertNew() {
  if (navigator.vibrate) navigator.vibrate(120);
  if (!soundOn || !audio) return;
  const osc = audio.createOscillator(), gain = audio.createGain();
  osc.frequency.value = 880; gain.gain.value = .15; osc.connect(gain).connect(audio.destination); osc.start(); osc.stop(audio.currentTime + .25);
}
$('#sound').onclick = () => {
  soundOn = !soundOn; if (soundOn && !audio) audio = new (window.AudioContext || window.webkitAudioContext)();
  $('#sound').textContent = soundOn ? '🔔 Aviso' : '🔕 Aviso'; $('#sound').setAttribute('aria-pressed', String(soundOn));
};
$('#full').onclick = () => { if (document.fullscreenElement) document.exitFullscreen(); else document.documentElement.requestFullscreen?.().catch(() => {}); };
async function keepAwake() { try { if ('wakeLock' in navigator && !wakeLock) { wakeLock = await navigator.wakeLock.request('screen'); wakeLock.addEventListener('release', () => wakeLock = null); } } catch (_) {} }
document.addEventListener('pointerdown', keepAwake, {once: true});
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') { keepAwake(); poll(true); } });

// ---------------------------------------------------------------- acceso
function showLogin() {
  $('#board').innerHTML = `<form class="login" id="login"><h2>Tablet de ${esc(DEST)}</h2><label>Usuario <input id="u" autocomplete="username" required></label>
    <label>Contraseña <input id="p" type="password" autocomplete="current-password" required></label><button class="tool">Entrar</button><p id="login-error"></p></form>`;
  $('#login').onsubmit = async e => {
    e.preventDefault();
    const r = await fetch('/api/login', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({username: $('#u').value, password: $('#p').value, device})});
    const result = await r.json();
    if (!r.ok) { $('#login-error').textContent = result.error; return; }
    start();
  };
}
async function start() {
  if (!TITLES[DEST]) { $('#board').innerHTML = '<p class="empty">Destino desconocido. Usa /kds/bebidas o /kds/tapas.</p>'; return; }
  try {
    const r = await fetch('/api/me', {cache: 'no-store'});
    if (!r.ok) { showLogin(); return; }
    identity = await r.json();
    if (!['admin', 'barra'].includes(identity.role)) { $('#board').innerHTML = '<p class="empty">Este usuario no tiene acceso a barra.</p>'; return; }
    await poll(true);
  } catch (_) { setOnline(false); setTimeout(start, 2000); }
}
start();
setInterval(() => { if (identity) poll(); }, 1500);
setInterval(tick, 1000);
