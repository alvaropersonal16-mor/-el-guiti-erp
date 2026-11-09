'use strict';
// ERP · Para llevar, Reservas, Clientes, Mensajes/Impresión, IVA y precios. Diseñado para móvil (390 px) y escritorio.
// Usa las funciones de erp.js (api, notice, page, escapeHtml, money) y de erp_menu.js (writeOnce).
(() => {
  const PAGES = {
    takeaway: ['🥡', 'Para llevar', renderTakeaway], reservations: ['📅', 'Reservas', renderReservations],
    customers: ['👥', 'Clientes', renderCustomers], messages: ['✉', 'Mensajes y cola', renderMessages], vat: ['％', 'IVA y precios', renderVat],
    documents: ['🧾', 'Facturas', renderDocuments], cash: ['💶', 'Caja y cierres', renderCash],
  };
  const e = escapeHtml;
  const STATUS = {scheduled: 'Programado', preparing: 'En preparación', ready: 'Listo', delivered: 'Entregado', cancelled: 'Cancelado', no_show: 'No recogido'};
  const RES = {pending: 'Pendiente', confirmed: 'Confirmada', cancelled: 'Cancelada', no_response: 'Sin respuesta', arrived: 'Presentada', no_show: 'No presentada'};
  const MSG = {pending: 'Pendiente', sending: 'Enviando', sent: 'Enviado', failed: 'Fallido', blocked: 'Bloqueado (sin consentimiento)', confirmed: 'Confirmación recibida', cancelled: 'Cancelación recibida / anulado', no_response: 'Sin respuesta'};
  const JOB = {pending: 'En cola', sending: 'Enviando', printed: 'Impreso', error: 'Error (reintento automático)', failed: 'Fallido', uncertain: 'Incierto: comprobar papel', cancelled: 'Sustituido'};
  // Fechas legibles en español: «Viernes, 13 de noviembre de 2026» (completa) y «vie, 13/11/2026» (corta). Nunca «11-13».
  const longDate = iso => { const t = new Date(iso + 'T12:00').toLocaleDateString('es-ES', {weekday: 'long', day: 'numeric', month: 'long', year: 'numeric'}); return t.charAt(0).toUpperCase() + t.slice(1); };
  const shortDate = iso => new Date(iso + 'T12:00').toLocaleDateString('es-ES', {weekday: 'short', day: '2-digit', month: '2-digit', year: 'numeric'});
  const time = t => new Date(t * 1000).toLocaleTimeString('es-ES', {hour: '2-digit', minute: '2-digit'});
  const day = t => new Date(t * 1000).toLocaleDateString('es-ES', {weekday: 'short', day: '2-digit', month: '2-digit'});
  const iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  const inputDate = t => { const d = new Date(t * 1000); return `${iso(d)}T${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`; };
  let current = null, catalog = null, form = null, resView = 'day', resDay = iso(new Date()), customerSel = null;
  const root = name => $('#' + name + '-body');
  const warn = (msg, bad = true) => notice(msg, bad);
  async function write(path, data) { try { return await writeOnce(path, data); } catch (err) { warn(err.message); throw err; } }
  const ask = (label, required = true) => { const v = prompt(label); if (v === null) return null; if (required && !v.trim()) { warn('Escribe un motivo.'); return null; } return v.trim(); };
  async function loadCatalog() { if (!catalog) catalog = await api('/api/erp/products'); return catalog; }

  // ---------------------------------------------------------------- navegación
  const nav = document.querySelector('nav[aria-label="Navegación principal"]');
  const content = document.querySelector('.content');
  for (const [name, [icon, title]] of Object.entries(PAGES)) {
    const button = document.createElement('button');
    button.className = 'nav'; button.dataset.page = name; button.innerHTML = `<span>${icon}</span> ${title}`;
    button.addEventListener('click', () => open(name));
    nav.insertBefore(button, nav.querySelector('[data-page="audit"]'));
    const section = document.createElement('section');
    section.id = name; section.className = 'page'; section.hidden = true;
    section.innerHTML = `<div class="heading"><div><p class="eyebrow">${e(title.toUpperCase())}</p><h1>${e(title)}</h1></div></div><div id="${name}-body"></div>`;
    content.appendChild(section);
  }
  async function open(name) { current = name; page(name); $('#breadcrumb').textContent = PAGES[name][1]; form = null; await render(); }
  async function render() { if (!current) return; try { await PAGES[current][2](); } catch (err) { root(current).innerHTML = `<p class="empty">${e(err.message)}</p>`; } }
  setInterval(() => { if (current && !$('#' + current).hidden && !form && !document.activeElement.closest?.('#' + current + ' form, #' + current + ' input, #' + current + ' textarea, #' + current + ' select')) render(); }, 10000);
  const tag = (text, cls = '') => `<span class="tag ${cls}">${e(text)}</span>`;

  // ---------------------------------------------------------------- Para llevar
  async function renderTakeaway() {
    const data = await api('/api/erp/takeaways?scope=open'); await loadCatalog();
    const r = root('takeaway');
    if (form && form.kind === 'takeaway') { takeawayForm(r); return; }
    const cards = data.takeaways.map(t => {
      const pend = Object.entries(t.pending).filter(([, n]) => n).map(([s, n]) => `${s} ${n}`).join(' · ');
      const mins = Math.round(t.due_in / 60);
      const lines = t.lines.map(l => `${l.qty}× ${e(l.product_name)}${l.note ? ' 💬 ' + e(l.note) : ''}${l.supplements.length ? ' + ' + e(l.supplements.join(', ')) : ''}`).join('<br>');
      const buttons = [];
      if (t.status === 'scheduled') buttons.push(['modify', 'Modificar'], ['cancel', 'Cancelar']);
      if (t.status === 'preparing') buttons.push(['add', 'Añadir producto'], ['cancel', 'Cancelar']);
      if (t.collectable) buttons.push(['collect', 'Cobrar y entregar']);
      if (['preparing', 'ready'].includes(t.status) && identity.manager) buttons.push(['noshow', 'No recogido']);
      if (t.status === 'ready' && !t.collectable) buttons.push(['cancel', 'Cancelar']);
      return `<div class="card ops-card ${t.activated_late ? 'urgent' : ''}"><div class="ops-head"><b>${e(t.code)} · ${e(t.customer_name)}</b>${tag(STATUS[t.status], t.status)}</div>
        <p class="ops-big">Recogida ${day(t.pickup_at)} ${time(t.pickup_at)} <small>${t.status === 'scheduled' ? `(se activa a las ${time(t.pickup_at - 900)})` : mins >= 0 ? `(en ${mins} min)` : `(hace ${-mins} min)`}</small></p>
        ${t.activated_late ? '<p class="ops-warn">⚠ Activado con menos de 15 min de margen</p>' : ''}${t.overdue ? '<p class="ops-warn">⏰ Pasan de la hora de recogida</p>' : ''}
        <p>${lines}</p>${t.notes ? `<p><i>${e(t.notes)}</i></p>` : ''}${pend ? `<p class="muted">Pendiente de preparar: ${e(pend)}</p>` : ''}
        <p><b>${t.account ? money(t.account.balance_cents) + ' a cobrar al recoger' : '≈ ' + money(t.estimate_cents) + ' (estimado)'}</b>${t.phone ? ` · ${e(t.phone)}` : ''}</p>
        <div class="ops-actions">${buttons.map(([a, l]) => `<button class="${a === 'collect' ? 'primary' : 'secondary'}" data-a="${a}" data-id="${t.id}" data-v="${t.version}">${l}</button>`).join('')}</div></div>`;
    }).join('') || '<div class="card"><p class="empty">No hay pedidos para llevar abiertos.</p></div>';
    r.innerHTML = `<p><button class="primary" id="tk-new">+ Nuevo pedido para llevar</button></p><p class="muted">Se cobra solo al recoger. Se envía a cocina, montaditos y barra 15 minutos antes de la hora.</p>${cards}`;
    $('#tk-new').onclick = () => { form = {kind: 'takeaway', lines: [], pickup: inputDate(Date.now() / 1000 + 3600), name: '', phone: '', notes: '', customer: null}; render(); };
    r.querySelectorAll('[data-a]').forEach(b => b.onclick = () => takeawayAction(b.dataset.a, +b.dataset.id, +b.dataset.v, data.takeaways.find(t => t.id === +b.dataset.id)));
  }
  async function takeawayAction(action, id, version, t) {
    const base = `/api/erp/takeaways/${id}`;
    try {
      if (action === 'cancel') { const reason = ask('Motivo de la cancelación'); if (!reason) return; await write(base + '/cancel', {version, reason}); warn('Pedido cancelado.', false); }
      if (action === 'noshow') { const reason = ask('Motivo (el cliente no ha recogido el pedido)'); if (!reason) return; await write(base + '/no-show', {version, reason}); warn('Marcado como no recogido: queda pendiente de pago.', false); }
      if (action === 'collect') {
        const method = confirm(`Cobrar ${money(t.account.balance_cents)} al recoger.\n\nAceptar = EFECTIVO · Cancelar = elegir TARJETA`) ? 'cash' : (confirm('¿Cobrar con TARJETA?') ? 'card' : null);
        if (!method) return;
        const r = await write(base + '/collect', {version, method}); warn(`Cobrado ${money(r.amount_cents)} (${method === 'cash' ? 'efectivo' : 'tarjeta'}) y entregado.`, false);
      }
      if (action === 'modify') { form = {kind: 'takeaway', id, version, lines: t.lines.map(l => ({name: l.product_name, qty: l.qty, note: l.note || '', supplements: l.supplements})), pickup: inputDate(t.pickup_at), name: t.customer_name, phone: t.phone || '', notes: t.notes || '', customer: t.customer_id}; }
      if (action === 'add') { form = {kind: 'takeaway', id, version, add: true, lines: [], pickup: inputDate(t.pickup_at), name: t.customer_name, phone: t.phone || '', notes: t.notes || ''}; }
    } catch (_) { /* aviso ya mostrado */ }
    await render();
  }
  function takeawayForm(r) {
    const f = form, cats = [...new Set(catalog.products.map(p => p.category))];
    r.innerHTML = `<form class="card ops-form" id="tk-form"><h2>${f.add ? 'Añadir productos' : f.id ? 'Modificar pedido' : 'Nuevo pedido para llevar'}</h2>
      ${f.add ? '' : `<label>Buscar cliente existente <input id="tk-search" placeholder="Nombre o teléfono" autocomplete="off"></label><div id="tk-found"></div>
      <label>Nombre del cliente * <input id="tk-name" value="${e(f.name)}" maxlength="60" required></label><label>Teléfono <input id="tk-phone" inputmode="tel" value="${e(f.phone)}"></label>
      <label>Fecha y hora de recogida * <input id="tk-pickup" type="datetime-local" value="${f.pickup}" required></label><label>Observaciones <input id="tk-notes" value="${e(f.notes)}" maxlength="300"></label>
      ${f.id ? '' : '<label class="ops-check"><input type="checkbox" id="tk-save"> Guardar al cliente en la agenda (ficha permanente; necesita teléfono). Sin marcar, solo se guardan nombre y teléfono en este pedido y se borran a los 30 días.</label>'}`}
      <h3>Productos</h3><div class="ops-row"><select id="tk-cat">${cats.map(c => `<option>${e(c)}</option>`).join('')}</select><select id="tk-prod"></select><input id="tk-qty" type="number" min="1" max="99" value="1" aria-label="Cantidad"><input id="tk-note" placeholder="Observación" maxlength="120"></div>
      <div class="ops-row">${catalog.supplements.map(s => `<label><input type="checkbox" data-sup="${e(s.id)}"> ${e(s.name)} (${money(s.price_cents)})</label>`).join('')}</div>
      <p><button type="button" class="secondary" id="tk-add">+ Añadir a la lista</button></p><div id="tk-lines"></div>
      <div class="ops-actions"><button class="primary" type="submit">${f.id && !f.add ? 'Guardar cambios' : f.add ? 'Enviar productos' : 'Confirmar pedido (sin cobrar)'}</button><button type="button" class="secondary" id="tk-cancel">Volver</button></div></form>`;
    const fillProducts = () => { $('#tk-prod').innerHTML = catalog.products.filter(p => p.category === $('#tk-cat').value).map(p => `<option>${e(p.name)}</option>`).join(''); };
    const showLines = () => { $('#tk-lines').innerHTML = f.lines.map((l, i) => `<div class="account-row"><span>${l.qty}× ${e(l.name)} ${l.supplements.length ? '+' + e(l.supplements.join(',')) : ''} ${l.note ? '💬 ' + e(l.note) : ''}</span><button type="button" class="secondary" data-rm="${i}">Quitar</button></div>`).join('') || '<p class="muted">Aún no hay productos.</p>'; $('#tk-lines').querySelectorAll('[data-rm]').forEach(b => b.onclick = () => { f.lines.splice(+b.dataset.rm, 1); showLines(); }); };
    $('#tk-cat').onchange = fillProducts; fillProducts(); showLines();
    $('#tk-add').onclick = () => { f.lines.push({name: $('#tk-prod').value, qty: Math.max(1, Math.min(99, +$('#tk-qty').value || 1)), note: $('#tk-note').value.trim(), supplements: [...r.querySelectorAll('[data-sup]:checked')].map(c => c.dataset.sup)}); $('#tk-note').value = ''; r.querySelectorAll('[data-sup]').forEach(c => c.checked = false); showLines(); };
    $('#tk-cancel').onclick = () => { form = null; render(); };
    if ($('#tk-search')) $('#tk-search').oninput = async ev => {
      const q = ev.target.value.trim(); if (q.length < 2) { $('#tk-found').innerHTML = ''; return; }
      try { const found = (await api('/api/erp/customers?q=' + encodeURIComponent(q))).customers; $('#tk-found').innerHTML = found.map(c => `<button type="button" class="secondary" data-c="${c.id}" data-n="${e(c.name)}" data-p="${e(c.phone || '')}">${e(c.name)} · ${e(c.phone || 'sin teléfono')}</button>`).join('') || '<small>Sin coincidencias: se creará al guardar si hay teléfono.</small>'; $('#tk-found').querySelectorAll('[data-c]').forEach(b => b.onclick = () => { f.customer = +b.dataset.c; $('#tk-name').value = b.dataset.n; if (!b.dataset.p.startsWith('•')) $('#tk-phone').value = b.dataset.p; $('#tk-found').innerHTML = `<small>Cliente seleccionado: ${e(b.dataset.n)}</small>`; }); } catch (_) {}
    };
    $('#tk-form').onsubmit = async ev => {
      ev.preventDefault();
      if (!f.lines.length) { warn('Añade al menos un producto.'); return; }
      try {
        if (f.add) { await write(`/api/erp/takeaways/${f.id}/modify`, {version: f.version, add_items: f.lines}); warn('Productos enviados a preparación.', false); }
        else {
          const body = {customer_name: $('#tk-name').value, phone: $('#tk-phone').value || undefined, pickup_at: new Date($('#tk-pickup').value).getTime() / 1000, items: f.lines, notes: $('#tk-notes').value || undefined};
          if (f.customer) body.customer_id = f.customer; else if ($('#tk-save') && $('#tk-save').checked) body.save_customer = true;
          const res = f.id ? await write(`/api/erp/takeaways/${f.id}/modify`, {version: f.version, customer_name: body.customer_name, phone: body.phone || '', notes: body.notes || '', pickup_at: body.pickup_at, items: body.items}) : await write('/api/erp/takeaways', body);
          warn(res.warning || (f.id ? 'Pedido modificado.' : `Pedido ${res.code} confirmado. Sin cobro hasta la recogida.`), !!res.warning);
        }
        form = null;
      } catch (_) { return; }
      render();
    };
  }

  // ---------------------------------------------------------------- Reservas
  async function renderReservations() {
    const r = root('reservations');
    if (form && form.kind === 'reservation') { reservationForm(r); return; }
    const start = new Date(resDay + 'T12:00'); const end = new Date(start); end.setDate(end.getDate() + (resView === 'week' ? 6 : 0));
    let data, title = '';
    if (resView === 'upcoming') data = await api('/api/erp/reservations/upcoming');
    else if (resView === 'pending') data = await api('/api/erp/crm/pending-confirmations');
    else data = await api(`/api/erp/reservations?from=${iso(start)}&to=${iso(end)}`);
    const edit = data.can_edit;
    const tabs = [['day', 'Día'], ['week', 'Semana'], ['upcoming', 'Próximas'], ['pending', 'Por confirmar']];
    const slots = (data.slots || []).map(s => `<span class="tag ${s.used >= s.capacity ? 'error' : ''}">${shortDate(s.date)} ${s.time}: ${s.used}/${s.capacity}</span>`).join(' ');
    const rows = data.reservations.map(x => {
      const m = x.reminder;
      const actions = !edit ? '' : [x.status !== 'arrived' && x.status !== 'cancelled' ? ['confirmed', 'Confirmar'] : null, ['arrived', 'Presentada'], ['no_show', 'No presentada'], ['cancelled', 'Cancelar']]
        .filter(Boolean).filter(([s]) => s !== x.status).map(([s, l]) => `<button class="secondary" data-st="${s}" data-id="${x.id}" data-v="${x.version}">${l}</button>`).join('') + `<button class="secondary" data-mod="${x.id}">Editar</button>`;
      return `<div class="card ops-card"><div class="ops-head"><b class="res-date">${longDate(x.date)} · ${x.time}</b>${tag(RES[x.status], x.status)}</div>
        <p class="res-who"><b>${e(x.customer_name)}</b> · ${x.party} persona${x.party === 1 ? '' : 's'}</p>
        <p>${e(x.phone || 'sin teléfono')}${x.notes ? ' · <i>' + e(x.notes) + '</i>' : ''}</p>${m ? `<p class="muted">Recordatorio: ${e(MSG[m.status] || m.status)}${m.error ? ' — ' + e(m.error) : ''}</p>` : ''}
        <div class="ops-actions">${actions}${edit && m && ['sent', 'no_response'].includes(m.status) ? `<button class="secondary" data-reply="${x.id}">Simular respuesta</button>` : ''}<button class="secondary" data-hist="${x.id}">Historial</button></div><div id="h${x.id}"></div></div>`;
    }).join('') || '<div class="card"><p class="empty">No hay reservas en este periodo.</p></div>';
    r.innerHTML = `<div class="ops-tabs">${tabs.map(([k, l]) => `<button class="${resView === k ? 'primary' : 'secondary'}" data-view="${k}">${l}</button>`).join('')}${edit ? '<button class="primary" id="rs-new">+ Nueva reserva</button>' : ''}</div>
      ${['day', 'week'].includes(resView) ? `<p class="ops-row"><button class="secondary" id="rs-prev">‹</button><input type="date" id="rs-date" value="${resDay}"><button class="secondary" id="rs-next">›</button></p><p>${slots || '<small class="muted">Sin franjas configuradas este día.</small>'}</p>` : ''}${rows}
      ${edit && identity.manager ? '<p><button class="secondary" id="rs-slots">Franjas y capacidad</button></p><div id="rs-slotbox"></div>' : ''}`;
    r.querySelectorAll('[data-view]').forEach(b => b.onclick = () => { resView = b.dataset.view; render(); });
    const shift = n => { const d = new Date(resDay + 'T12:00'); d.setDate(d.getDate() + n * (resView === 'week' ? 7 : 1)); resDay = iso(d); render(); };
    if ($('#rs-prev')) { $('#rs-prev').onclick = () => shift(-1); $('#rs-next').onclick = () => shift(1); $('#rs-date').onchange = ev => { resDay = ev.target.value; render(); }; }
    if ($('#rs-new')) $('#rs-new').onclick = () => { form = {kind: 'reservation', date: resDay, time: '20:30', party: 2, name: '', phone: '', notes: '', consent: false, customer: null}; render(); };
    r.querySelectorAll('[data-st]').forEach(b => b.onclick = async () => {
      let reason; if (b.dataset.st === 'cancelled') { reason = ask('Motivo de la cancelación'); if (!reason) return; }
      try { await write(`/api/erp/reservations/${b.dataset.id}/status`, {version: +b.dataset.v, status: b.dataset.st, ...(reason ? {reason} : {})}); } catch (_) {} render(); });
    r.querySelectorAll('[data-mod]').forEach(b => b.onclick = () => { const x = data.reservations.find(y => y.id === +b.dataset.mod); form = {kind: 'reservation', id: x.id, version: x.version, date: x.date, time: x.time, party: x.party, name: x.customer_name, phone: '', notes: x.notes || '', consent: false}; render(); });
    r.querySelectorAll('[data-reply]').forEach(b => b.onclick = async () => { const t = prompt('Simulación de respuesta del cliente: 1 = confirmar, 2 = cancelar'); if (!t) return; try { await write('/api/erp/messaging/simulate-reply', {reservation_id: +b.dataset.reply, text: t.trim()}); } catch (_) {} render(); });
    r.querySelectorAll('[data-hist]').forEach(b => b.onclick = async () => { const d = await api('/api/erp/reservations/' + b.dataset.hist); $('#h' + b.dataset.hist).innerHTML = '<ul class="ops-hist">' + d.history.map(h => `<li>${new Date(h.at * 1000).toLocaleString('es-ES')} · ${e(h.actor || 'sistema')} · ${e(h.action)} ${e(h.detail || '')}</li>`).join('') + '</ul>'; });
    if ($('#rs-slots')) $('#rs-slots').onclick = slotEditor;
  }
  async function slotEditor() {
    const d = await api('/api/erp/reservations/slots'), names = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom'];
    $('#rs-slotbox').innerHTML = `<div class="card">${d.slots.map(s => `<div class="account-row"><span>${s.weekday !== null ? names[s.weekday] : shortDate(s.date)} ${s.time}</span><label>Capacidad <input type="number" min="1" max="500" value="${s.capacity}" data-cap="${s.id}"></label><label><input type="checkbox" data-act="${s.id}" ${s.active ? 'checked' : ''}> activa</label></div>`).join('')}
      <div class="ops-row"><select id="sl-day">${names.map((n, i) => `<option value="${i}">${n}</option>`).join('')}</select><input id="sl-time" value="20:30" size="5"><input id="sl-cap" type="number" value="${d.default_capacity}" min="1"><button class="primary" id="sl-add">Añadir franja semanal</button></div><small class="muted">La capacidad cuenta reservas por franja, no mesas físicas.</small></div>`;
    document.querySelectorAll('[data-cap]').forEach(i => i.onchange = async () => { try { await write('/api/erp/reservations/slots/' + i.dataset.cap, {capacity: +i.value}); warn('Capacidad guardada.', false); } catch (_) {} });
    document.querySelectorAll('[data-act]').forEach(i => i.onchange = async () => { try { await write('/api/erp/reservations/slots/' + i.dataset.act, {active: i.checked}); } catch (_) {} });
    $('#sl-add').onclick = async () => { try { await write('/api/erp/reservations/slots', {weekday: +$('#sl-day').value, time: $('#sl-time').value, capacity: +$('#sl-cap').value}); slotEditor(); } catch (_) {} };
  }
  function reservationForm(r) {
    const f = form;
    r.innerHTML = `<form class="card ops-form" id="rs-form"><h2>${f.id ? 'Modificar reserva' : 'Nueva reserva'}</h2>
      ${f.id ? '' : '<label>Buscar cliente existente <input id="rs-search" placeholder="Nombre o teléfono" autocomplete="off"></label><div id="rs-found"></div>'}
      <label>Cliente * <input id="rs-name" value="${e(f.name)}" required maxlength="60"></label><label>Teléfono ${f.id ? '(vacío = sin cambios)' : ''} <input id="rs-phone" inputmode="tel" value="${e(f.phone)}"></label>
      <div class="ops-row"><label>Fecha * <input type="date" id="rs-d" value="${f.date}" required></label><label>Hora * <input type="time" id="rs-t" value="${f.time}" required></label><label>Personas * <input type="number" id="rs-n" min="1" max="100" value="${f.party}" required></label></div>
      <label>Observaciones <input id="rs-notes" value="${e(f.notes)}" maxlength="300"></label>
      ${f.id ? '' : '<label class="ops-check"><input type="checkbox" id="rs-save"> Guardar al cliente en la agenda (ficha permanente)</label>'}
      ${f.id ? '' : '<label class="ops-check"><input type="checkbox" id="rs-consent"> El cliente acepta recibir por mensaje el recordatorio de ESTA reserva (se registra el consentimiento)</label>'}
      <div class="ops-actions"><button class="primary" type="submit">Guardar reserva</button><button type="button" class="secondary" id="rs-cancel">Volver</button></div></form>`;
    $('#rs-cancel').onclick = () => { form = null; render(); };
    if ($('#rs-search')) $('#rs-search').oninput = async ev => {
      const q = ev.target.value.trim(); if (q.length < 2) { $('#rs-found').innerHTML = ''; return; }
      try { const found = (await api('/api/erp/customers?q=' + encodeURIComponent(q))).customers; $('#rs-found').innerHTML = found.map(c => `<button type="button" class="secondary" data-c="${c.id}" data-n="${e(c.name)}">${e(c.name)} · ${e(c.phone || '')} · ${c.visits} visitas, ${c.absences} ausencias</button>`).join(''); $('#rs-found').querySelectorAll('[data-c]').forEach(b => b.onclick = () => { f.customer = +b.dataset.c; $('#rs-name').value = b.dataset.n; $('#rs-phone').value = ''; $('#rs-found').innerHTML = `<small>Cliente seleccionado: ${e(b.dataset.n)}</small>`; }); } catch (_) {}
    };
    $('#rs-form').onsubmit = async ev => {
      ev.preventDefault();
      const body = {date: $('#rs-d').value, time: $('#rs-t').value, party: +$('#rs-n').value, notes: $('#rs-notes').value || undefined};
      try {
        let res;
        if (f.id) { Object.assign(body, {version: f.version, customer_name: $('#rs-name').value}); if ($('#rs-phone').value) body.phone = $('#rs-phone').value; res = await write('/api/erp/reservations/' + f.id, body); }
        else {
          if (f.customer) body.customer_id = f.customer; else { body.customer_name = $('#rs-name').value; body.phone = $('#rs-phone').value || undefined; }
          if ($('#rs-save').checked && !f.customer) body.save_customer = true;
          if ($('#rs-consent').checked) { body.consent_messages = true; body.consent_source = 'phone'; }
          try { res = await write('/api/erp/reservations', body); } catch (err) { if (err.status === 409 && /Franja completa/.test(err.message) && identity.manager && confirm(err.message + '\n\n¿Forzar la reserva igualmente?')) res = await write('/api/erp/reservations', {...body, override: true}); else throw err; }
        }
        warn(res.warning || 'Reserva guardada.', !!res.warning); form = null;
      } catch (_) { return; }
      render();
    };
  }

  // ---------------------------------------------------------------- Clientes
  async function renderCustomers() {
    const r = root('customers'); const status = await api('/api/erp/status');
    r.innerHTML = `<div class="card ops-form"><label>Buscar por nombre o teléfono <input id="cu-q" placeholder="Mínimo 2 letras o cifras" autocomplete="off" value="${e(customerSel?.q || '')}"></label>
      <p class="muted">Datos personales protegidos: el teléfono se oculta sin permiso de reservas. La agenda no se usa para publicidad.</p></div><div id="cu-list"></div><div id="cu-detail"></div>
      <p><button class="secondary" id="cu-new">+ Nuevo cliente</button> ${identity.manager ? '<button class="secondary" id="cu-ret">Retención de datos</button>' : ''}</p><div id="cu-extra"></div>`;
    const list = async () => {
      const q = $('#cu-q').value.trim(); customerSel = {q};
      const d = await api('/api/erp/customers?q=' + encodeURIComponent(q));
      $('#cu-list').innerHTML = d.customers.map(c => `<div class="card ops-card"><div class="ops-head"><b>${e(c.name)}</b><small>${e(c.phone || 'sin teléfono')}</small></div><p class="muted">${c.visits} visitas · ${c.absences} ausencias · ${c.takeaway_orders} pedidos para llevar${c.last_visit ? ' · última visita ' + day(c.last_visit) : ''}</p>${d.can_edit ? `<button class="secondary" data-open="${c.id}">Abrir ficha</button>` : ''}</div>`).join('') || (q.length >= 2 ? '<p class="empty">Sin resultados.</p>' : '');
      $('#cu-list').querySelectorAll('[data-open]').forEach(b => b.onclick = () => customerDetail(+b.dataset.open));
    };
    $('#cu-q').oninput = list; if (customerSel?.q) list();
    $('#cu-new').onclick = async () => {
      const name = ask('Nombre del cliente'); if (!name) return; const phone = prompt('Teléfono (opcional)') || undefined;
      try { await write('/api/erp/customers', {name, ...(phone ? {phone} : {})}); warn('Cliente creado.', false); $('#cu-q').value = name; list(); } catch (_) {}
    };
    if ($('#cu-ret')) $('#cu-ret').onclick = async () => { const d = await api('/api/erp/customers/retention'); $('#cu-extra').innerHTML = `<div class="card"><h3>Sin actividad en ${d.retention_months} meses</h3>${d.candidates.map(c => `<div class="account-row"><span>${e(c.name)} · ${day(c.last_activity)}</span><button class="secondary" data-anon="${c.id}">Anonimizar</button></div>`).join('') || '<p class="empty">Ninguno.</p>'}<small>Nada se borra automáticamente: lo decide una persona.</small></div>`; $('#cu-extra').querySelectorAll('[data-anon]').forEach(b => b.onclick = () => anonymizeCustomer(+b.dataset.anon)); };
  }
  async function anonymizeCustomer(id) {
    const reason = ask('Motivo (p. ej. solicitud del cliente). Se borrarán nombre, teléfono y notas de forma irreversible.'); if (!reason || !confirm('¿Anonimizar definitivamente a este cliente?')) return;
    try { await write(`/api/erp/customers/${id}/anonymize`, {reason}); warn('Cliente anonimizado.', false); } catch (_) {} render();
  }
  async function customerDetail(id) {
    const c = (await api('/api/erp/customers/' + id)).customer;
    $('#cu-detail').innerHTML = `<div class="card ops-card"><div class="ops-head"><h2>${e(c.name)}</h2><button class="secondary" id="cd-close">Cerrar</button></div><p>${e(c.phone || 'sin teléfono')} ${c.consent_messages ? tag('Acepta recordatorios', 'ok') : tag('Sin consentimiento de mensajes')}</p>
      <p><b>Preferencias:</b> ${e(c.preferences || '—')}<br><b>Observaciones:</b> ${e(c.notes || '—')}</p>
      <p>${c.visits} visitas · ${c.absences} ausencias · ${c.takeaway_orders} pedidos para llevar</p>
      <div class="ops-actions"><button class="secondary" id="cd-edit">Editar</button><button class="secondary" id="cd-consent">Registrar consentimiento</button>${identity.manager ? '<button class="secondary" id="cd-anon">Anonimizar</button>' : ''}</div>
      <h3>Reservas</h3>${c.reservations.map(x => `<div>${shortDate(x.date)} ${x.time} · ${x.party} pers. · ${RES[x.status]}</div>`).join('') || '<small>Ninguna</small>'}
      <h3>Pedidos para llevar</h3>${c.takeaways.map(x => `<div>${e(x.code)} · ${day(x.pickup_at)} · ${STATUS[x.status]}</div>`).join('') || '<small>Ninguno</small>'}
      <h3>Consentimientos</h3>${c.consents.map(k => `<div>${new Date(k.at * 1000).toLocaleDateString('es-ES')} · ${k.purpose === 'reservation_messages' ? 'Mensajes de reserva' : 'Conservar datos'}: <b>${k.granted ? 'concedido' : 'retirado'}</b> (${e(k.source)}, ${e(k.actor || '')})</div>`).join('') || '<small>Sin registros</small>'}</div>`;
    $('#cd-close').onclick = () => { $('#cu-detail').innerHTML = ''; };
    $('#cd-edit').onclick = async () => { const name = prompt('Nombre', c.name); if (name === null) return; const phone = prompt('Teléfono (vacío = quitar)', c.phone || ''); const prefs = prompt('Preferencias que el cliente ha facilitado', c.preferences || ''); const notes = prompt('Observaciones', c.notes || ''); try { await write('/api/erp/customers/' + id, {name, phone: phone || '', preferences: prefs || '', notes: notes || ''}); warn('Ficha guardada.', false); customerDetail(id); } catch (_) {} };
    $('#cd-consent').onclick = async () => { const granted = confirm('Aceptar = el cliente CONCEDE recibir recordatorios de sus reservas.\nCancelar = el cliente lo RETIRA.'); try { await write(`/api/erp/customers/${id}/consent`, {purpose: 'reservation_messages', granted, source: 'in_person'}); warn('Consentimiento registrado.', false); customerDetail(id); } catch (_) {} };
    if ($('#cd-anon')) $('#cd-anon').onclick = () => anonymizeCustomer(id);
  }

  // ---------------------------------------------------------------- Mensajes e impresión
  async function renderMessages() {
    const r = root('messages'); let box = '', settings = null;
    try { box = await api('/api/erp/crm/outbox'); settings = (await api('/api/erp/crm/settings')).settings; } catch (_) { box = null; }
    const queue = await api('/api/erp/print/queue');
    const staff = identity.role === 'admin' ? (await api('/api/erp/permissions/manager')).users : [];
    r.innerHTML = `<div class="card"><h2>Recordatorios de reservas</h2><p class="banner">Proveedor: <b>simulador</b>. No se envía ningún mensaje real (requiere Internet y un proveedor autorizado: ver RECORDATORIOS_RESERVAS.md).</p>
      ${box ? `<p class="muted">${Object.entries(box.counts).map(([k, n]) => `${MSG[k] || k}: ${n}`).join(' · ') || 'Sin mensajes'}</p>${box.messages.map(m => `<div class="account-row"><span><b>${e(m.customer_name)}</b> ${shortDate(m.date)} ${m.time}<br><small>${e(m.body)}</small></span>${tag(MSG[m.status] || m.status, m.status)}${m.error ? `<small>${e(m.error)}</small>` : ''}</div>`).join('')}
      ${settings ? `<label><input type="checkbox" id="ms-sound" ${settings.takeaway_alert_sound === '1' ? 'checked' : ''}> Aviso sonoro al activarse un pedido para llevar</label><label>Pitidos por aviso (0–10) <input type="number" id="ms-repeat" min="0" max="10" value="${e(settings.takeaway_alert_repeat)}" style="width:80px"></label><label><input type="checkbox" id="ms-on" ${settings.reminders_enabled === '1' ? 'checked' : ''}> Recordatorios activos</label>` : ''}` : '<p class="empty">Sin permiso para ver los mensajes.</p>'}</div>
      <div class="card"><h2>Cola de impresión</h2><p class="muted">${Object.entries(queue.counts).map(([k, n]) => `${JOB[k] || k}: ${n}`).join(' · ') || 'Sin trabajos'}${queue.attention ? ` · <b>${queue.attention} requieren atención</b>` : ''}</p>
      ${queue.jobs.map(j => `<div class="account-row"><span><b>${e(j.title)}</b><br><small>${e(j.printer)} · ${time(j.created)}${j.error ? ' · ' + e(j.error) : ''}</small></span>${tag(JOB[j.status] || j.status, j.status)}<span>${['uncertain', 'failed', 'error'].includes(j.status) ? `<button class="secondary" data-res="${j.id}">Ya salió</button><button class="secondary" data-re="${j.id}">Reimprimir</button>` : j.status === 'printed' && identity.manager ? `<button class="secondary" data-re="${j.id}" data-p="1">Copia</button>` : ''}</span></div>`).join('')}</div>`;
    if (staff.length) {
      r.insertAdjacentHTML('beforeend', `<div class="card"><h2>Quién puede gestionar reservas y agenda</h2><p class="muted">Administración y encargados siempre pueden. Al resto se les oculta el teléfono de los clientes.</p>${staff.map(u => `<label class="ops-check"><input type="checkbox" data-rp="${u.id}" ${u.reservations ? 'checked' : ''}> ${e(u.username)}</label>`).join('')}</div>`);
      r.querySelectorAll('[data-rp]').forEach(c => c.onchange = async () => { try { await write('/api/erp/permissions/reservations', {user_id: +c.dataset.rp, enabled: c.checked}); warn('Permiso actualizado.', false); } catch (_) { c.checked = !c.checked; } });
    }
    if ($('#ms-sound')) $('#ms-sound').onchange = async ev => { try { await write('/api/erp/crm/settings', {takeaway_alert_sound: ev.target.checked ? '1' : '0'}); } catch (_) {} };
    if ($('#ms-repeat')) $('#ms-repeat').onchange = async ev => { try { await write('/api/erp/crm/settings', {takeaway_alert_repeat: String(+ev.target.value)}); } catch (_) {} };
    if ($('#ms-on')) $('#ms-on').onchange = async ev => { try { await write('/api/erp/crm/settings', {reminders_enabled: ev.target.checked ? '1' : '0'}); } catch (_) {} };
    r.querySelectorAll('[data-res]').forEach(b => b.onclick = async () => { const reason = ask('¿Dónde está el ticket? (queda registrado)'); if (!reason) return; try { await write(`/api/erp/print/jobs/${b.dataset.res}/resolve`, {outcome: 'printed', reason}); } catch (_) {} render(); });
    r.querySelectorAll('[data-re]').forEach(b => b.onclick = async () => { const reason = ask('Motivo de la reimpresión'); if (!reason) return; if (!b.dataset.p && !confirm('Puede salir un ticket duplicado. ¿Has comprobado que el original no salió?')) return; try { await write(`/api/erp/print/jobs/${b.dataset.re}/reprint`, {reason, confirm_duplicate: true}); } catch (_) {} render(); });
  }

  // ---------------------------------------------------------------- IVA y precios
  async function renderVat() {
    const r = root('vat');
    let report; try { report = await api('/api/erp/menu/validation'); } catch (err) { r.innerHTML = `<p class="empty">${e(err.message)}</p>`; return; }
    const summary = await api('/api/erp/tax/summary');
    const pct = bp => bp === null || bp === undefined ? '—' : (bp / 100).toLocaleString('es-ES') + ' %';
    r.innerHTML = `<div class="card"><p class="banner">Precios simulados y tipos de IVA <b>propuestos</b>: ${report.prices_pending} de ${report.total_active} precios y ${report.taxes_pending} tipos pendientes de verificar. Sin verificar no se usan para una venta real.</p>
      <p><a class="secondary" href="/api/erp/menu/template.csv" download="carta-plantilla.csv">Plantilla de importación (CSV)</a> <a class="secondary" href="/api/erp/menu/tax-review.csv" download="revision-iva-gestoria.csv">Listado para la gestoría (CSV)</a></p>
      <label>Importar CSV verificado<small class="csv-cols">Columnas separadas por «;»: id · nombre · pvp_eur · iva_mesa_pct · iva_llevar_pct · verificado</small><textarea id="vt-csv" rows="5" placeholder="Pega aquí el CSV. Solo las filas con verificado=si cambian precios o IVA."></textarea></label>
      <div class="ops-actions"><button class="secondary" id="vt-prev">Vista previa</button><button class="primary" id="vt-apply">Aplicar</button></div><div id="vt-out"></div></div>
      <div class="card"><h2>IVA vendido (informativo, no es declaración)</h2>${summary.rows.map(x => `<div class="account-row"><span>${pct(x.rate_bp)} · ${x.modality === 'takeaway' ? 'para llevar' : 'en mesa'}</span><span>PVP ${money(x.gross_cents)} = base ${x.base_cents === null ? '—' : money(x.base_cents)} + cuota ${x.tax_cents === null ? '—' : money(x.tax_cents)}</span></div>`).join('') || '<p class="empty">Aún sin ventas.</p>'}</div>
      <div class="card"><h2>Pendiente de validar</h2>${report.pending.slice(0, 200).map(p => `<div class="account-row"><span><b>${e(p.name)}</b><br><small>${e(p.tax_note || '')}</small></span><span>mesa ${pct(p.tax_rate_bp)} · llevar ${pct(p.tax_rate_takeaway_bp ?? p.tax_rate_bp)}<br>${tag(p.price_status === 'verified' ? 'precio verificado' : 'precio simulado')} ${tag(p.tax_status === 'verified' ? 'IVA verificado' : 'IVA propuesto')}</span></div>`).join('')}</div>`;
    const run = async apply => { try { const res = await write('/api/erp/menu/import', {csv: $('#vt-csv').value, apply}); $('#vt-out').innerHTML = `<p>${apply ? 'Aplicado.' : 'Vista previa (nada cambia):'}</p>` + res.rows.map(x => `<div>${e(x.name)}: ${x.skipped ? 'ignorada (' + e(x.skipped) + ')' : Object.entries(x.changes).map(([k, [a, b]]) => `${e(k)} ${a} → ${b}`).join(', ') || 'sin cambios'}</div>`).join(''); if (apply) { catalog = null; setTimeout(render, 1500); } } catch (_) {} };
    $('#vt-prev').onclick = () => run(false); $('#vt-apply').onclick = () => { if (confirm('¿Aplicar los precios e IVA verificados?')) run(true); };
  }
  // ---------------------------------------------------------------- Facturas (simulación, sin validez fiscal)
  const DOC_TAG = {ticket: 'Ticket', invoice: 'Factura', rectificative: 'Rectificativa'};
  const cents = text => { const n = Math.round(parseFloat(String(text).replace(',', '.')) * 100); return Number.isFinite(n) && n >= 0 ? n : null; };
  const askMoney = label => { const v = prompt(label); if (v === null) return null; const c = cents(v); if (c === null) { warn('Escribe un importe válido, por ejemplo 12,50.'); return null; } return c; };
  const pctRate = bp => (bp / 100).toLocaleString('es-ES') + ' %';
  const docFilter = {q: '', kind: '', from: '', to: ''};
  const docQuery = (extra = {}) => { const p = new URLSearchParams(Object.entries({...docFilter, ...extra}).filter(([, v]) => v)); return p.toString() ? '?' + p : ''; };
  async function renderDocuments() {
    const r = root('documents');
    const [pending, list, summary, settings] = await Promise.all([api('/api/erp/fiscal/pending'), api('/api/erp/fiscal/documents' + docQuery({limit: 30})), api('/api/erp/fiscal/summary' + docQuery()), api('/api/erp/fiscal/settings')]);
    const s = settings.settings;
    r.innerHTML = `<div class="card"><p class="banner">SIMULACIÓN · sin validez fiscal. Los tipos de IVA son <b>propuestos</b> hasta que la gestoría los verifique. Una factura no se edita: se corrige con una rectificativa.</p>
      <p class="muted">Emisor: <b>${e(s.fiscal_name)}</b> · NIF ${e(s.fiscal_nif || 'sin configurar')} · ${e(s.fiscal_address)}</p>
      <div class="ops-actions">${identity.manager ? '<button class="secondary" id="dc-issuer">Datos del emisor</button>' : ''}<button class="secondary" id="dc-verify">Comprobar integridad</button></div><div id="dc-check"></div></div>
      <div class="card"><h2>Cuentas cobradas sin documento</h2>${pending.accounts.map(a => `<div class="account-row"><span><b>${e(a.label)}</b> · cuenta ${a.account_id}<br><small>${a.settled ? day(a.settled) + ' ' + time(a.settled) : ''}</small></span><span>${money(a.total_cents)}<br><button class="secondary" data-ticket="${a.account_id}">Ticket</button> <button class="secondary" data-invoice="${a.account_id}">Factura</button></span></div>`).join('') || '<p class="empty">Todas las cuentas cobradas tienen documento.</p>'}</div>
      <div class="card ops-form"><h2>Documentos emitidos</h2>
        <label>Buscar (número, cliente o NIF) <input id="dc-q" value="${e(docFilter.q)}" autocomplete="off"></label>
        <label>Tipo <select id="dc-kind"><option value="">Todos</option>${Object.entries(DOC_TAG).map(([k, v]) => `<option value="${k}"${docFilter.kind === k ? ' selected' : ''}>${v}</option>`).join('')}</select></label>
        <label>Desde <input id="dc-from" type="date" value="${e(docFilter.from)}"></label><label>Hasta <input id="dc-to" type="date" value="${e(docFilter.to)}"></label>
        <div class="ops-actions"><button class="secondary" id="dc-apply">Filtrar</button><a class="secondary" href="/api/erp/fiscal/book.csv${docQuery()}" download="libro-documentos.csv">Libro para la gestoría (CSV)</a></div></div>
      ${list.documents.map(d => `<div class="card ops-card"><div class="ops-head"><b>${e(d.code)}</b><span>${money(d.total_cents)}</span></div>
        <p class="muted">${e(DOC_TAG[d.kind])} · ${day(d.issued_at)} ${time(d.issued_at)}${d.customer_name ? ' · ' + e(d.customer_name) + ' (' + e(d.customer_nif) + ')' : ''}</p>
        <p>${d.rectified ? tag('Rectificado', 'bad') : ''} ${d.replaced ? tag('Sustituido por factura') : ''} ${d.tax_verified ? tag('IVA verificado', 'ok') : tag('IVA propuesto')} <small>huella ${e(d.huella)}</small></p>
        <div class="ops-actions"><a class="secondary" href="/api/erp/fiscal/documents/${d.id}/print" target="_blank" rel="noopener">Ver / imprimir</a><button class="secondary" data-copy="${d.id}">Imprimir copia</button>${identity.manager && d.kind !== 'rectificative' && !d.rectified ? `<button class="secondary" data-rect="${d.id}">Rectificar</button>` : ''}</div></div>`).join('') || '<p class="empty">Sin documentos con estos filtros.</p>'}
      ${list.total > list.documents.length ? `<p class="muted">Mostrando ${list.documents.length} de ${list.total}: afina la búsqueda o usa el CSV completo.</p>` : ''}
      <div class="card"><h2>Resumen por tipo de IVA (informativo)</h2>${summary.rows.map(x => `<div class="account-row"><span>${pctRate(x.rate_bp)}</span><span>base ${money(x.base_cents)} + cuota ${money(x.tax_cents)} = ${money(x.gross_cents)}</span></div>`).join('') || '<p class="empty">Aún sin documentos.</p>'}
        <small>${summary.documents} documentos computables${summary.unverified_documents ? ', ' + summary.unverified_documents + ' con IVA sin verificar' : ''}. Las rectificativas restan; los tickets sustituidos por factura no suman.</small></div>`;
    $('#dc-verify').onclick = async () => { const v = await api('/api/erp/fiscal/verify'); $('#dc-check').innerHTML = `<p>${v.ok ? tag('Integridad correcta', 'ok') : tag('ALTERACIÓN DETECTADA', 'bad')} Documentos: ${v.documents.count}${v.documents.gaps.length ? ' · huecos en ' + e(v.documents.gaps.join(', ')) : ''} · Cierres: ${v.cash_closes.count} · Registro: ${v.audit.count}${v.ok ? '' : '<br><b>Avisa a administración: algún registro no coincide con su huella.</b>'}</p>`; };
    if ($('#dc-issuer')) $('#dc-issuer').onclick = async () => {
      const name = prompt('Razón social del emisor', s.fiscal_name); if (name === null) return; const nif = prompt('NIF/CIF del emisor (vacío = sin configurar)', s.fiscal_nif); if (nif === null) return; const address = prompt('Dirección del emisor', s.fiscal_address); if (address === null) return;
      try { await write('/api/erp/fiscal/settings', {fiscal_name: name, fiscal_nif: nif, fiscal_address: address}); warn('Datos del emisor guardados.', false); } catch (_) {} render();
    };
    $('#dc-apply').onclick = () => { docFilter.q = $('#dc-q').value.trim(); docFilter.kind = $('#dc-kind').value; docFilter.from = $('#dc-from').value; docFilter.to = $('#dc-to').value; render(); };
    r.querySelectorAll('[data-ticket]').forEach(b => b.onclick = async () => { try { const d = await write(`/api/erp/accounts/${b.dataset.ticket}/documents`, {kind: 'ticket'}); warn(`Ticket ${d.code} emitido.`, false); window.open(`/api/erp/fiscal/documents/${d.id}/print`, '_blank', 'noopener'); } catch (_) {} render(); });
    r.querySelectorAll('[data-invoice]').forEach(b => b.onclick = async () => {
      const name = prompt('Razón social o nombre del cliente'); if (!name) return; const nif = prompt('NIF/CIF del cliente'); if (!nif) return; const address = prompt('Dirección del cliente'); if (!address) return; const email = prompt('Email (opcional)') || undefined;
      try { const d = await write(`/api/erp/accounts/${b.dataset.invoice}/documents`, {kind: 'invoice', customer: {name, nif, address, ...(email ? {email} : {})}}); warn(`Factura ${d.code} emitida.`, false); window.open(`/api/erp/fiscal/documents/${d.id}/print`, '_blank', 'noopener'); } catch (_) {} render();
    });
    r.querySelectorAll('[data-copy]').forEach(b => b.onclick = () => window.open(`/api/erp/fiscal/documents/${b.dataset.copy}/print?copy=1`, '_blank', 'noopener'));
    r.querySelectorAll('[data-rect]').forEach(b => b.onclick = async () => { const reason = ask('Motivo de la rectificación'); if (!reason || !confirm('Se emitirá una factura rectificativa por el importe total. ¿Continuar?')) return; try { const d = await write(`/api/erp/fiscal/documents/${b.dataset.rect}/rectify`, {reason}); warn(`Rectificativa ${d.code} emitida. La devolución del dinero se registra aparte.`, false); } catch (_) {} render(); });
  }

  // ---------------------------------------------------------------- Caja: informe X, movimientos y cierre Z
  async function renderCash() {
    const r = root('cash');
    const [x, closes] = await Promise.all([api('/api/erp/cash/report'), api('/api/erp/cash/closes')]);
    const c = x.report;
    r.innerHTML = `<div class="card"><p class="banner">SIMULACIÓN · sin validez fiscal. El informe X lee el turno sin cerrarlo; el cierre Z lo congela, anota el arqueo y abre el turno siguiente.</p>
      <h2>Turno abierto desde ${day(c.opened)} ${time(c.opened)}</h2>
      <div class="account-row"><span>Fondo inicial</span><b>${money(c.opening_cents)}</b></div>
      <div class="account-row"><span>Efectivo cobrado (${c.payments.cash.count})</span><b>${money(c.payments.cash.cents)}</b></div>
      <div class="account-row"><span>Tarjeta cobrada (${c.payments.card.count})</span><b>${money(c.payments.card.cents)}</b></div>
      <div class="account-row"><span>Devoluciones efectivo / tarjeta</span><b>${money(c.refunds.cash.cents)} / ${money(c.refunds.card.cents)}</b></div>
      <div class="account-row"><span>Entradas / salidas de efectivo</span><b>${money(c.movements.in_cents)} / ${money(c.movements.out_cents)}</b></div>
      <div class="account-row"><span><b>Efectivo esperado en caja</b></span><b>${money(c.expected_cash_cents)}</b></div>
      <div class="account-row"><span><b>Venta neta del turno</b></span><b>${money(c.net.total)}</b></div>
      ${c.open_accounts.count ? `<p class="banner">Hay ${c.open_accounts.count} cuentas abiertas con ${money(c.open_accounts.balance_cents)} pendientes.</p>` : ''}
      ${c.tax_unverified_accounts ? `<p class="muted">${c.tax_unverified_accounts} cuentas con IVA propuesto (sin verificar).</p>` : ''}
      <div class="ops-actions"><button class="secondary" id="cs-in">+ Entrada de efectivo</button><button class="secondary" id="cs-out">− Salida de efectivo</button><button class="primary" id="cs-close">Cerrar caja (Z)</button></div></div>
      <div class="card"><h2>IVA del turno (informativo)</h2>${c.vat.map(v => `<div class="account-row"><span>${pctRate(v.rate_bp)}</span><span>base ${money(v.base_cents)} + cuota ${money(v.tax_cents)} = ${money(v.gross_cents)}</span></div>`).join('') || '<p class="empty">Sin ventas en este turno.</p>'}</div>
      <div class="card"><h2>Movimientos de efectivo</h2>${x.movements.map(m => `<div class="account-row"><span>${m.kind === 'in' ? 'Entrada' : 'Salida'} · ${e(m.reason)}<br><small>${time(m.at)} · ${e(m.actor)}</small></span><b>${m.kind === 'in' ? '+' : '−'}${money(m.amount_cents)}</b></div>`).join('') || '<p class="empty">Ninguno.</p>'}</div>
      <div class="card"><h2>Cierres anteriores</h2>${closes.closes.map(k => `<div class="account-row"><span>Z nº ${k.number}<br><small>${day(k.closed_at)} ${time(k.closed_at)} · huella ${e(k.huella)}</small></span><span>${k.difference_cents ? tag('Diferencia ' + money(k.difference_cents), 'bad') : tag('Cuadra', 'ok')}<br><a class="secondary" href="/api/erp/cash/closes/${k.id}/print" target="_blank" rel="noopener">Ver / imprimir</a></span></div>`).join('') || '<p class="empty">Todavía no hay cierres.</p>'}</div>`;
    const move = kind => async () => { const amount = askMoney(kind === 'in' ? 'Importe que entra en caja (€)' : 'Importe que sale de caja (€)'); if (!amount) return; const reason = ask('Motivo'); if (!reason) return; try { await write('/api/erp/cash/movements', {kind, amount_cents: amount, reason}); warn('Movimiento anotado.', false); } catch (_) {} render(); };
    $('#cs-in').onclick = move('in'); $('#cs-out').onclick = move('out');
    $('#cs-close').onclick = async () => {
      const counted = askMoney(`Efectivo contado en caja (€). Esperado: ${money(c.expected_cash_cents)}`); if (counted === null) return;
      const diff = counted - c.expected_cash_cents; let note;
      if (diff) { note = ask(`Diferencia de ${money(diff)}. Motivo`); if (!note) return; }
      const next = askMoney('Fondo de caja para el turno siguiente (€)'); if (next === null) return;
      if (!confirm('¿Cerrar la caja y abrir un turno nuevo? El cierre no se puede deshacer.')) return;
      try {
        const d = await write('/api/erp/cash/close', {counted_cash_cents: counted, next_opening_cents: next, ...(note ? {note} : {}), ...(c.open_accounts.count ? {confirm_open_accounts: true} : {})});
        warn(`Cierre Z nº ${d.number} hecho.`, false); window.open(`/api/erp/cash/closes/${d.id}/print`, '_blank', 'noopener');
      } catch (_) {} render();
    };
  }
})();
