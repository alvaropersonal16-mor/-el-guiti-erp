async (page) => {
  // TPV de barra (1280x800): mesa -> cantidad x producto -> nota -> Can -> enviar -> preparar -> cobros -> cierre.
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
  const shot = async name => { if (SHOT_DIR) await page.screenshot({path: path.join(SHOT_DIR, name + '.png')}); };
  try {
    const port = await new Promise((resolve,reject) => {
      let output='';
      const timer=setTimeout(()=>reject(Error('Fixture TPV: '+stderr)),10000);
      child.stdout.on('data', bytes=>{output+=bytes;const match=output.match(/^(\d+)\r?\n/);if(match){clearTimeout(timer);resolve(+match[1]);}});
      child.once('exit',code=>{clearTimeout(timer);reject(Error('Fixture TPV terminó: '+code+' '+stderr));});
    });
    const base=`http://127.0.0.1:${port}`;
    page.on('dialog', dialog=>dialog.accept());
    await page.setViewportSize({width:1280,height:800});
    await page.goto(base+'/tpv');
    await page.waitForFunction(()=>document.querySelectorAll('[data-pick]').length===7);
    await shot('tpv-mesas');
    await page.click('[data-pick="7"]');
    await page.waitForFunction(()=>document.querySelector('#tlabel').textContent==='Salón pequeño · P7');
    const notice = text => page.waitForFunction(t=>!document.querySelector('#notice').hidden&&document.querySelector('#notice').textContent.includes(t), text, {timeout:8000});

    // 3 x Caña con el teclado; Pulpo con nota; Can cambia la cantidad de la línea seleccionada.
    await page.click('[data-cat="Bebidas"]');
    await page.click('[data-k="3"]');
    await page.click('[data-prod="c086"]');
    await page.click('[data-cat="Mariscos"]');
    await page.click('[data-prod="c032"]');
    await page.click('#addnote');
    await page.click('[data-chip="Para compartir"]');
    await page.click('#n-ok');
    await page.click('[data-k="2"]');
    await page.click('#qtykey');
    const draft = await page.$$eval('.row.draft', rows=>rows.map(r=>r.textContent.replace(/\s+/g,' ').trim()));
    check(draft.length===2 && draft[0].startsWith('3') && draft[1].startsWith('2') && draft[1].includes('para compartir'), 'Borrador: '+draft.join(' | '));
    await shot('tpv-borrador');
    const layout = await page.evaluate(()=>({overflow: document.documentElement.scrollWidth>innerWidth+1,
      small:[...document.querySelectorAll('button')].filter(b=>b.offsetParent&&b.getBoundingClientRect().height<44).map(b=>b.id||b.className)}));
    check(!layout.overflow && !layout.small.length, 'Disposición: '+JSON.stringify(layout));

    await page.click('#a-send');
    await notice('Comanda enviada');
    await page.waitForFunction(()=>!document.querySelector('.row.draft') && document.querySelector('.grp').textContent.includes('Comanda #'));
    check((await page.locator('.st.pending').count())===2, 'Sin estados de preparación');

    // Barra (tablet de bebidas y de tapas) prepara desde otro "dispositivo".
    await page.evaluate(async()=>{const me=await (await fetch('/api/me')).json(),st=await (await fetch('/api/state')).json();
      for(const l of st.orders){const r=await fetch('/api/pick',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':me.csrf,'X-Request-ID':crypto.randomUUID().replaceAll('-','')},body:JSON.stringify({id:l.id,version:l.version})});if(!r.ok)throw Error((await r.json()).error);}});
    await page.waitForFunction(()=>document.querySelectorAll('.st.served').length===2, null, {timeout:8000});

    // Con deuda no se cierra; pre-cuenta a la impresora virtual.
    await page.click('#a-close');
    await notice('deuda pendiente');
    await page.click('#print');
    await notice('Pre-cuenta impresa');

    // Parcial 5 € en efectivo; dividir entre 2 y cobrar una parte con tarjeta; resto en efectivo con entregado 50 €.
    await page.click('[data-k="5"]');
    await page.click('#paycash');
    await notice('Cobro registrado');
    await page.click('#a-split');
    await page.click('[data-n="2"]');
    await page.click('#paycard');
    await notice('Cobro registrado');
    await page.click('[data-k="5"]'); await page.click('[data-k="0"]');
    await page.click('#cashall');
    await notice('Cambio');
    const changeText = await page.textContent('#notice');
    await page.waitForFunction(()=>document.querySelector('#tstate').textContent==='Cobrada', null, {timeout:8000});
    await shot('tpv-cobrada');

    await page.click('#a-close');
    await notice('cerrada');
    await page.waitForFunction(()=>document.querySelector('#tstate').textContent==='Libre', null, {timeout:8000});
    const payments = await page.evaluate(async()=>(await (await fetch('/api/erp/accounts/1')).json()).payments.map(p=>p.method));
    check(JSON.stringify(payments)==='["cash","card","cash"]', 'Cobros: '+payments);
    return {payments, change: changeText.trim()};
  } finally {
    child.stdin.write('\n'); await new Promise(r=>setTimeout(r,500)); child.kill();
  }
}
