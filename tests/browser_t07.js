async (page) => {
  const base = new URL(page.url()).origin;
  const context = await page.context().browser().newContext();
  const pda = await context.newPage();
  let posts = 0;
  pda.on('request', r => { if(r.url().endsWith('/api/order')) posts++; });
  try {
    await pda.goto(base + '/?view=pda');
    await pda.waitForSelector('#cats [data-cat]');
    // Mesa 1: dos toques en Almeja y pausa; mesa 2: una Croqueta. Borradores independientes.
    await PDA.tap(pda, 'Almeja Chirla (Ración)', 2);
    await PDA.tab(pda, 'order');
    await pda.locator('#pause').check();
    await pda.selectOption('#table', '2');
    await PDA.tap(pda, 'Croquetas');
    await pda.reload();
    await pda.waitForSelector('#cats [data-cat]');
    if(await PDA.badge(pda, 'Croquetas') !== 1 || await PDA.badge(pda, 'Almeja Chirla (Ración)') !== 0) throw Error('Se mezclaron mesas');
    if(await pda.locator('#table').inputValue() !== '2') throw Error('Mesa seleccionada perdida');
    await pda.selectOption('#table', '1');
    if(await PDA.badge(pda, 'Almeja Chirla (Ración)') !== 2 || await PDA.badge(pda, 'Croquetas') !== 0) throw Error('Borrador 1 perdido');
    await PDA.tab(pda, 'order');
    if(!await pda.locator('#pause').isChecked()) throw Error('Pausa del borrador 1 perdida');
    if(posts) throw Error('Se envio al cambiar mesa o recargar');
    await pda.selectOption('#table', '2');
    await PDA.send(pda);
    await PDA.sent(pda);
    await pda.reload();
    await pda.waitForSelector('#cats [data-cat]');
    if(posts !== 1 || await PDA.badge(pda, 'Croquetas') !== 0) throw Error('Se repitio el envio confirmado');
    await pda.selectOption('#table', '1');
    if(await PDA.badge(pda, 'Almeja Chirla (Ración)') !== 2) throw Error('Confirmar mesa 2 borro mesa 1');
    return {result:'PASS', tables:[1,2], separateDrafts:true, reload:true, posts};
  } finally { await context.close(); }
}
