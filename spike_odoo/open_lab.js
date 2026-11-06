// Ventana visible aislada: ninguna contraseña se imprime o guarda en el repo.
const fs=require('fs'),path=require('path'),os=require('os');
const root='C:/Users/Usuario/odoo-spike-local';
let pw;
for(const d of fs.readdirSync(path.join(os.homedir(),'AppData/Local/npm-cache/_npx'))){
  const p=path.join(os.homedir(),'AppData/Local/npm-cache/_npx',d,'node_modules/playwright');
  if(fs.existsSync(p)){pw=require(p);break;}
}
if(!pw)throw Error('Playwright existente no localizado; no instalar');
let liveContext;
(async()=>{
 const lease=JSON.parse(fs.readFileSync(root+'/config/integration-session.json','utf8'));
 if(!lease.authorized||Date.now()/1000>=lease.expires_at)throw Error('Sesión autorizada caducada');
 const cfg=JSON.parse(fs.readFileSync(root+'/config/bridge.json','utf8'));
 const c=JSON.parse(fs.readFileSync(root+'/config/credentials.json','utf8'));
 const context=await pw.chromium.launchPersistentContext(root+'/tmp/guiti-visible-guest',{
   executablePath:'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
   headless:false,args:['--guest','--start-maximized'],viewport:null});
 liveContext=context;
 const timer=setInterval(async()=>{
   if(Date.now()/1000>=lease.expires_at||fs.readFileSync(root+'/logs/integration-control.txt','utf8').trim()==='stop'){
     clearInterval(timer);await context.close();
   }
 },1000);
 context.on('close',()=>clearInterval(timer));
 const source=await context.request.post('http://127.0.0.1:18876/api/login',{
   data:{username:cfg.pda_username,password:cfg.pda_password,device:'lab-visible-browser'}});
 if(!source.ok()){await context.close();throw Error('Login El Guiti rechazado');}
 const auth=await context.request.post('http://127.0.0.1:18069/web/session/authenticate',{
   data:{jsonrpc:'2.0',method:'call',params:{db:'guiti_spike_f1',login:c.odoo_login,password:c.odoo_password},id:1}});
 const data=await auth.json();
 if(!data.result?.uid){await context.close();throw Error('Login Odoo rechazado');}
 const pages=[];
 for(const view of ['pda','cocina','montaditos','barra']){
   const page=pages.length?await context.newPage():context.pages()[0];
   await page.goto('http://127.0.0.1:18876/?view='+view,{waitUntil:'domcontentloaded'});
   if(await page.locator('#username').isVisible()){
     await page.locator('#username').fill(cfg.pda_username);
     await page.locator('#password').fill(cfg.pda_password);
     await page.locator('#login button').click();
   }
   await page.locator('#identity').waitFor({state:'attached'});
   await page.waitForFunction(()=>document.getElementById('identity')?.textContent.includes('lab_pda'));
   await page.evaluate(v=>document.title='El Guiti · '+v.toUpperCase(),view);
   pages.push(page);
 }
 const pos=await context.newPage();await pos.goto('http://127.0.0.1:18069/web/login?db=guiti_spike_f1',{waitUntil:'domcontentloaded'});
 if(await pos.locator('[name="login"]').isVisible()){
   await pos.locator('[name="login"]').fill(c.odoo_login);
   await pos.locator('[name="password"]').fill(c.odoo_password);
   await pos.getByRole('button',{name:/log in/i}).click();
 }
 await pos.locator('.o_main_navbar').waitFor();
 await pos.goto(cfg.pos_url,{waitUntil:'domcontentloaded'});
 await pages[0].bringToFront();
 console.log('Ventana visible: PDA, cocina, montaditos, barra y TPV. Credenciales no impresas.');
})().catch(async e=>{console.error(e.message);if(liveContext)await liveContext.close();process.exitCode=1;});
