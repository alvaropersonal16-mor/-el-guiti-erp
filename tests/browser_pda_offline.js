async (page) => {
  // Comandero sin red: el envío queda pendiente con su identificador; al reintentar no se duplica.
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
    await page.setViewportSize({width:390,height:844});
    await page.goto(base+'/pda');
    await page.click('[data-zone="Salón grande"]');
    await page.click('[data-table="9"]');
    await page.click('[data-cat="Bebidas"]');
    await page.click('[data-add="c086"]');
    await page.click('[data-go="ticket"]');
    await page.context().setOffline(true);
    await page.click('#send');
    await page.waitForFunction(()=>document.querySelector('#toast').textContent.includes('no se duplicará'));
    check((await page.textContent('#send')).includes('Reintentar'), 'Sin botón de reintento');
    // Recarga sin red: el envío pendiente sobrevive (localStorage).
    await page.context().setOffline(false);
    await page.reload();
    await page.waitForSelector('[data-zone="Salón grande"]');
    await page.click('[data-zone="Salón grande"]');
    await page.click('[data-table="9"]');
    await page.click('[data-go="ticket"]');
    await page.waitForSelector('#send');
    // Doble toque: una sola comanda.
    await page.evaluate(()=>{const b=document.querySelector('#send');b.click();b.click();});
    await page.waitForFunction(()=>document.querySelector('.ticket .grp') && !document.querySelector('.ticket.draft'), null, {timeout:8000});
    const commands = await page.evaluate(async()=>(await (await fetch('/api/erp/tables/9')).json()).commands.length);
    check(commands === 1, 'Comandas duplicadas: '+commands);
    return {commands};
  } finally {
    child.stdin.write('\n'); await new Promise(r=>setTimeout(r,500)); child.kill();
  }
}
