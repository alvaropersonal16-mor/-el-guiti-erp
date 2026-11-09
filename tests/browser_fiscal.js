async (page) => {
  // ERP › Facturas y Caja: ticket, factura, rectificativa, movimiento, informe X y cierre Z, en móvil y escritorio, sin desbordes.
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
    const answers = [];
    const open = async (w, h) => {
      const ctx = await browser.newContext({viewport: {width: w, height: h}});
      const p = await ctx.newPage();
      ctx.on('page', popup => { if (popup !== p) popup.close().catch(() => {}); });
      p.on('dialog', d => d.type() === 'prompt' ? d.accept(answers.length ? answers.shift() : '') : d.accept());
      await p.goto(base + '/erp'); await p.waitForFunction(() => !document.querySelector('#identity').textContent.startsWith('Conectando'));
      return p;
    };
    const api = (p, url, data) => p.evaluate(async ([url, data]) => { const me = await (await fetch('/api/me')).json(); const r = await fetch(url, data ? {method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRF-Token': me.csrf, 'X-Request-ID': crypto.randomUUID().replaceAll('-', '')}, body: JSON.stringify(data)} : {}); return {status: r.status, body: await r.json()}; }, [url, data]);
    const sale = async (p, table, name, method) => {
      const state = (await api(p, '/api/state')).body;
      const order = await api(p, '/api/order', {table, session_id: null, table_version: state.table_versions[String(table)] || 0, request_id: crypto_id(), pause: false, items: [{name, qty: 2}]});
      check(order.status === 200, 'Comanda: ' + JSON.stringify(order.body));
      const accounts = (await api(p, '/api/erp/accounts')).body.accounts;
      const account = accounts.reduce((a, b) => a.id > b.id ? a : b);
      const paid = await api(p, `/api/erp/accounts/${account.id}/payments`, {method, amount_cents: account.balance_cents});
      check(paid.status === 200, 'Cobro: ' + JSON.stringify(paid.body));
      return account.id;
    };
    const crypto_id = () => Array.from({length: 32}, () => Math.floor(Math.random() * 16).toString(16)).join('');
    const noOverflow = async (p, label) => { const o = await p.evaluate(() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})); check(o.sw <= o.iw + 1, `${label}: desbordamiento horizontal ${o.sw}>${o.iw}`); };

    for (const [w, h, label] of [[390, 844, 'móvil'], [1280, 800, 'escritorio']]) {
      const p = await open(w, h);
      await sale(p, label === 'móvil' ? 1 : 2, 'Croquetas', 'cash');
      await sale(p, label === 'móvil' ? 3 : 4, 'Caña estrella levante', 'card');
      // --- Facturas
      await p.locator('[data-page="documents"]').click();
      await p.waitForSelector('[data-ticket]');
      check((await p.locator('#documents-body').innerText()).includes('SIMULACIÓN'), 'Debe avisar de que es simulación');
      await noOverflow(p, `Facturas ${label} (antes)`);
      await p.locator('[data-ticket]').first().click();
      const body = sel => p.locator(sel);
      await body('#documents-body').getByText(/T-\d{4}-\d{5}/).first().waitFor();
      await body('#documents-body').getByText(/IVA propuesto/i).first().waitFor();
      answers.push('Bar Ficticio SL', 'B12345674', 'Calle Inventada 5', '');
      await p.locator('[data-invoice]').first().click();
      await body('#documents-body').getByText(/F-\d{4}-\d{5}/).first().waitFor();
      await noOverflow(p, `Facturas ${label} (después)`);
      // Rectificar la factura (el usuario local es administración).
      answers.push('Error de NIF');
      await p.locator('[data-rect]').first().click();
      await body('#documents-body').getByText(/R-\d{4}-\d{5}/).first().waitFor();
      await p.locator('#dc-verify').click();
      await body('#dc-check').getByText(/Integridad correcta/i).waitFor();
      // --- Caja
      await p.locator('[data-page="cash"]').click();
      await p.waitForSelector('#cs-close');
      await noOverflow(p, `Caja ${label}`);
      answers.push('20', 'Cambio de monedas');
      await p.locator('#cs-in').click();
      await body('#cash-body').getByText('Cambio de monedas').first().waitFor();
      answers.push('1', 'Falta cambio', '50');         // contado, motivo de la diferencia, fondo siguiente
      await p.locator('#cs-close').click();
      await body('#cash-body').getByText(/Z nº \d+/).first().waitFor();
      await noOverflow(p, `Caja ${label} (tras cierre)`);
      check((await p.locator('#cash-body').innerText()).includes('Diferencia'), 'El cierre con diferencia debe mostrarse');
      await p.context().close();
    }
    return {documents: true, cash: true, mobileAndDesktop: true};
  } finally {
    try { child.stdin.write('\n'); } catch (_) {}
    setTimeout(() => child.kill(), 3000);
  }
}
