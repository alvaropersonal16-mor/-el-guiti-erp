'use strict';
// Comandero (PDA) El Guiti: Mesas -> Familias/Carta -> Ticket actual -> Cobro.
const $ = s => document.querySelector(s);
const {S, esc, money} = POS;
const QUICK_NOTES = ['Sin sal', 'Poco hecho', 'Muy hecho', 'Sin cebolla', 'Para compartir', 'Sin hielo', 'Del tiempo', 'Primero'];
let screen = 'mesas', table = null, zone = null, category = null, detail = null, nextQty = 1, last = null;
let buffer = '', split = 1, sheetOpen = false, change = null, busy = false;

function toast(text, error = false) { const t = $('#toast'); t.textContent = text; t.className = 'toast' + (error ? ' err' : ''); t.hidden = false; clearTimeout(toast.t); toast.t = setTimeout(() => t.hidden = true, 3400); }
function go(name) { if (!table && name !== 'mesas' && name !== 'llevar') return; if (screen === 'llevar' && name !== 'llevar') Takeaway.unmount(); screen = name; change = null; render(); }
document.querySelectorAll('[data-go]').forEach(b => b.onclick = () => go(b.dataset.go));
$('#back').onclick = () => { if (screen === 'llevar') { if (!Takeaway.back()) go('mesas'); } else if (screen === 'carta' && category) { category = null; render(); } else go('mesas'); };

async function openTable(n) { table = n; category = null; buffer = ''; split = 1; screen = 'carta'; await refreshDetail(); render(); }
async function refreshDetail() { if (table) { try { detail = await POS.detail(table); } catch (e) { if (e.status) toast(e.message, true); } } }  // sin red: se conserva el último detalle

// ---------------------------------------------------------------- cabecera fija
function header() {
  $('#back').hidden = screen === 'mesas' || (screen === 'llevar' && Takeaway.view === 'list');
  $('#nav').hidden = !table || screen === 'llevar';
  document.querySelectorAll('[data-go]').forEach(b => b.classList.toggle('on', b.dataset.go === screen));
  const count = table ? POS.draftCount(table) : 0;
  $('#draft-badge').hidden = !count; $('#draft-badge').textContent = count;
  if (screen === 'llevar') { $('#caption').textContent = 'EL GUITI · COMANDERO'; $('#title').textContent = ({detail: 'Pedido para llevar', form: 'Pedido para llevar'})[Takeaway.view] || '🥡 Para llevar'; $('#money').hidden = true; return; }
  if (screen === 'mesas' || !table) { $('#caption').textContent = 'EL GUITI · COMANDERO'; $('#title').textContent = 'Seleccionar mesa'; $('#money').hidden = true; return; }
  const t = S.byTable[table] || {};
  $('#caption').textContent = ({carta: 'Familias y productos', ticket: 'Ticket actual', cobro: 'Cobro'})[screen];
  $('#title').textContent = POS.label(table);
  $('#money').hidden = false;
  $('#state').textContent = POS.TABLE[t.status] || '';
  $('#amount').textContent = money((t.balance_cents || 0) + POS.draftTotal(table));
}

function render() {
  header();
  $('#net').classList.toggle('off', !S.online);
  if (screen === 'mesas') renderTables(); else if (screen === 'llevar') renderLlevar(); else if (screen === 'carta') renderCarta(); else if (screen === 'ticket') renderTicket(); else renderCobro();
}

// ---------------------------------------------------------------- secciones: Mesas | 🥡 Para llevar
function modeTabs(active) {
  return `<div class="modes" role="tablist" aria-label="Sección"><button role="tab" data-mode="mesas" aria-selected="${active === 'mesas'}" class="${active === 'mesas' ? 'on' : ''}"><span>▦</span> Mesas</button>
    <button role="tab" data-mode="llevar" aria-selected="${active === 'llevar'}" class="${active === 'llevar' ? 'on' : ''}"><span>🥡</span> Para llevar</button></div>`;
}
function bindModes() { document.querySelectorAll('[data-mode]').forEach(b => b.onclick = () => { if (b.dataset.mode !== screen) go(b.dataset.mode); }); }
function renderLlevar() {
  $('#screen').innerHTML = modeTabs('llevar') + '<div id="tk-host"></div>';
  bindModes();
  Takeaway.mount($('#tk-host'), {onView: () => header()});
}

// ---------------------------------------------------------------- 1. mesas (dinámicas)
let tableView = 'lista', managing = false;
function tableCard(t) {
  const draft = POS.draftCount(t.table), pend = t.pending ? t.pending.cocina + t.pending.montaditos + t.pending.barra : 0;
  const free = t.status === 'free' && !draft;
  return `<div class="tcard-wrap"><button class="tcard ${t.status} ${draft ? 'draft' : ''}" data-table="${t.table}" aria-label="Mesa ${esc(t.label)}: ${POS.TABLE[t.status]}">
      <b>${esc(t.label)}</b><small>${POS.TABLE[t.status]}</small>
      <span class="amt">${t.session_id ? money(t.balance_cents) : t.debt_cents ? 'Debe ' + money(t.debt_cents) : ''}</span>
      ${draft ? `<i class="dot" title="Borrador sin enviar">${draft}</i>` : ''}${pend ? `<em>${pend} en prep.</em>` : ''}</button>
      ${managing && free ? `<button class="retire" data-retire="${t.table}" aria-label="Retirar mesa ${esc(t.label)}">Retirar</button>` : ''}</div>`;
}
function renderTables() {
  const zones = POS.zones();
  if (!zones.includes(zone)) zone = zones[0];
  const legend = `<div class="legend"><span style="--c:var(--free)">Libre</span><span style="--c:var(--prep)">En preparación</span><span style="--c:var(--charge)">Por cobrar</span><span style="--c:var(--paid)">Cobrada</span><span style="--c:var(--debt)">Deuda</span><span style="--c:#fff;outline:2px dashed var(--amber)">Borrador sin enviar</span></div>`;
  let body;
  if (tableView === 'plano') {
    const {items, height} = POS.layout(zone);
    body = `<div class="floor" style="aspect-ratio:1000/${height}">${items.map(f => {
      const draft = POS.draftCount(f.table);
      return `<button class="tbl ${f.shape === 'round' ? 'round' : ''} ${f.status} ${draft ? 'draft' : ''}" data-table="${f.table}" aria-label="Mesa ${esc(f.label)}: ${POS.TABLE[f.status]}"
        style="left:${f.x / 10}%;top:${f.y / height * 100}%;width:${f.w / 10}%;height:${f.h / height * 100}%"><b>${esc(f.label)}</b><small>${f.session_id ? money(f.balance_cents) : f.debt_cents ? 'Debe' : ''}</small></button>`;
    }).join('')}</div><p class="hint-small">Plano ilustrativo: colócalo en ERP › Plano de sala.</p>`;
  } else {
    body = `<div class="tgrid">${S.tables.filter(t => t.zone === zone).map(tableCard).join('')}</div>`;
  }
  const open = S.tables.filter(t => t.zone === zone && t.session_id).length;
  $('#screen').innerHTML = `${modeTabs('mesas')}<div class="zones">${zones.map(z => `<button data-zone="${esc(z)}" class="${z === zone ? 'on' : ''}">${esc(z)} <small>${S.tables.filter(t => t.zone === z).length}</small></button>`).join('')}</div>
    <div class="ttools"><span>${S.tables.filter(t => t.zone === zone).length} mesas · ${open} ocupadas</span>
      <button id="view-toggle">${tableView === 'lista' ? '▣ Plano' : '☷ Lista'}</button><button id="manage" class="${managing ? 'on' : ''}">${managing ? 'Hecho' : 'Gestionar'}</button><button id="add-table">＋ Mesa</button></div>
    ${body}${legend}`;
  document.querySelectorAll('[data-zone]').forEach(b => b.onclick = () => { zone = b.dataset.zone; render(); });
  document.querySelectorAll('[data-table]').forEach(b => b.onclick = () => openTable(+b.dataset.table));
  document.querySelectorAll('[data-retire]').forEach(b => b.onclick = () => retire(+b.dataset.retire));
  $('#view-toggle').onclick = () => { tableView = tableView === 'lista' ? 'plano' : 'lista'; render(); };
  $('#manage').onclick = () => { managing = !managing; render(); };
  $('#add-table').onclick = addTableSheet;
  bindModes();
}
async function addTableSheet() {
  const zones = POS.zones();
  let suggestion = '';
  try { suggestion = (await POS.suggestLabel(zone)).label; } catch (_) {}
  let free = [];
  try { free = (await POS.availableNumbers()).available.slice(0, 30); } catch (_) {}
  openSheet(`<h3>Añadir mesa</h3><p>Se asigna un número libre. La mesa aparece al momento en todos los dispositivos.</p>
    <b>Zona</b><div class="chips">${zones.map(z => `<button data-zchoice="${esc(z)}" class="${z === zone ? 'on' : ''}">${esc(z)}</button>`).join('')}</div>
    <input id="t-zone" class="field" maxlength="30" placeholder="…o escribe una zona nueva" value="${esc(zone)}">
    <b>Etiqueta</b><input id="t-label" class="field" maxlength="12" value="${esc(suggestion)}" placeholder="Ej. G19">
    <b>Número interno (opcional)</b><input id="t-num" class="field" inputmode="numeric" list="t-nums" placeholder="Automático (el más bajo libre)"><datalist id="t-nums">${free.map(n => `<option value="${n}">`).join('')}</datalist>
    <button class="big" id="t-ok">Añadir mesa</button><button class="big ghost" id="t-cancel">Cancelar</button>`);
  document.querySelectorAll('[data-zchoice]').forEach(b => b.onclick = async () => {
    $('#t-zone').value = b.dataset.zchoice;
    try { $('#t-label').value = (await POS.suggestLabel(b.dataset.zchoice)).label; } catch (_) {}
  });
  $('#t-cancel').onclick = closeSheet;
  $('#t-ok').onclick = async () => {
    const z = $('#t-zone').value.trim(), l = $('#t-label').value.trim();
    if (!z) { toast('Indica la zona', true); return; }
    try { const r = await POS.addTable(z, l, Number($('#t-num').value) || undefined); closeSheet(); zone = r.zone; toast(`Mesa ${r.label} añadida (nº ${r.table})`); render(); }
    catch (e) { toast(e.message, true); }
  };
}
async function retire(n) {
  const t = S.byTable[n];
  if (!confirm(`¿Retirar la mesa ${t.label}? Su historial se conserva y se puede recuperar desde el ERP.`)) return;
  try { await POS.retireTable(n); toast(`Mesa ${t.label} retirada`); } catch (e) { toast(e.message, true); }
  render();
}

// ---------------------------------------------------------------- 2. familias y productos
function renderCarta() {
  const lastLine = last ? `<div class="last"><span>${last.qty} × ${esc(last.name)}</span><span>${money(last.qty * last.price)}</span></div>` : '';
  const qtys = `<div class="qtybar"><small>Cantidad</small>${[1, 2, 3, 4, 5, 6].map(q => `<button data-q="${q}" class="${q === nextQty ? 'on' : ''}">${q}</button>`).join('')}</div>`;
  if (!category) {
    const used = new Set(S.products.map(p => p.category));
    $('#screen').innerHTML = lastLine + `<div class="cats">${S.categories.filter(c => used.has(c.name)).map(c => `<button class="cat" style="--c:${esc(c.color)}" data-cat="${esc(c.name)}"><span>${esc(c.icon)}</span>${esc(c.name)}</button>`).join('')}</div>`;
    document.querySelectorAll('[data-cat]').forEach(b => b.onclick = () => { category = b.dataset.cat; render(); });
    return;
  }
  const items = S.products.filter(p => p.category === category);
  const inDraft = id => POS.draft(table).items.filter(i => i.id === id).reduce((a, i) => a + i.qty, 0);
  $('#screen').innerHTML = lastLine + `<div class="crumb"><button id="cats">‹ Familias</button><b>${esc(category)}</b></div>` + qtys +
    `<div class="prods">${items.map(p => `<div class="prod"><button class="add" data-add="${esc(p.id)}"><b>${esc(p.name)}</b><small>${money(p.price_cents)} · ${POS.where(p)}</small></button>
      <button class="more" data-more="${esc(p.id)}" aria-label="Opciones de ${esc(p.name)}">⋯</button>${inDraft(p.id) ? `<span class="badge">${inDraft(p.id)}</span>` : ''}</div>`).join('')}</div>`;
  $('#cats').onclick = () => { category = null; render(); };
  document.querySelectorAll('[data-q]').forEach(b => b.onclick = () => { nextQty = +b.dataset.q; render(); });
  document.querySelectorAll('[data-add]').forEach(b => b.onclick = () => addProduct(S.products.find(p => p.id === b.dataset.add), nextQty));
  document.querySelectorAll('[data-more]').forEach(b => b.onclick = () => productSheet(S.products.find(p => p.id === b.dataset.more)));
}
function addProduct(p, qty, note = '', supplements = []) {
  try { POS.add(table, p, qty, note, supplements); } catch (e) { toast(e.message, true); return; }
  last = {name: p.name, qty, price: p.price_cents + S.supplements.filter(s => supplements.includes(s.id)).reduce((a, s) => a + s.price_cents, 0)};
  nextQty = 1;
  if (navigator.vibrate) navigator.vibrate(15);
  render();
}
function productSheet(p, editIndex = null) {
  const item = editIndex === null ? null : POS.draft(table).items[editIndex];
  let qty = item ? item.qty : nextQty, chosen = item ? [...(item.supplements || [])] : [];
  openSheet(`<h3>${esc(p.name)}</h3><small>${money(p.price_cents)} · ${POS.where(p)}</small>
    <div class="stepper"><button id="s-minus" aria-label="Menos">−</button><b id="s-qty">${qty}</b><button id="s-plus" aria-label="Más">+</button></div>
    ${S.supplements.length ? `<b>Suplementos</b><div class="chips">${S.supplements.map(s => `<label><input type="checkbox" data-sup="${esc(s.id)}" ${chosen.includes(s.id) ? 'checked' : ''}> ${esc(s.name)} +${money(s.price_cents)}</label>`).join('')}</div>` : ''}
    <b>Nota para preparación</b><div class="chips">${QUICK_NOTES.map(n => `<button data-chip="${esc(n)}">${esc(n)}</button>`).join('')}</div>
    <textarea id="s-note" maxlength="120" placeholder="Escribe una nota…">${esc(item ? item.note : '')}</textarea>
    <button class="big" id="s-ok">${item ? 'Guardar cambios' : 'Añadir al ticket'}</button>${item ? '<button class="big warn" id="s-del">Quitar del borrador</button>' : ''}<button class="big ghost" id="s-cancel">Cancelar</button>`);
  const show = () => $('#s-qty').textContent = qty;
  $('#s-minus').onclick = () => { qty = Math.max(1, qty - 1); show(); };
  $('#s-plus').onclick = () => { qty = Math.min(99, qty + 1); show(); };
  document.querySelectorAll('[data-chip]').forEach(b => b.onclick = () => { const t = $('#s-note'); t.value = (t.value ? t.value + ', ' : '') + b.dataset.chip.toLowerCase(); });
  $('#s-cancel').onclick = closeSheet;
  if (item) $('#s-del').onclick = () => { POS.setQty(table, editIndex, 0); closeSheet(); render(); };
  $('#s-ok').onclick = () => {
    chosen = [...document.querySelectorAll('[data-sup]:checked')].map(i => i.dataset.sup);
    const note = $('#s-note').value.trim().slice(0, 120);
    closeSheet();
    if (item) { POS.setQty(table, editIndex, qty); POS.setNote(table, editIndex, note); POS.setSupplements(table, editIndex, chosen); render(); }
    else addProduct(p, qty, note, chosen);
  };
}
function openSheet(html) { $('#sheet').innerHTML = html; $('#sheet-back').hidden = false; sheetOpen = true; }
function closeSheet() { $('#sheet-back').hidden = true; sheetOpen = false; }
$('#sheet-back').onclick = e => { if (e.target.id === 'sheet-back') closeSheet(); };

// ---------------------------------------------------------------- 3. ticket actual
function renderTicket() {
  const d = POS.draft(table), acc = detail && detail.account, pending = POS.pendingOrder(table);
  const canCancel = S.status.can_cancel;
  const confirmed = (detail ? detail.commands : []).map(c => `<tr class="grp"><td colspan="4">Comanda #${c.id} · ${POS.time(c.created)} · enviada</td></tr>${c.lines.map(l => `<tr>
      <td>${l.qty}</td><td>${esc(l.product)}<span class="sub">${l.note ? `<span class="note">💬 ${esc(l.note)}</span> · ` : ''}${POS.where(l)}</span><span class="st ${l.status}">${POS.STATUS[l.status]}</span>
      ${canCancel && ['pending', 'waiting', 'paused'].includes(l.status) ? ` <button class="mini warn" data-cancel="${l.id}">Anular</button>` : ''}</td>
      <td class="n">${l.unit_cents == null ? '—' : money(l.unit_cents)}</td><td class="n">${l.total_cents == null ? '—' : money(l.total_cents)}</td></tr>`).join('')}`).join('');
  const draftRows = d.items.map((i, k) => {
    const sub = [i.note ? `<span class="note">💬 ${esc(i.note)}</span>` : '', (i.supplements || []).map(id => esc((S.supplements.find(s => s.id === id) || {}).name || id)).join(', '), POS.where(i)].filter(Boolean).join(' · ');
    return `<tr><td><b>${i.qty}</b></td><td>${esc(i.name)}<span class="sub">${sub}</span>
      <span class="rowbtns"><button class="mini" data-minus="${k}" aria-label="Quitar uno">−</button><button class="mini" data-plus="${k}" aria-label="Añadir uno">+</button><button class="mini" data-edit="${k}" aria-label="Nota y suplementos">✎</button></span></td>
      <td class="n">${money(POS.unit(i))}</td><td class="n">${money(i.qty * POS.unit(i))}</td></tr>`;
  }).join('');
  $('#screen').innerHTML = `${acc ? `<div class="totals"><div><small>Consumido</small><b>${money(acc.charged_cents)}</b></div><div><small>Pagado</small><b>${money(acc.paid_cents)}</b></div><div><small>Pendiente</small><b>${money(acc.balance_cents)}</b></div></div>` : ''}
    ${d.items.length || pending ? `<table class="ticket draft"><thead><tr><th>Uds</th><th>Borrador · sin enviar</th><th>Precio</th><th>Total</th></tr></thead><tbody>${draftRows || '<tr><td colspan="4">Envío pendiente de confirmar</td></tr>'}</tbody></table>` : ''}
    ${confirmed ? `<table class="ticket"><thead><tr><th>Uds</th><th>Producto</th><th>Precio</th><th>Total</th></tr></thead><tbody>${confirmed}</tbody></table>` : (!d.items.length ? '<p class="empty">Sin productos. Ve a Carta para añadir.</p>' : '')}
    <div class="sticky">${d.items.length || pending ? `<button class="big gold" id="send">${pending ? 'Reintentar envío' : `Enviar comanda · ${POS.draftCount(table)} uds · ${money(POS.draftTotal(table))}`}</button>` : ''}
    <button class="big ghost" id="bill" ${acc ? '' : 'disabled'}>🖨 Imprimir pre-cuenta</button></div>`;
  document.querySelectorAll('[data-minus]').forEach(b => b.onclick = () => { const k = +b.dataset.minus; POS.setQty(table, k, d.items[k].qty - 1); render(); });
  document.querySelectorAll('[data-plus]').forEach(b => b.onclick = () => { const k = +b.dataset.plus; POS.setQty(table, k, d.items[k].qty + 1); render(); });
  document.querySelectorAll('[data-edit]').forEach(b => b.onclick = () => { const k = +b.dataset.edit; productSheet(S.products.find(p => p.id === d.items[k].id) || {...d.items[k]}, k); });
  document.querySelectorAll('[data-cancel]').forEach(b => b.onclick = () => cancelSheet(detail.commands.flatMap(c => c.lines).find(l => l.id === +b.dataset.cancel)));
  const send = $('#send'); if (send) send.onclick = sendOrder;
  $('#bill').onclick = printBill;
}
async function sendOrder() {
  if (busy) return; busy = true;
  try { await POS.send(table); toast('Comanda enviada a preparación'); await refreshDetail(); }
  catch (e) { toast(e.message, true); await refreshDetail(); }
  finally { busy = false; render(); }
}
function cancelSheet(line) {
  const reasons = {order_error: 'Error de comanda', customer_cancel: 'El cliente cancela', sold_out: 'Agotado', other: 'Otro (explicar)'};
  openSheet(`<h3>Anular ${line.qty} × ${esc(line.product)}</h3><p>Solo líneas aún no preparadas. Queda en auditoría.</p>
    <div class="reasons">${Object.entries(reasons).map(([k, v]) => `<button data-reason="${k}">${v}</button>`).join('')}</div>
    <textarea id="c-text" maxlength="500" placeholder="Explicación (obligatoria si es «Otro»)"></textarea><button class="big ghost" id="c-back">Volver</button>`);
  $('#c-back').onclick = closeSheet;
  document.querySelectorAll('[data-reason]').forEach(b => b.onclick = async () => {
    const text = $('#c-text').value.trim();
    if (b.dataset.reason === 'other' && !text) { toast('Escribe la explicación', true); return; }
    closeSheet();
    try { await POS.cancelLine(line, b.dataset.reason, text); toast('Línea anulada'); } catch (e) { toast(e.message, true); }
    await refreshDetail(); render();
  });
}
async function printBill() {
  try { const r = await POS.printBill(table); toast(r.status === 'printed' ? '🖨 Pre-cuenta impresa en ' + r.printer : 'No se pudo imprimir: ' + (r.error || r.status), r.status !== 'printed'); }
  catch (e) { toast(e.message, true); }
}

// ---------------------------------------------------------------- 4. cobro
function renderCobro() {
  const a = detail && detail.accountDetail;
  if (!S.status.cashier) { $('#screen').innerHTML = `<p class="banner info">Tu usuario no tiene permiso de cobro. Pide a administración que te lo conceda en el ERP.</p><button class="big ghost" id="bill">🖨 Imprimir pre-cuenta</button>`; $('#bill').onclick = printBill; return; }
  if (!a) { $('#screen').innerHTML = '<p class="empty">Esta mesa no tiene cuenta.</p>'; return; }
  const due = a.balance_cents, payable = due > 0 && (a.account.status === 'open' || (a.account.status === 'incident' && a.incident && !a.incident.resolution));
  const byUnits = a.payments.length && a.payments[0].by_units;
  const entered = POS.parseCents(buffer) || 0;
  const part = split > 1 ? Math.ceil(due / split) : due;
  const closeable = detail.session && due === 0 && !detail.pending_lines;
  $('#screen').innerHTML = `${change !== null ? `<p class="banner ok">Cambio: ${money(change)}</p>` : ''}
    ${a.account.status === 'incident' ? `<p class="banner debt">Deuda de una visita anterior (cuenta ${a.account.id}). Puedes cobrarla aquí.</p>` : ''}
    <section class="pay"><p class="due">Pendiente<b>${money(due)}</b></p>
    ${POS.payPending() ? '<p class="banner info">Hay un cobro sin confirmar.</p><button class="big" id="retry">Reintentar cobro</button>' : !payable ? `<p class="banner ${due ? 'info' : 'ok'}">${due ? 'Esta cuenta no admite cobros ahora.' : 'Cuenta saldada'}</p>` : byUnits ? '<p class="banner info">Esta cuenta se cobra por unidades: termina el cobro desde el TPV o el ERP.</p>' : `
    <div class="fields"><div class="on"><small>Entregado / importe</small><b id="entered">${buffer ? money(entered) : '—'}</b></div><div><small>Cambio</small><b>${money(Math.max(0, entered - due))}</b></div></div>
    <div class="quick"><button data-quick="${due}">Exacto</button>${[500, 1000, 2000, 5000].map(c => `<button data-quick="${c}">${c / 100} €</button>`).join('')}</div>
    <div class="keys">${['7', '8', '9', 'C', '4', '5', '6', '⌫', '1', '2', '3', ',', '0', '00'].map(k => `<button data-key="${k}" class="${k === 'C' ? 'clr' : ''}">${k === 'C' ? 'CLR' : k}</button>`).join('')}
      <button class="cash" data-method="cash">Efectivo</button><button class="card" data-method="card">Tarjeta</button></div>
    <div class="split"><span>Dividir entre</span><button class="mini" id="split-minus">−</button><b>${split}</b><button class="mini" id="split-plus">+</button>${split > 1 ? `<button class="mini" id="split-use" style="padding:0 12px">Parte: ${money(part)}</button>` : ''}</div>`}
    </section>
    <button class="big ghost" id="bill">🖨 Imprimir pre-cuenta</button>
    <button class="big warn" id="close" ${detail.session ? '' : 'disabled'}>${closeable ? 'Cerrar mesa' : 'Cerrar mesa (requiere saldo cero y nada pendiente)'}</button>`;
  $('#bill').onclick = printBill;
  $('#close').onclick = closeTable;
  const retry = $('#retry'); if (retry) retry.onclick = () => runPay(() => POS.resumePay());
  document.querySelectorAll('[data-key]').forEach(b => b.onclick = () => {
    const k = b.dataset.key;
    if (k === 'C') buffer = ''; else if (k === '⌫') buffer = buffer.slice(0, -1);
    else if (k === ',') { if (!buffer.includes(',')) buffer = (buffer || '0') + ','; }
    else if (!(buffer.includes(',') && buffer.split(',')[1].length >= 2) && buffer.length < 8) buffer += k;
    change = null; render();
  });
  document.querySelectorAll('[data-quick]').forEach(b => b.onclick = () => { buffer = (+b.dataset.quick / 100).toFixed(2).replace('.', ','); change = null; render(); });
  if ($('#split-minus')) {
    $('#split-minus').onclick = () => { split = Math.max(1, split - 1); render(); };
    $('#split-plus').onclick = () => { split = Math.min(20, split + 1); render(); };
    const use = $('#split-use'); if (use) use.onclick = () => { buffer = (part / 100).toFixed(2).replace('.', ','); render(); };
  }
  document.querySelectorAll('[data-method]').forEach(b => b.onclick = () => {
    const method = b.dataset.method, given = entered || due;
    const amount = Math.min(given, due);
    if (method === 'card' && given > due) { toast('Con tarjeta no se puede cobrar más del pendiente', true); return; }
    const back = method === 'cash' ? given - amount : 0;
    if (!confirm(`Cobrar ${money(amount)} ${method === 'cash' ? 'en efectivo' : 'con tarjeta'}${back ? ` · entregado ${money(given)} · cambio ${money(back)}` : ''}? (simulado)`)) return;
    runPay(() => POS.pay(a.account.id, [{method, amount_cents: amount}]), back);
  });
}
async function runPay(action, back = 0) {
  if (busy) return; busy = true;
  try { await action(); buffer = ''; change = back; if (split > 1) split -= 1; toast('Cobro registrado'); }
  catch (e) { toast(e.message, true); }
  finally { busy = false; await refreshDetail(); render(); }
}
async function closeTable() {
  if (!confirm(`¿Cerrar ${POS.label(table)}?`)) return;
  try { await POS.closeTable(table, detail.session.id); toast(POS.label(table) + ' cerrada'); table = null; screen = 'mesas'; detail = null; }
  catch (e) { toast(e.message, true); await refreshDetail(); }
  render();
}

// ---------------------------------------------------------------- arranque y sincronización
(async () => {
  try { await POS.init('pda'); render(); }
  catch (e) { $('#screen').innerHTML = `<p class="banner debt">No se pudo iniciar: ${esc(e.message)}. Inicia sesión desde la PDA clásica (/?view=pda) si el servidor no es la demo local.</p>`; return; }
  setInterval(async () => {
    const changed = await POS.poll();
    $('#net').classList.toggle('off', !S.online);
    if (screen === 'llevar') { if (changed && !sheetOpen) await Takeaway.refresh(); return; }   // la vista de pedidos para llevar se refresca sola y no pierde el formulario
    if (!changed || sheetOpen || busy) return;
    if (table) await refreshDetail();
    if (!(screen === 'cobro' && buffer)) render(); else header();
  }, 2000);
})();
