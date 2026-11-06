async (page) => {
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
      const timer=setTimeout(()=>reject(Error('Fixture ERP: '+stderr)),10000);
      child.stdout.on('data', bytes=>{output+=bytes;const match=output.match(/^(\d+)\r?\n/);if(match){clearTimeout(timer);resolve(+match[1]);}});
      child.once('exit',code=>{clearTimeout(timer);reject(Error('Fixture ERP terminó: '+code+' '+stderr));});
    });
    const base=`http://127.0.0.1:${port}`;
    page.on('dialog', dialog=>dialog.accept());
    await page.setViewportSize({width:390,height:844});
    await page.goto(base+'/erp');
    await page.waitForFunction(()=>document.querySelector('#metric-tables').textContent==='0');
    if(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth))throw Error('Desbordamiento móvil');
    await page.keyboard.press('Tab');
    if(!(await page.evaluate(()=>document.activeElement.tagName==='BUTTON')))throw Error('Navegación por teclado no disponible');
    await page.click('[data-page="tpv"]');
    await page.locator('.product').first().click();
    await page.locator('.product').first().click();
    await page.locator('[data-extra="salsa"]').check();
    await page.locator('[data-note="0"]').fill('Prueba ficticia');
    await page.evaluate(()=>{const original=window.fetch;let first=true;window.fetch=async (...args)=>{const response=await original(...args);if(first&&args[0]==='/api/order'){first=false;throw Error('respuesta perdida');}return response;};});
    await page.click('#send-order');
    await page.waitForFunction(()=>document.querySelector('#notice').textContent.includes('No se pudo confirmar'));
    await page.reload();
    await page.click('[data-page="tpv"]');
    await page.waitForSelector('#send-order');
    if(!(await page.locator('#send-order').textContent()).includes('pendiente'))throw Error('No recuperó el envío');
    await page.click('#send-order');
    await page.waitForFunction(()=>document.querySelector('#notice').textContent.includes('enviada correctamente'));
    const result=await page.evaluate(async()=>({state:await (await fetch('/api/state')).json(),accounts:await (await fetch('/api/erp/accounts')).json()}));
    if(result.state.orders.length!==1||result.accounts.accounts.length!==1)throw Error('Reintento duplicado');
    if(!result.state.orders[0].note.includes('Extra salsa'))throw Error('Suplemento no llegó a estación');
    if(result.accounts.accounts[0].charged_cents<=50)throw Error('Cargo incorrecto');
    await page.click('[data-page="accounts"]');
    await page.locator('#accounts-list [data-account]').first().click();
    await page.waitForSelector('[data-pay="cash"]');
    await page.selectOption('#payment-mode','units');
    await page.locator('[data-charge]').first().fill('1');
    await page.evaluate(()=>{const original=window.fetch;let first=true;window.fetch=async (...args)=>{const response=await original(...args);if(first&&String(args[0]).endsWith('/payments')){first=false;throw Error('respuesta perdida');}return response;};});
    await page.click('[data-pay="cash"]');
    await page.waitForFunction(()=>document.querySelector('#notice').textContent.includes('No se pudo confirmar el cobro'));
    await page.reload();
    await page.click('[data-page="accounts"]');
    await page.locator('#accounts-list [data-account]').first().click();
    await page.click('#retry-payment');
    await page.waitForFunction(()=>document.querySelector('#notice').textContent.includes('Cobro simulado registrado'));
    let detail=await page.evaluate(async()=>await (await fetch('/api/erp/accounts/1')).json());
    if(detail.payments.length!==1||detail.balance_cents<=0)throw Error('Cobro parcial duplicado o saldo incorrecto');
    await page.locator('[data-charge]').first().fill('1');
    await page.click('[data-pay="card"]');
    await page.waitForFunction(()=>!sessionStorage.getItem('erp_payment')&&document.querySelector('#notice').textContent.includes('Cobro simulado registrado'));
    detail=await page.evaluate(async()=>await (await fetch('/api/erp/accounts/1')).json());
    if(detail.payments.length!==2||detail.balance_cents!==0)throw Error('Cobro dividido incorrecto');
    await page.evaluate(async id=>{const me=await (await fetch('/api/me')).json();const response=await fetch('/api/pick',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':me.csrf,'X-Request-ID':crypto.randomUUID().replaceAll('-','')},body:JSON.stringify({id,version:0})});if(!response.ok)throw Error('No se pudo recoger la línea');},result.state.orders[0].id);
    await page.locator('#accounts-list [data-account]').first().click();
    await page.waitForSelector('#refund-button');
    await page.locator('#refund-reason').fill('Simulación');
    await page.click('#refund-button');
    await page.waitForFunction(()=>document.querySelector('#notice').textContent.includes('Devolución simulada registrada'));
    detail=await page.evaluate(async()=>await (await fetch('/api/erp/accounts/1')).json());
    if(detail.refunds.length!==1||detail.balance_cents!==0)throw Error('Devolución incorrecta');
    await page.click('[data-page="tpv"]');
    await page.selectOption('#table','2');
    await page.locator('.product').first().click();
    await page.click('#send-order');
    await page.waitForFunction(()=>document.querySelector('#notice').textContent.includes('Comanda enviada correctamente'));
    const second=await page.evaluate(async()=>await (await fetch('/api/state')).json());
    const secondOrder=second.orders.find(o=>o.table_no===2);
    await page.evaluate(async id=>{const me=await (await fetch('/api/me')).json();const response=await fetch('/api/pick',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':me.csrf,'X-Request-ID':crypto.randomUUID().replaceAll('-','')},body:JSON.stringify({id,version:0})});if(!response.ok)throw Error('No se pudo recoger');},secondOrder.id);
    await page.click('[data-page="accounts"]');
    await page.locator('#accounts-list [data-account="2"]').click();
    await page.locator('#incident-reason').fill('Impago de prueba');
    await page.click('#incident-button');
    await page.waitForFunction(()=>document.querySelector('#notice').textContent.includes('Impago registrado'));
    const incident=await page.evaluate(async()=>await (await fetch('/api/erp/accounts/2')).json());
    if(incident.account.status!=='incident'||incident.balance_cents<=0)throw Error('Incidencia incorrecta');
    await page.selectOption('#account-filter','incident');
    if(await page.locator('#accounts-list [data-account]').count()!==1)throw Error('Filtro de impagos incorrecto');
    await page.click('[data-page="audit"]');
    await page.waitForFunction(()=>document.querySelector('#audit-list').textContent.includes('erp_incident'));
    const pda=await page.context().newPage();
    try{
      await pda.goto(base+'/?view=pda');
      await pda.waitForSelector('#cats [data-cat]');
      await pda.selectOption('#table','23');
      const synthetic=await pda.evaluate(()=>Object.fromEntries(['cocina','montaditos','barra'].map(station=>[station,S.menu.find(m=>m.station===station).name])));
      await PDA.tap(pda,synthetic.cocina);
      await PDA.tap(pda,synthetic.montaditos);
      await PDA.tap(pda,synthetic.barra);
      await PDA.send(pda);
      await PDA.sent(pda);
      const live=await pda.evaluate(async()=>await (await fetch('/api/state')).json());
      const stations=new Set(live.orders.filter(o=>o.table_no===23).map(o=>o.station));
      if(!['cocina','montaditos','barra'].every(s=>stations.has(s)))throw Error('La comanda PDA no llegó a las tres estaciones');
      const list=await pda.evaluate(async()=>await (await fetch('/api/erp/accounts')).json());
      const pdaAccount=list.accounts.find(a=>a.table_no===23);
      const pdaDetail=await pda.evaluate(async id=>await (await fetch('/api/erp/accounts/'+id)).json(),pdaAccount.id);
      if(pdaDetail.charges.length!==3)throw Error('La comanda PDA no creó los tres cargos');
    }finally{await pda.close();}
    return {orders:result.state.orders.length,charged:result.accounts.accounts[0].charged_cents};
  } finally {
    await new Promise((resolve,reject)=>{if(child.exitCode!==null)return resolve();const timer=setTimeout(()=>reject(Error('No se detuvo fixture ERP')),5000);child.once('exit',code=>{clearTimeout(timer);code===0?resolve():reject(Error('Salida fixture ERP '+code));});child.stdin.end('\n');});
  }
}
