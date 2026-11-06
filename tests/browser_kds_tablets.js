async (page) => {
  // Dos tablets de barra (bebidas apaisada 1280x800, tapas vertical 800x1280) sobre el mismo servidor.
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
    const drinks = page;
    const tapas = await page.context().newPage();
    await drinks.setViewportSize({width:1280,height:800});
    await tapas.setViewportSize({width:800,height:1280});
    await drinks.goto(base+'/kds/bebidas');
    await tapas.goto(base+'/kds/tapas');
    for (const p of [drinks, tapas]) await p.waitForSelector('.empty');

    // Comanda mixta desde la "PDA" (API con la sesión de la demo).
    const order = (table, items) => drinks.evaluate(async ([table, items]) => {
      const me = await (await fetch('/api/me')).json(), st = await (await fetch('/api/state')).json();
      const session = st.sessions.find(s => s.table_no === table), id = crypto.randomUUID().replaceAll('-','');
      const r = await fetch('/api/order', {method:'POST', headers:{'Content-Type':'application/json','X-CSRF-Token':me.csrf,'X-Request-ID':id},
        body: JSON.stringify({table, session_id: session ? session.id : null, table_version: st.table_versions[table], request_id: id, pause:false, items})});
      if (!r.ok) throw Error((await r.json()).error); return r.json();
    }, [table, items]);
    await order(3, [{name:'Caña estrella levante',qty:2},{name:'Pulpo al horno',qty:1,note:'trozos grandes'},{name:'Croquetas',qty:1}]);
    await order(7, [{name:'Café con leche',qty:1}]);

    await drinks.waitForFunction(()=>document.querySelectorAll('.ticket').length===2);
    await tapas.waitForFunction(()=>document.querySelectorAll('.ticket').length===1);
    const drinkText = await drinks.locator('#board').innerText(), tapaText = await tapas.locator('#board').innerText();
    check(drinkText.includes('Caña') && drinkText.includes('Café') && !drinkText.includes('Pulpo') && !drinkText.includes('Croquetas'), 'Bebidas muestra productos ajenos: '+drinkText);
    check(tapaText.includes('Pulpo') && tapaText.includes('trozos grandes') && !tapaText.includes('Caña'), 'Tapas muestra productos ajenos: '+tapaText);
    check(drinkText.includes('producto(s) en tapas'), 'Falta el aviso del otro destino');

    // Ergonomía de tablet: sin desbordamiento y objetivos táctiles grandes.
    for (const p of [drinks, tapas]) {
      const m = await p.evaluate(()=>({overflow: document.documentElement.scrollWidth > innerWidth,
        minTouch: Math.min(...[...document.querySelectorAll('button')].filter(b=>b.offsetParent).map(b=>b.getBoundingClientRect().height))}));
      check(!m.overflow, 'Desbordamiento horizontal'); check(m.minTouch >= 56, 'Botón demasiado pequeño: '+m.minTouch);
    }

    // Bebidas recoge el ticket de la mesa 3 con un toque; tapas no se ve afectada.
    await drinks.locator('.ticket', {hasText:'MESA P3'}).locator('.done').click();
    await drinks.waitForFunction(()=>document.querySelectorAll('.ticket').length===1);
    await tapas.waitForTimeout(1800);
    check(await tapas.locator('.ticket').count() === 1, 'Tapas perdió su ticket');

    // Deshacer devuelve el ticket a la tablet de bebidas.
    await drinks.click('#undo');
    await drinks.waitForFunction(()=>document.querySelectorAll('.ticket').length===2);

    // Tapas recoge una línea suelta.
    await tapas.locator('.line').first().click();
    await tapas.waitForSelector('.empty');

    // Sin conexión: la acción queda pendiente y se envía al volver, sin duplicar.
    await drinks.context().setOffline(true);
    await drinks.locator('.ticket', {hasText:'MESA P7'}).locator('.done').click();
    await drinks.waitForFunction(()=>document.querySelector('#net').classList.contains('off'));
    await drinks.context().setOffline(false);
    await drinks.waitForFunction(()=>document.querySelectorAll('.ticket').length===1, null, {timeout:10000});
    const picks = await drinks.evaluate(async()=>{const e=await (await fetch('/api/audit')).json();return e.events.filter(x=>x.kind==='pick').length;});
    return {tablets: 2, picksAudited: picks};
  } finally {
    child.stdin.write('\n'); await new Promise(r=>setTimeout(r,500)); child.kill();
  }
}
