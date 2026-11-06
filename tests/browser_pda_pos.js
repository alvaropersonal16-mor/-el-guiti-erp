async (page) => {
  // Comandero /pda en móvil: plano -> familias -> productos -> ticket -> envío -> preparación -> cobro -> cierre.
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
      const timer=setTimeout(()=>reject(Error('Fixture: '+stderr)),10000);
      child.stdout.on('data', bytes=>{output+=bytes;const match=output.match(/^(\d+)\r?\n/);if(match){clearTimeout(timer);resolve(+match[1]);}});
      child.once('exit',code=>{clearTimeout(timer);reject(Error('Fixture terminó: '+code+' '+stderr));});
    });
    const base=`http://127.0.0.1:${port}`;
    page.on('dialog', d=>d.accept());
    await page.setViewportSize({width:390,height:844});
    await page.goto(base+'/pda');
    await page.waitForFunction(()=>document.querySelectorAll('.tcard').length===7);
    await page.click('[data-zone="Terraza"]');
    await page.waitForFunction(()=>document.querySelectorAll('.tcard').length===9);
    await page.click('[data-zone="Salón grande"]');
    await page.waitForFunction(()=>document.querySelectorAll('.tcard').length===18);
    await page.click('[data-zone="Salón pequeño"]');
    const layout = async () => page.evaluate(()=>({overflow: document.documentElement.scrollWidth>innerWidth+1,
      small:[...document.querySelectorAll('button')].filter(b=>b.offsetParent&&b.getBoundingClientRect().height<44).map(b=>b.id||b.className||b.textContent.trim().slice(0,12))}));
    let m = await layout(); check(!m.overflow && !m.small.length, 'Mesas: '+JSON.stringify(m));
    await shot('pda-1-mesas');

    // Mesa S5 -> familias con icono -> Bebidas: 2 cañas con la barra de cantidad.
    await page.click('[data-table="5"]');
    await page.waitForSelector('.cat');
    check((await page.textContent('#title')) === 'Salón pequeño · P5', 'Cabecera sin mesa');
    check(await page.locator('.cat').count() >= 8, 'Faltan familias');
    await shot('pda-2-familias');
    await page.click('[data-cat="Bebidas"]');
    await page.click('[data-q="2"]');
    await page.click('[data-add="c086"]');
    await page.waitForFunction(()=>document.querySelector('.last')&&document.querySelector('.last').textContent.includes('2 × Caña'));
    m = await layout(); check(!m.overflow && !m.small.length, 'Productos: '+JSON.stringify(m));
    await shot('pda-3-productos');
    // Pulpo con cantidad y nota rápida desde la hoja de opciones.
    await page.click('#cats');
    await page.click('[data-cat="Mariscos"]');
    await page.click('[data-more="c032"]');
    await page.click('#s-plus');
    await page.click('[data-chip="Para compartir"]');
    await page.click('#s-ok');
    // Croquetas con suplemento.
    await page.click('#cats');
    await page.click('[data-cat="Rebozados y frituras"]');
    await page.click('[data-more="c044"]');
    await page.check('[data-sup="queso"]');
    await page.click('#s-ok');
    check((await page.textContent('#draft-badge')) === '5', 'Contador del borrador incorrecto');

    // Ticket: borrador separado, enviar.
    await page.click('[data-go="ticket"]');
    await page.waitForSelector('.ticket.draft');
    check(await page.locator('.ticket.draft tbody tr').count() === 3, 'Borrador con filas inesperadas');
    check((await page.textContent('.ticket.draft')).includes('para compartir'), 'Nota no visible');
    await shot('pda-4-ticket');
    await page.click('#send');
    await page.waitForFunction(()=>!document.querySelector('.ticket.draft') && document.querySelector('.ticket .grp') && document.querySelector('.ticket .grp').textContent.includes('Comanda #'));
    check((await page.locator('.st.pending').count()) >= 2, 'Sin estados de preparación');

    // Cocina y barra preparan (API con la sesión demo); el ticket se actualiza solo.
    await page.evaluate(async()=>{
      const me=await (await fetch('/api/me')).json(), st=await (await fetch('/api/state')).json();
      const lines=st.orders.sort((a,b)=>(a.station==='cocina'?0:1)-(b.station==='cocina'?0:1));
      for(const l of lines){const r=await fetch('/api/pick',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':me.csrf,'X-Request-ID':crypto.randomUUID().replaceAll('-','')},body:JSON.stringify({id:l.id,version:l.version})});if(!r.ok)throw Error((await r.json()).error);}
    });
    await page.waitForFunction(()=>document.querySelectorAll('.st.served').length===3, null, {timeout:8000});

    // Cobro: cerrar con deuda se bloquea; entregado 50 € -> cambio.
    await page.click('[data-go="cobro"]');
    await page.waitForSelector('.due');
    await page.click('#close');
    await page.waitForFunction(()=>document.querySelector('#toast').textContent.includes('deuda pendiente'));
    const due = await page.evaluate(()=>document.querySelector('.due b').textContent);
    await page.click('[data-key="5"]'); await page.click('[data-key="0"]');
    check((await page.textContent('#entered')).includes('50,00'), 'Teclado sin importe');
    m = await layout(); check(!m.overflow && !m.small.length, 'Cobro: '+JSON.stringify(m));
    await shot('pda-5-cobro');
    await page.click('[data-method="cash"]');
    await page.waitForFunction(()=>document.querySelector('.banner.ok')&&document.querySelector('.banner.ok').textContent.includes('Cambio'));
    const change = await page.textContent('.banner.ok');
    await page.waitForFunction(()=>document.querySelector('.due b').textContent.includes('0,00'));
    await page.click('#close');
    await page.waitForFunction(()=>document.querySelector('[data-table="5"]') && document.querySelector('[data-table="5"]').classList.contains('free'));

    // Mesa S6: división entre 2 (tarjeta + efectivo).
    await page.click('[data-table="6"]');
    await page.click('[data-cat="Bebidas"]');
    await page.click('[data-q="4"]');
    await page.click('[data-add="c086"]');
    await page.click('[data-go="ticket"]');
    await page.click('#send');
    await page.waitForFunction(()=>!document.querySelector('.ticket.draft'));
    await page.click('[data-go="cobro"]');
    await page.waitForSelector('#split-plus');
    await page.click('#split-plus');
    await page.click('#split-use');
    await page.click('[data-method="card"]');
    await page.waitForFunction(()=>document.querySelector('#toast').textContent.includes('Cobro registrado'));
    await page.click('[data-quick]');
    await page.click('[data-method="cash"]');
    await page.waitForFunction(()=>document.querySelector('.due b') && document.querySelector('.due b').textContent.includes('0,00'), null, {timeout:8000});
    const payments = await page.evaluate(async()=>{const a=await (await fetch('/api/erp/accounts')).json();return a.accounts.map(x=>x.paid_cents);});
    return {due, change: change.trim(), accounts: payments.length};
  } finally {
    child.stdin.write('\n'); await new Promise(r=>setTimeout(r,500)); child.kill();
  }
}
