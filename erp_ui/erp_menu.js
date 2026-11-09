'use strict';
// Carta editable e impresoras del ERP. Usa api(), notice(), money(), escapeHtml() e identity de erp.js.
let menuData = null, menuEditing = null, menuQuery = '', menuCategory = '', lastWrite = null;
const STATION_NAMES = {cocina: 'Cocina', montaditos: 'Montaditos', barra: 'Barra'};
const DEST_NAMES = {bebidas: 'Barra · Bebidas', tapas: 'Barra · Tapas'};
const where = p => p.station === 'barra' ? DEST_NAMES[p.destination || 'bebidas'] : STATION_NAMES[p.station];
const euros = cents => (cents / 100).toFixed(2).replace('.', ',');
function cents(raw) {
  raw = String(raw).trim().replace(',', '.');
  if (!/^\d+(\.\d{1,2})?$/.test(raw)) return null;
  const [whole, frac = ''] = raw.split('.');
  return Number(whole) * 100 + Number(frac.padEnd(2, '0'));
}
// Escritura idempotente: si la respuesta se pierde, se reintenta con el mismo identificador.
async function writeOnce(path, data) {
  const same = lastWrite && lastWrite.path === path && JSON.stringify(lastWrite.data) === JSON.stringify(data);
  const operation = same ? lastWrite : {path, data, id: crypto.randomUUID().replaceAll('-', '')};
  lastWrite = operation;
  try { const result = await api(path, data, operation.id); lastWrite = null; return result; }
  catch (e) { if (e.status) lastWrite = null; throw e; }
}

// ---------------------------------------------------------------- carta
async function renderMenuEditor() {
  const root = $('#carta-body');
  try { menuData = await api('/api/erp/menu'); } catch (e) { root.innerHTML = `<p class="empty">${escapeHtml(e.message)}</p>`; return; }
  const cats = [...new Set(menuData.products.map(p => p.category))];
  const q = menuQuery.trim().toLocaleLowerCase('es');
  const visible = menuData.products.filter(p => (!menuCategory || p.category === menuCategory) && (!q || p.name.toLocaleLowerCase('es').includes(q)));
  const edit = menuData.can_edit;
  root.innerHTML = `${edit ? '' : '<p class="notice">Solo consulta: editar la carta requiere permiso de encargado o administración.</p>'}
    <div class="card controls"><label>Buscar <input id="menu-search" type="search" value="${escapeHtml(menuQuery)}" placeholder="Nombre del producto"></label>
    <label>Categoría <select id="menu-cat"><option value="">Todas</option>${cats.map(c => `<option ${c === menuCategory ? 'selected' : ''}>${escapeHtml(c)}</option>`).join('')}</select></label>
    ${edit ? '<button class="primary" id="menu-new">+ Nuevo producto</button>' : ''}</div>
    <div id="menu-form"></div>
    <div class="card">${visible.map(p => `<div class="account-row menu-row ${p.active ? '' : 'inactive'}"><div><b>${escapeHtml(p.name)}</b><small>${escapeHtml(p.category)} · ${where(p)} · IVA ${(p.tax_rate_bp / 100).toLocaleString('es-ES')} % (llevar ${((p.tax_rate_takeaway_bp ?? p.tax_rate_bp) / 100).toLocaleString('es-ES')} %)${p.tax_status === 'verified' ? '' : ' · <b style="color:#9b4a00">IVA sin verificar</b>'}${p.price_status === 'verified' ? '' : ' · <b style="color:#9b4a00">precio simulado</b>'}</small></div>
      <span class="tag">${p.active ? 'En carta' : 'Retirado'}</span><b>${money(p.price_cents)}</b>
      ${edit ? `<span><button class="secondary" data-edit="${escapeHtml(p.id)}">Editar</button> <button class="secondary" data-toggle="${escapeHtml(p.id)}">${p.active ? 'Retirar' : 'Volver a carta'}</button></span>` : '<span></span>'}</div>`).join('') || '<p class="empty">Sin productos.</p>'}</div>
    <div class="section-title"><h2>Familias (icono y color en PDA y TPV)</h2></div><div class="card" id="families"></div>
    <div class="section-title"><h2>Suplementos</h2></div>
    <div class="card">${menuData.supplements.map(s => `<div class="account-row"><b>${escapeHtml(s.name)}</b><span class="tag">${s.active ? 'Activo' : 'Retirado'}</span>
      ${edit ? `<label>Precio (€) <input class="menu-price" data-extra-price="${escapeHtml(s.id)}" value="${euros(s.price_cents)}"></label><span><button class="secondary" data-extra-save="${escapeHtml(s.id)}">Guardar</button> <button class="secondary" data-extra-toggle="${escapeHtml(s.id)}">${s.active ? 'Retirar' : 'Activar'}</button></span>` : `<b>${money(s.price_cents)}</b><span></span>`}</div>`).join('')}
    ${edit ? `<div class="account-row"><input id="extra-id" placeholder="id (ej. sin_gluten)" maxlength="30"><input id="extra-name" placeholder="Nombre" maxlength="40"><input id="extra-price" placeholder="Precio €"><button class="secondary" id="extra-new">Añadir suplemento</button></div>` : ''}</div>
    <p class="hint">Los cambios se aplican al momento en PDA, TPV y pantallas. Las comandas y cargos ya registrados conservan su nombre, estación y precio. Todo cambio queda en auditoría.</p>`;
  $('#menu-search').oninput = e => { menuQuery = e.target.value; clearTimeout(window.menuTimer); window.menuTimer = setTimeout(() => renderMenuEditor().then(() => { const s = $('#menu-search'); s.focus(); s.setSelectionRange(s.value.length, s.value.length); }), 250); };
  $('#menu-cat').onchange = e => { menuCategory = e.target.value; renderMenuEditor(); };
  renderFamilies($('#families'), menuData);
  if (!edit) return;
  $('#menu-new').onclick = () => { menuEditing = {id: null, name: '', category: menuCategory || cats[0] || '', station: 'barra', destination: 'bebidas', price_cents: 0, tax_rate_bp: 1000, active: 1}; productForm(cats); };
  document.querySelectorAll('[data-edit]').forEach(b => b.onclick = () => { menuEditing = {...menuData.products.find(p => p.id === b.dataset.edit)}; productForm(cats); });
  document.querySelectorAll('[data-toggle]').forEach(b => b.onclick = async () => {
    const p = menuData.products.find(x => x.id === b.dataset.toggle);
    if (!confirm(`${p.active ? 'Retirar de la carta' : 'Volver a poner en carta'} «${p.name}»?`)) return;
    try { await writeOnce('/api/erp/menu/products/' + encodeURIComponent(p.id), {active: !p.active}); notice(p.active ? 'Producto retirado de la carta.' : 'Producto de nuevo en carta.'); renderMenuEditor(); } catch (e) { notice(e.message, true); }
  });
  document.querySelectorAll('[data-extra-save]').forEach(b => b.onclick = async () => {
    const price = cents(document.querySelector(`[data-extra-price="${b.dataset.extraSave}"]`).value);
    if (price === null) { notice('Precio no válido.', true); return; }
    try { await writeOnce('/api/erp/menu/supplements/' + b.dataset.extraSave, {price_cents: price}); notice('Suplemento guardado.'); renderMenuEditor(); } catch (e) { notice(e.message, true); }
  });
  document.querySelectorAll('[data-extra-toggle]').forEach(b => b.onclick = async () => {
    const s = menuData.supplements.find(x => x.id === b.dataset.extraToggle);
    try { await writeOnce('/api/erp/menu/supplements/' + s.id, {active: !s.active}); renderMenuEditor(); } catch (e) { notice(e.message, true); }
  });
  $('#extra-new').onclick = async () => {
    const id = $('#extra-id').value.trim(), name = $('#extra-name').value.trim(), price = cents($('#extra-price').value);
    if (!/^[a-z_]{1,30}$/.test(id) || !name || price === null) { notice('Indica id (minúsculas y _), nombre y precio.', true); return; }
    try { await writeOnce('/api/erp/menu/supplements/' + id, {name, price_cents: price}); notice('Suplemento añadido.'); renderMenuEditor(); } catch (e) { notice(e.message, true); }
  };
}
function productForm(cats) {
  const p = menuEditing;
  $('#menu-form').innerHTML = `<div class="card menu-form"><div class="section-title" style="margin:0 0 12px"><h2>${p.id ? 'Editar ' + escapeHtml(p.name) : 'Nuevo producto'}</h2></div>
    <div class="controls" style="flex-wrap:wrap">
    <label>Nombre <input id="f-name" maxlength="60" value="${escapeHtml(p.name)}"></label>
    <label>Categoría <input id="f-cat" maxlength="40" list="f-cats" value="${escapeHtml(p.category)}"><datalist id="f-cats">${cats.map(c => `<option value="${escapeHtml(c)}">`).join('')}</datalist></label>
    <label>Se prepara en <select id="f-station">${[['cocina', 'cocina', null], ['montaditos', 'montaditos', null], ['barra:bebidas', 'barra', 'bebidas'], ['barra:tapas', 'barra', 'tapas']].map(([value, station, dest]) => `<option value="${value}" ${station === p.station && (!dest || dest === (p.destination || 'bebidas')) ? 'selected' : ''}>${dest ? DEST_NAMES[dest] : STATION_NAMES[station]}</option>`).join('')}</select></label>
    <label>Precio (€) <input id="f-price" inputmode="decimal" value="${euros(p.price_cents)}"></label>
    <label>IVA (%) <input id="f-tax" inputmode="decimal" value="${(p.tax_rate_bp / 100).toString().replace('.', ',')}"></label>
    <label>Orden <input id="f-sort" type="number" min="0" value="${p.sort_order ?? ''}" placeholder="al final"></label></div>
    <p><button class="primary" id="f-save">Guardar</button> <button class="secondary" id="f-cancel">Cancelar</button></p>
    ${p.id ? '<p class="hint">Cambiar la estación o la tablet de barra solo afecta a comandas nuevas. Cambiar el nombre deja las líneas pendientes con el nombre anterior.</p>' : ''}</div>`;
  $('#f-name').focus();
  $('#f-cancel').onclick = () => { menuEditing = null; $('#menu-form').innerHTML = ''; };
  $('#f-save').onclick = async () => {
    const price = cents($('#f-price').value), tax = cents($('#f-tax').value), sort = $('#f-sort').value.trim();
    if (price === null || tax === null || tax > 10000) { notice('Precio o IVA no válidos.', true); return; }
    const [station, destination = null] = $('#f-station').value.split(':');
    const data = {name: $('#f-name').value, category: $('#f-cat').value, station, destination, price_cents: price, tax_rate_bp: tax};
    if (sort !== '') data.sort_order = Number(sort);
    if (!data.name.trim() || !data.category.trim()) { notice('Nombre y categoría son obligatorios.', true); return; }
    try {
      await writeOnce(p.id ? '/api/erp/menu/products/' + encodeURIComponent(p.id) : '/api/erp/menu/products', data);
      notice(p.id ? 'Producto actualizado. Ya aparece así en PDA y TPV.' : 'Producto creado. Ya se puede pedir desde PDA y TPV.');
      menuEditing = null; renderMenuEditor();
    } catch (e) { notice(e.status ? e.message : 'No se pudo confirmar. Pulsa Guardar de nuevo: no se duplicará.', true); }
  };
}

// ---------------------------------------------------------------- impresoras
let printerEditing = null;
async function renderPrinters() {
  const root = $('#printers-body');
  let data;
  try { data = await api('/api/erp/printers'); } catch (e) { root.innerHTML = `<p class="empty">${escapeHtml(e.message)}</p>`; return; }
  const admin = identity.role === 'admin';
  const statusName = {pending: 'En cola', sending: 'Enviando', printed: 'Impreso', error: 'Error'};
  root.innerHTML = `<div class="card">${data.printers.map(p => `<div class="account-row"><div><b>${escapeHtml(p.name)}</b><small>${p.kind === 'virtual' ? 'Virtual (demo, guarda el ticket como texto)' : 'Red ' + escapeHtml(p.host) + ':' + p.port} · ${p.width} columnas</small></div>
      <span>${p.bills ? '<span class="tag">Pre-cuentas</span> ' : ''}${p.stations.map(s => `<span class="tag">Comandas ${STATION_NAMES[s]}</span>`).join(' ')}</span><span class="tag">${p.active ? 'Activa' : 'Desactivada'}</span>
      ${admin ? `<button class="secondary" data-printer="${p.id}">Editar</button>` : '<span></span>'}</div>`).join('')}
    ${admin ? '<p><button class="primary" id="printer-new">+ Añadir impresora</button></p>' : ''}</div>
    <div id="printer-form"></div>
    <div class="section-title"><h2>Últimos trabajos</h2><button class="text-button" id="jobs-refresh">Actualizar</button></div>
    <div class="card">${data.jobs.map(j => `<div class="account-row"><div><b>${escapeHtml(j.title)}</b><small>${escapeHtml(j.printer)} · ${new Date(j.created * 1000).toLocaleTimeString('es-ES')}${j.error ? ' · ' + escapeHtml(j.error) : ''}</small></div>
      <span class="tag ${j.status === 'error' ? 'tag-error' : ''}">${statusName[j.status]}</span><span>${j.content ? `<details><summary>Ver ticket</summary><pre class="ticket-preview">${escapeHtml(j.content)}</pre></details>` : ''}</span>
      <button class="secondary" data-reprint="${j.id}">Reimprimir</button></div>`).join('') || '<p class="empty">Todavía no se ha impreso nada.</p>'}</div>
    <p class="hint">Las impresoras térmicas de red reciben ESC/POS por TCP (normalmente el puerto 9100). Solo se admiten IP de la red local. La pre-cuenta no es una factura.</p>`;
  $('#jobs-refresh').onclick = renderPrinters;
  document.querySelectorAll('[data-reprint]').forEach(b => b.onclick = async () => {
    try { const r = await writeOnce(`/api/erp/print/jobs/${b.dataset.reprint}/retry`, {}); notice(r.status === 'printed' ? 'Reimpreso.' : 'Reimpresión con error: ' + (r.error || r.status), r.status !== 'printed'); renderPrinters(); } catch (e) { notice(e.message, true); }
  });
  if (!admin) return;
  $('#printer-new').onclick = () => { printerEditing = {id: null, name: '', kind: 'network', host: '192.168.1.', port: 9100, width: 42, bills: false, stations: [], active: true}; printerForm(); };
  document.querySelectorAll('[data-printer]').forEach(b => b.onclick = () => { const p = data.printers.find(x => x.id === +b.dataset.printer); printerEditing = {...p, bills: !!p.bills, active: !!p.active}; printerForm(); });
}
function printerForm() {
  const p = printerEditing;
  $('#printer-form').innerHTML = `<div class="card"><div class="controls" style="flex-wrap:wrap">
    <label>Nombre <input id="p-name" maxlength="40" value="${escapeHtml(p.name)}"></label>
    <label>Tipo <select id="p-kind"><option value="network" ${p.kind === 'network' ? 'selected' : ''}>Red (ESC/POS)</option><option value="virtual" ${p.kind === 'virtual' ? 'selected' : ''}>Virtual (demo)</option></select></label>
    <label>IP <input id="p-host" value="${escapeHtml(p.host || '')}" placeholder="192.168.1.50"></label>
    <label>Puerto <input id="p-port" type="number" value="${p.port}"></label>
    <label>Columnas <select id="p-width">${[32, 42, 48].map(w => `<option ${w === p.width ? 'selected' : ''}>${w}</option>`).join('')}</select></label></div>
    <p><label><input type="checkbox" id="p-bills" ${p.bills ? 'checked' : ''}> Imprime pre-cuentas</label>
    <label><input type="checkbox" data-st="cocina" ${p.stations.includes('cocina') ? 'checked' : ''}> Comandas de cocina</label>
    <label><input type="checkbox" data-st="barra" ${p.stations.includes('barra') ? 'checked' : ''}> Comandas de barra</label>
    <label><input type="checkbox" id="p-active" ${p.active ? 'checked' : ''}> Activa</label></p>
    <p class="hint">Montaditos no imprime comandas: su pantalla controla la marcha (esperar a cocina, pausas).</p>
    <p><button class="primary" id="p-save">Guardar</button> <button class="secondary" id="p-cancel">Cancelar</button></p></div>`;
  $('#p-cancel').onclick = () => { $('#printer-form').innerHTML = ''; };
  $('#p-save').onclick = async () => {
    const data = {name: $('#p-name').value, kind: $('#p-kind').value, port: Number($('#p-port').value), width: Number($('#p-width').value),
      bills: $('#p-bills').checked, active: $('#p-active').checked, stations: [...document.querySelectorAll('[data-st]:checked')].map(i => i.dataset.st)};
    if (data.kind === 'network') data.host = $('#p-host').value.trim();
    try { await writeOnce(p.id ? '/api/erp/printers/' + p.id : '/api/erp/printers', data); notice('Impresora guardada.'); renderPrinters(); } catch (e) { notice(e.message, true); }
  };
}
