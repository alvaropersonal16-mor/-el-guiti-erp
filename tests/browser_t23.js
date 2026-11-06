// Authenticated pilot simulation: five PDA + three stations, no DEMO or LAN bind.
async (page) => {
  const fs=require('fs'),path=require('path'),os=require('os');
  const {spawn,execFileSync}=require('child_process');
  const root=path.resolve(''),temp=fs.mkdtempSync(path.join(os.tmpdir(),'el-guiti-t23-'));
  const shots=path.resolve('capturas/t23');fs.mkdirSync(shots,{recursive:true});
  const py=path.join(root,'.venv','Scripts','python.exe');
  const db=path.join(temp,'pilot.db');let child,port;
  const contexts=[],pda=[],screens=[],errors=[];
  const check=(ok,msg)=>{if(!ok)throw Error(msg)};
  const code='import sys; from run_demo import create_server; import security; '+
    's=create_server(sys.argv[1],port=int(sys.argv[2])); '+
    'users=[*( ("waiter"+str(i),"waiter") for i in range(1,6)),("cocina","cocina"),("montaditos","montaditos"),("barra","barra")]; '+
    '[(security.provision(u,"synthetic-pilot-password-23",r)) for u,r in users] if sys.argv[3]=="seed" else None; '+
    'import threading; t=threading.Thread(target=s.serve_forever); t.start(); print(s.server_port,flush=True); '+
    'sys.stdin.readline(); s.shutdown(); t.join(); s.server_close()';
  const stop=async()=>{if(!child)return;const own=child;child=null;await new Promise((resolve,reject)=>{
    if(own.exitCode!==null)return resolve();
    const timer=setTimeout(()=>reject(Error('Fixture did not close on stdin')),5000);
    own.once('exit',code=>{clearTimeout(timer);code===0?resolve():reject(Error('Fixture stop exit '+code))});
    own.stdin.end('stop\n');
  })};
  const start=async(database,seed=false)=>{
    child=spawn(py,['-u','-c',code,database,String(port||0),seed?'seed':'reuse'],{cwd:root,stdio:['pipe','pipe','pipe']});
    let output='',stderr='';child.stderr.on('data',b=>stderr+=b);
    const own=child;
    port=await new Promise((resolve,reject)=>{
      const timer=setTimeout(()=>reject(Error('Fixture startup timeout '+stderr)),12000);
      own.stdout.on('data',b=>{output+=b;const m=output.match(/^(\d+)\r?\n/);if(m){clearTimeout(timer);resolve(+m[1])}});
      own.once('exit',()=>{clearTimeout(timer);reject(Error('Fixture exited '+stderr))});
    });
  };
  const login=async(p,user)=>{
    await p.waitForSelector('#username');await p.locator('#username').fill(user);
    await p.locator('#password').fill('synthetic-pilot-password-23');await p.locator('#login button').click();
    await p.waitForFunction(()=>canWrite());
  };
  const cli=(args)=>JSON.parse(execFileSync(py,[path.join(root,'storage_backup.py'),...args],{cwd:root,encoding:'utf8'}));
  try {
    await start(db,true);
    console.log('T23 fixture loopback ready');
    const base='http://127.0.0.1:'+port;
    for(const [user,view] of [...Array.from({length:5},(_,i)=>['waiter'+(i+1),'pda']),...['cocina','montaditos','barra'].map(x=>[x,x])]) {
      const ctx=await page.context().browser().newContext({viewport:{width:1920,height:1080},hasTouch:true});contexts.push(ctx);
      const p=await ctx.newPage();p.setDefaultTimeout(12000);p.on('pageerror',e=>errors.push(e.message));await p.goto(base+'/?view='+view);await p.bringToFront();await login(p,user);
      check((await (await p.request.get(base+'/api/me')).json()).demo===false,'DEMO enabled in normal fixture');
      console.log('T23 authenticated '+user);
      (view==='pda'?pda:screens).push(p);
    }
    console.log('T23 eight authenticated clients ready');
    // Browser users cannot gain privileges by choosing a view or calling APIs.
    check((await PDA.post(pda[0],'pick',{id:1,version:0})).status===403,'Waiter may pick');
    check((await PDA.post(screens[0],'order',{})).status===403,'Station may order');
    for(const [i,p] of pda.entries()) {
      await p.bringToFront();
      await p.selectOption('#table',String(i+1));await PDA.tap(p,'Croquetas');
      await PDA.tap(p,'Montadito de lomo (Solo)');await PDA.tap(p,'Cortado');
    }
    await Promise.all(pda.map(p=>p.evaluate(async()=>{pdaTab='order';render();await sendOrder();if(cart.length||pending)throw Error('Concurrent send failed')})));
    console.log('T23 concurrent orders sent');
    for(const p of screens){await p.bringToFront();await p.waitForFunction(()=>S.orders.length===15)}
    const firstInstance=await pda[0].evaluate(()=>S.instance_id);
    // Actual Chromium network emulation. No automatic send upon recovery.
    const p=pda[0];await p.bringToFront();await PDA.tap(p,'Croquetas',2);await PDA.tab(p,'order');
    await contexts[0].setOffline(true);await p.waitForFunction(()=>!canWrite());
    await p.evaluate(()=>sendOrder());check(await p.locator('#send').isDisabled(),'Offline send enabled');
    await contexts[0].setOffline(false);await p.waitForFunction(()=>canWrite());
    check(await p.evaluate(()=>cart.length===1&&cart[0].qty===2),'Draft lost on network cut');
    let committed=false;
    await p.route('**/api/order',async route=>{const response=await route.fetch();check(response.ok(),'Synthetic send failed');committed=true;await route.abort('failed')});
    await p.locator('#send').click();await p.waitForFunction(()=>document.getElementById('send').textContent.includes('Reintentar'));
    check(committed,'Lost response was not after commit');
    const pendingId=await p.evaluate(()=>pending.request_id);
    await p.unroute('**/api/order');await stop();
    check(await fetch(base+'/api/state').then(()=>false,()=>true),'Old process still listening after stop');
    console.log('T23 stopped after committed response loss');
    for(const screen of screens){await screen.bringToFront();await screen.waitForFunction(()=>!canWrite())}
    await start(db);
    await p.bringToFront();await p.reload();await p.waitForSelector('#cats [data-cat]');await p.waitForFunction(()=>canWrite());
    check(await p.evaluate(()=>pending.request_id)===pendingId,'Pending ID changed after restart/reload');
    check(await p.evaluate(()=>S.instance_id)===firstInstance,'Ordinary restart changed DB identity');
    await PDA.tab(p,'order');await p.locator('#send').click();await PDA.sent(p);
    console.log('T23 restart and retry complete');
    const current=await p.evaluate(()=>S);
    check(current.orders.length===16,'Duplicate or missing lines after restart');
    check(current.events.filter(e=>e.kind==='order').length===6,'Duplicate business event after retry');
    for(const screen of screens){await screen.bringToFront();await screen.waitForFunction(()=>canWrite()&&S.orders.length===16)}
    await screens[2].screenshot({path:path.join(shots,'barra-autenticada.png')});
    const backups=path.join(temp,'backups');fs.mkdirSync(backups);
    const backup=cli(['backup','--database',db,'--directory',backups]);
    const restoredDir=path.join(temp,'restored');
    const restored=cli(['restore','--backup',backup.backup,'--destination',restoredDir]);
    check(restored.sessions_revoked===8,'Restoration did not revoke eight sessions');
    await stop();await start(path.join(restoredDir,'guiti.db'));
    console.log('T23 restored server started');
    // Existing eight sessions must fail on the actual restarted restored server.
    for(const q of [...pda,...screens])check((await q.request.get(base+'/api/me')).status()===401,'Old restored session survived');
    await p.bringToFront();await p.waitForSelector('#username');
    await p.locator('#username').fill('waiter1');await p.locator('#password').fill('synthetic-pilot-password-23');await p.locator('#login button').click();
    await p.waitForFunction(()=>serverChanged&&!canWrite());
    await p.screenshot({path:path.join(shots,'restauracion-bloqueada.png')});
    await p.reload();await p.waitForFunction(()=>canWrite());
    check(await p.evaluate(()=>S.orders.length)===16,'Restoration lost orders');
    check(await p.evaluate(()=>S.instance_id)!==firstInstance,'Restoration did not change identity');
    check(errors.length===0,errors.join(';'));
    const result={authenticatedClients:8,fiveConcurrentOrders:true,offlineDraft:true,lostResponseAfterCommit:true,realProcessRestart:true,retrySameIdNoDuplicate:true,restoreRevokedSessions:8,restoredLines:16,instanceChangeBlocked:true,browserErrors:errors};
    fs.writeFileSync(path.join(shots,'navegador-t23.json'),JSON.stringify(result,null,2));return result;
  } catch(error) {console.log('T23 detail: '+error.stack);throw error} finally {
    await Promise.all(contexts.map(c=>c.close()));await stop();
    // Only this invocation's private temporary root. Never follow other paths.
    const resolved=path.resolve(temp),prefix=path.resolve(os.tmpdir())+path.sep;
    if(!resolved.startsWith(prefix)||!path.basename(resolved).startsWith('el-guiti-t23-'))throw Error('Unsafe fixture cleanup path');
    fs.rmSync(resolved,{recursive:true,force:true});
  }
}
