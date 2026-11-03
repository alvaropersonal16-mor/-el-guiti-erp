// Ejecutar como funcion Playwright sobre una pagina abierta en una demo VACIA.
// No requiere cambios en el HTML. No llama a reset ni accede a guiti.db.
async (page) => {
  const base = new URL(page.url()).origin;
  const initial = await (await page.request.get(base + '/api/state')).json();
  if (initial.orders.length) throw Error('La demo debe estar vacia; iniciar otra sesion temporal');
  const context = await page.context().browser().newContext();
  const errors = [];
  const pda = await context.newPage();
  const cocina = await context.newPage();
  const mont = await context.newPage();
  for (const p of [pda, cocina, mont]) p.on('pageerror', e => errors.push(e.message));
  try {
    await pda.goto(base + '/?view=pda');
    await cocina.goto(base + '/?view=cocina');
    await mont.goto(base + '/?view=montaditos');
    await pda.bringToFront();
    await pda.waitForSelector('#cats [data-cat]');
    await pda.selectOption('#table', '7');
    await PDA.tap(pda, 'Almeja Chirla (Ración)', 2);
    await PDA.tap(pda, 'Croquetas');
    await PDA.tap(pda, 'Montadito de lomo (Solo)');
    await PDA.send(pda);
    await cocina.bringToFront();
    await cocina.waitForFunction(() => document.querySelectorAll('.cell').length === 2);
    const quantities = await cocina.locator('.cell strong').allTextContents();
    if (quantities.join(',') !== '2,1') throw Error('Cantidades incorrectas');
    await mont.bringToFront();
    await mont.waitForSelector('.ordercard.wait');
    if (!await mont.locator('[data-pick-mont]').isDisabled()) throw Error('Linea en espera habilitada');
    if (await mont.locator('.ordercard.wait').count() !== 1) throw Error('Recogida anticipada');
    await cocina.bringToFront();
    await cocina.locator('.cell').first().click();
    await cocina.waitForFunction(() => document.querySelectorAll('.cell').length === 1);
    await mont.bringToFront();
    if (await mont.locator('.ordercard.wait').count() !== 1) throw Error('Activacion anticipada');
    await cocina.bringToFront();
    await cocina.locator('.cell').click();
    await cocina.waitForFunction(() => document.querySelectorAll('.cell').length === 0);
    await mont.bringToFront();
    await mont.waitForSelector('.ordercard:not(.wait):not(.paused)');
    await pda.bringToFront();
    await pda.waitForFunction(() => document.querySelector('#view').textContent.includes('PREPARAR'));
    await mont.bringToFront();
    await mont.locator('[data-pick-mont]').click();
    await mont.waitForFunction(() => document.querySelectorAll('.ordercard').length === 0);
    const state = await (await pda.request.get(base + '/api/state')).json();
    if (state.orders.length !== 0 || state.batches.length !== 0 || state.commands.length !== 0) {
      throw Error('Estado final incorrecto');
    }
    if (errors.length) throw Error(errors.join('\n'));
    return { result: 'PASS', views: 3, table: 7, kitchenQuantities: quantities, createdLines: 3, pendingLines: 0, errors };
  } finally {
    await context.close();
  }
}
