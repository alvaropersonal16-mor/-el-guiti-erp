'use strict';
// TPV de barra El Guiti. Izquierda: ticket, total, teclado y cobros. Centro: familias y
// productos. Derecha: acciones rápidas. Todo pasa por el núcleo común (pos_ui/core.js).
const $ = s => document.querySelector(s);
const {S, esc, money} = POS;
const QUICK_NOTES = ['Sin sal', 'Poco hecho', 'Muy hecho', 'Sin cebolla', 'Para compartir', 'Sin hielo', 'Del tiempo'];
let table = null, detail = null, category = null, buffer = '', selected = null, busy = false, dialogOpen = false, zone = null;

function notice(text, kind = '') { const n = $('#notice'); n.textContent = text; n.className = 'notice ' + kind; n.hidden = false; clearTimeout(notice.t); notice.t = setTimeout(() => n.hidden = true, 3800); }
const err = e => notice(e.message, 'err');
const entered = () => POS.parseCents(buffer);
const qtyFromBuffer = () => /^\d{1,2}$/.test(buffer) && +buffer > 0 ? +buffer : null;

async function selectTable(n) {
  table = n; selected = null; buffer = ''; closeDialog();
  await refreshDetail(); render();
}
async function refreshDetail() { if (!table) { detail = null; return; } try { detail = await POS.detail(table); } catch (e) { if (e.status) err(e); } }  // sin red: se conserva el último detalle

// ---------------------------------------------------------------- render
function render() {
  $('#date').textContent = new Date().toLocaleString('es-ES', {day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit'});
  $('#who').textContent = S.identity ? S.identity.username : '—';
  $('#net').textContent = S.online ? '● en línea' : '● sin conexión'; $('#net').classList.toggle('off', !S.online);
  const t = table ? S.byTable[table] || {} : null;
  $('#tlabel').textContent = table ? POS.label(table) : 'Elige mesa';
  $('#tstate').textContent = table ? (POS.TABLE[t.status] || '') : 'Sin mesa';
  renderTicket(); renderCats(); renderProds(); renderPad();
  const count = table ? POS.draftCount(table) : 0;
  $('#a-send').classList.toggle('has', count > 0);
  $('#a-send').querySelector('span').textContent = table && POS.pendingOrder(table) ? 'Reintentar envío' : count ? `Enviar comanda (${count})` : 'Enviar comanda';
  for (const id of ['print', 'cashall', 'delline', 'addnote', 'a-send', 'a-split', 'a-pay', 'a-close', 'paycash', 'paycard', 'qtykey']) $('#' + id).disabled = !table;
}
function renderTicket() {
  if (!table) { $('#lines').innerHTML = '<p class="empty">Pulsa «Cambiar mesa» para empezar.</p>'; $('#total').textContent = 'Total 0,00 €'; $('#paid-info').textContent = ''; return; }
  const d = POS.draft(table), acc = detail && detail.account;
  let html = '';
  if (d.items.length || POS.pendingOrder(table)) {
    html += `<div class="grp draft">Borrador · sin enviar</div>` + d.items.map((i, k) => `<button class="row draft ${selected && selected.kind === 'draft' && selected.index === k ? 'sel' : ''}" data-draft="${k}">
      <span>${i.qty}</span><span>${esc(i.name)}<small>${i.note ? `<span class="note">💬 ${esc(i.note)}</span> · ` : ''}${(i.supplements || []).map(id => esc((S.supplements.find(s => s.id === id) || {}).name || id)).join(', ')}${(i.supplements || []).length ? ' · ' : ''}${POS.where(i)}</small></span>
      <span class="n">${money(POS.unit(i))}</span><span class="n">${money(i.qty * POS.unit(i))}</span></button>`).join('');
  }
  for (const c of (detail ? detail.commands : []).slice().reverse()) {
    html += `<div class="grp">Comanda #${c.id} · ${POS.time(c.created)}</div>` + c.lines.map(l => `<button class="row ${l.status === 'cancelled' ? 'cancelled' : ''} ${selected && selected.kind === 'line' && selected.id === l.id ? 'sel' : ''}" data-line="${l.id}">
      <span>${l.qty}</span><span>${esc(l.product)}<small>${l.note ? `<span class="note">💬 ${esc(l.note)}</span> · ` : ''}${POS.where(l)} · <span class="st ${l.status}">${POS.STATUS[l.status]}</span></small></span>
      <span class="n">${l.unit_cents == null ? '—' : money(l.unit_cents)}</span><span class="n">${l.total_cents == null ? '—' : money(l.total_cents)}</span></button>`).join('');
  }
  $('#lines').innerHTML = html || '<p class="empty">Mesa sin productos. Elige una familia.</p>';
  const total = (acc ? acc.balance_cents : 0) + POS.draftTotal(table);
  $('#total').textContent = 'Total ' + money(total);
  $('#paid-info').textContent = acc ? `Consumido ${money(acc.charged_cents)} · Pagado ${money(acc.paid_cents)}${POS.draftTotal(table) ? ' · Borrador ' + money(POS.draftTotal(table)) : ''}` : (POS.draftTotal(table) ? 'Borrador sin enviar' : '');
  document.querySelectorAll('[data-draft]').forEach(b => b.onclick = () => { selected = {kind: 'draft', index: +b.dataset.draft}; renderTicket(); });
  document.querySelectorAll('[data-line]').forEach(b => b.onclick = () => { selected = {kind: 'line', id: +b.dataset.line}; renderTicket(); });
}
function renderCats() {
  const used = new Set(S.products.map(p => p.category));
  const cats = S.categories.filter(c => used.has(c.name));
  if (!cats.some(c => c.name === category)) category = cats[0] ? cats[0].name : null;
  $('#cats').innerHTML = cats.map(c => `<button class="cat ${c.name === category ? 'on' : ''}" style="--c:${esc(c.color)}" data-cat="${esc(c.name)}"><span>${esc(c.icon)}</span>${esc(c.name)}</button>`).join('');
  document.querySelectorAll('[data-cat]').forEach(b => b.onclick = () => { category = b.dataset.cat; renderCats(); renderProds(); $('#prods').scrollTop = 0; });
}
function renderProds() {
  const color = (S.categories.find(c => c.name === category) || {}).color || '#5f7d6e';
  const inDraft = id => table ? POS.draft(table).items.filter(i => i.id === id).reduce((a, i) => a + i.qty, 0) : 0;
  $('#prods').innerHTML = S.products.filter(p => p.category === category).map(p => `<button class="prod" style="--c:${esc(color)}" data-prod="${esc(p.id)}">${esc(p.name)}<em>${money(p.price_cents)}</em>${inDraft(p.id) ? `<i>${inDraft(p.id)}</i>` : ''}</button>`).join('');
  document.querySelectorAll('[data-prod]').forEach(b => b.onclick = () => addProduct(S.products.find(p => p.id === b.dataset.prod)));
}
function renderPad() {
  const due = detail && detail.accountDetail ? detail.accountDetail.balance_cents : 0;
  const cents = entered();
  $('#buffer').textContent = buffer;
  $('#hint').textContent = !buffer ? 'Cantidad o importe' : qtyFromBuffer() ? `× ${buffer} al tocar producto · o ${money(cents)}${due && cents > due ? ' · cambio ' + money(cents - due) : ''}` : `${money(cents || 0)}${due && cents > due ? ' · cambio ' + money(cents - due) : ''}`;
}
document.querySelectorAll('[data-scroll]').forEach(b => b.onclick = () => { const el = $('#' + b.dataset.scroll); el.scrollBy({top: +b.dataset.dir * (el.clientHeight - 40)}); });

// ---------------------------------------------------------------- teclado y productos
document.querySelectorAll('[data-k]').forEach(b => b.onclick = () => {
  const k = b.dataset.k;
  if (k === 'C') buffer = ''; else if (k === 'B') buffer = buffer.slice(0, -1);
  else if (k === ',') { if (!buffer.includes(',')) buffer = (buffer || '0') + ','; }
  else if (!(buffer.includes(',') && buffer.split(',')[1].length >= 2) && buffer.length < 8) buffer += k;
  renderPad();
});
function addProduct(p) {
  if (!table) { notice('Primero elige una mesa', 'err'); openTables(); return; }
  const qty = qtyFromBuffer() || 1;
  try { POS.add(table, p, qty); } catch (e) { err(e); return; }
  buffer = ''; selected = {kind: 'draft', index: POS.draft(table).items.findIndex(i => i.id === p.id && !i.note && !(i.supplements || []).length)};
  render();
}
$('#qtykey').onclick = () => {
  const q = qtyFromBuffer();
  if (!selected || selected.kind !== 'draft' || !q) { notice('Escribe una cantidad y selecciona una línea del borrador', 'err'); return; }
  POS.setQty(table, selected.index, q); buffer = ''; render();
};

// ---------------------------------------------------------------- botones del ticket
$('#print').onclick = async () => { try { const r = await POS.printBill(table); notice(r.status === 'printed' ? 'Pre-cuenta impresa en ' + r.printer : 'No se pudo imprimir: ' + (r.error || r.status), r.status === 'printed' ? 'ok' : 'err'); } catch (e) { err(e); } };
$('#delline').onclick = () => {
  if (!selected) { notice('Selecciona una línea del ticket', 'err'); return; }
  if (selected.kind === 'draft') { POS.setQty(table, selected.index, 0); selected = null; render(); return; }
  const line = detail.commands.flatMap(c => c.lines).find(l => l.id === selected.id);
  if (!line || !['pending', 'waiting', 'paused'].includes(line.status)) { notice('Solo se anulan líneas no preparadas. Las servidas se corrigen desde el ERP con permiso de encargado.', 'err'); return; }
  if (!S.status.can_cancel) { notice('Tu usuario no tiene permiso de anulación', 'err'); return; }
  const reasons = {order_error: 'Error de comanda', customer_cancel: 'El cliente cancela', sold_out: 'Agotado', other: 'Otro'};
  openDialog(`<h2>Anular ${line.qty} × ${esc(line.product)}</h2><p>Queda registrado en auditoría con el motivo.</p><div class="choices">${Object.entries(reasons).map(([k, v]) => `<button data-reason="${k}" style="font-size:16px;padding:0 18px">${v}</button>`).join('')}</div>
    <label>Explicación (obligatoria con «Otro») <input type="text" id="c-text" maxlength="500"></label><p><button class="btn" id="d-close">Volver</button></p>`);
  document.querySelectorAll('[data-reason]').forEach(b => b.onclick = async () => {
    const text = $('#c-text').value.trim();
    if (b.dataset.reason === 'other' && !text) { notice('Escribe la explicación', 'err'); return; }
    closeDialog();
    try { await POS.cancelLine(line, b.dataset.reason, text); notice('Línea anulada', 'ok'); selected = null; } catch (e) { err(e); }
    await refreshDetail(); render();
  });
};
$('#addnote').onclick = () => {
  if (!selected || selected.kind !== 'draft') { notice('Selecciona una línea del borrador para añadir nota o suplementos', 'err'); return; }
  const item = POS.draft(table).items[selected.index];
  openDialog(`<h2>${esc(item.name)}</h2><div class="chips">${QUICK_NOTES.map(n => `<button data-chip="${esc(n)}">${esc(n)}</button>`).join('')}</div>
    <label>Nota para preparación <input type="text" id="n-text" maxlength="120" value="${esc(item.note || '')}"></label>
    ${S.supplements.length ? `<b>Suplementos</b><div class="chips">${S.supplements.map(s => `<label><input type="checkbox" data-sup="${esc(s.id)}" ${(item.supplements || []).includes(s.id) ? 'checked' : ''}> ${esc(s.name)} +${money(s.price_cents)}</label>`).join('')}</div>` : ''}
    <p><button class="btn pri" id="n-ok">Guardar</button> <button class="btn" id="d-close">Cancelar</button></p>`);
  document.querySelectorAll('[data-chip]').forEach(b => b.onclick = () => { const t = $('#n-text'); t.value = (t.value ? t.value + ', ' : '') + b.dataset.chip.toLowerCase(); });
  $('#n-ok').onclick = () => { POS.setNote(table, selected.index, $('#n-text').value.trim()); POS.setSupplements(table, selected.index, [...document.querySelectorAll('[data-sup]:checked')].map(i => i.dataset.sup)); closeDialog(); render(); };
};

// ---------------------------------------------------------------- cobros
function account() { return detail && detail.accountDetail; }
function payable() {
  const a = account();
  if (!S.status.cashier) { notice('Tu usuario no tiene permiso de cobro', 'err'); return null; }
  if (!a || a.balance_cents <= 0) { notice('No hay importe pendiente', 'err'); return null; }
  if (POS.draftCount(table)) { notice('Hay productos sin enviar. Envía la comanda antes de cobrar.', 'err'); return null; }
  if (a.payments.length && a.payments[0].by_units) { notice('Esta cuenta se cobra por unidades: usa «Pagos»', 'err'); return null; }
  return a;
}
async function charge(method, amount, tendered) {
  const a = account(), back = method === 'cash' ? tendered - amount : 0;
  if (!confirm(`Cobrar ${money(amount)} ${method === 'cash' ? 'en efectivo' : 'con tarjeta'}${back > 0 ? ` · entregado ${money(tendered)} · cambio ${money(back)}` : ''}? (simulado)`)) return;
  await run(() => POS.pay(a.account.id, [{method, amount_cents: amount}]), back > 0 ? `Cobrado. Cambio: ${money(back)}` : 'Cobro registrado');
}
async function run(action, done) {
  if (busy) return; busy = true;
  try { await action(); buffer = ''; notice(done, 'ok'); } catch (e) { err(e); }
  finally { busy = false; await refreshDetail(); render(); }
}
$('#cashall').onclick = () => { const a = payable(); if (a) { const given = entered() && entered() > a.balance_cents ? entered() : a.balance_cents; charge('cash', a.balance_cents, given); } };
$('#paycash').onclick = () => { const a = payable(); if (!a) return; const given = entered() || a.balance_cents; charge('cash', Math.min(given, a.balance_cents), given); };
$('#paycard').onclick = () => { const a = payable(); if (!a) return; const given = entered() || a.balance_cents; if (given > a.balance_cents) { notice('Con tarjeta no se puede cobrar más del pendiente', 'err'); return; } charge('card', given, given); };

$('#a-split').onclick = () => {
  const a = payable(); if (!a) return;
  openDialog(`<h2>Dividir ticket · pendiente ${money(a.balance_cents)}</h2><p>Elige entre cuántas personas. El importe de una parte queda en el teclado; cobra cada parte en efectivo o con tarjeta.</p>
    <div class="choices">${[2, 3, 4, 5, 6, 8, 10].map(n => `<button data-n="${n}">${n}<small style="display:block;font-size:12px">${money(Math.ceil(a.balance_cents / n))}</small></button>`).join('')}</div><p><button class="btn" id="d-close">Cancelar</button></p>`);
  document.querySelectorAll('[data-n]').forEach(b => b.onclick = () => { buffer = (Math.ceil(a.balance_cents / +b.dataset.n) / 100).toFixed(2).replace('.', ','); closeDialog(); renderPad(); notice(`Parte de ${b.dataset.n}: ${buffer} € en el teclado`, 'ok'); });
};
$('#a-pay').onclick = () => {
  const a = account();
  if (POS.payPending()) { openDialog(`<h2>Cobro sin confirmar</h2><p>Se reintentará con el mismo identificador: no se duplica.</p><p><button class="btn pri" id="p-retry">Reintentar</button> <button class="btn" id="d-close">Cerrar</button></p>`); $('#p-retry').onclick = () => { closeDialog(); run(() => POS.resumePay(), 'Cobro registrado'); }; return; }
  if (!S.status.cashier) { notice('Tu usuario no tiene permiso de cobro', 'err'); return; }
  if (!a || a.balance_cents <= 0) { notice('No hay importe pendiente', 'err'); return; }
  const units = a.payments.length ? !!a.payments[0].by_units : null;
  const pend = c => c.quantity - c.paid_units - c.cancelled_units, price = c => c.price_cents + c.supplements.reduce((n, e) => n + e.price_cents, 0);
  openDialog(`<h2>Pagos · pendiente ${money(a.balance_cents)}</h2>
    ${units !== true ? `<h3>Mixto (efectivo + tarjeta)</h3><div class="chips"><label>Efectivo € <input type="text" id="m-cash" inputmode="decimal" style="width:120px"></label><label>Tarjeta € <input type="text" id="m-card" inputmode="decimal" style="width:120px"></label><button class="btn" id="m-rest">Resto a tarjeta</button><button class="btn pri" id="m-go">Cobrar mixto</button></div>` : ''}
    ${units !== false ? `<h3>Por unidades</h3><div class="units">${a.charges.filter(c => pend(c) > 0).map(c => `<div><span>${esc(c.name)} · ${money(price(c))}</span><span><button data-u="${c.id}" data-d="-1">−</button> <b id="u-${c.id}">0</b>/${pend(c)} <button data-u="${c.id}" data-d="1">+</button></span></div>`).join('')}</div>
      <p><button class="btn" data-upay="cash">Unidades en efectivo</button> <button class="btn pri" data-upay="card">Unidades con tarjeta</button></p>` : ''}
    <h3>Historial</h3>${a.payments.map(p => `<p>${p.method === 'cash' ? 'Efectivo' : 'Tarjeta'} · ${money(p.amount_cents)} · ${esc(p.actor)} · ${POS.time(p.created)}</p>`).join('') || '<p>Sin cobros.</p>'}
    <p><button class="btn" id="d-close">Cerrar</button></p>`);
  const pick = {};
  document.querySelectorAll('[data-u]').forEach(b => b.onclick = () => { const c = a.charges.find(x => x.id === +b.dataset.u); pick[c.id] = Math.max(0, Math.min(pend(c), (pick[c.id] || 0) + +b.dataset.d)); $('#u-' + c.id).textContent = pick[c.id]; });
  document.querySelectorAll('[data-upay]').forEach(b => b.onclick = () => {
    const list = Object.entries(pick).filter(([, n]) => n).map(([id, n]) => ({charge_id: +id, units: n}));
    if (!list.length) { notice('Elige unidades', 'err'); return; }
    const amount = list.reduce((s, u) => s + u.units * price(a.charges.find(c => c.id === u.charge_id)), 0);
    if (!confirm(`Cobrar ${money(amount)} por unidades?`)) return;
    closeDialog(); run(() => POS.pay(a.account.id, [{method: b.dataset.upay, amount_cents: amount, units: list}]), 'Cobro por unidades registrado');
  });
  if ($('#m-go')) {
    $('#m-rest').onclick = () => { const cash = POS.parseCents($('#m-cash').value) || 0; $('#m-card').value = (Math.max(0, a.balance_cents - cash) / 100).toFixed(2).replace('.', ','); };
    $('#m-go').onclick = () => {
      const cash = POS.parseCents($('#m-cash').value || '0'), card = POS.parseCents($('#m-card').value || '0');
      if (cash === null || card === null || cash + card <= 0 || cash + card > a.balance_cents) { notice('Importes no válidos o superiores al pendiente', 'err'); return; }
      if (!confirm(`Cobrar ${money(cash)} en efectivo y ${money(card)} con tarjeta?`)) return;
      const steps = []; if (cash) steps.push({method: 'cash', amount_cents: cash}); if (card) steps.push({method: 'card', amount_cents: card});
      closeDialog(); run(() => POS.pay(a.account.id, steps), 'Cobro mixto registrado');
    };
  }
};

// ---------------------------------------------------------------- acciones de la derecha
$('#a-send').onclick = async () => {
  if (busy) return; busy = true;
  try { await POS.send(table); notice('Comanda enviada a cocina y barra', 'ok'); selected = null; } catch (e) { err(e); }
  finally { busy = false; await refreshDetail(); render(); }
};
$('#a-close').onclick = async () => {
  if (!detail || !detail.session) { notice('La mesa no tiene visita abierta', 'err'); return; }
  if (POS.draftCount(table)) { notice('Hay productos sin enviar en el borrador', 'err'); return; }
  if (!confirm(`¿Cerrar ${POS.label(table)}?`)) return;
  try { await POS.closeTable(table, detail.session.id); notice(POS.label(table) + ' cerrada', 'ok'); } catch (e) { err(e); }
  await refreshDetail(); render();
};
$('#a-tables').onclick = () => openTables();
let tableView = 'lista', managing = false;
function openTables() {
  const zones = POS.zones();
  if (!zone || !zones.includes(zone)) zone = zones[0];
  const inZone = S.tables.filter(t => t.zone === zone);
  let body;
  if (tableView === 'plano') {
    const {items, height} = POS.layout(zone);
    body = `<div class="floor" style="aspect-ratio:1000/${height};width:min(100%,calc((92vh - 150px) * ${1000 / height}));margin:0 auto">${items.map(f => `<button class="tbl ${f.shape === 'round' ? 'round' : ''} ${f.status} ${POS.draftCount(f.table) ? 'draft' : ''} ${f.table === table ? 'cur' : ''}" data-pick="${f.table}"
      style="left:${f.x / 10}%;top:${f.y / height * 100}%;width:${f.w / 10}%;height:${f.h / height * 100}%">${esc(f.label)}<small>${f.session_id ? money(f.balance_cents) : f.debt_cents ? 'Debe ' + money(f.debt_cents) : ''}</small></button>`).join('')}</div>`;
  } else {
    body = `<div class="tgrid">${inZone.map(t => { const draft = POS.draftCount(t.table), free = t.status === 'free' && !draft;
      return `<div class="tcell"><button class="tcard ${t.status} ${draft ? 'draft' : ''} ${t.table === table ? 'cur' : ''}" data-pick="${t.table}"><b>${esc(t.label)}</b><small>${POS.TABLE[t.status]}</small>
        <span>${t.session_id ? money(t.balance_cents) : t.debt_cents ? 'Debe ' + money(t.debt_cents) : ''}</span>${draft ? `<i>${draft}</i>` : ''}</button>
        ${managing && free ? `<button class="retire" data-retire="${t.table}">Retirar</button>` : ''}</div>`; }).join('')}</div>`;
  }
  openDialog(`<div class="bar"><h2>Mesas</h2><div class="zones">${zones.map(z => `<button data-zone="${esc(z)}" class="${z === zone ? 'on' : ''}">${esc(z)} · ${S.tables.filter(t => t.zone === z).length}</button>`).join('')}</div>
      <span><button class="btn" id="t-view">${tableView === 'lista' ? '▣ Plano' : '☷ Lista'}</button> <button class="btn ${managing ? 'pri' : ''}" id="t-manage">${managing ? 'Hecho' : 'Gestionar'}</button> <button class="btn" id="t-add">＋ Mesa</button> <button class="btn" id="t-take">🥡 Para llevar</button> <button class="btn" id="d-close">Cerrar</button></span></div>${body}`, 'tables');
  document.querySelectorAll('[data-zone]').forEach(b => b.onclick = () => { zone = b.dataset.zone; openTables(); });
  document.querySelectorAll('[data-pick]').forEach(b => b.onclick = () => selectTable(+b.dataset.pick));
  document.querySelectorAll('[data-retire]').forEach(b => b.onclick = async () => {
    const t = S.byTable[+b.dataset.retire];
    if (!confirm(`¿Retirar la mesa ${t.label}? Su historial se conserva y se puede recuperar desde el ERP.`)) return;
    try { await POS.retireTable(t.table); notice(`Mesa ${t.label} retirada`, 'ok'); if (table === t.table) { table = null; detail = null; render(); } } catch (e) { err(e); }
    openTables();
  });
  $('#t-view').onclick = () => { tableView = tableView === 'lista' ? 'plano' : 'lista'; openTables(); };
  $('#t-manage').onclick = () => { managing = !managing; openTables(); };
  $('#t-add').onclick = addTableDialog;
  $('#t-take').onclick = () => Takeaway.open();
}
async function addTableDialog() {
  let suggestion = '';
  try { suggestion = (await POS.suggestLabel(zone)).label; } catch (_) {}
  let free = [];
  try { free = (await POS.availableNumbers()).available.slice(0, 30); } catch (_) {}
  openDialog(`<h2>Añadir mesa</h2><p>Se asigna un número libre y aparece al momento en todos los dispositivos.</p>
    <div class="zones">${POS.zones().map(z => `<button data-zc="${esc(z)}" class="${z === zone ? 'on' : ''}">${esc(z)}</button>`).join('')}</div>
    <label>Zona <input type="text" id="t-zone" maxlength="30" value="${esc(zone)}"></label>
    <label>Etiqueta <input type="text" id="t-label" maxlength="12" value="${esc(suggestion)}"></label>
    <label>Número interno (opcional) <input type="text" id="t-num" inputmode="numeric" list="t-nums" placeholder="Automático"></label><datalist id="t-nums">${free.map(n => `<option value="${n}">`).join('')}</datalist>
    <p><button class="btn pri" id="t-ok">Añadir mesa</button> <button class="btn" id="t-back">Volver</button></p>`);
  document.querySelectorAll('[data-zc]').forEach(b => b.onclick = async () => { $('#t-zone').value = b.dataset.zc; try { $('#t-label').value = (await POS.suggestLabel(b.dataset.zc)).label; } catch (_) {} });
  $('#t-back').onclick = openTables;
  $('#t-ok').onclick = async () => {
    const z = $('#t-zone').value.trim(), l = $('#t-label').value.trim();
    if (!z) { notice('Indica la zona', 'err'); return; }
    try { const r = await POS.addTable(z, l, Number($('#t-num').value) || undefined); zone = r.zone; notice(`Mesa ${r.label} añadida (nº ${r.table})`, 'ok'); openTables(); } catch (e) { err(e); }
  };
}
$('#a-open').onclick = () => {
  const open = S.tables.filter(t => t.session_id || t.debt_cents || POS.draftCount(t.table));
  openDialog(`<div class="bar"><h2>Tickets abiertos</h2><button class="btn" id="d-close">Cerrar</button></div><div class="list">${open.map(t => `<button data-pick="${t.table}"><b>${esc(POS.label(t.table))}</b><span>${POS.TABLE[t.status]}${POS.draftCount(t.table) ? ' · borrador' : ''} · pend. C${t.pending.cocina} M${t.pending.montaditos} B${t.pending_bar.bebidas} T${t.pending_bar.tapas}</span><span>${money(t.balance_cents)}</span><span>${t.debt_cents ? 'Deuda ' + money(t.debt_cents) : ''}</span></button>`).join('') || '<p class="empty">No hay tickets abiertos.</p>'}</div>`);
  document.querySelectorAll('[data-pick]').forEach(b => b.onclick = () => selectTable(+b.dataset.pick));
};
$('#a-take').onclick = () => Takeaway.open();
$('#a-logout').onclick = async () => { try { await POS.api('/api/logout', {}); location.href = '/'; } catch (e) { err(e); } };

let dialogKind = null;
function openDialog(html, kind = null) { dialogKind = kind; $('#dialog').innerHTML = html; $('#overlay').hidden = false; dialogOpen = true; const c = $('#d-close'); if (c) c.onclick = closeDialog; }
function closeDialog() { $('#overlay').hidden = true; dialogOpen = false; }
$('#overlay').onclick = e => { if (e.target.id === 'overlay') closeDialog(); };

// ---------------------------------------------------------------- arranque y sincronización
(async () => {
  try { await POS.init('tpv'); render(); openTables(); }
  catch (e) { $('#lines').innerHTML = `<p class="empty">No se pudo iniciar: ${esc(e.message)}</p>`; return; }
  setInterval(async () => {
    const changed = await POS.poll();
    $('#net').textContent = S.online ? '● en línea' : '● sin conexión'; $('#net').classList.toggle('off', !S.online);
    if (!changed || busy) return;
    if (table) await refreshDetail();
    if (!dialogOpen) render();
    else if (dialogKind === 'tables') openTables();   // las mesas de otros dispositivos aparecen al momento
  }, 2000);
})();
