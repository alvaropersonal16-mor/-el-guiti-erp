async (page) => {
  const base = new URL(page.url()).origin;
  const context = await page.context().browser().newContext();
  const pda = await context.newPage();
  let release, held=false, active=0, maximum=0, posts=0;
  const gate = new Promise(resolve=>release=resolve);
  pda.on('request',r=>{if(r.url().endsWith('/api/order'))posts++;});
  try {
    await pda.goto(base+'/?view=pda');
    await pda.waitForSelector('#cats [data-cat]');
    await pda.selectOption('#table','15');
    await PDA.tap(pda,'Almeja Chirla (Ración)');
    await pda.evaluate(()=>{globalThis.oldPaint=false;for(const name of ['render','updateBatches']){const original=globalThis[name];globalThis[name]=function(){if(S.orders.some(o=>o.id===987654321))globalThis.oldPaint=true;return original()}}});
    await pda.route('**/api/state',async route=>{
      active++;maximum=Math.max(maximum,active);
      try {
        const response=await route.fetch();
        if(!held){held=true;const old=await response.json();old.orders.push({id:987654321,table_no:15,qty:88,product:'Almeja Chirla (Ración)',station:'cocina',picked:null,batch:0});await gate;await route.fulfill({json:old});}
        else await route.fulfill({response});
      } finally {active--;}
    });
    await pda.evaluate(()=>{refresh();refresh();refresh();});
    for(let i=0;i<100&&!held;i++)await new Promise(r=>setTimeout(r,20));
    if(!held)throw Error('No se retuvo la consulta');
    await PDA.send(pda);
    await pda.waitForFunction(()=>syncEpoch>0);
    release();
    await pda.waitForFunction(()=>canWrite()&&S.orders.some(o=>o.table_no===15));
    if(maximum!==1||await pda.evaluate(()=>globalThis.oldPaint||S.orders.some(o=>o.id===987654321)))throw Error('Solapamiento o respuesta vieja aplicada');
    await pda.unroute('**/api/state');
    // Una revision inferior tampoco puede sustituir la ya conocida.
    await pda.route('**/api/state',async route=>{
      const response=await route.fetch(),data=await response.json();data.revision=-1;
      await route.fulfill({json:data});
    });
    const oldResult=await pda.evaluate(async()=>{await refresh(true);return {blocked:!canWrite(),revision:S.revision}});
    if(!oldResult.blocked||oldResult.revision<0)throw Error('No se rechazo revision antigua');
    await pda.unroute('**/api/state');
    await pda.waitForFunction(()=>canWrite());
    await PDA.tap(pda,'Croquetas',2);
    const count=posts;
    await context.setOffline(true);
    await pda.waitForFunction(()=>!canWrite());
    await pda.evaluate(()=>sendOrder());
    if(posts!==count||!await pda.locator('#send').isDisabled())throw Error('Escritura offline');
    if(!await pda.locator('#connection').textContent().then(t=>t.includes('datos de hace')))throw Error('Sin antiguedad visible');
    await context.setOffline(false);
    await pda.waitForFunction(()=>canWrite());
    if(posts!==count)throw Error('Envio automatico inesperado');
    if(await PDA.badge(pda,'Croquetas')!==2)throw Error('Borrador perdido');
    // Simular servidor que no responde: el timeout libera la consulta.
    let releaseTimeout;const timeoutGate=new Promise(resolve=>releaseTimeout=resolve);
    await pda.route('**/api/state',async route=>{await timeoutGate;try{await route.abort()}catch(e){}});
    await pda.evaluate(()=>{refresh(true)});
    await pda.waitForFunction(()=>!canWrite(),{},{timeout:7000});
    if(!await pda.locator('#send').isDisabled())throw Error('Timeout no bloquea acciones');
    await pda.unroute('**/api/state');releaseTimeout();
    await pda.waitForFunction(()=>canWrite());
    return {result:'PASS',oneQuery:maximum,oldResponseIgnored:true,revisionChecked:true,offlineDraft:true,timeout:true,posts};
  } finally {release();await context.close();}
}
