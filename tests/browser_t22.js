// Real Chromium, synthetic temporary data only. Run: node tests/run_browser.js t22
async (page) => {
  const fs = require('fs'), path = require('path');
  const shots = path.resolve(SHOT_DIR || 'capturas/t22');
  fs.mkdirSync(shots, {recursive:true});
  const base = new URL(page.url()).origin;
  const ctx = await page.context().browser().newContext({hasTouch:true, viewport:{width:1920,height:1080}});
  const pages = await Promise.all(['pda','cocina','montaditos','barra'].map(async view => {
    const p = await ctx.newPage(); await p.goto(base+'/?view='+view);
    await p.waitForFunction(() => canWrite()); return p;
  }));
  const [pda,kitchen,mont,bar] = pages, errors=[];
  pages.forEach(p=>p.on('pageerror', e=>errors.push(e.message)));
  const check=(ok,msg)=>{if(!ok)throw Error(msg)};
  const note=('Sin sal. Salsa aparte. '+ 'Comprobar el comentario completo antes de recoger. '.repeat(2)).slice(0,120);
  const menu = await pda.evaluate(()=>S.menu);
  const k=menu.find(x=>x.station==='cocina').name;
  const ms=menu.filter(x=>x.station==='montaditos').slice(0,2).map(x=>x.name);
  const bs=menu.filter(x=>x.station==='barra').slice(0,2).map(x=>x.name);
  const send = (table,items,pause=false) => pda.evaluate(async ({table,items,pause})=>{
    const state=await (await authFetch('/api/state')).json();
    const response=await authFetch('/api/order',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({table,items,pause,session_id:state.sessions.find(s=>s.table_no===table)?.id??null,table_version:state.table_versions[table],request_id:requestId()})});
    if(!response.ok)throw Error(await response.text());return response.json();
  },{table,items,pause});
  const act = async (route,data) => {const r=await PDA.post(pda,route,data);check(r.status===200,JSON.stringify(r));return r.body};
  const shot = async(p,name)=>p.screenshot({path:path.join(shots,name+'.png')});
  const metrics=[];
  try {
    await kitchen.bringToFront();
    const positions=await kitchen.locator('.prodname').evaluateAll(es=>es.map(e=>({text:e.textContent,x:e.getBoundingClientRect().x})));
    const sent=await send(1,[{name:k,qty:12,note},{name:ms[0],qty:2,note},{name:ms[1],qty:3},{name:bs[0],qty:2,note},{name:bs[1],qty:3}]);
    await mont.bringToFront();
    const card=mont.locator(`[data-batch="${sent.batch}"]`);
    await card.waitFor();check(await card.locator('button:disabled').count()===2,'Wait not enforced');
    check((await card.textContent()).includes('Comanda #'+sent.command_id),'Missing command identity');
    await act('pause',{batch:sent.batch,pause:true});
    await kitchen.bringToFront();
    await kitchen.locator(`[data-pick="${sent.order_ids[0]}"]`).tap();
    await mont.bringToFront();await mont.waitForSelector(`[data-batch="${sent.batch}"].paused`);
    check(await card.locator('button:disabled').count()===2,'Manual pause lost on activation');
    await act('pause',{batch:sent.batch,pause:false});
    await mont.waitForSelector(`[data-pick-mont="${sent.order_ids[1]}"]:enabled`);
    await mont.locator(`[data-pick-mont="${sent.order_ids[1]}"]`).tap();
    await mont.waitForFunction(id=>!document.querySelector(`[data-pick-mont="${id}"]`),sent.order_ids[1]);
    check(await card.locator('button').count()===1,'Mont pickup not independent');
    await mont.reload();await mont.waitForSelector(`[data-pick-mont="${sent.order_ids[2]}"]:enabled`);
    // Existing activation must survive later kitchen orders and reload.
    await send(1,[{name:k,qty:1}]);await mont.reload();
    await mont.waitForSelector(`[data-pick-mont="${sent.order_ids[2]}"]:enabled`);
    await bar.bringToFront();
    await bar.locator(`[data-pick-bar="${sent.order_ids[3]}"]`).tap();
    await bar.waitForFunction(id=>!document.querySelector(`[data-pick-bar="${id}"]`),sent.order_ids[3]);
    check(await bar.locator(`[data-pick-bar="${sent.order_ids[4]}"]`).count()===1,'Bar pickup not independent');
    await bar.locator('#undo').tap();await bar.waitForSelector(`[data-pick-bar="${sent.order_ids[3]}"]`);
    await bar.locator(`[data-pick-ticket="${sent.command_id}"]`).tap();
    await bar.waitForFunction(id=>!document.querySelector(`[data-pick-ticket="${id}"]`),sent.command_id);
    check(await bar.locator('#undo').isEnabled(),'Ticket undo disabled immediately after pickup');
    await bar.reload();await bar.waitForSelector('#undo:enabled');
    await bar.locator('#bar-history-toggle').tap();await bar.waitForSelector('.ticket-history');
    check((await bar.locator('#bar-history').textContent()).includes('RECOGIDO'),'Missing persisted history');
    await bar.locator('#bar-history').scrollIntoViewIfNeeded();await shot(bar,'barra-historial-1920x1080');
    await bar.locator('#undo').tap();await bar.waitForSelector(`[data-pick-ticket="${sent.command_id}"]`);
    // Simultaneous commands, with many cells for one kitchen product.
    const start=Date.now();
    await Promise.all(Array.from({length:28},(_,i)=>send(i+2,[{name:k,qty:i%2?99:1,note:i%3===0?'X'.repeat(120):note},{name:ms[i%2],qty:2,note},{name:bs[i%2],qty:3,note}],i%3===0)));
    await kitchen.bringToFront();await kitchen.waitForFunction(()=>S.orders.filter(o=>o.station==='cocina').length===29);
    const syncMs=Date.now()-start;
    await mont.bringToFront();await mont.waitForFunction(()=>S.orders.filter(o=>o.station==='montaditos').length===29);
    await bar.bringToFront();await bar.waitForFunction(()=>S.orders.filter(o=>o.station==='barra').length===30);
    check(await bar.evaluate(()=>S.orders.length===88&&new Set(S.orders.map(o=>o.id)).size===88),'Lost or duplicated simultaneous lines');
    const stable=await kitchen.locator('.prodname').evaluateAll(es=>es.map(e=>({text:e.textContent,x:e.getBoundingClientRect().x})));
    check(JSON.stringify(stable)===JSON.stringify(positions),'Kitchen columns moved under load');
    for(const [width,height] of [[1920,1080],[2560,1440],[1920,1200]]) {
      const size=width+'x'+height;
      for(const [view,p,selector] of [['cocina',kitchen,'.cell'],['montaditos',mont,'[data-pick-mont]'],['barra',bar,'[data-pick-bar]']]) {
        await p.setViewportSize({width,height});await p.bringToFront();await p.reload();await p.waitForFunction(()=>canWrite());
        await p.locator(selector).first().waitFor();
        const result=await p.evaluate(selector=>{
          const controls=[...document.querySelectorAll(selector)];
          return {overflow:document.documentElement.scrollWidth>innerWidth,minTouch:Math.min(...controls.map(e=>Math.min(e.getBoundingClientRect().width,e.getBoundingClientRect().height))),clippedNotes:[...document.querySelectorAll('#view .note')].filter(e=>e.scrollWidth>e.clientWidth+1||e.scrollHeight>e.clientHeight+1).length};
        },selector);
        check(!result.overflow,view+' horizontal overflow '+size);check(result.minTouch>=44,view+' touch size '+size);check(result.clippedNotes===0,view+' clipped notes '+size);
        if(view==='cocina'){
          check(await p.locator('.prodrow').count()===27,'Missing fixed products');
          const ids=await p.locator('.cell').evaluateAll(es=>es.map(e=>+e.dataset.pick));
          check(ids.every((n,i)=>!i||n>ids[i-1]),'Kitchen arrival order');
        } else {
          const ids=await p.locator(view==='barra'?'.tickets:first-of-type [data-ticket]':'[data-batch]').evaluateAll(es=>es.map(e=>+(e.dataset.ticket||e.dataset.batch)));
          check(ids.every((n,i)=>!i||n>ids[i-1]),view+' arrival order');
          if(view==='montaditos')check(await p.locator('.ordercard button:disabled').first().evaluate(e=>getComputedStyle(e).opacity==='1'),'Disabled text too faint');
        }
        await shot(p,view+'-'+size);await p.locator(selector).last().scrollIntoViewIfNeeded();await shot(p,view+'-'+size+'-final');
        // Unchanged polling must preserve the touched node and scroll position.
        await p.evaluate(selector=>window.t22Node=document.querySelector(selector),selector);
        await p.waitForTimeout(1150);check(await p.evaluate(selector=>window.t22Node===document.querySelector(selector),selector),view+' replaces unchanged controls');
        await ctx.setOffline(true);await p.evaluate(()=>window.dispatchEvent(new Event('offline')));
        check(await p.locator(selector).first().isDisabled(),view+' permits offline pickup');
        await ctx.setOffline(false);await p.evaluate(()=>window.dispatchEvent(new Event('online')));await p.waitForFunction(()=>canWrite());
        metrics.push({view,size,...result});
      }
    }
    check(errors.length===0,'Browser errors: '+errors.join(';'));
    fs.writeFileSync(path.join(shots,'resultados.json'),JSON.stringify({browser:ctx.browser().version(),syncMs,metrics,errors},null,2));
    return {resolutions:3,screens:3,screenshots:19,simultaneousCommands:28,syncMs,notesUnclipped:true,waitPause:true,independentPickup:true,reloadHistory:true};
  } finally {await ctx.close()}
}
