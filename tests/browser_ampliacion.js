async (page) => {
  // Ampliación: ERP en móvil (390 px), Para llevar desde PDA y TPV, reservas y clientes, pantallas de cocina.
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
  const noOverflow = async (p, label) => check(await p.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), 'Desbordamiento horizontal en ' + label);
  try {
    const port = await new Promise((resolve,reject) => {
      let output='';
      const timer=setTimeout(()=>reject(Error('Fixture: '+stderr)),15000);
      child.stdout.on('data', bytes=>{output+=bytes;const match=output.match(/^(\d+)\r?\n/);if(match){clearTimeout(timer);resolve(+match[1]);}});
      child.once('exit',code=>{clearTimeout(timer);reject(Error('Fixture terminó: '+code+' '+stderr));});
    });
    const base = `http://127.0.0.1:${port}`;
    const browser = page.context().browser();
    const mobile = await browser.newContext({viewport:{width:390,height:844}, isMobile:true, hasTouch:true, userAgent:'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36'});
    const erp = await mobile.newPage();
    const pdaCtx = await browser.newContext({viewport:{width:390,height:844}, isMobile:true, hasTouch:true});
    const pda = await pdaCtx.newPage();
    const tpvCtx = await browser.newContext({viewport:{width:1280,height:800}});
    const tpv = await tpvCtx.newPage();
    for (const p of [erp, pda, tpv]) { p.on('dialog', d => d.accept()); p.on('pageerror', e => { throw e; }); }

    // ---- ERP móvil: Para llevar
    await erp.goto(base + '/erp');
    await erp.waitForSelector('[data-page="takeaway"]');
    await erp.locator('[data-page="takeaway"]').click();
    await erp.locator('#tk-new').click();
    await erp.fill('#tk-name', 'Ana Móvil');
    await erp.fill('#tk-phone', '600111222');
    await erp.selectOption('#tk-cat', 'Rebozados y frituras');
    await erp.selectOption('#tk-prod', 'Croquetas');
    await erp.locator('#tk-add').click();
    await erp.locator('#tk-form button[type=submit]').click();
    await erp.waitForSelector('text=Sin cobro hasta la recogida', {timeout: 8000}).catch(() => {});
    await erp.waitForSelector('.ops-card:has-text("Ana Móvil")');
    check((await erp.locator('.ops-card').first().innerText()).includes('Programado'), 'El pedido debe quedar programado');
    await noOverflow(erp, 'ERP Para llevar');

    // ---- ERP móvil: Reservas y clientes
    await erp.locator('[data-page="reservations"]').click();
    await erp.locator('#rs-new').click();
    await erp.fill('#rs-name', 'Familia Pérez');
    await erp.fill('#rs-phone', '611222333');
    const friday = await erp.evaluate(() => { const d = new Date(); d.setDate(d.getDate() + ((5 - d.getDay() + 7) % 7 || 7)); return d.toISOString().slice(0, 10); });
    await erp.fill('#rs-d', friday); await erp.fill('#rs-t', '20:30'); await erp.fill('#rs-n', '5');
    await erp.check('#rs-consent');
    await erp.locator('#rs-form button[type=submit]').click();
    await erp.waitForSelector('.ops-card:has-text("Familia Pérez")', {timeout: 8000}).catch(async () => { await erp.locator('[data-view="upcoming"]').click(); await erp.waitForSelector('.ops-card:has-text("Familia Pérez")'); });
    await noOverflow(erp, 'ERP Reservas');
    await erp.locator('[data-page="customers"]').click();
    await erp.fill('#cu-q', 'Pérez');
    await erp.waitForSelector('#cu-list .ops-card:has-text("Familia Pérez")');
    await noOverflow(erp, 'ERP Clientes');
    await erp.locator('[data-page="messages"]').click();
    await erp.waitForSelector('text=Proveedor:');
    await noOverflow(erp, 'ERP Mensajes');
    await erp.locator('[data-page="vat"]').click();
    await erp.waitForSelector('text=pendientes de verificar');
    await noOverflow(erp, 'ERP IVA');

    // ---- PDA móvil: nuevo pedido para llevar (activación inmediata: faltan menos de 15 min)
    await pda.goto(base + '/pda');
    await pda.waitForSelector('[data-mode="llevar"]');
    await pda.locator('[data-mode="llevar"]').click();
    await pda.waitForSelector('.tk-card:has-text("Ana Móvil")');
    await pda.locator('#tk-new').click();
    await pda.fill('#f-name', 'Luis PDA');
    await pda.locator('[data-plus="30"]').click();
    await pda.locator('[data-plus="30"]').click();     // 30 min: dentro de los 15 minutos de activación no; se activa más tarde
    await pda.fill('#f-pick', await pda.evaluate(() => { const d = new Date(Date.now() + 8 * 60000), p = n => String(n).padStart(2, '0'); return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`; }));
    await pda.fill('#f-q', 'Caña');
    await pda.locator('[data-prod="Caña estrella levante"]').click();
    await pda.locator('#f-confirm').click();
    await pda.waitForSelector('.tk-card:has-text("Luis PDA")');
    check((await pda.locator('#tk-msg').innerText()).includes('15 minutos'), 'La PDA debe avisar de la activación inmediata');
    await noOverflow(pda, 'PDA Para llevar');

    // ---- La pantalla de cocina/barra clásica muestra «PARA LLEVAR»
    const bar = await browser.newContext({viewport:{width:1280,height:800}});
    const barra = await bar.newPage();
    await barra.goto(base + '/?view=barra');
    await barra.waitForSelector('text=PARA LLEVAR', {timeout: 10000});
    const tablet = await bar.newPage();
    await tablet.goto(base + '/kds/bebidas');
    await tablet.waitForSelector('.ticket header.take', {timeout: 10000});

    // ---- Preparar el pedido y cobrarlo SOLO al recoger (desde el TPV)
    const lines = await pda.evaluate(async () => (await POS.api('/api/state')).orders.map(o => ({id: o.id, version: o.version, station: o.station, command: o.command_id})));
    for (const line of lines.filter(l => l.station === 'barra' || l.station === 'cocina')) await pda.evaluate(([id, version]) => POS.api('/api/pick', {id, version}), [line.id, line.version]);
    await tpv.goto(base + '/tpv');
    await tpv.waitForSelector('#t-take');
    await tpv.locator('#t-take').click();
    await tpv.waitForSelector('#tk-ov .card:has-text("Luis PDA") >> text=Cobrar y entregar', {timeout: 15000});
    await tpv.locator('#tk-ov .card:has-text("Luis PDA") [data-a="collect"]').click();
    await tpv.waitForSelector('text=Pedido entregado', {timeout: 8000});
    const paid = await tpv.evaluate(async () => (await POS.api('/api/erp/takeaways?scope=all')).takeaways.find(t => t.customer_name === 'Luis PDA'));
    check(paid.status === 'delivered' && paid.payment_id, 'El pedido debe quedar entregado y con pago registrado');
    const before = await tpv.evaluate(async () => (await POS.api('/api/erp/takeaways?scope=all')).takeaways.find(t => t.customer_name === 'Ana Móvil'));
    check(before.status === 'scheduled' && !before.account, 'El pedido programado no puede tener cuenta ni cobro');
    return {checks: 'ERP móvil, PDA, TPV, pantallas de preparación y cobro en recogida'};
  } finally {
    try { child.stdin.write('\n'); } catch (_) {}
    setTimeout(() => child.kill(), 3000);
  }
}
