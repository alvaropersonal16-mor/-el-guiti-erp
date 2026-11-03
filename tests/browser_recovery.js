async (page) => {
  const base = new URL(page.url()).origin;
  const context = await page.context().browser().newContext();
  const pda = await context.newPage();
  let posts = 0;
  pda.on('request',r=>{if(r.url().endsWith('/api/order'))posts++;});
  try {
    await pda.goto(base + '/?view=pda');
    await pda.waitForSelector('#cats [data-cat]');
    // Migracion de borrador T06 a formato de varias mesas T07.
    await pda.evaluate(() => localStorage.setItem('elguiti.draft.v1', JSON.stringify({table:12,cart:{'Almeja Chirla (Ración)':1},pause:true,pending:null})));
    await pda.reload();
    await pda.waitForSelector('#cats [data-cat]');
    if(await pda.locator('#table').inputValue() !== '12' || !await pda.locator('#pause').isChecked()) throw Error('Migracion perdio borrador');
    if(await PDA.badge(pda, 'Almeja Chirla (Ración)') !== 1) throw Error('El borrador antiguo no se convirtio en tarjetas');
    // Sin almacenamiento no se permite una escritura cuya identidad se perderia.
    await pda.evaluate(() => {globalThis.originalSetItem=Storage.prototype.setItem;Storage.prototype.setItem=function(){throw Error('quota')};});
    await PDA.tab(pda, 'order');
    await pda.locator('#send').click();
    if(posts !== 0) throw Error('Se envio sin guardar primero');
    await pda.evaluate(() => Storage.prototype.setItem=globalThis.originalSetItem);
    // Respuesta perdida antes de llegar al servidor; cambiar de mesa preserva ID.
    await pda.route('**/api/order',route=>route.abort('failed'));
    await pda.locator('#send').click();
    await pda.waitForFunction(() => document.getElementById('send').textContent.includes('Reintentar'));
    const id = await pda.evaluate(() => JSON.parse(localStorage.getItem('elguiti.draft.v1')).drafts[12].pending.request_id);
    await pda.unroute('**/api/order');
    await pda.selectOption('#table','13');
    await PDA.tap(pda, 'Croquetas');
    await pda.reload();
    await pda.waitForSelector('#table');
    await pda.selectOption('#table','12');
    const restored = await pda.evaluate(() => JSON.parse(localStorage.getItem('elguiti.draft.v1')).drafts[12].pending.request_id);
    if(restored !== id) throw Error('Se cambio ID al cambiar mesa');
    await PDA.tab(pda, 'order');
    await pda.locator('#send').click();
    await PDA.sent(pda);
    // Rechazo definitivo deja corregir el carrito, sin congelarlo como incierto.
    // Un borrador con un producto ya retirado de la carta se rechaza, pero se puede corregir quitandolo.
    await pda.selectOption('#table','14');
    await PDA.tap(pda, 'Almeja Chirla (Ración)');
    await pda.evaluate(() => {cart.push({name:'Producto retirado',qty:1,note:''});saveDraft();paintCart();});
    await PDA.send(pda);
    await pda.waitForFunction(() => document.getElementById('toast').textContent.includes('rechazada'));
    const removed = pda.locator('#cart-list li').filter({hasText:'Producto retirado'});
    if(await removed.locator('[data-less]').isDisabled()) throw Error('No se puede corregir rechazo');
    await removed.locator('[data-less]').click();
    await pda.locator('#send').click();
    await PDA.sent(pda);
    const state = await (await pda.request.get(base + '/api/state')).json();
    if(state.orders.filter(o=>o.table_no===12).length !== 1 || state.orders.find(o=>o.table_no===14).qty !== 1) throw Error('Recuperacion incorrecta');
    return {result:'PASS',migration:true,storageFailureBlocksSend:true,pendingPerTable:true,rejectedDraftEditable:true};
  } finally { await context.close(); }
}
