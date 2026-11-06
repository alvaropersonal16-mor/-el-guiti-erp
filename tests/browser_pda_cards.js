// PDA móvil de tarjetas táctiles: mesa, toques múltiples, contador, quitar, comentarios, categorías,
// borradores independientes, envío y sincronización con cocina, montaditos y barra. Navegador real (Chromium).
async (page) => {
  const base = new URL(page.url()).origin;
  const context = await page.context().browser().newContext({hasTouch: true, isMobile: true, viewport: {width: 390, height: 844}});
  const pda = await context.newPage(), kitchen = await context.newPage(), mont = await context.newPage(), bar = await context.newPage();
  const errors = [];
  for (const p of [pda, kitchen, mont, bar]) p.on('pageerror', e => errors.push(e.message));
  const check = (ok, message) => { if (!ok) throw Error(message); };
  const cartLines = async () => (await pda.locator('#cart-list li').allInnerTexts()).map(t => t.replace(/\s+/g, ' ').trim());
  const result = {};
  try {
    await kitchen.goto(base + '/?view=cocina'); await mont.goto(base + '/?view=montaditos'); await bar.goto(base + '/?view=barra');
    await pda.goto(base + '/?view=pda');
    await pda.bringToFront(); // Playwright solo actúa a velocidad normal en la pestaña visible
    await pda.waitForSelector('#cats [data-cat]');

    // 1. Selección de mesa
    await pda.selectOption('#table', '23');
    check(await pda.locator('#table').inputValue() === '23', 'Mesa no seleccionada');
    result.mesa = 23;

    // 2. Varios toques y contador: la tarjeta y la pestaña Comanda suman
    const cortado = await PDA.open(pda, 'Cortado');
    check(await cortado.locator('.badge').isHidden(), 'Contador visible sin pedir');
    for (let i = 0; i < 3; i++) await cortado.tap();
    check(await cortado.locator('.badge').textContent() === '3', 'Contador de la tarjeta incorrecto');
    check(await cortado.evaluate(e => e.classList.contains('on')), 'Tarjeta sin marcar');
    await PDA.tap(pda, 'Cerveza sin alcohol (Heineken 0,0)');
    check(await pda.locator('#cart-count').textContent() === '4', 'Contador de la comanda incorrecto');
    result.contador = true;

    // 3. Cambio de categorías: cada una muestra solo sus productos y conserva los contadores
    const categories = await pda.locator('#cats [data-cat]').evaluateAll(b => b.map(x => x.dataset.cat));
    check(categories.length === 8, 'Categorías: ' + categories.length);
    for (const category of categories) {
      await pda.locator(`#cats [data-cat="${category}"]`).click();
      check(await pda.locator(`#cats [data-cat="${category}"]`).evaluate(e => e.classList.contains('active')), 'Categoría sin marcar: ' + category);
      const expected = await pda.evaluate(c => S.menu.filter(m => m.category === c).map(m => m.name), category);
      const shown = await pda.locator('#tiles [data-plus]').evaluateAll(b => b.map(x => x.dataset.plus));
      check(expected.length > 0 && JSON.stringify(shown) === JSON.stringify(expected), 'Productos de ' + category + ' incorrectos');
    }
    check(await PDA.badge(pda, 'Cortado') === 3, 'Se perdió el contador al cambiar de categoría');
    result.categorias = categories.length;

    // 4. Quitar unidades desde la comanda (sin botones +/− en la carta)
    check(await pda.locator('[data-minus]').count() === 0, 'Quedan botones menos');
    await PDA.tab(pda, 'order');
    let lines = await cartLines();
    check(lines.length === 2 && lines[0].startsWith('3×Cortado'), 'Líneas: ' + lines);
    await pda.locator('#cart-list li', {hasText: 'Cortado'}).locator('[data-less]').click();
    check((await cartLines())[0].startsWith('2×Cortado'), 'Quitar 1 no resta');
    check(await PDA.badge(pda, 'Cortado') === 2, 'La tarjeta no refleja la resta');
    await PDA.tab(pda, 'order');
    await pda.locator('#cart-list li', {hasText: 'Heineken'}).locator('[data-less]').click();
    check((await cartLines()).length === 1, 'Quitar la última unidad no elimina la línea');
    result.quitar = true;

    // 5. Comentarios: a una unidad (divide la línea) y a toda la línea
    await pda.locator('#cart-list li', {hasText: 'Cortado'}).locator('[data-note]').click();
    check(await pda.locator('#note-dialog').isVisible(), 'No abre el diálogo de nota');
    check(await pda.locator('#note-text').getAttribute('maxlength') === '120', 'Sin límite de 120');
    await pda.locator('#note-text').fill('sin azúcar');
    await pda.locator('#note-one').check();
    await pda.locator('#note-save').click();
    lines = await cartLines();
    check(lines.length === 2 && lines.some(l => l.includes('1×Cortado') && l.includes('sin azúcar')) && lines.some(l => l.includes('1×Cortado') && !l.includes('sin azúcar')), 'División por nota incorrecta: ' + JSON.stringify(lines));
    check(await PDA.badge(pda, 'Cortado') === 2, 'La suma con nota cambió');
    await PDA.tap(pda, 'Cortado'); // un toque nuevo va a la línea SIN nota
    await PDA.tab(pda, 'order');
    lines = await cartLines();
    check(lines.some(l => l.includes('2×Cortado') && !l.includes('💬 sin')) && lines.some(l => l.includes('1×Cortado') && l.includes('sin azúcar')), 'El toque mezcló la nota: ' + JSON.stringify(lines));
    await PDA.tap(pda, 'Gamba al ajillo', 2);
    await PDA.tap(pda, 'Montadito de lomo (Solo)');
    await PDA.tab(pda, 'order');
    await pda.locator('#cart-list li', {hasText: 'Gamba al ajillo'}).locator('[data-note]').click();
    await pda.locator('#note-text').fill('sin picante');
    await pda.locator('#note-save').click();
    check((await cartLines()).some(l => l.includes('2×Gamba al ajillo') && l.includes('sin picante')), 'Nota de línea completa');
    // Cancelar no modifica; la nota vacía la quita
    await pda.locator('#cart-list li', {hasText: 'Montadito'}).locator('[data-note]').click();
    await pda.locator('#note-text').fill('descartada');
    await pda.locator('#note-cancel').click();
    check(!(await cartLines()).some(l => l.includes('descartada')), 'Cancelar guardó la nota');
    result.comentarios = true;

    // Límite 99 en una tarjeta
    await pda.evaluate(() => { for (let i = 0; i < 100; i++) addProduct('Marinera'); });
    check(await PDA.badge(pda, 'Marinera') === 99, 'Límite de 99');
    await pda.evaluate(() => { cart = cart.filter(l => l.name !== 'Marinera'); saveDraft(); paintCart(); });

    // 6. Borradores independientes por mesa, también tras recargar
    await pda.selectOption('#table', '24');
    check(await pda.locator('#cart-count').isHidden(), 'La mesa 24 hereda la comanda de la 23');
    await PDA.tap(pda, 'Boquerones');
    await pda.reload(); await pda.waitForSelector('#cats [data-cat]');
    check(await pda.locator('#table').inputValue() === '24' && await PDA.badge(pda, 'Boquerones') === 1, 'Borrador de la mesa 24 perdido');
    await pda.selectOption('#table', '23');
    check(await PDA.badge(pda, 'Cortado') === 3 && await PDA.badge(pda, 'Gamba al ajillo') === 2 && await PDA.badge(pda, 'Boquerones') === 0, 'Borrador de la mesa 23 incorrecto');
    await PDA.tab(pda, 'order');
    check((await cartLines()).some(l => l.includes('sin azúcar')) && (await cartLines()).some(l => l.includes('sin picante')), 'Notas del borrador perdidas');
    result.borradores = true;

    // 7. Envío y sincronización con cocina, montaditos y barra (sin recargar esas páginas)
    await PDA.send(pda);
    await PDA.sent(pda);
    check(await pda.evaluate(() => pdaTab) === 'menu', 'Tras enviar no vuelve a la carta');
    const state = await (await pda.request.get(base + '/api/state')).json();
    const sent = state.orders.filter(o => o.table_no === 23).map(o => `${o.product}|${o.qty}|${o.note || ''}|${o.station}`).sort();
    check(JSON.stringify(sent) === JSON.stringify(['Cortado|1|sin azúcar|barra', 'Cortado|2||barra', 'Gamba al ajillo|2|sin picante|cocina', 'Montadito de lomo (Solo)|1||montaditos'].sort()), 'Líneas guardadas: ' + sent);
    check(state.orders.filter(o => o.table_no === 24).length === 0, 'Se envió la mesa 24');
    check(await PDA.badge(pda, 'Cortado') === 0, 'La comanda enviada sigue en el borrador');
    await pda.selectOption('#table', '24');
    check(await PDA.badge(pda, 'Boquerones') === 1, 'Enviar la 23 borró el borrador de la 24');
    const cell = kitchen.locator('.cell').filter({hasText: 'MESA 23'});
    await cell.waitFor();
    check((await cell.innerText()).includes('2') && (await cell.innerText()).includes('sin picante'), 'Casilla de cocina: ' + await cell.innerText());
    await bar.bringToFront();
    const ticket = bar.locator('.ticket').filter({hasText: 'MESA 23'});
    await ticket.waitFor();
    const ticketText = await ticket.innerText();
    check(ticketText.includes('sin azúcar') && ticketText.includes('Cortado'), 'Ticket de barra: ' + ticketText);
    await mont.bringToFront();
    const card = mont.locator('.ordercard').filter({hasText: 'MESA 23'});
    await card.waitFor();
    check(await card.evaluate(e => e.classList.contains('wait')), 'El montadito no espera a cocina');
    result.envio = true;

    // 8. Recogidas: cocina quita solo su casilla; barra recoge el ticket entero; el montadito se activa
    await kitchen.bringToFront(); await cell.tap();
    await kitchen.waitForFunction(() => !document.querySelector('.cell'));
    await bar.bringToFront(); await ticket.locator('[data-pick-ticket]').tap();
    await bar.waitForFunction(() => !document.querySelector('.ticket'));
    await mont.bringToFront();
    await mont.waitForSelector('.ordercard:not(.wait):not(.paused)');
    await pda.bringToFront(); await pda.selectOption('#table', '23'); await PDA.tab(pda, 'mesa');
    await pda.waitForFunction(() => document.getElementById('table-batches').textContent.includes('PREPARAR'));
    const final = await (await pda.request.get(base + '/api/state')).json();
    check(final.orders.filter(o => o.table_no === 23).length === 1, 'Pendientes tras recoger: ' + final.orders.length);
    check(errors.length === 0, errors.join('\n'));
    result.recogidas = true;
    return {result: 'PASS', ...result};
  } finally { await context.close(); }
}
