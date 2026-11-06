async (page) => {
  // TPV y ERP en una tablet táctil emulada: objetivos de 48 px o más y sin desbordamiento horizontal.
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
  let context;
  try {
    const port = await new Promise((resolve,reject) => {
      let output='';
      const timer=setTimeout(()=>reject(Error('Fixture: '+stderr)),10000);
      child.stdout.on('data', bytes=>{output+=bytes;const match=output.match(/^(\d+)\r?\n/);if(match){clearTimeout(timer);resolve(+match[1]);}});
      child.once('exit',code=>{clearTimeout(timer);reject(Error('Fixture terminó: '+code+' '+stderr));});
    });
    const base=`http://127.0.0.1:${port}`;
    context = await page.context().browser().newContext({viewport:{width:1280,height:800}, hasTouch:true, isMobile:true, deviceScaleFactor:1.5});
    const tab = await context.newPage();
    tab.on('dialog', d=>d.accept());
    const measure = () => tab.evaluate(()=>{
      const visible=[...document.querySelectorAll('button,select,input:not([type=checkbox])')].filter(b=>b.offsetParent&&getComputedStyle(b).visibility!=='hidden');
      const small=visible.filter(b=>b.getBoundingClientRect().height<48).map(b=>(b.id||b.className||b.tagName)+':'+Math.round(b.getBoundingClientRect().height));
      return {coarse: matchMedia('(pointer:coarse)').matches, overflow: document.documentElement.scrollWidth>innerWidth+1, small, count: visible.length};
    });
    const results = {};
    await tab.goto(base+'/tpv');
    await tab.waitForSelector('[data-pick="4"]');
    await tab.tap('[data-pick="4"]');
    await tab.tap('.prod');
    results.tpv = await measure();
    await tab.goto(base+'/pda');
    await tab.waitForSelector('[data-table="4"]');
    results.pdaMesas = await measure();
    await tab.tap('[data-table="4"]');
    await tab.tap('.cat');
    results.pdaCarta = await measure();
    await tab.goto(base+'/erp');
    await tab.waitForFunction(()=>document.querySelector('#metric-tables').textContent!=='—');
    results.erp = await measure();
    await tab.tap('[data-page="carta"]');
    await tab.waitForSelector('[data-edit]');
    results.carta = await measure();
    for (const [name, r] of Object.entries(results)) {
      if (!r.coarse) throw Error('Emulación táctil no activa');
      if (r.overflow) throw Error(name+': desbordamiento horizontal');
      if (r.small.length) throw Error(name+': objetivos pequeños '+r.small.slice(0,8).join(', '));
    }
    return Object.fromEntries(Object.entries(results).map(([k,v])=>[k,v.count]));
  } finally {
    if (context) await context.close().catch(()=>{});
    child.stdin.write('\n'); await new Promise(r=>setTimeout(r,500)); child.kill();
  }
}
