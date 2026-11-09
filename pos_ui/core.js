'use strict';
// Núcleo compartido de PDA (/pda) y TPV (/tpv). No tiene reglas de negocio propias:
// comandas con /api/order (visita, versión de mesa, idempotencia), anulación con
// /api/cancel, cierre con /api/close-table y cobros con /api/erp/accounts/<id>/payments.
const POS = (() => {
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const money = c => new Intl.NumberFormat('es-ES', {style: 'currency', currency: 'EUR'}).format((c || 0) / 100);
  const uuid = () => crypto.randomUUID().replaceAll('-', '');
  const parseCents = raw => { raw = String(raw ?? '').trim().replace(',', '.'); if (!/^\d+(\.\d{0,2})?$/.test(raw)) return null; const [w, f = ''] = raw.split('.'); return Number(w) * 100 + Number(f.padEnd(2, '0')); };
  const time = t => new Date(t * 1000).toLocaleTimeString('es-ES', {hour: '2-digit', minute: '2-digit'});
  const STATUS = {pending: 'En preparación', waiting: 'En espera', paused: 'Pausado', served: 'Servido', cancelled: 'Anulada'};
  const TABLE = {free: 'Libre', open: 'Abierta', preparing: 'En preparación', to_charge: 'Por cobrar', paid: 'Cobrada', debt: 'Deuda'};
  const where = x => x.station === 'barra' ? (x.destination === 'tapas' ? 'Barra · tapas' : 'Barra · bebidas') : ({cocina: 'Cocina', montaditos: 'Montaditos'})[x.station];

  const S = {identity: null, status: null, products: [], supplements: [], categories: [],
             tables: [], byTable: {}, revision: -1, instanceId: null, online: false};
  let client = 'pda', store = null, pendingPay = null;

  async function api(path, data, requestId) {
    const options = {cache: 'no-store', headers: {'X-Client': client === 'tpv' ? 'tpv' : 'erp'}};
    if (client === 'pda') options.headers = {};   // la PDA no marca cliente, igual que la PDA clásica
    if (data !== undefined) {
      options.method = 'POST';
      options.headers = {...options.headers, 'Content-Type': 'application/json', 'X-CSRF-Token': S.identity.csrf, 'X-Request-ID': requestId || uuid()};
      options.body = JSON.stringify(data);
    }
    const response = await fetch(path, options);
    const result = await response.json();
    if (!response.ok) { const e = new Error(result.error || 'No se pudo completar'); e.status = response.status; e.code = result.code; throw e; }
    return result;
  }

  // ------------------------------------------------------------ borradores (por mesa, persistentes)
  const key = () => 'pos_store_' + client;
  function load() {
    try { store = JSON.parse(localStorage.getItem(key()) || 'null'); } catch (_) { store = null; }
    if (!store || store.instance_id !== S.instanceId) store = {instance_id: S.instanceId, drafts: {}, pending: {}};
    try { pendingPay = JSON.parse(localStorage.getItem(key() + '_pay') || 'null'); } catch (_) { pendingPay = null; }
    if (pendingPay && pendingPay.instance_id !== S.instanceId) pendingPay = null;
  }
  const save = () => localStorage.setItem(key(), JSON.stringify(store));
  const savePay = () => pendingPay ? localStorage.setItem(key() + '_pay', JSON.stringify(pendingPay)) : localStorage.removeItem(key() + '_pay');
  function draft(n) { return (store.drafts[n] = store.drafts[n] || {items: [], binding: null}); }
  function bind(n) { const t = S.byTable[n]; draft(n).binding = {session_id: t ? t.session_id : null, table_version: t ? t.table_version : 0}; }
  function add(n, product, qty = 1, note = '', supplements = []) {
    if (store.pending[n]) throw new Error('Hay un envío sin confirmar en esta mesa. Reinténtalo primero.');
    const d = draft(n);
    if (!d.items.length || !d.binding) bind(n);
    note = (note || '').trim();
    const same = d.items.find(i => i.id === product.id && (i.note || '') === note && JSON.stringify(i.supplements || []) === JSON.stringify(supplements));
    if (same) same.qty = Math.min(99, same.qty + qty);
    else if (d.items.length < 40) d.items.push({id: product.id, name: product.name, station: product.station, destination: product.destination, price_cents: product.price_cents, qty: Math.min(99, qty), note, supplements});
    save();
  }
  function setQty(n, i, qty) { const d = draft(n); if (qty <= 0) d.items.splice(i, 1); else d.items[i].qty = Math.min(99, qty); if (!d.items.length) d.binding = null; save(); }
  function setNote(n, i, note) { draft(n).items[i].note = String(note || '').slice(0, 120); save(); }
  function setSupplements(n, i, ids) { draft(n).items[i].supplements = ids; save(); }
  const extras = ids => S.supplements.filter(s => (ids || []).includes(s.id)).reduce((a, s) => a + s.price_cents, 0);
  const unit = item => item.price_cents + extras(item.supplements);
  const draftTotal = n => draft(n).items.reduce((a, i) => a + i.qty * unit(i), 0);
  const draftCount = n => draft(n).items.reduce((a, i) => a + i.qty, 0);

  async function send(n) {
    let p = store.pending[n];
    if (!p) {
      const d = draft(n);
      if (!d.items.length) throw new Error('No hay productos que enviar');
      if (!d.binding) bind(n);
      const id = uuid();
      p = store.pending[n] = {id, body: {table: n, session_id: d.binding.session_id, table_version: d.binding.table_version, request_id: id, pause: false,
        items: d.items.map(i => ({name: i.name, qty: i.qty, note: i.note || '', supplements: i.supplements || []}))}};
      save();
    }
    try {
      const result = await api('/api/order', p.body, p.id);
      delete store.pending[n]; store.drafts[n] = {items: [], binding: null}; save();
      await poll(true);
      return result;
    } catch (e) {
      if (e.status && e.status < 500) {
        delete store.pending[n]; save();
        await poll(true); bind(n); save();          // el borrador se conserva, asociado a la visita actual
        if (e.code === 'session_conflict') e.message = 'La mesa ha cambiado en otro dispositivo. Revisa el ticket y vuelve a enviar.';
      } else { e.retry = true; e.message = 'Sin confirmación. Pulsa Enviar otra vez: no se duplicará.'; }
      throw e;
    }
  }

  // ------------------------------------------------------------ estado
  async function poll(force = false) {
    try {
      const d = await api('/api/erp/tables');
      S.online = true;
      if (S.instanceId && S.instanceId !== d.instance_id) { S.instanceId = d.instance_id; load(); }
      S.instanceId = d.instance_id;
      if (force || d.revision !== S.revision) { S.revision = d.revision; S.tables = d.tables; S.byTable = Object.fromEntries(d.tables.map(t => [t.table, t])); return true; }
      return false;
    } catch (_) { S.online = false; return false; }
  }
  async function detail(n, accountId = null) {
    const d = await api('/api/erp/tables/' + n);
    const id = accountId ?? d.account?.id ?? d.debts[0]?.account_id ?? null;
    d.accountDetail = id ? await api('/api/erp/accounts/' + id) : null;
    return d;
  }
  // Mesas dinámicas: zona y etiqueta vienen del servidor (/api/erp/tables).
  const floorOf = n => S.byTable[n] || {table: n, label: String(n), zone: ''};
  const label = n => { const f = floorOf(n); return f.zone ? `${f.zone} · ${f.label}` : 'Mesa ' + n; };
  const zones = () => [...new Set(S.tables.map(t => t.zone))];
  // Plano ilustrativo opcional: las mesas sin posición se colocan en rejilla.
  function layout(zone) {
    const items = S.tables.filter(t => t.zone === zone);
    const placed = items.filter(t => t.x != null && t.y != null);
    let top = placed.length ? Math.max(...placed.map(t => t.y + t.h)) + 40 : 40, i = 0;
    const out = items.map(t => (t.x != null && t.y != null) ? {...t} : {...t, x: 40 + (i % 5) * 190, y: top + Math.floor(i++ / 5) * 190, w: 130, h: 120});
    return {items: out, height: Math.max(420, ...out.map(t => t.y + t.h + 40))};
  }
  async function addTable(zone, tableLabel, number) { const r = await api('/api/erp/tables', {zone, ...(tableLabel ? {label: tableLabel} : {}), ...(number ? {table: number} : {})}); await poll(true); return r; }
  const availableNumbers = () => api('/api/erp/tables/available');
  async function retireTable(n) { const r = await api(`/api/erp/tables/${n}/retire`, {}); delete store.drafts[n]; save(); await poll(true); return r; }
  const suggestLabel = zone => api('/api/erp/tables/suggest?zone=' + encodeURIComponent(zone));

  // ------------------------------------------------------------ cobro (pasos persistentes, mismo identificador al reintentar)
  async function pay(accountId, steps) {
    if (pendingPay) throw new Error('Hay un cobro sin confirmar. Reinténtalo primero.');
    pendingPay = {instance_id: S.instanceId, account_id: accountId, steps: steps.map(data => ({id: uuid(), data, done: false}))};
    savePay();
    return resumePay();
  }
  async function resumePay() {
    if (!pendingPay) return null;
    for (const step of pendingPay.steps) {
      if (step.done) continue;
      try { await api(`/api/erp/accounts/${pendingPay.account_id}/payments`, step.data, step.id); step.done = true; savePay(); }
      catch (e) {
        if (e.status && e.status < 500) { const done = pendingPay.steps.filter(s => s.done).length; pendingPay = null; savePay(); await poll(true); if (done) e.message += ` (${done} cobro(s) ya registrado(s))`; throw e; }
        e.retry = true; e.message = 'Cobro sin confirmar. Reinténtalo: no se duplicará.'; throw e;
      }
    }
    const result = pendingPay; pendingPay = null; savePay(); await poll(true);
    return result;
  }
  const payPending = () => pendingPay;

  const printBill = n => api('/api/erp/print/bill', {table: n});
  async function closeTable(n, sessionId) { const r = await api('/api/close-table', {table: n, session_id: sessionId}); await poll(true); return r; }
  async function cancelLine(line, reason, explanation) { const r = await api('/api/cancel', {id: line.id, version: line.version, reason, explanation: explanation || ''}); await poll(true); return r; }

  async function init(kind) {
    client = kind;
    S.identity = await api('/api/me');
    const [status, catalog] = await Promise.all([api('/api/erp/status'), api('/api/erp/products')]);
    S.status = status; S.products = catalog.products; S.supplements = catalog.supplements; S.categories = catalog.categories;
    await poll(true); load();
  }
  async function reloadCatalog() { const c = await api('/api/erp/products'); S.products = c.products; S.supplements = c.supplements; S.categories = c.categories; }

  return {S, api, esc, money, uuid, parseCents, time, STATUS, TABLE, where, init, poll, detail, floorOf, label, zones, layout, addTable, availableNumbers, retireTable, suggestLabel, reloadCatalog,
          draft, add, setQty, setNote, setSupplements, unit, draftTotal, draftCount, send, pendingOrder: n => store.pending[n] || null,
          pay, resumePay, payPending, printBill, closeTable, cancelLine};
})();
