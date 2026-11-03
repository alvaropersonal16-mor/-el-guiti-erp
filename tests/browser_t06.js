async (page) => {
  const base = new URL(page.url()).origin;
  const context = await page.context().browser().newContext();
  const pda = await context.newPage();
  const initial = await (await page.request.get(base + '/api/state')).json();
  let release;
  const gate = new Promise(resolve => release = resolve);
  let committed = false, posts = 0;
  try {
    await pda.goto(base + '/?view=pda');
    await pda.waitForSelector('#cats [data-cat]');
    await pda.selectOption('#table', '7');
    await PDA.tap(pda, 'Almeja Chirla (Ración)');
    await PDA.tab(pda, 'order');
    await pda.locator('#pause').check();
    await pda.route('**/api/order', async route => {
      posts++;
      await route.fetch(); // El servidor confirma; se pierde solo la respuesta.
      committed = true;
      await gate;
      await route.abort('failed');
    });
    await pda.evaluate(() => { document.getElementById('send').onclick(); document.getElementById('send').onclick(); });
    await pda.waitForFunction(() => document.getElementById('send').disabled);
    for (let i = 0; i < 100 && !committed; i++) await new Promise(r => setTimeout(r, 20));
    if (!committed || posts !== 1) throw Error('El doble envio no esta bloqueado');
    const before = await pda.evaluate(() => JSON.parse(localStorage.getItem('elguiti.draft.v1')));
    const id = before.drafts[7].pending.request_id;
    release();
    await pda.waitForFunction(() => !document.getElementById('send').disabled);
    await pda.unroute('**/api/order');
    await pda.reload();
    await pda.waitForFunction(() => document.getElementById('send').textContent.includes('Reintentar'));
    const restored = await pda.evaluate(() => JSON.parse(localStorage.getItem('elguiti.draft.v1')));
    if (restored.drafts[7].pending.request_id !== id || restored.drafts[7].cart[0].name !== 'Almeja Chirla (Ración)' || restored.drafts[7].cart[0].qty !== 1 || !restored.drafts[7].pause || restored.table !== 7) {
      throw Error('Se perdio el identificador o el borrador');
    }
    await PDA.tab(pda, 'order');
    await pda.locator('#send').click();
    await PDA.sent(pda);
    await pda.reload();
    await pda.waitForSelector('#cats [data-cat]');
    const saved = await pda.evaluate(() => JSON.parse(localStorage.getItem('elguiti.draft.v1')));
    if (saved.drafts[7].pending || saved.drafts[7].cart.length) throw Error('Se recupero una comanda confirmada');
    const state = await (await pda.request.get(base + '/api/state')).json();
    if (state.orders.length - initial.orders.length !== 1 || posts !== 1) throw Error('Comanda duplicada');
    return {result:'PASS', doubleTap:true, lostResponse:true, reload:true, sameId:id, orders:1};
  } finally {
    release();
    await context.close();
  }
}
