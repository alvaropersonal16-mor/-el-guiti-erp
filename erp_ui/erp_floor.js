'use strict';
// ERP › Plano de sala: arrastrar mesas, zonas, etiquetas y formas. Lo usan PDA y TPV.
let floorModel = null, floorZone = null, floorSelected = null;
async function renderFloor() {
  const root = $('#floor-body');
  try { floorModel = await api('/api/erp/floor'); } catch (e) { root.innerHTML = `<p class="empty">${escapeHtml(e.message)}</p>`; return; }
  // Posiciones opcionales: las mesas sin posición se colocan en rejilla al editar.
  for (const zone of new Set(floorModel.tables.map(t => t.zone))) {
    const items = floorModel.tables.filter(t => t.zone === zone), placed = items.filter(t => t.x != null && t.y != null);
    let top = placed.length ? Math.max(...placed.map(t => t.y + t.h)) + 40 : 40, i = 0;
    for (const t of items) if (t.x == null || t.y == null) { t.x = 40 + (i % 5) * 190; t.y = Math.min(1000 - t.h, top + Math.floor(i / 5) * 190); i++; }
  }
  drawFloor();
}
function drawFloor() {
  const root = $('#floor-body'), edit = !!identity.manager;
  const zones = [...new Set(floorModel.tables.map(t => t.zone))];
  if (!zones.includes(floorZone)) floorZone = zones[0];
  const items = floorModel.tables.filter(t => t.zone === floorZone);
  const height = Math.max(500, ...items.map(t => t.y + t.h + 40));
  const sel = floorModel.tables.find(t => t.table === floorSelected);
  root.innerHTML = `${edit ? '' : '<p class="notice">Solo consulta: editar el plano requiere permiso de encargado.</p>'}
    <div class="card controls">${zones.map(z => `<button class="secondary ${z === floorZone ? 'selected-zone' : ''}" data-fzone="${escapeHtml(z)}">${escapeHtml(z)}</button>`).join('')}
      ${edit ? '<button class="secondary" id="floor-add">＋ Añadir mesa</button> <button class="primary" id="floor-save">Guardar plano</button>' : ''}</div>
    <div class="floor-layout"><div class="floor-edit" id="floor-canvas" style="aspect-ratio:1000/${height}">${items.map(t => `<div class="ftable ${t.shape} ${t.table === floorSelected ? 'on' : ''}" data-ft="${t.table}"
      style="left:${t.x / 10}%;top:${t.y / height * 100}%;width:${t.w / 10}%;height:${t.h / height * 100}%"><b>${escapeHtml(t.label)}</b><small>Mesa ${t.table}</small></div>`).join('')}</div>
    <aside class="card">${sel ? `<h2>Mesa ${sel.table}</h2>
      <label>Etiqueta <input id="ft-label" maxlength="12" value="${escapeHtml(sel.label)}" ${edit ? '' : 'disabled'}></label>
      <label>Zona <input id="ft-zone" maxlength="30" list="ft-zones" value="${escapeHtml(sel.zone)}" ${edit ? '' : 'disabled'}><datalist id="ft-zones">${zones.map(z => `<option value="${escapeHtml(z)}">`).join('')}</datalist></label>
      <label>Forma <select id="ft-shape" ${edit ? '' : 'disabled'}>${[['square', 'Cuadrada'], ['round', 'Redonda'], ['rect', 'Rectangular']].map(([v, n]) => `<option value="${v}" ${v === sel.shape ? 'selected' : ''}>${n}</option>`).join('')}</select></label>
      <label>Ancho <input id="ft-w" type="number" min="40" max="400" step="10" value="${sel.w}" ${edit ? '' : 'disabled'}></label>
      <label>Alto <input id="ft-h" type="number" min="40" max="400" step="10" value="${sel.h}" ${edit ? '' : 'disabled'}></label>
      ${edit ? '<button class="secondary" id="ft-apply">Aplicar</button>' : ''}` : '<p class="empty">Toca una mesa para editarla. Arrástrala para colocarla.</p>'}</aside></div>
    <p class="hint">El plano es una vista opcional: PDA y TPV muestran las mesas en lista por zona. Las posiciones se ven al guardar. Una mesa se mueve a otra zona cambiando su zona.</p>
    ${floorModel.retired.length ? `<div class="section-title"><h2>Mesas retiradas (historial conservado)</h2></div><div class="card">${floorModel.retired.map(t => `<div class="account-row"><b>${escapeHtml(t.label)}</b><span>${escapeHtml(t.zone)} · nº ${t.table}</span><small>Retirada ${new Date(t.retired_at * 1000).toLocaleString('es-ES')}</small>${edit ? `<button class="secondary" data-restore="${t.table}">Recuperar</button>` : '<span></span>'}</div>`).join('')}</div>` : ''}`;
  document.querySelectorAll('[data-restore]').forEach(b => b.onclick = async () => { try { await api(`/api/erp/tables/${b.dataset.restore}/restore`, {}, crypto.randomUUID().replaceAll('-', '')); notice('Mesa recuperada.'); await renderFloor(); } catch (e) { notice(e.message, true); } });
  const add = $('#floor-add');
  if (add) add.onclick = async () => { const zone = prompt('Zona de la nueva mesa', floorZone); if (!zone) return; try { const r = await api('/api/erp/tables', {zone}, crypto.randomUUID().replaceAll('-', '')); notice(`Mesa ${r.label} añadida (nº ${r.table}).`); floorZone = r.zone; await renderFloor(); } catch (e) { notice(e.message, true); } };
  document.querySelectorAll('[data-fzone]').forEach(b => b.onclick = () => { floorZone = b.dataset.fzone; floorSelected = null; drawFloor(); });
  const save = $('#floor-save');
  if (save) save.onclick = async () => {
    try { await api('/api/erp/floor', {tables: floorModel.tables}, crypto.randomUUID().replaceAll('-', '')); notice('Plano guardado.'); await renderFloor(); }
    catch (e) { notice(e.message, true); }
  };
  const apply = $('#ft-apply');
  if (apply) apply.onclick = () => {
    Object.assign(sel, {label: $('#ft-label').value.trim(), zone: $('#ft-zone').value.trim() || sel.zone, shape: $('#ft-shape').value,
                        w: Math.max(40, Math.min(400, +$('#ft-w').value || sel.w)), h: Math.max(40, Math.min(400, +$('#ft-h').value || sel.h))});
    sel.x = Math.min(sel.x, 1000 - sel.w); floorZone = sel.zone; drawFloor(); notice('Cambio aplicado. Pulsa «Guardar plano».');
  };
  const canvas = $('#floor-canvas');
  document.querySelectorAll('[data-ft]').forEach(el => {
    el.onpointerdown = ev => {
      const t = floorModel.tables.find(x => x.table === +el.dataset.ft);
      floorSelected = t.table;
      if (!edit) { drawFloor(); return; }
      ev.preventDefault(); el.setPointerCapture(ev.pointerId);
      const rect = canvas.getBoundingClientRect(), start = {x: ev.clientX, y: ev.clientY, tx: t.x, ty: t.y};
      let moved = false;
      el.onpointermove = m => {
        const dx = (m.clientX - start.x) / rect.width * 1000, dy = (m.clientY - start.y) / rect.height * height;
        if (Math.abs(dx) + Math.abs(dy) > 4) moved = true;
        t.x = Math.max(0, Math.min(1000 - t.w, Math.round((start.tx + dx) / 10) * 10));
        t.y = Math.max(0, Math.min(1000 - t.h, Math.round((start.ty + dy) / 10) * 10));
        el.style.left = t.x / 10 + '%'; el.style.top = t.y / height * 100 + '%';
      };
      el.onpointerup = () => { el.onpointermove = null; el.onpointerup = null; drawFloor(); if (moved) notice('Mesa movida. Pulsa «Guardar plano».'); };
    };
  });
}

// ERP › Carta › Familias: icono y color de cada familia.
async function renderFamilies(container, data) {
  if (!data.can_edit) { container.innerHTML = data.categories.map(c => `<span class="tag">${escapeHtml(c.icon)} ${escapeHtml(c.name)}</span>`).join(' '); return; }
  container.innerHTML = data.categories.map(c => `<div class="account-row"><b>${escapeHtml(c.name)}</b><label>Icono <input class="menu-price" data-ficon="${escapeHtml(c.name)}" value="${escapeHtml(c.icon)}" maxlength="8"></label>
    <label>Color <input type="color" data-fcolor="${escapeHtml(c.name)}" value="${escapeHtml(c.color)}"></label><button class="secondary" data-fsave="${escapeHtml(c.name)}">Guardar</button></div>`).join('');
  container.querySelectorAll('[data-fsave]').forEach(b => b.onclick = async () => {
    const name = b.dataset.fsave;
    try {
      await api('/api/erp/menu/categories', {name, icon: container.querySelector(`[data-ficon="${CSS.escape(name)}"]`).value.trim(), color: container.querySelector(`[data-fcolor="${CSS.escape(name)}"]`).value}, crypto.randomUUID().replaceAll('-', ''));
      notice('Familia actualizada. Ya se ve así en PDA y TPV.');
    } catch (e) { notice(e.message, true); }
  });
}
