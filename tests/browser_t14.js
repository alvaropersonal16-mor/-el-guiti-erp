async (page) => {
  const base=new URL(page.url()).origin,context=await page.context().browser().newContext();
  const pda=await context.newPage(),kitchen=await context.newPage(),mont=await context.newPage();
  try{
    await pda.goto(base+'/?view=pda');await kitchen.goto(base+'/?view=cocina');await mont.goto(base+'/?view=montaditos');
    await pda.bringToFront();await pda.waitForSelector('#cats [data-cat]');await pda.selectOption('#table','16');
    await PDA.tap(pda,'Croquetas');await PDA.send(pda);
    await pda.waitForFunction(()=>canWrite()&&document.getElementById('send').textContent.includes('(0)'));
    const first=await pda.evaluate(()=>currentSession().id);
    if(!await pda.locator('#close-table').isDisabled())throw Error('Cierre permitido con pendientes');
    await PDA.tap(pda,'Montadito de lomo (Solo)');await PDA.send(pda);
    await pda.waitForFunction(()=>canWrite()&&S.batches.some(b=>b.table_no===16));
    const state=await(await pda.request.get(base+'/api/state')).json();
    const line=state.orders.find(o=>o.table_no===16&&o.station==='cocina');
    const batch=state.batches.find(b=>b.table_no===16);
    if(batch.activated||batch.session_id!==first)throw Error('No espera cocina previa de la visita');
    await kitchen.bringToFront();await kitchen.locator('.cell').filter({hasText:'MESA 16'}).click();
    await mont.bringToFront();await mont.waitForSelector(`[data-batch="${batch.id}"] button:enabled`);
    await mont.locator(`[data-batch="${batch.id}"] button`).click();
    await pda.bringToFront();await pda.waitForFunction(()=>!document.getElementById('close-table').disabled);
    await PDA.tab(pda,'mesa');await pda.locator('#close-table').click();await pda.waitForFunction(()=>canWrite()&&!currentSession());
    await PDA.tap(pda,'Montadito de salchicha (Solo)');await PDA.send(pda);
    await pda.waitForFunction(()=>canWrite()&&currentSession());
    const next=await pda.evaluate(()=>({session:currentSession().id,batch:S.batches.find(b=>b.session_id===currentSession().id)}));
    if(next.session===first||next.batch.activated!==1)throw Error('Nueva visita hereda estado antiguo');
    const undo=await PDA.post(pda,'undo',{id:line.id,version:line.version});
    if(undo.status!==409)throw Error('Deshacer reabre visita cerrada');
    // Otra PDA cierra mientras aqui queda un borrador local sin enviar.
    await pda.selectOption('#table','17');await PDA.tap(pda,'Almeja Chirla (Ración)');await PDA.send(pda);
    await pda.waitForFunction(()=>canWrite()&&currentSession());
    const old=await pda.evaluate(()=>{const l=S.orders.find(o=>o.table_no===17);return {session:currentSession().id,line:l.id,version:l.version}});
    const picked=await PDA.post(pda,'pick',{id:old.line,version:old.version});
    if(picked.status!==200)throw Error('No se recogio la linea auxiliar');
    await PDA.tap(pda,'Croquetas');
    const close=await PDA.post(pda,'close-table',{table:17,session_id:old.session});
    if(close.status!==200)throw Error('No se cerro visita auxiliar');
    await PDA.send(pda);
    await pda.waitForFunction(()=>document.getElementById('toast').textContent.includes('rechazada'));
    await pda.waitForFunction(()=>canWrite());
    const rejected=await(await pda.request.get(base+'/api/state')).json();
    if(rejected.orders.some(o=>o.table_no===17)||await PDA.badge(pda,'Croquetas')!==1)throw Error('Se mezclo el borrador con otra visita');
    await PDA.send(pda);await pda.waitForFunction(()=>canWrite()&&currentSession());
    if(await pda.evaluate(id=>currentSession().id===id,old.session))throw Error('Visita antigua reutilizada');
    return {result:'PASS',closeBlockedWithPending:true,newVisitIndependent:true,previousKitchenWaited:true,closedVisitUndoBlocked:true,staleDraftBlocked:true};
  }finally{await context.close();}
}
