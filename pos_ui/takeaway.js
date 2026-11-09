'use strict';
// Pedidos para llevar en el comandero (PDA, vista integrada «🥡 Para llevar») y en el TPV (panel superpuesto).
// Reglas (las aplica el servidor): se confirma sin cobrar; precio e IVA quedan congelados al confirmar; se activa 15 min antes
// de la recogida y se reparte por puestos; se cobra SOLO al entregar. Los identificadores internos 9000–9999 nunca se muestran.
const Takeaway = (() => {
  const {esc, money} = POS;
  const STATUS = {scheduled: 'Programado', preparing: 'En preparación', ready: 'LISTO', delivered: 'Entregado', cancelled: 'Cancelado', no_show: 'No recogido'};
  const ICON = {scheduled: '🕒', preparing: '🍳', ready: '✅', delivered: '✔', cancelled: '✖', no_show: '⚠'};
  const FILTERS = [['active', 'Activos'], ['delivered', 'Entregados'], ['cancelled', 'Cancelados']];
  const DRAFT = 'guiti_tk_draft_v1';
  let host = null, embedded = false, hooks = {}, view = 'list', filter = 'active', detailId = null, form = null, timer = null, busy = false, last = null, overlay = null;
  try { form = JSON.parse(localStorage.getItem(DRAFT) || 'null'); } catch (_) { form = null; }
  if (form && form.id) form = null;

  const style = document.createElement('style');
  style.textContent = `.tkv{font:16px system-ui,sans-serif;color:#1c3029;box-sizing:border-box}.tkv *{box-sizing:border-box}
  .tkv.tkv-fixed{position:fixed;left:0;right:0;bottom:0;top:0;z-index:200;background:#f4f5f0;overflow:auto;padding:10px 12px 40px}
  .tkv .bar2{display:flex;gap:8px;align-items:center;justify-content:space-between;margin:0 0 10px}.tkv h2{margin:0;font-size:20px}
  .tkv button{min-height:52px;border:0;border-radius:12px;padding:0 16px;font:inherit;font-weight:700;background:#dfe8e0;color:#173a2f;cursor:pointer}
  .tkv button.pri{background:#1f6b4f;color:#fff}.tkv button.bad{background:#fbe0dc;color:#8a2a1b}.tkv button.on{background:#e1a856}.tkv button.wide{width:100%}
  .tkv button.newbtn{width:100%;min-height:60px;font-size:19px;box-shadow:0 2px 6px #1f6b4f55}
  .tkv .chips{display:flex;gap:8px;margin:10px 0}.tkv .chips button{flex:1;min-height:46px;padding:0 6px;font-size:15px}
  .tkv .card{background:#fff;border-radius:14px;padding:12px;margin:10px 0;box-shadow:0 1px 3px #0002;border-left:8px solid #cbd5cc}
  .tkv .row{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0}.tkv .row>*{flex:1 1 auto}
  .tkv input,.tkv select{width:100%;min-height:50px;font:inherit;border:1px solid #cdd9cf;border-radius:10px;padding:0 12px}
  .tkv label{display:block;font-weight:700;margin:10px 0 2px}.tkv .warn{color:#9b4a00;font-weight:700}.tkv .muted{color:#51655a}
  .tkv .msg{padding:10px;border-radius:10px;background:#e7f1ea;margin:8px 0}.tkv .msg.err{background:#fbe0dc;color:#8a2a1b}
  .tkv .tk-rowbtn{display:flex;width:100%;min-height:72px;align-items:center;gap:12px;padding:8px 6px;background:transparent;text-align:left;border-radius:10px}
  .tkv .tk-time{flex:0 0 74px;font-size:24px;font-weight:800;line-height:1}.tkv .tk-time small{display:block;font-size:12px;font-weight:600;color:#51655a;margin-top:3px}
  .tkv .tk-main{flex:1 1 auto;min-width:0;display:flex;flex-direction:column;gap:3px;align-items:flex-start}.tkv .tk-main b{display:block;font-size:18px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.tkv .tk-main small{color:#51655a}
  .tkv .tk-side{flex:0 0 auto;text-align:right;display:flex;flex-direction:column;gap:4px;align-items:flex-end}.tkv .tk-side b{font-size:17px}
  .tkv .chip{display:inline-block;border-radius:20px;padding:3px 10px;font-size:13px;font-weight:800;white-space:nowrap}
  .tkv .card.st-scheduled{border-left-color:#5b7fa6}.tkv .st-scheduled .chip{background:#dde8f4;color:#244a73}
  .tkv .card.st-preparing{border-left-color:#e0a020}.tkv .st-preparing .chip{background:#fff0c9;color:#7a5200}
  .tkv .card.st-ready{border-left-color:#1f8a4f}.tkv .st-ready .chip{background:#1f8a4f;color:#fff}
  .tkv .card.st-delivered{border-left-color:#8da398}.tkv .st-delivered .chip{background:#e5ebe7;color:#3c5348}
  .tkv .card.st-cancelled{border-left-color:#c76b61}.tkv .st-cancelled .chip{background:#f3d6d2;color:#8a2a1b}.tkv .st-cancelled .tk-time,.tkv .st-cancelled .tk-main b{text-decoration:line-through;color:#7a6560}
  .tkv .card.st-no_show{border-left-color:#b3261e}.tkv .st-no_show .chip{background:#b3261e;color:#fff}
  .tkv .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:8px}.tkv .grid button{min-height:64px;text-align:left;font-weight:600;font-size:15px}
  .tkv .line{display:flex;align-items:center;gap:6px;border-bottom:1px solid #e5ebe5;padding:6px 0}.tkv .line span{flex:1}.tkv .line button{min-height:44px;padding:0 12px}
  .tkv .dl{display:flex;justify-content:space-between;gap:10px;padding:6px 0;border-bottom:1px solid #eef1ee}.tkv .tk-big{font-size:22px;font-weight:800}
  .tkv details{margin:10px 0}.tkv summary{min-height:44px;display:flex;align-items:center;font-weight:700}`;
  document.head.appendChild(style);

  const hhmm = t => new Date(t * 1000).toLocaleTimeString('es-ES', {hour: '2-digit', minute: '2-digit'});
  const dayLabel = t => { const d = new Date(t * 1000), n = new Date(); return d.toDateString() === n.toDateString() ? 'hoy' : d.toLocaleDateString('es-ES', {weekday: 'short', day: '2-digit', month: '2-digit'}); };
  const inputDate = t => { const d = new Date(t * 1000), p = n => String(n).padStart(2, '0'); return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`; };
  const units = t => t.lines.reduce((n, l) => n + l.qty, 0);
  const amount = t => t.status === 'cancelled' ? `<s>${money(t.estimate_cents)}</s>` : t.status === 'scheduled' ? '≈ ' + money(t.estimate_cents)
    : t.account ? money(['ready', 'no_show'].includes(t.status) ? t.account.balance_cents : t.account.charged_cents) : money(t.estimate_cents);
  const saveDraft = () => { try { if (form && !form.id && !form.add) localStorage.setItem(DRAFT, JSON.stringify(form)); else localStorage.removeItem(DRAFT); } catch (_) {} };
  function say(text, error) { const m = host && host.querySelector('#tk-msg'); if (m) { m.className = 'msg' + (error ? ' err' : ''); m.textContent = text; m.hidden = !text; } }

  async function write(path, data) {   // mismo identificador si se repite la misma operación tras un corte
    const same = last && last.path === path && JSON.stringify(last.data) === JSON.stringify(data);
    const op = same ? last : {path, data, id: POS.uuid()};
    last = op;
    try { const r = await POS.api(path, data, op.id); last = null; return r; }
    catch (e) { if (e.status) last = null; say(e.message, true); throw e; }
  }

  // ---------------------------------------------------------------- montaje
  function ensureOverlay() {
    if (!overlay) { overlay = document.createElement('div'); overlay.id = 'tk-ov'; overlay.className = 'tkv tkv-fixed tkv-fixed-top'; overlay.setAttribute('role', 'dialog'); overlay.setAttribute('aria-modal', 'true'); document.body.appendChild(overlay); }
    return overlay;
  }
  async function open() {      // TPV: panel superpuesto
    host = ensureOverlay(); embedded = false; hooks = {}; host.hidden = false;
    await refresh(true);
    clearInterval(timer); timer = setInterval(() => { if (!host.hidden && !busy) refresh(); }, 5000);
  }
  function close() { if (overlay) overlay.hidden = true; clearInterval(timer); }
  async function mount(el, h) {      // PDA: vista integrada dentro de la propia pantalla
    host = el; embedded = true; hooks = h || {}; clearInterval(timer);
    host.className = 'tkv'; await refresh(true);
  }
  function unmount() { if (embedded) host = null; }
  async function refresh(force) {
    if (!host) return;
    if (view === 'form') { if (force || !host.querySelector('#f-confirm')) formView(); return; }
    if (view === 'detail') return detail(force);
    return list();
  }
  const mark = () => { if (hooks.onView) hooks.onView(view); };
  const topBar = title => embedded ? '' : `<div class="bar2"><h2>${title}</h2><button id="tk-x" aria-label="Cerrar">✕</button></div>`;
  const bindClose = () => { const x = host.querySelector('#tk-x'); if (x) x.onclick = close; };

  // ---------------------------------------------------------------- lista
  async function list() {
    view = 'list'; mark();
    let rows;
    try {
      const data = await POS.api('/api/erp/takeaways?scope=' + (filter === 'active' ? 'open' : 'all'));
      rows = data.takeaways;
    } catch (e) { if (host) host.innerHTML = `<p class="msg err">${esc(e.message)}</p>`; return; }
    if (!host) return;
    if (filter === 'active') rows = rows.filter(t => ['scheduled', 'preparing', 'ready', 'no_show'].includes(t.status)).sort((a, b) => a.pickup_at - b.pickup_at);
    else rows = rows.filter(t => t.status === filter).sort((a, b) => b.pickup_at - a.pickup_at);
    const cashier = POS.S.status.cashier;
    host.innerHTML = `${topBar('🥡 Para llevar')}<div id="tk-msg" class="msg" hidden></div>
      <button class="pri newbtn" id="tk-new">＋ Nuevo pedido</button>
      <div class="chips">${FILTERS.map(([k, l]) => `<button data-f="${k}" class="${filter === k ? 'on' : ''}">${l}</button>`).join('')}</div>
      ${filter === 'active' ? '<p class="muted" style="margin:0 0 4px">Ordenados por hora de recogida. Se cobra solo al recoger.</p>' : ''}
      ${rows.map(t => `<div class="card tk-card st-${t.status}" data-code="${esc(t.code)}">
        <button class="tk-rowbtn" data-open="${t.id}" aria-label="${esc(t.code)} ${esc(t.customer_name)}, ${STATUS[t.status]}">
          <span class="tk-time">${hhmm(t.pickup_at)}<small>${dayLabel(t.pickup_at)}</small></span>
          <span class="tk-main"><b>${esc(t.customer_name)}</b><small>${esc(t.code)} · ${units(t)} uds.${t.activated_late && ['preparing', 'ready'].includes(t.status) ? ' · ⚠' : ''}</small><span class="chip">${ICON[t.status]} ${STATUS[t.status]}</span></span>
          <span class="tk-side"><b>${amount(t)}</b></span></button>
        ${t.collectable && cashier ? `<button class="pri wide" data-a="collect" data-id="${t.id}" data-v="${t.version}">💶 Cobrar y entregar ${money(t.account.balance_cents)}</button>` : ''}</div>`).join('')
        || `<div class="card"><p class="muted" style="margin:0">${filter === 'active' ? 'No hay pedidos para llevar activos.' : 'Nada que mostrar.'}</p></div>`}`;
    bindClose();
    host.querySelector('#tk-new').onclick = () => startForm();
    host.querySelectorAll('[data-f]').forEach(b => b.onclick = () => { filter = b.dataset.f; list(); });
    host.querySelectorAll('[data-open]').forEach(b => b.onclick = () => { detailId = +b.dataset.open; detail(true); });
    host.querySelectorAll('[data-a="collect"]').forEach(b => b.onclick = () => collect(rows.find(t => t.id === +b.dataset.id)));
  }

  // ---------------------------------------------------------------- detalle
  async function detail(force) {
    view = 'detail'; mark();
    if (!force && busy) return;
    let t;
    try { t = (await POS.api('/api/erp/takeaways/' + detailId)).takeaway; } catch (e) { view = 'list'; await list(); say(e.message, true); return; }
    if (!host) return;
    const s = POS.S.status, cashier = s.cashier, manager = s.manager, canCancel = s.can_cancel;
    const b = [];
    if (t.collectable && cashier) b.push(`<button class="pri wide" data-a="collect">💶 Cobrar y entregar ${money(t.account.balance_cents)}</button>`);
    else if (t.collectable) b.push('<p class="warn" style="margin:0">Falta permiso de cobro: avisa a un encargado.</p>');
    if (t.status === 'scheduled') b.push('<button data-a="modify">✏ Modificar pedido</button>');
    if (t.status === 'preparing') b.push('<button data-a="add">＋ Añadir producto</button>');
    if (['scheduled', 'preparing', 'ready'].includes(t.status)) b.push(`<button class="bad" data-a="cancel">${t.status !== 'scheduled' && !canCancel ? '🔒 ' : ''}Cancelar pedido</button>`);
    if (manager && ['preparing', 'ready'].includes(t.status)) b.push('<button class="bad" data-a="noshow">No recogido</button>');
    const pend = Object.entries(t.pending).filter(([, n]) => n).map(([st, n]) => `${st} ${n}`).join(' · ');
    const total = t.lines.every(l => l.unit_cents != null) ? t.lines.reduce((n, l) => n + l.qty * l.unit_cents, 0) : null;
    host.innerHTML = `${topBar(esc(t.code))}<div id="tk-msg" class="msg" hidden></div>
      <button class="wide" id="tk-back" style="margin-bottom:8px">‹ Volver a pedidos</button>
      <div class="card st-${t.status}"><div class="bar2" style="margin:0"><b style="font-size:20px">${esc(t.customer_name)}</b><span class="chip">${ICON[t.status]} ${STATUS[t.status]}</span></div>
        <div class="muted">${esc(t.code)}${t.phone ? ' · ' + esc(t.phone) : ''}</div>
        <div class="tk-big">Recogida ${hhmm(t.pickup_at)} <small class="muted" style="font-size:14px">${dayLabel(t.pickup_at)}</small></div>
        ${t.activated_late && ['preparing', 'ready'].includes(t.status) ? '<div class="warn">⚠ Se activó con menos de 15 min de margen</div>' : ''}
        ${t.status === 'scheduled' ? `<div class="muted">Entra en preparación a las ${hhmm(t.pickup_at - 900)}</div>` : ''}
        ${t.notes ? `<div style="margin-top:6px"><i>${esc(t.notes)}</i></div>` : ''}
        ${t.status === 'cancelled' && t.cancel_reason ? `<div class="warn">Motivo: ${esc(t.cancel_reason)}</div>` : ''}
        ${t.status === 'delivered' && t.delivered_at ? `<div class="muted">Entregado y cobrado a las ${hhmm(t.delivered_at)}</div>` : ''}</div>
      <div class="card" style="border-left-color:#cbd5cc"><b>Productos</b>${t.lines.map(l => `<div class="dl"><span>${l.qty}× ${esc(l.product_name)}${l.note ? ' 💬 ' + esc(l.note) : ''}${l.supplements.length ? ' + ' + esc(l.supplements.join(', ')) : ''}</span><span>${l.unit_cents != null ? money(l.qty * l.unit_cents) : ''}</span></div>`).join('')}
        <div class="dl"><b>${total != null ? 'Total (precio fijado al confirmar)' : 'Total'}</b><b>${amount(t)}</b></div>
        ${pend ? `<div class="muted">Pendiente de preparar: ${esc(pend)}</div>` : ''}</div>
      <div class="row" style="flex-direction:column">${b.join('')}</div>
      <details><summary>Historial</summary>${(t.log || []).map(e => `<div class="muted">${new Date(e.at * 1000).toLocaleString('es-ES', {day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit'})} · ${esc(e.actor || 'sistema')} · ${esc(e.action)}</div>`).join('')}</details>`;
    bindClose();
    host.querySelector('#tk-back').onclick = () => { view = 'list'; list(); };
    host.querySelectorAll('[data-a]').forEach(btn => btn.onclick = () => act(btn.dataset.a, t));
  }

  async function collect(t) {
    busy = true;
    try {
      const cash = confirm(`Cobrar ${money(t.account.balance_cents)} y entregar a ${t.customer_name}.\n\nAceptar = EFECTIVO · Cancelar = otra opción`);
      const method = cash ? 'cash' : (confirm('¿Cobrar con TARJETA?') ? 'card' : null);
      if (!method) return;
      let tendered;
      if (method === 'cash') { const raw = prompt('Entregado por el cliente (vacío = importe justo)', ''); if (raw === null) return; if (raw.trim()) { tendered = POS.parseCents(raw); if (tendered === null) { say('Importe no válido', true); return; } } }
      const r = await write(`/api/erp/takeaways/${t.id}/collect`, {version: t.version, method, ...(tendered ? {tendered_cents: tendered} : {})});
      view = 'list'; busy = false; await list();
      say(`Cobrado ${money(r.amount_cents)}${r.change_cents ? ' · Cambio ' + money(r.change_cents) : ''}. Pedido entregado.`);
    } catch (_) { /* mensaje ya mostrado */ } finally { busy = false; }
  }

  async function act(action, t) {
    const base = `/api/erp/takeaways/${t.id}`;
    if (action === 'collect') return collect(t);
    busy = true;
    try {
      if (action === 'cancel') {
        const reason = prompt('Motivo de la cancelación'); if (!reason || !reason.trim()) return;
        await write(base + '/cancel', {version: t.version, reason: reason.trim()}); view = 'list'; busy = false; await list(); say('Pedido cancelado.');
      } else if (action === 'noshow') {
        const reason = prompt('Motivo (el cliente no ha venido)'); if (!reason || !reason.trim()) return;
        await write(base + '/no-show', {version: t.version, reason: reason.trim()}); view = 'list'; busy = false; await list(); say('Marcado como no recogido: queda pendiente de pago.');
      } else if (action === 'modify' || action === 'add') {
        form = {id: t.id, version: t.version, add: action === 'add', lines: action === 'add' ? [] : t.lines.map(l => ({name: l.product_name, qty: l.qty, note: l.note || '', supplements: l.supplements})),
                pickup: inputDate(t.pickup_at), name: t.customer_name, phone: t.phone || '', notes: t.notes || '', category: null, q: ''};
        busy = false; formView();
      }
    } catch (_) { /* mensaje ya mostrado */ } finally { busy = false; }
  }

  // ---------------------------------------------------------------- formulario (el borrador de un pedido nuevo se conserva)
  function startForm() {
    if (!form || form.id) form = {lines: [], pickup: inputDate(Date.now() / 1000 + 3600), name: '', phone: '', notes: '', category: null, q: ''};
    formView();
  }
  function formView() {
    view = 'form'; mark();
    const f = form, products = POS.S.products, cats = POS.S.categories.map(c => c.name);
    f.category = f.category || cats[0];
    const shown = f.q ? products.filter(p => p.name.toLowerCase().includes(f.q.toLowerCase())) : products.filter(p => p.category === f.category);
    const quick = [30, 45, 60, 90].map(m => `<button type="button" data-plus="${m}">+${m >= 60 ? (m / 60) + ' h' : m + ' min'}</button>`).join('');
    host.innerHTML = `${topBar(f.add ? 'Añadir productos' : f.id ? 'Modificar pedido' : 'Nuevo pedido')}<div id="tk-msg" class="msg" hidden></div>
      <button class="wide" id="tk-back" style="margin-bottom:6px">‹ ${f.id ? 'Volver al pedido' : 'Volver a pedidos (se guarda el borrador)'}</button>
      ${f.add ? '' : `<label>Nombre del cliente *</label><input id="f-name" value="${esc(f.name)}" maxlength="60" autocomplete="off">
      <div id="f-found"></div><label>Teléfono (opcional)</label><input id="f-phone" inputmode="tel" value="${esc(f.phone)}">
      <label>Recogida *</label><input id="f-pick" type="datetime-local" value="${f.pickup}"><div class="row">${quick}</div>
      <label>Observaciones</label><input id="f-notes" value="${esc(f.notes)}" maxlength="300">
      ${f.id ? '' : '<label style="display:flex;gap:8px;align-items:flex-start;font-weight:400"><input type="checkbox" id="f-agenda" style="width:auto;min-height:0;margin-top:4px"> Guardar en la agenda de clientes (ficha permanente). Sin marcar, el teléfono solo queda en este pedido y se borra a los 30 días.</label>'}`}
      <label>Productos</label><input id="f-q" placeholder="Buscar producto…" value="${esc(f.q)}"><div class="row">${cats.map(c => `<button type="button" class="${c === f.category && !f.q ? 'on' : ''}" data-cat="${esc(c)}">${esc(c)}</button>`).join('')}</div>
      <div class="grid">${shown.map(p => `<button type="button" data-prod="${esc(p.name)}">${esc(p.name)}<br><small>${money(p.price_cents)}</small></button>`).join('')}</div>
      <div class="card"><b>Pedido (${f.lines.reduce((n, l) => n + l.qty, 0)} uds.)</b>${f.lines.map((l, i) => `<div class="line"><span>${l.qty}× ${esc(l.name)}${l.note ? ' 💬' + esc(l.note) : ''}${l.supplements.length ? ' +' + esc(l.supplements.join(',')) : ''}</span>
        <button type="button" data-q="${i}" data-d="-1">−</button><button type="button" data-q="${i}" data-d="1">＋</button><button type="button" data-n="${i}">💬</button>${POS.S.supplements.map(s => `<button type="button" class="${l.supplements.includes(s.id) ? 'on' : ''}" data-s="${i}:${esc(s.id)}">${esc(s.name.replace('Extra ', '+'))}</button>`).join('')}</div>`).join('') || '<div>Toca un producto para añadirlo.</div>'}</div>
      <button class="pri wide" id="f-confirm">${f.add ? 'Enviar productos a preparación' : f.id ? 'Guardar cambios' : 'Confirmar pedido (sin cobrar)'}</button>`;
    bindClose();
    const keep = () => { if (!f.add) { f.name = host.querySelector('#f-name').value; f.phone = host.querySelector('#f-phone').value; f.pickup = host.querySelector('#f-pick').value; f.notes = host.querySelector('#f-notes').value; const a = host.querySelector('#f-agenda'); if (a) f.agenda = a.checked; } saveDraft(); };
    const redraw = () => { keep(); formView(); };
    if (!f.add) { const a = host.querySelector('#f-agenda'); if (a) a.checked = !!f.agenda; host.querySelectorAll('#f-name,#f-phone,#f-pick,#f-notes').forEach(i => i.addEventListener('input', keep)); }
    host.querySelector('#tk-back').onclick = () => { keep(); if (f.id) { view = 'detail'; detail(true); } else { view = 'list'; list(); } };
    host.querySelector('#f-q').oninput = ev => { keep(); f.q = ev.target.value; formView(); const q = host.querySelector('#f-q'); q.focus(); q.setSelectionRange(q.value.length, q.value.length); };
    host.querySelectorAll('[data-cat]').forEach(b => b.onclick = () => { f.category = b.dataset.cat; f.q = ''; redraw(); });
    host.querySelectorAll('[data-prod]').forEach(b => b.onclick = () => { const n = b.dataset.prod, same = f.lines.find(l => l.name === n && !l.note && !l.supplements.length); if (same) same.qty = Math.min(99, same.qty + 1); else f.lines.push({name: n, qty: 1, note: '', supplements: []}); redraw(); });
    host.querySelectorAll('[data-q]').forEach(b => b.onclick = () => { const l = f.lines[+b.dataset.q]; l.qty += +b.dataset.d; if (l.qty < 1) f.lines.splice(+b.dataset.q, 1); else l.qty = Math.min(99, l.qty); redraw(); });
    host.querySelectorAll('[data-n]').forEach(b => b.onclick = () => { const l = f.lines[+b.dataset.n], v = prompt('Observación (máx. 120)', l.note); if (v !== null) { l.note = v.trim().slice(0, 120); redraw(); } });
    host.querySelectorAll('[data-s]').forEach(b => b.onclick = () => { const [i, id] = b.dataset.s.split(':'), l = f.lines[+i]; l.supplements = l.supplements.includes(id) ? l.supplements.filter(x => x !== id) : [...l.supplements, id]; redraw(); });
    host.querySelectorAll('[data-plus]').forEach(b => b.onclick = () => { host.querySelector('#f-pick').value = inputDate(Date.now() / 1000 + +b.dataset.plus * 60); keep(); });
    if (host.querySelector('#f-name')) host.querySelector('#f-name').oninput = async ev => {
      keep(); const q = ev.target.value.trim(); f.customer = null; if (q.length < 3) { host.querySelector('#f-found').innerHTML = ''; return; }
      try { const found = (await POS.api('/api/erp/customers?q=' + encodeURIComponent(q))).customers.slice(0, 4); host.querySelector('#f-found').innerHTML = found.map(c => `<button type="button" data-c="${c.id}" data-n="${esc(c.name)}" data-p="${esc(c.phone || '')}" style="width:100%;margin:2px 0">${esc(c.name)} · ${esc(c.phone || '')}</button>`).join(''); host.querySelectorAll('[data-c]').forEach(b => b.onclick = () => { f.customer = +b.dataset.c; host.querySelector('#f-name').value = b.dataset.n; if (!b.dataset.p.startsWith('•')) host.querySelector('#f-phone').value = b.dataset.p; keep(); host.querySelector('#f-found').innerHTML = '<small>Cliente de la agenda seleccionado</small>'; }); } catch (_) {}
    };
    host.querySelector('#f-confirm').onclick = async () => {
      keep();
      if (!f.lines.length) { say('Añade al menos un producto.', true); return; }
      busy = true;
      try {
        let res;
        if (f.add) res = await write(`/api/erp/takeaways/${f.id}/modify`, {version: f.version, add_items: f.lines});
        else {
          const pick = new Date(f.pickup).getTime() / 1000;
          if (!f.name.trim() || !pick) { say('Indica nombre y hora de recogida.', true); busy = false; return; }
          if (f.id) res = await write(`/api/erp/takeaways/${f.id}/modify`, {version: f.version, customer_name: f.name, phone: f.phone || '', notes: f.notes || '', pickup_at: pick, items: f.lines});
          else res = await write('/api/erp/takeaways', {customer_name: f.name, ...(f.phone ? {phone: f.phone} : {}), pickup_at: pick, items: f.lines, ...(f.notes ? {notes: f.notes} : {}), ...(f.customer ? {customer_id: f.customer} : (f.agenda ? {save_customer: true} : {}))});
        }
        form = null; saveDraft(); busy = false; view = 'list'; await list();
        say(res.warning || (res.code ? `Pedido ${res.code} confirmado. Sin cobro hasta la recogida.` : 'Guardado.'), !!res.warning);
      } catch (_) { busy = false; }
    };
  }
  function back() {      // ‹ de la cabecera: del detalle o del formulario vuelve a la lista (el borrador del pedido nuevo se conserva)
    if (view === 'list' || !host) return false;
    if (view === 'form' && form) { try { const n = host.querySelector('#f-name'); if (n && !form.add) { form.name = n.value; form.phone = host.querySelector('#f-phone').value; form.pickup = host.querySelector('#f-pick').value; form.notes = host.querySelector('#f-notes').value; } saveDraft(); } catch (_) {} }
    view = 'list'; list(); return true;
  }
  return {open, close, mount, unmount, refresh, back, get view() { return view; }};
})();
