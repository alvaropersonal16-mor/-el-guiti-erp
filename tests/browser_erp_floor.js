async (page) => {
  // ERP › Plano de sala: arrastrar una mesa y guardar; ERP › Carta › Familias: cambiar icono. El comandero lo refleja.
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
    page.on('dialog', d=>d.accept());
    await page.setViewportSize({width:1280,height:900});
    await page.goto(base+'/erp');
    await page.waitForFunction(()=>document.querySelector('#metric-tables').textContent!=='—');
    await page.click('[data-page="floor"]');
    await page.waitForSelector('[data-ft="1"]');
    const box = await page.locator('[data-ft="1"]').boundingBox();
    await page.mouse.move(box.x + box.width/2, box.y + box.height/2);
    await page.mouse.down();
    await page.mouse.move(box.x + box.width/2 + 120, box.y + box.height/2 + 60, {steps: 8});
    await page.mouse.up();
    await page.waitForSelector('#ft-label');
    await page.fill('#ft-label', 'Ventana');
    await page.click('#ft-apply');
    await page.click('#floor-save');
    await page.waitForFunction(()=>document.querySelector('#notice').textContent.includes('Plano guardado'));
    const saved = await page.evaluate(async()=>(await (await fetch('/api/erp/floor')).json()).tables.find(t=>t.table===1));
    check(saved.x > 40 && saved.label === 'Ventana', 'Plano no guardado: '+JSON.stringify(saved));

    await page.click('[data-page="carta"]');
    await page.waitForSelector('[data-ficon="Bebidas"]');
    await page.fill('[data-ficon="Bebidas"]', '🍻');
    await page.click('[data-fsave="Bebidas"]');
    await page.waitForFunction(()=>document.querySelector('#notice').textContent.includes('Familia actualizada'));

    await page.setViewportSize({width:390,height:844});
    await page.goto(base+'/pda');
    await page.waitForSelector('[data-table="1"]');
    await page.click('#view-toggle');                      // plano: vista opcional
    await page.waitForSelector('.floor [data-table="1"]');
    const pda = await page.evaluate(()=>{const b=document.querySelector('[data-table="1"]');return {label:b.textContent, left:parseFloat(b.style.left)};});
    check(pda.label.includes('Ventana') && Math.abs(pda.left - saved.x/10) < 0.01, 'PDA sin el plano nuevo: '+JSON.stringify(pda));
    await page.click('.floor [data-table="1"]');
    await page.waitForSelector('[data-cat="Bebidas"]');
    check((await page.textContent('[data-cat="Bebidas"]')).includes('🍻'), 'Icono de familia no actualizado');
    return {x: saved.x, y: saved.y, label: saved.label};
  } finally {
    child.stdin.write('\n'); await new Promise(r=>setTimeout(r,500)); child.kill();
  }
}
