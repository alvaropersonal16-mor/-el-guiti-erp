// Ejecuta los tests de navegador (tests/browser_*.js, formato `async (page) => {...}`) con Playwright real.
// Cada test usa su propia demo VACÍA y temporal (run_demo.py --demo-local) en un puerto libre.
//   node tests/run_browser.js [filtro]          PLAYWRIGHT_DIR=<carpeta con node_modules/playwright> si no se encuentra.
const fs = require('fs'), path = require('path'), os = require('os'), net = require('net');
const {spawn, execFileSync} = require('child_process');
const root = path.resolve(__dirname, '..');
function findPlaywright() {
  const candidates = [process.env.PLAYWRIGHT_DIR, path.join(root, 'node_modules')].filter(Boolean);
  const npx = path.join(os.homedir(), 'AppData', 'Local', 'npm-cache', '_npx');
  if (fs.existsSync(npx)) for (const d of fs.readdirSync(npx)) candidates.push(path.join(npx, d, 'node_modules'));
  for (const c of candidates) { const p = path.join(c, 'playwright'); if (fs.existsSync(p)) return require(p); }
  throw Error('Playwright no encontrado (defina PLAYWRIGHT_DIR)');
}
const freePort = () => new Promise(r => { const s = net.createServer().listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => r(p)) }) });
async function startDemo() {
  const port = await freePort();
  const py = path.join(root, '.venv', 'Scripts', 'python.exe');
  const child = spawn(py, ['-u', 'run_demo.py', '--demo-local', '--port', String(port)], {cwd: root, stdio: ['ignore', 'pipe', 'pipe']});
  for (let i = 0; i < 100; i++) {
    try { if ((await fetch(`http://127.0.0.1:${port}/api/me`)).ok) return {child, base: `http://127.0.0.1:${port}`}; } catch (e) {}
    await new Promise(r => setTimeout(r, 150));
  }
  child.kill(); throw Error('La demo no arrancó');
}
const stop = child => { try { execFileSync('taskkill', ['/PID', String(child.pid), '/T', '/F'], {stdio: 'ignore'}) } catch (e) {} };

// Utilidades de la PDA móvil disponibles como `PDA` en los tests (que son funciones `async (page) => ...`).
global.SHOT_DIR = process.env.SHOT_DIR || null;
global.PDA = {
  tab: (p, t) => p.locator(`.bottomnav [data-tab="${t}"]`).click(),
  async open(p, name) { // abre la pestaña Carta, la categoría del producto y devuelve su tarjeta
    await p.waitForSelector('.bottomnav [data-tab]');
    await PDA.tab(p, 'menu');
    await p.waitForSelector('#cats [data-cat]');
    const category = await p.evaluate(n => S.menu.find(m => m.name === n).category, name);
    await p.locator(`#cats [data-cat="${category}"]`).click();
    return p.locator(`#tiles [data-plus="${name}"]`);
  },
  async tap(p, name, times = 1) { const t = await PDA.open(p, name); for (let i = 0; i < times; i++) await t.click(); },
  async badge(p, name) { const t = await PDA.open(p, name); return (await t.locator('.badge').isHidden()) ? 0 : +(await t.locator('.badge').textContent()); },
  async send(p) { await PDA.tab(p, 'order'); await p.locator('#send').click(); },
  sent: p => p.waitForFunction(() => document.getElementById('send').textContent.includes('(0)')),
  // POST autenticado desde la propia página (CSRF e identificador de acción incluidos).
  post: (p, path, data) => p.evaluate(async ([path, data]) => { const r = await authFetch('/api/' + path, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)}); return {status: r.status, body: await r.json()}; }, [path, data]),
};
(async () => {
  const {chromium} = findPlaywright();
  const filter = process.argv[2] || '';
  const files = fs.readdirSync(__dirname).filter(f => /^browser_.*\.js$/.test(f) && f.includes(filter)).sort();
  // Sin descargas: usa el Chromium ya instalado por Playwright (cualquier versión) o, si no hay, Edge.
  const cache = path.join(os.homedir(), 'AppData', 'Local', 'ms-playwright');
  const chrome = fs.existsSync(cache) ? fs.readdirSync(cache).filter(d => d.startsWith('chromium-')).map(d => path.join(cache, d, 'chrome-win', 'chrome.exe')).find(fs.existsSync) : null;
  const browser = await chromium.launch(chrome ? {executablePath: chrome} : {channel: 'msedge'});
  console.log('Navegador:', browser.version(), chrome ? '(Chromium de Playwright)' : '(Edge)');
  let failed = 0;
  for (const file of files) {
    const demo = await startDemo(), started = Date.now();
    const context = await browser.newContext();
    const page = await context.newPage();
    try {
      await page.goto(demo.base + '/?view=pda');
      const fn = eval('(' + fs.readFileSync(path.join(__dirname, file), 'utf8') + ')');
      const result = await fn(page);
      console.log(`PASS ${file} (${((Date.now() - started) / 1000).toFixed(1)} s)`, result === undefined ? '' : JSON.stringify(result).slice(0, 300));
    } catch (e) {
      failed++; console.log(`FAIL ${file}: ${String(e.stack || e).split('\n').slice(0, 6).join(' | ')}`);
    } finally { await context.close().catch(() => {}); stop(demo.child); }
  }
  await browser.close();
  console.log(failed ? `${failed} FALLO(S)` : 'TODOS LOS TESTS DE NAVEGADOR PASAN');
  process.exit(failed ? 1 : 0);
})().catch(e => { console.error(e); process.exit(2); });
