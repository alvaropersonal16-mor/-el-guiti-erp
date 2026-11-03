async (page) => {
  const base = new URL(page.url()).origin;
  const context = await page.context().browser().newContext();
  const pda = await context.newPage(), kitchen = await context.newPage();
  try {
    await pda.goto(base + '/?view=pda');
    await kitchen.goto(base + '/?view=cocina');
    await pda.bringToFront();
    await pda.waitForSelector('#cats [data-cat]');
    await pda.selectOption('#table', '9');
    await PDA.tap(pda, 'Almeja Chirla (Ración)');
    await PDA.tap(pda, 'Montadito de lomo (Solo)');
    await PDA.send(pda);
    await PDA.sent(pda);
    // Nuevo borrador con pausa; el foco queda en una tarjeta de la carta.
    await PDA.tab(pda, 'order');
    await pda.locator('#pause').check();
    await PDA.tap(pda, 'Croquetas', 2);
    await pda.locator('#tiles [data-plus="Croquetas"]').focus();
    await pda.evaluate(() => globalThis.savedFocus = document.activeElement);
    await kitchen.bringToFront();
    const cell = kitchen.locator('.cell').filter({hasText:'MESA 9'});
    await cell.waitFor();
    await cell.click();
    await pda.bringToFront();
    await pda.waitForFunction(() => document.getElementById('table-batches').textContent.includes('PREPARAR'));
    const result = await pda.evaluate(() => ({
      focus: document.activeElement === globalThis.savedFocus && globalThis.savedFocus.isConnected,
      table: document.getElementById('table').value,
      quantity: globalThis.savedFocus.querySelector('.badge').textContent,
      pause: document.getElementById('pause').checked
    }));
    if(!result.focus || result.table !== '9' || result.quantity !== '2' || !result.pause) throw Error(JSON.stringify(result));
    return {result:'PASS', liveActivation:true, ...result};
  } finally { await context.close(); }
}
