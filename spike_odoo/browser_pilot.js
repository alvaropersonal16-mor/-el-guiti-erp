// Prueba manual asistida, solo laboratorio. Usa Playwright/Chromium ya instalados.
const fs = require('fs'), path = require('path'), os = require('os');
const root = 'C:/Users/Usuario/odoo-spike-local';
const cfg = JSON.parse(fs.readFileSync(root + '/config/bridge.json', 'utf8'));
let pw, executablePath;
for (const d of fs.readdirSync(path.join(os.homedir(), 'AppData/Local/npm-cache/_npx'))) {
  const p = path.join(os.homedir(), 'AppData/Local/npm-cache/_npx', d, 'node_modules/playwright');
  if (fs.existsSync(p)) { pw = require(p); break; }
}
for (const d of fs.readdirSync(path.join(os.homedir(), 'AppData/Local/ms-playwright')).filter(d => d.startsWith('chromium-'))) {
  for (const sub of ['chrome-win/chrome.exe', 'chrome-win64/chrome.exe']) {
    const p = path.join(os.homedir(), 'AppData/Local/ms-playwright', d, sub);
    if (fs.existsSync(p)) executablePath = p;
  }
}
if (!pw || !executablePath) throw Error('No instalar navegadores: falta el existente');
(async () => {
  const browser = await pw.chromium.launch({executablePath, headless: true});
  const page = await browser.newPage({viewport: {width: 1920, height: 1080}});
  try {
    if (process.argv[2] === 'send') {
      await page.goto('http://127.0.0.1:18876/?view=pda');
      await page.locator('#username').fill(cfg.pda_username);
      await page.locator('#password').fill(cfg.pda_password);
      await page.locator('#login button').click();
      await page.locator('.bottomnav').waitFor();
      const state = await page.evaluate(async () => (await fetch('/api/state')).json());
      if (state.orders.length) throw Error('Ya hay comandas; no volver a sembrar el piloto');
      for (const [name, qty] of [['Croquetas', 2], ['Montadito de lomo (Solo)', 1], ['Cortado', 2]]) {
        const cat = await page.evaluate(n => S.menu.find(p => p.name === n).category, name);
        await page.locator('.bottomnav [data-tab="menu"]').click();
        await page.locator('#cats [data-cat]').filter({hasText: cat}).click();
        for (let i = 0; i < qty; i++) await page.locator(`[data-plus="${name}"]`).click();
      }
      await page.locator('.bottomnav [data-tab="order"]').click();
      const response = page.waitForResponse(r => r.url().endsWith('/api/order') && r.request().method() === 'POST');
      await page.locator('#send').click();
      const sent = await response;
      if (!sent.ok()) throw Error('No se confirmó la comanda PDA');
      const receipt = await sent.json();
      fs.writeFileSync(root + '/logs/pda-command-result.json', JSON.stringify(receipt, null, 2));
      for (const view of ['pda', 'cocina', 'montaditos', 'barra']) {
        await page.locator(`[data-view="${view}"]`).click();
        await page.screenshot({path: root + `/logs/pilot-${view}.png`, fullPage: true});
      }
      console.log(JSON.stringify({browser: browser.version(),pda: receipt}));
    } else {
      const credentials = JSON.parse(fs.readFileSync(root + '/config/credentials.json', 'utf8'));
      await page.goto('http://127.0.0.1:18069/web/login?db=guiti_spike_f1', {waitUntil:'domcontentloaded'});
      await page.locator('[name="login"]').fill(credentials.odoo_login);
      await page.locator('[name="password"]').fill(credentials.odoo_password);
      await page.getByRole('button', {name:/log in/i}).click();
      await page.locator('.o_main_navbar').waitFor({timeout:60000});
      await page.goto(cfg.pos_url, {waitUntil:'domcontentloaded',timeout:60000});
      await page.locator('div.pos').waitFor({timeout:90000});
      await page.locator('.open-register-btn').waitFor({timeout:30000});
      await page.locator('.open-register-btn').click();
      await page.locator('.login-overlay').waitFor({state:'hidden',timeout:30000});
      await page.screenshot({path:root+'/logs/pilot-odoo-pos.png',fullPage:true});
      fs.writeFileSync(root+'/logs/pos-browser-state.txt',await page.locator('body').innerText());
      console.log((await page.locator('body').innerText()).slice(0,4000));
    }
  } finally { await browser.close(); }
})().catch(e=>{ console.error(e.message); process.exitCode=1; });
