async (page) => {
  // Revisión visual y de navegación: PDA Mesas ↔ Para llevar (borradores), avisos no bloqueantes, ERP/TPV/KDS sin recortes.
  const path = require('path');
  const {spawn} = require('child_process');
  const root = path.resolve(process.cwd());
  const py = path.join(root, '.venv', 'Scripts', 'python.exe');
  const script = 'import sys,threading; from erp_simulation import SimulationWorkspace; '+
    'w=SimulationWorkspace(); s=w.create_server(port=0,local_demo=True); '+
    't=threading.Thread(target=s.serve_forever); t.start(); print(s.server_port,flush=True); '+
    'sys.stdin.readline(); s.shutdown(); t.join(); s.server_close(); w.close()';
  const child = spawn(py, ['-u','-c',script], {cwd:root, stdio:['pipe','pipe','pipe']});
  let stderr = '';
  child.stderr.on('data', bytes => stderr += bytes);
  const check = (ok, message) => { if (!ok) throw Error(message); };
  try {
    const port = await new Promise((resolve,reject) => {
      let output='';
      const timer=setTimeout(()=>reject(Error('Fixture: '+stderr)),15000);
      child.stdout.on('data', bytes=>{output+=bytes;const match=output.match(/^(\d+)\r?\n/);if(match){clearTimeout(timer);resolve(+match[1]);}});
      child.once('exit',code=>{clearTimeout(timer);reject(Error('Fixture terminó: '+code+' '+stderr));});
    });
    const base = `http://127.0.0.1:${port}`;
    const browser = page.context().browser();
    let promptAnswer = 'Motivo de prueba';
    const open = async (url, w, h, mobile = false) => {
      const ctx = await browser.newContext({viewport: {width: w, height: h}, ...(mobile ? {isMobile: true, hasTouch: true} : {})});
      const p = await ctx.newPage();
      p.on('dialog', d => d.type() === 'prompt' ? d.accept(d.message().startsWith('Entregado') ? '' : promptAnswer) : d.accept());
      p.on('pageerror', e => { throw e; });
      await p.goto(base + url); await p.waitForTimeout(900);
      return p;
    };
    const api = (p, url, data) => p.evaluate(async ([url, data]) => { const me = await (await fetch('/api/me')).json(); const r = await fetch(url, data ? {method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRF-Token': me.csrf, 'X-Request-ID': crypto.randomUUID().replaceAll('-', '')}, body: JSON.stringify(data)} : {}); return {status: r.status, body: await r.json()}; }, [url, data]);
    // Elementos visibles que se salen del ancho (ignora los que viven en un contenedor con desplazamiento propio).
    const clipped = (p, label) => p.evaluate(() => {
      const vw = window.innerWidth, bad = [];
      const scrollable = el => { for (let a = el.parentElement; a; a = a.parentElement) { const o = getComputedStyle(a).overflowX; if (o === 'auto' || o === 'scroll') return true; } return false; };
      for (const el of document.querySelectorAll('body *')) {
        const cs = getComputedStyle(el), r = el.getBoundingClientRect();
        if (cs.display === 'none' || cs.visibility === 'hidden' || r.width === 0 || r.height === 0 || el.closest('[hidden]') || ['SCRIPT', 'STYLE', 'OPTION', 'DATALIST'].includes(el.tagName)) continue;
        if (cs.position === 'fixed' && (r.left > vw || r.right < 0)) continue;
        if ((r.right > vw + 1 || r.left < -1) && !scrollable(el)) bad.push(`${el.tagName.toLowerCase()}${el.id ? '#' + el.id : ''}.${String(el.className).slice(0, 30)} [${Math.round(r.left)}..${Math.round(r.right)}] «${(el.textContent || '').trim().slice(0, 30)}»`);
      }
      return {bad: bad.slice(0, 6), scrollW: document.documentElement.scrollWidth, vw};
    }).then(r => { check(!r.bad.length && r.scrollW <= r.vw + 1, `${label}: elementos cortados o desplazamiento horizontal ${JSON.stringify(r)}`); });
    // El control es el que recibe el clic (no hay nada encima) y está dentro de la pantalla.
    const reachable = (p, selector, label) => p.evaluate(sel => {
      const el = document.querySelector(sel); if (!el) return {missing: true};
      el.scrollIntoView({block: 'nearest'});
      const r = el.getBoundingClientRect(), hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
      return {ok: !!hit && (el === hit || el.contains(hit) || hit.contains(el)), inside: r.left >= 0 && r.right <= window.innerWidth && r.top >= 0 && r.bottom <= window.innerHeight, by: hit && (hit.id || hit.className || hit.tagName)};
    }, selector).then(r => check(!r.missing && r.ok && r.inside, `${label}: ${selector} no es accesible ${JSON.stringify(r)}`));
    const texts = p => p.evaluate(() => document.body.innerText);
    // «Entendido» reconoce el aviso más antiguo; si hay más (+N) aparece el siguiente.
    const ackAll = async p => { for (let i = 0; i < 6 && await p.locator('#tk-alert [data-ack]').count(); i++) { await p.locator('#tk-alert [data-ack]').click(); await p.waitForTimeout(500); } };

    // ============================================================ PDA 390×844: Mesas ↔ Para llevar
    const pda = await open('/pda', 390, 844, true);
    await pda.waitForSelector('[data-mode="llevar"]');
    check(await pda.locator('#take-open').count() === 0, 'Ya no debe haber un botón suelto «Llevar»');
    check((await pda.locator('.modes button').allInnerTexts()).join('|').includes('Mesas') && (await pda.locator('.modes').innerText()).includes('Para llevar'), 'Faltan las dos secciones');
    await clipped(pda, 'PDA mesas');
    // borrador de una mesa
    await pda.locator('[data-table]').first().dispatchEvent('click');
    await pda.waitForTimeout(600);
    await pda.evaluate(() => { const t = POS.S.tables[0].table; POS.add(t, POS.S.products[0]); });
    const tableDraft = await pda.evaluate(() => POS.draftCount(POS.S.tables[0].table));
    check(tableDraft === 1, 'El borrador de mesa no se creó');
    await pda.locator('#back').click(); await pda.waitForTimeout(400);
    // tres pedidos creados en orden inverso a su hora de recogida
    const mk = (name, minutes, item) => api(pda, '/api/erp/takeaways', {customer_name: name, pickup_at: Date.now() / 1000 + minutes * 60, items: [{name: item, qty: 1}]});
    const late = await mk('Tercero Tarde', 300, 'Croquetas');
    const early = await mk('Primero Pronto', 100, 'Caña estrella levante');
    const mid = await mk('Segundo Medio', 200, 'Boquerones');
    check([late, early, mid].every(r => r.status === 200 && r.body.status === 'scheduled'), 'No se crearon los pedidos programados');
    await pda.locator('[data-mode="llevar"]').click();
    await pda.waitForSelector('#tk-new');
    const order = await pda.locator('.tk-card .tk-main b').allInnerTexts();
    check(order.join('|') === 'Primero Pronto|Segundo Medio|Tercero Tarde', 'Orden por hora de recogida incorrecto: ' + order.join('|'));
    const card = await pda.locator('.tk-card').first().innerText();
    check(/LL-\d{4}/.test(card) && /\d{2}:\d{2}/.test(card) && /€/.test(card) && /Programado/.test(card), 'La tarjeta debe mostrar código, hora, importe y estado: ' + card);
    check(!/\b9\d{3}\b/.test(await texts(pda)), 'No deben verse los identificadores internos 9000–9999');
    check((await pda.locator('.tk-card.st-scheduled').count()) === 3, 'Estado programado diferenciado');
    await clipped(pda, 'PDA para llevar (lista)');
    await reachable(pda, '#tk-new', 'PDA'); await reachable(pda, '[data-mode="mesas"]', 'PDA');
    // un solo toque para volver a Mesas, sin perder el borrador de la mesa
    await pda.locator('[data-mode="mesas"]').click(); await pda.waitForSelector('.tcard');
    check(await pda.locator('.tcard.draft').count() === 1, 'El borrador de la mesa debe seguir ahí');
    check(!(await texts(pda)).includes('Primero Pronto'), 'Los pedidos para llevar no se mezclan con las mesas');
    // formulario de pedido nuevo: se conserva al cambiar de sección y al recargar
    await pda.locator('[data-mode="llevar"]').click(); await pda.locator('#tk-new').click();
    await pda.fill('#f-name', 'Borrador Test'); await pda.fill('#f-phone', '600000777');
    await pda.fill('#f-q', 'Anchoas'); await pda.locator('[data-prod="Anchoas"]').click();
    await clipped(pda, 'PDA formulario de pedido');
    await pda.locator('[data-mode="mesas"]').click(); await pda.waitForSelector('.tcard');
    await pda.locator('[data-mode="llevar"]').click(); await pda.waitForSelector('#f-confirm');
    check((await pda.inputValue('#f-name')) === 'Borrador Test' && (await pda.locator('.line').innerText()).includes('Anchoas'), 'El pedido en curso debe conservarse al ir a Mesas y volver');
    await pda.reload(); await pda.waitForSelector('[data-mode="llevar"]');
    await pda.locator('[data-mode="llevar"]').click(); await pda.waitForSelector('#tk-new');
    await pda.locator('#tk-new').click(); await pda.waitForSelector('#f-name');
    check((await pda.inputValue('#f-name')) === 'Borrador Test', 'El borrador del pedido debe sobrevivir a una recarga');
    check(await pda.evaluate(() => POS.draftCount(POS.S.tables[0].table)) === 1, 'El borrador de mesa debe sobrevivir a una recarga');
    // confirmar con recogida inmediata (<15 min): se activa con aviso
    await pda.fill('#f-pick', await pda.evaluate(() => { const d = new Date(Date.now() + 9 * 60000), p = n => String(n).padStart(2, '0'); return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`; }));
    await pda.locator('#f-confirm').click();
    await pda.waitForSelector('.tk-card:has-text("Borrador Test")');
    check((await pda.locator('.tk-card:has-text("Borrador Test")').innerText()).includes('En preparación'), 'Debe quedar en preparación');
    check((await pda.locator('#tk-msg').innerText()).includes('15 minutos'), 'Debe avisar de la activación inmediata');
    // el borrador se borra al confirmar
    await pda.locator('#tk-new').click(); check((await pda.inputValue('#f-name')) === '', 'Tras confirmar, el formulario nuevo empieza vacío'); await pda.locator('#tk-back').click();
    // detalle
    await pda.locator('.tk-card:has-text("Primero Pronto") [data-open]').click();
    await pda.waitForSelector('[data-a="cancel"]');
    const detail = await texts(pda);
    check(/Primero Pronto/.test(detail) && /Caña estrella levante/.test(detail) && /Total \(precio fijado al confirmar\)/.test(detail), 'El detalle debe mostrar productos y total congelado');
    for (const sel of ['[data-a="modify"]', '[data-a="cancel"]', '#tk-back']) await reachable(pda, sel, 'PDA detalle');
    await clipped(pda, 'PDA detalle del pedido');
    // cancelar (programado) y ver el estado cancelado
    await pda.locator('[data-a="cancel"]').click(); await pda.waitForSelector('.tk-card');
    await pda.locator('[data-f="cancelled"]').click(); await pda.waitForSelector('.tk-card.st-cancelled');
    check((await pda.locator('.tk-card.st-cancelled').count()) === 1, 'El pedido cancelado debe verse en «Cancelados»');
    // listo + cobro en la recogida
    const mine = await api(pda, '/api/state');
    const slot = Object.entries(mine.body.takeaway).find(([, t]) => t.name === 'Borrador Test')[0];
    for (const o of mine.body.orders.filter(o => String(o.table_no) === slot)) await api(pda, '/api/pick', {id: o.id, version: o.version});
    await pda.locator('[data-f="active"]').click(); await pda.waitForSelector('.tk-card.st-ready', {timeout: 8000});
    check((await pda.locator('.tk-card.st-ready').innerText()).includes('LISTO'), 'Estado listo diferenciado');
    await pda.locator('.tk-card.st-ready [data-a="collect"]').click(); await pda.waitForSelector('#tk-msg:has-text("entregado")', {timeout: 8000});
    await pda.locator('[data-f="delivered"]').click(); await pda.waitForSelector('.tk-card.st-delivered');
    await clipped(pda, 'PDA entregados');

    // ============================================================ Avisos no bloqueantes
    const hot = await api(pda, '/api/erp/takeaways', {customer_name: 'Aviso Nuevo', pickup_at: Date.now() / 1000 + 7 * 60, items: [{name: 'Croquetas', qty: 1}, {name: 'Caña estrella levante', qty: 1}, {name: 'Montadito de lomo (Solo)', qty: 1}]});
    check(hot.status === 200, 'No se pudo crear el pedido que dispara el aviso');
    const strip = async (p, label) => {
      await p.waitForSelector('#tk-alert', {timeout: 10000});
      const m = await p.evaluate(() => { const s = document.getElementById('tk-alert'), b = s.querySelector('[data-ack]'), r = s.getBoundingClientRect(), br = b.getBoundingClientRect(); return {h: r.height, w: r.width, vw: innerWidth, top: r.top, btn: [br.left, br.right, br.height], one: s.querySelectorAll('[data-ack]').length, text: s.innerText}; });
      check(m.h <= 60 && m.top === 0 && m.w <= m.vw + 1, `${label}: la franja debe ser compacta (${JSON.stringify(m)})`);
      check(m.btn[0] >= 0 && m.btn[1] <= m.vw && m.btn[2] >= 40 && m.one === 1, `${label}: «Entendido» debe estar a la vista y ser pulsable ${JSON.stringify(m.btn)}`);
      await reachable(p, '#tk-alert [data-ack]', label);
      return m;
    };
    await pda.locator('[data-mode="mesas"]').click();
    const m1 = await strip(pda, 'PDA');
    for (const sel of ['[data-mode="llevar"]', '[data-mode="mesas"]', '#add-table', '[data-table]', '#back']) { if (sel !== '#back') await reachable(pda, sel, 'PDA con aviso'); }
    check(await pda.evaluate(() => document.getElementById('bar').getBoundingClientRect().top >= document.getElementById('tk-alert').getBoundingClientRect().bottom - 1), 'La cabecera de la PDA no debe quedar bajo el aviso');
    await pda.locator('[data-mode="llevar"]').click(); await pda.waitForSelector('#tk-new');
    await reachable(pda, '#tk-new', 'PDA con aviso'); await clipped(pda, 'PDA con aviso');
    await pda.locator('[data-table]').first().isVisible().catch(() => {});

    // ERP móvil 390×844
    const erp = await open('/erp', 390, 844, true);
    await strip(erp, 'ERP móvil');
    for (const name of ['takeaway', 'reservations', 'customers', 'messages', 'vat', 'carta', 'dashboard']) {
      await erp.locator(`[data-page="${name}"]`).click();       // clic real: falla si el aviso tapa el menú
      await erp.waitForTimeout(900);
      await reachable(erp, '#refresh', 'ERP móvil'); await clipped(erp, 'ERP móvil ' + name);
    }
    await erp.locator('[data-page="vat"]').click(); await erp.waitForTimeout(700);
    check(await erp.locator('#vat .csv-cols').isVisible(), 'La descripción de las columnas del CSV debe verse');
    await reachable(erp, '#tk-alert [data-ack]', 'ERP IVA');
    // carta: los tres controles repartidos y accesibles
    await erp.locator('[data-page="carta"]').click(); await erp.waitForSelector('#menu-search');
    const ctl = await erp.evaluate(() => ['#menu-search', '#menu-cat', '#menu-new'].map(s => { const r = document.querySelector(s).getBoundingClientRect(); return [Math.round(r.left), Math.round(r.right), Math.round(r.top), Math.round(r.height)]; }));
    check(ctl.every(c => c[0] >= 0 && c[1] <= 390 && c[3] >= 44), 'Controles de la carta recortados o pequeños ' + JSON.stringify(ctl));
    check(ctl[0][2] < ctl[1][2] && ctl[1][2] < ctl[2][2], 'Los controles de la carta deben ir uno bajo otro en móvil ' + JSON.stringify(ctl));
    // reservas: fecha en español completa
    const friday = await erp.evaluate(() => { const d = new Date(); d.setDate(d.getDate() + ((5 - d.getDay() + 7) % 7 || 7)); return d.toISOString().slice(0, 10); });
    await api(erp, '/api/erp/reservations', {customer_name: 'Fecha Legible', phone: '611000111', date: friday, time: '20:30', party: 4});
    await erp.locator('[data-page="reservations"]').click(); await erp.waitForSelector('[data-view="upcoming"]'); await erp.locator('[data-view="upcoming"]').click(); await erp.waitForSelector('.res-date');
    const rd = await erp.locator('.res-date').first().innerText();
    check(/^(Lunes|Martes|Miércoles|Jueves|Viernes|Sábado|Domingo), \d{1,2} de [a-záéíóú]+ de 20\d\d · \d{2}:\d{2}$/.test(rd), 'Fecha de reserva no legible: «' + rd + '»');
    check(!/\b\d{2}-\d{2}\b/.test(await erp.locator('.ops-card').first().innerText()), 'No debe quedar el formato ambiguo mes-día');
    // «Entendido» en el ERP: pulsa y desaparece el aviso del puesto «front» (también en la PDA, mismo puesto)
    await api(erp, '/api/erp/takeaways', {customer_name: 'Aviso Extra', pickup_at: Date.now() / 1000 + 6 * 60, items: [{name: 'Boquerones', qty: 1}]});
    await erp.waitForSelector('#tk-alert .tk-more', {timeout: 8000});
    check((await erp.locator('#tk-alert').innerText()).includes('+1') && (await erp.locator('#tk-alert').boundingBox()).height <= 60, 'Con varios avisos debe indicar «+N» sin crecer');
    await ackAll(erp);
    await erp.waitForFunction(() => !document.getElementById('tk-alert'));
    check(await erp.evaluate(() => !document.documentElement.classList.contains('tk-on') && !document.documentElement.style.getPropertyValue('--tk-h')), 'Al cerrar el aviso se recupera el espacio');

    // ERP escritorio y TPV 1280×800 (con aviso del puesto de cocina aún pendiente en otras pantallas)
    const tpv = await open('/tpv', 1280, 800);
    await tpv.waitForSelector('#t-take');
    check(await tpv.locator('#tk-alert').count() === 0, 'El puesto front ya reconoció el aviso');
    await api(tpv, '/api/erp/takeaways', {customer_name: 'Aviso Dos', pickup_at: Date.now() / 1000 + 6 * 60, items: [{name: 'Croquetas', qty: 1}]});
    const tm = await strip(tpv, 'TPV');
    for (const sel of ['#t-take', '#t-add', '#d-close']) await reachable(tpv, sel, 'TPV con aviso');
    await tpv.locator('#t-take').click(); await tpv.waitForSelector('#tk-new');
    for (const sel of ['#tk-new', '#tk-x', '#tk-alert [data-ack]']) await reachable(tpv, sel, 'TPV panel Para llevar');
    check(await tpv.evaluate(() => document.getElementById('tk-ov').getBoundingClientRect().top >= document.getElementById('tk-alert').getBoundingClientRect().bottom - 1), 'El panel de pedidos del TPV no debe quedar bajo el aviso');
    await tpv.locator('#tk-x').click();
    await tpv.locator('#d-close').click();
    await reachable(tpv, '#a-send', 'TPV'); await reachable(tpv, '#a-logout', 'TPV'); await clipped(tpv, 'TPV 1280×800');
    check(await tpv.evaluate(() => document.querySelector('.app').getBoundingClientRect().bottom <= innerHeight + 1), 'El TPV debe caber en pantalla con el aviso');

    // Cocina, montaditos, barra y tablets en varias resoluciones, con aviso activo
    const screens = [['/?view=cocina', 'cocina', '#tk-alert', 'header'], ['/?view=montaditos', 'montaditos', '#tk-alert', 'header'], ['/?view=barra', 'barra', '#tk-alert', 'header'],
                     ['/kds/bebidas', 'tablet bebidas', '#tk-alert', 'header.top'], ['/kds/tapas', 'tablet tapas', null, 'header.top']];
    for (const [w, h] of [[1280, 800], [1024, 768], [1920, 1080], [800, 1280]]) {
      for (const [url, name, alert, header] of screens) {
        const p = await open(url, w, h);
        const label = `${name} ${w}×${h}`;
        if (alert) {
          await strip(p, label);
          check(await p.evaluate(sel => document.querySelector(sel).getBoundingClientRect().top >= document.getElementById('tk-alert').getBoundingClientRect().bottom - 1, header), `${label}: la cabecera no debe quedar bajo el aviso`);
          const btn = await p.evaluate(() => { const b = document.querySelector('header button, header .tool, #sound'); if (!b) return true; const r = b.getBoundingClientRect(), hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return !!hit && (b === hit || b.contains(hit)); });
          check(btn, `${label}: un botón de la cabecera queda tapado`);
        }
        await clipped(p, label);
        await p.context().close();
      }
    }
    // Pulsar «Entendido» en cocina: desaparece y la cabecera recupera su sitio
    const cocina = await open('/?view=cocina', 1280, 800);
    await strip(cocina, 'cocina'); await ackAll(cocina);
    await cocina.waitForFunction(() => !document.getElementById('tk-alert'));
    check(await cocina.evaluate(() => document.querySelector('header').getBoundingClientRect().top === 0), 'La cabecera de cocina debe volver arriba');

    // ============================================================ Tablet de bebidas: cabecera compacta
    const tab = await open('/kds/bebidas', 1280, 800);
    await tab.waitForSelector('.ticket header.take');
    const hd = await tab.evaluate(() => { const h = document.querySelector('.ticket header.take'), r = h.getBoundingClientRect(), n = h.querySelector('.tkname'); return {h: r.height, text: h.innerText, nameOneLine: n.getBoundingClientRect().height < 40, pill: h.querySelector('.tkpill').innerText, hour: h.querySelector('.tkhour').innerText, code: h.querySelector('.tkcode').innerText, fs: parseFloat(getComputedStyle(n).fontSize)}; });
    check(hd.h <= 125, 'La cabecera de pedido para llevar debe ser compacta (' + hd.h + ' px)');
    check(/PARA LLEVAR/.test(hd.pill) && /LL-\d{4}/.test(hd.code) && /\d{2}:\d{2}/.test(hd.hour) && hd.nameOneLine && hd.fs >= 24, 'Cabecera de tablet incompleta ' + JSON.stringify(hd));
    await clipped(tab, 'tablet bebidas cabecera');
    return {tabs: true, order: order.join(', '), drafts: 'conservados', alertHeight: Math.round(m1.h), tpvAlert: Math.round(tm.h), header: hd.h, reservation: rd};
  } finally {
    try { child.stdin.write('\n'); } catch (_) {}
    setTimeout(() => child.kill(), 3000);
  }
}
