async (page) => {
  // Mesas dinámicas entre dispositivos: PDA (móvil) y TPV (1280x800) sobre el mismo servidor; recuperación en el ERP.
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
      const timer=setTimeout(()=>reject(Error('Fixture: '+stderr)),10000);
      child.stdout.on('data', bytes=>{output+=bytes;const match=output.match(/^(\d+)\r?\n/);if(match){clearTimeout(timer);resolve(+match[1]);}});
      child.once('exit',code=>{clearTimeout(timer);reject(Error('Fixture terminó: '+code+' '+stderr));});
    });
    const base=`http://127.0.0.1:${port}`;
    // Dos dispositivos: contextos separados (cada uno con su ventana y su almacenamiento).
    const tpvContext = await page.context().browser().newContext();
    const pda = page, tpv = await tpvContext.newPage();
    for (const p of [pda, tpv]) p.on('dialog', d=>d.accept());
    await pda.setViewportSize({width:390,height:844});
    await tpv.setViewportSize({width:1280,height:800});
    await pda.goto(base+'/pda');
    await tpv.goto(base+'/tpv');
    await pda.waitForSelector('.tcard');
    const zoneCounts = await pda.$$eval('[data-zone]', b=>b.map(x=>x.textContent.replace(/\s+/g,' ').trim()));
    check(JSON.stringify(zoneCounts)==='["Salón pequeño 7","Salón grande 18","Terraza 9"]', 'Zonas: '+zoneCounts);
    if (SHOT_DIR) await pda.screenshot({path: path.join(SHOT_DIR, 'pda-mesas-lista.png')});

    // 1. PDA añade una mesa en el salón grande con la etiqueta sugerida.
    await pda.click('[data-zone="Salón grande"]');
    await pda.click('#add-table');
    await pda.waitForFunction(()=>document.querySelector('#t-label') && document.querySelector('#t-label').value==='G19');
    await pda.click('#t-ok');
    await pda.waitForFunction(()=>document.querySelector('#toast').textContent.includes('G19'));
    check(await pda.locator('[data-table="35"]').count()===1, 'G19 no aparece en la PDA');

    // 2. El TPV la ve y añade otra en la terraza.
    await tpv.waitForSelector('[data-zone]');
    await tpv.click('[data-zone="Salón grande"]');
    await tpv.waitForSelector('[data-pick="35"]', {timeout:8000});
    await tpv.click('[data-zone="Terraza"]');
    await tpv.click('#t-add');
    await tpv.waitForFunction(()=>document.querySelector('#t-label') && document.querySelector('#t-label').value==='T10');
    await tpv.click('#t-ok');
    await tpv.waitForSelector('[data-pick="36"]');
    if (SHOT_DIR) await tpv.screenshot({path: path.join(SHOT_DIR, 'tpv-mesas-lista.png')});

    // 3. La PDA la recibe sola y la retira (libre). El TPV deja de mostrarla.
    await pda.click('[data-zone="Terraza"]');
    await pda.waitForSelector('[data-table="36"]', {timeout:8000});
    await pda.click('#manage');
    await pda.click('[data-retire="36"]');
    await pda.waitForFunction(()=>!document.querySelector('[data-table="36"]'));
    await tpv.waitForFunction(()=>!document.querySelector('[data-pick="36"]'), null, {timeout:8000});   // el TPV se actualiza solo

    // 4. Una mesa ocupada no se puede retirar; un borrador se ve en el plano de mesas.
    await pda.click('#manage');
    await pda.click('[data-zone="Salón grande"]');
    await pda.click('[data-table="35"]');
    await pda.click('[data-cat="Bebidas"]');
    await pda.click('[data-add="c086"]');
    await pda.click('[data-go="ticket"]');
    await pda.click('#send');
    await pda.waitForFunction(()=>!document.querySelector('.ticket.draft'));
    await pda.click('[data-go="mesas"]');
    await pda.click('[data-zone="Salón pequeño"]');
    await pda.click('[data-table="2"]');
    await pda.click('[data-cat="Bebidas"]');
    await pda.click('[data-add="c086"]');
    await pda.click('[data-go="mesas"]');
    check(await pda.locator('[data-table="2"].draft .dot').count()===1, 'Sin aviso de borrador en P2');
    await pda.click('#manage');
    check(await pda.locator('[data-retire="2"]').count()===0, 'Una mesa con borrador no debe ofrecer Retirar');
    await pda.click('[data-zone="Salón grande"]');
    check(await pda.locator('[data-retire="35"]').count()===0, 'Una mesa ocupada no debe ofrecer Retirar');
    check(await pda.locator('[data-retire="8"]').count()===1, 'Una mesa libre debe ofrecer Retirar');
    const occupied = await pda.evaluate(async()=>{const me=await (await fetch('/api/me')).json();const r=await fetch('/api/erp/tables/35/retire',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':me.csrf,'X-Request-ID':crypto.randomUUID().replaceAll('-','')},body:'{}'});return r.status;});
    check(occupied===409, 'El servidor debe rechazar retirar una mesa ocupada');

    // 5. ERP: la mesa retirada aparece con su historial y se recupera.
    await tpv.goto(base+'/erp');
    await tpv.waitForFunction(()=>document.querySelector('#metric-tables').textContent!=='—');
    await tpv.click('[data-page="floor"]');
    await tpv.waitForSelector('[data-restore="36"]');
    await tpv.click('[data-restore="36"]');
    await tpv.waitForFunction(()=>document.querySelector('#notice').textContent.includes('Mesa recuperada'));
    await pda.click('#manage');
    await pda.click('[data-zone="Terraza"]');
    await pda.waitForSelector('[data-table="36"]', {timeout:8000});
    await tpvContext.close();
    return {added: ['G19', 'T10'], retiredAndRestored: 'T10'};
  } finally {
    child.stdin.write('\n'); await new Promise(r=>setTimeout(r,500)); child.kill();
  }
}
