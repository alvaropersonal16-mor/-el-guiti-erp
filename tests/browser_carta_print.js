async (page) => {
  // Carta editable en el ERP -> PDA pide con el precio nuevo -> PDA y TPV imprimen pre-cuenta -> ERP ve el ticket.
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
  try {
    const port = await new Promise((resolve,reject) => {
      let output='';
      const timer=setTimeout(()=>reject(Error('Fixture: '+stderr)),10000);
      child.stdout.on('data', bytes=>{output+=bytes;const match=output.match(/^(\d+)\r?\n/);if(match){clearTimeout(timer);resolve(+match[1]);}});
      child.once('exit',code=>{clearTimeout(timer);reject(Error('Fixture terminó: '+code+' '+stderr));});
    });
    const base=`http://127.0.0.1:${port}`;
    page.on('dialog', dialog=>dialog.accept());
    await page.setViewportSize({width:1280,height:800});

    // 1. ERP: cambiar el precio de Croquetas a 7,50 €.
    await page.goto(base+'/erp');
    await page.waitForFunction(()=>document.querySelector('#metric-tables').textContent==='0');
    await page.click('[data-page="carta"]');
    await page.fill('#menu-search','Croquetas');
    await page.waitForSelector('[data-edit="c044"]');
    await page.click('[data-edit="c044"]');
    await page.fill('#f-price','7,50');
    await page.click('#f-save');
    await page.waitForFunction(()=>document.querySelector('#notice').textContent.includes('Producto actualizado'));

    // 1b. ERP: la Caña pasa de la tablet de bebidas a la de tapas.
    await page.fill('#menu-search','Caña estrella');
    await page.waitForSelector('[data-edit="c086"]');
    await page.click('[data-edit="c086"]');
    if (await page.inputValue('#f-station') !== 'barra:bebidas') throw Error('Destino inicial inesperado');
    await page.selectOption('#f-station','barra:tapas');
    await page.click('#f-save');
    await page.waitForFunction(()=>document.querySelector('#notice').textContent.includes('Producto actualizado'));
    await page.waitForFunction(()=>[...document.querySelectorAll('.menu-row')].some(r=>r.textContent.includes('Caña estrella levante')&&r.textContent.includes('Barra · Tapas')));

    // 2. PDA: pedir 2 croquetas en la mesa 1 e imprimir el ticket desde la pestaña Mesa.
    await page.goto(base+'/?view=pda');
    await PDA.tap(page,'Croquetas',2);
    await PDA.send(page); await PDA.sent(page);
    await PDA.tab(page,'mesa');
    await page.waitForSelector('#print-bill');
    await page.click('#print-bill');
    await page.waitForFunction(()=>document.getElementById('toast').textContent.includes('Ticket impreso'));

    // 3. TPV: misma mesa, botón Pre-cuenta.
    await page.goto(base+'/tpv');
    await page.waitForSelector('[data-pick="1"]');
    await page.click('[data-pick="1"]');
    await page.waitForSelector('#print:not([disabled])');
    await page.click('#print');
    await page.waitForFunction(()=>!document.querySelector('#notice').hidden&&document.querySelector('#notice').textContent.includes('Pre-cuenta impresa'));

    // 4. ERP: dos trabajos impresos con el total correcto (2 x 7,50).
    await page.goto(base+'/erp');
    await page.waitForFunction(()=>document.querySelector('#metric-tables').textContent==='1');
    await page.click('[data-page="printers"]');
    await page.waitForFunction(()=>document.querySelectorAll('[data-reprint]').length===2);
    const ticket = await page.locator('.ticket-preview').first().textContent();
    if (!ticket.includes('2 x Croquetas') || !ticket.includes('15,00 EUR') || !ticket.includes('no valido como factura')) throw Error('Ticket inesperado:\n'+ticket);
    return {jobs: 2, total: '15,00 EUR'};
  } finally {
    child.stdin.write('\n'); await new Promise(r=>setTimeout(r,500)); child.kill();
  }
}
