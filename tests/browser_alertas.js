async (page) => {
  // Avisos de «pedido para llevar activado»: visual por puesto, sonoro configurable, sin duplicados tras recargar/reconectar.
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
    const open = async (url, w = 1100, h = 700) => { const ctx = await browser.newContext({viewport: {width: w, height: h}}); const p = await ctx.newPage(); p.on('dialog', d => d.accept()); await p.goto(base + url); return p; };
    const api = (p, url, data) => p.evaluate(async ([url, data]) => { const me = await (await fetch('/api/me')).json(); const r = await fetch(url, data ? {method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRF-Token': me.csrf, 'X-Request-ID': crypto.randomUUID().replaceAll('-', '')}, body: JSON.stringify(data)} : {}); return {status: r.status, body: await r.json()}; }, [url, data]);

    const cocina = await open('/?view=cocina');
    const tablet = await open('/kds/bebidas');
    const pda = await open('/pda', 390, 844);
    await pda.waitForSelector('[data-mode="llevar"]');
    // Un solo pitido por dispositivo (configurable).
    check((await api(pda, '/api/erp/crm/settings', {takeaway_alert_repeat: '1'})).status === 200, 'No se pudo configurar el aviso');
    for (const p of [cocina, tablet]) check(await p.evaluate(() => !document.getElementById('tk-alert')), 'No debe haber aviso antes de activarse');

    // Programado: no avisa. Activado (recogida dentro de 15 min): avisa en los puestos afectados.
    await api(pda, '/api/erp/takeaways', {customer_name: 'Ana Aviso', pickup_at: Date.now() / 1000 + 3600, items: [{name: 'Croquetas', qty: 1}]});
    await pda.waitForTimeout(3500);
    check(await cocina.evaluate(() => !document.getElementById('tk-alert')), 'Un pedido programado no debe avisar');
    const made = await api(pda, '/api/erp/takeaways', {customer_name: 'Luis Aviso', pickup_at: Date.now() / 1000 + 8 * 60, items: [{name: 'Croquetas', qty: 1}, {name: 'Caña estrella levante', qty: 1}]});
    check(made.status === 200 && made.body.warning, 'Debe activarse en el acto con aviso');
    await cocina.waitForSelector('#tk-alert', {timeout: 8000});
    await tablet.waitForSelector('#tk-alert', {timeout: 8000});
    await pda.waitForSelector('#tk-alert', {timeout: 8000});
    check((await cocina.locator('#tk-alert [data-ack]').count()) === 1, 'Un único aviso en cocina');
    check((await cocina.locator('#tk-alert').innerText()).includes('Luis Aviso'), 'El aviso debe nombrar al cliente');
    check(!(await cocina.locator('#tk-alert').innerText()).includes('Ana Aviso'), 'El programado no debe aparecer');
    await cocina.waitForTimeout(1500);
    const beeps = await cocina.evaluate(() => window.GUITI_BEEPS);
    check(beeps === 1, 'Debe sonar una vez (sonó ' + beeps + ')');

    // Recarga (como una reconexión): el aviso sigue pendiente, pero el sonido NO se repite.
    await cocina.reload();
    await cocina.waitForSelector('#tk-alert');
    await cocina.waitForTimeout(4000);
    check((await cocina.locator('#tk-alert [data-ack]').count()) === 1, 'Tras recargar sigue un único aviso');
    check((await cocina.evaluate(() => window.GUITI_BEEPS)) === 0, 'Tras recargar no debe volver a sonar');

    // Sin red: el aviso se mantiene y al volver no se duplica ni suena.
    await cocina.context().setOffline(true);
    await cocina.waitForTimeout(3500);
    await cocina.context().setOffline(false);
    await cocina.waitForTimeout(4000);
    check((await cocina.locator('#tk-alert [data-ack]').count()) === 1, 'Tras reconectar sigue un único aviso');
    check((await cocina.evaluate(() => window.GUITI_BEEPS)) === 0, 'Tras reconectar no debe sonar de nuevo');

    // Acuse por puesto: cocina lo cierra; bebidas y PDA siguen avisando hasta que lo cierre cada puesto.
    await cocina.locator('#tk-alert [data-ack]').click();
    await cocina.waitForFunction(() => !document.getElementById('tk-alert'));
    await cocina.reload(); await cocina.waitForTimeout(3500);
    check(await cocina.evaluate(() => !document.getElementById('tk-alert')), 'Tras el acuse no vuelve a avisar en cocina');
    check(await tablet.evaluate(() => !!document.getElementById('tk-alert')), 'La tablet de bebidas aún no lo ha reconocido');
    await tablet.locator('#tk-alert [data-ack]').click();
    await pda.locator('#tk-alert [data-ack]').click();
    await pda.waitForFunction(() => !document.getElementById('tk-alert'));

    // Silenciar sonido en el servidor: un nuevo pedido avisa visualmente pero no suena.
    await api(pda, '/api/erp/crm/settings', {takeaway_alert_sound: '0'});
    const caja = await open('/?view=cocina');
    await api(pda, '/api/erp/takeaways', {customer_name: 'Marta Silencio', pickup_at: Date.now() / 1000 + 5 * 60, items: [{name: 'Croquetas', qty: 1}]});
    await caja.waitForSelector('#tk-alert', {timeout: 8000});
    await caja.waitForTimeout(1500);
    check((await caja.evaluate(() => window.GUITI_BEEPS)) === 0, 'Con el sonido desactivado no debe sonar');
    return {beeps: 1, afterReload: 0, afterReconnect: 0, perStationAck: true, soundOff: true};
  } finally {
    try { child.stdin.write('\n'); } catch (_) {}
    setTimeout(() => child.kill(), 3000);
  }
}
