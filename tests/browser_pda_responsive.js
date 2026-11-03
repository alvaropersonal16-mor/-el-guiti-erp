// Diseño responsive de la PDA en tamaños de móvil (Chromium con emulación táctil). Mide la maquetación;
// NO sustituye a una prueba en el dispositivo físico. Capturas en SHOT_DIR si está definida.
async (page) => {
  const base = new URL(page.url()).origin;
  const sizes = [[320, 568], [360, 640], [390, 844], [412, 915], [844, 390], [768, 1024]];
  const report = {};
  const fail = [];
  for (const [width, height] of sizes) {
    const context = await page.context().browser().newContext({hasTouch: true, isMobile: true, viewport: {width, height}, deviceScaleFactor: 2});
    const pda = await context.newPage();
    const label = `${width}x${height}`;
    const check = (ok, message) => { if (!ok) fail.push(`${label}: ${message}`); };
    const shot = async name => { if (SHOT_DIR) await pda.screenshot({path: `${SHOT_DIR}/pda_${label}_${name}.png`}); };
    try {
      await pda.goto(base + '/?view=pda');
      await pda.bringToFront();
      await pda.waitForSelector('#cats [data-cat]');
      await pda.selectOption('#table', '12');
      await PDA.tap(pda, 'Jamón, queso y almendras (1/2 Ración)', 2);   // nombre largo
      await PDA.tap(pda, 'Cerveza sin alcohol (San Miguel 0,0 tostada)');
      const noOverflow = async tab => { await PDA.tab(pda, tab); return pda.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth); };
      // Carta
      await PDA.open(pda, 'Marinera');
      const layout = await pda.evaluate(() => {
        const rect = e => e.getBoundingClientRect(), tiles = [...document.querySelectorAll('#tiles .tile')].map(rect);
        const nav = rect(document.querySelector('.bottomnav')), header = rect(document.querySelector('header'));
        return {
          columns: new Set(tiles.map(t => Math.round(t.left))).size, minTile: Math.min(...tiles.map(t => t.height)), minTileWidth: Math.min(...tiles.map(t => t.width)),
          navBottom: nav.bottom, navHeight: nav.height, innerHeight: window.innerHeight, header: header.height,
          catHeight: Math.min(...[...document.querySelectorAll('#cats button')].map(b => rect(b).height)),
          tableHeight: rect(document.getElementById('table')).height,
        };
      });
      check(await noOverflow('menu'), 'desborda en horizontal (carta)');
      check(layout.minTile >= 60 && layout.minTileWidth >= 100, `tarjetas pequeñas ${layout.minTile}x${layout.minTileWidth}`);
      check(width < 340 || layout.columns >= 2 || width >= 700, `solo ${layout.columns} columna(s)`);
      check(layout.catHeight >= 44 && layout.tableHeight >= 44 && layout.navHeight >= (height < 500 ? 48 : 56), `objetivos tactiles ${JSON.stringify(layout)}`);
      check(Math.abs(layout.navBottom - layout.innerHeight) < 1, 'barra inferior no anclada');
      await shot('carta');
      // El último producto de la categoría más larga queda accesible por encima de la barra inferior
      await PDA.open(pda, 'Tercio heineken');
      const last = await pda.evaluate(() => {
        window.scrollTo(0, document.body.scrollHeight);
        const t = [...document.querySelectorAll('#tiles .tile')].pop().getBoundingClientRect(), nav = document.querySelector('.bottomnav').getBoundingClientRect();
        return {tileBottom: t.bottom, navTop: nav.top};
      });
      check(last.tileBottom <= last.navTop + 1, 'la barra inferior tapa el último producto');
      await shot('bebidas_final');
      const fixedZones = await pda.evaluate(() => {
        const r = e => e.getBoundingClientRect(), header = r(document.querySelector('header')), bar = r(document.querySelector('.pdabar')), nav = r(document.querySelector('.bottomnav'));
        const headerSticky = getComputedStyle(document.querySelector('header')).position === 'sticky';
        const select = r(document.getElementById('table')), cats = r(document.getElementById('cats'));
        const top = Math.max(0, bar.bottom);   // tras desplazar: lo que queda fijo arriba
        return {headerHeight: header.height, headerSticky, barTop: bar.top, barBottom: bar.bottom, selectVisible: select.top >= 0 && select.bottom <= bar.bottom + 1, catsVisible: cats.top >= 0 && cats.bottom <= bar.bottom + 1,
          content: window.innerHeight - top - nav.height, contentRatio: (window.innerHeight - top - nav.height) / window.innerHeight, top};
      });
      check(fixedZones.selectVisible && fixedZones.catsVisible, `mesa/categorías no visibles al desplazar ${JSON.stringify(fixedZones)}`);
      check(fixedZones.barTop >= 0 && fixedZones.barTop <= 60, `barra mesa/categorías no fija arriba ${JSON.stringify(fixedZones)}`);
      check(fixedZones.headerHeight <= 48, `cabecera de ${Math.round(fixedZones.headerHeight)} px`);
      check(fixedZones.contentRatio >= (width < height ? 0.55 : 0.5), `solo ${Math.round(fixedZones.contentRatio * 100)} % de pantalla útil ${JSON.stringify(fixedZones)}`);
      report[label + '-fijo'] = {cabecera: Math.round(fixedZones.headerHeight), fijoSuperior: Math.round(fixedZones.top), util: Math.round(fixedZones.contentRatio * 100) + '%'};
      // Cabecera como la vería un camarero (rol emulado en el cliente: solo botón PDA)
      await pda.evaluate(() => { window.scrollTo(0, 0); const real = identity; identity = {...real, role: 'waiter', demo: false}; showIdentity(); });
      const waiter = await pda.evaluate(() => ({h: document.querySelector('header').getBoundingClientRect().height, visible: [...document.querySelectorAll('[data-view]')].filter(b => !b.hidden).length}));
      check(waiter.h <= 48 && waiter.visible === 1, `cabecera de camarero ${JSON.stringify(waiter)}`);
      await pda.evaluate(() => { identity = {...identity, role: 'admin', demo: true}; showIdentity(); });
      // Comanda
      check(await noOverflow('order'), 'desborda en horizontal (comanda)');
      const order = await pda.evaluate(() => {
        window.scrollTo(0, document.body.scrollHeight);
        const r = e => e.getBoundingClientRect(), send = r(document.getElementById('send')), nav = r(document.querySelector('.bottomnav'));
        return {sendTop: send.top, sendBottom: send.bottom, sendLeft: send.left, sendRight: send.right, sendHeight: send.height, navTop: nav.top, buttons: [...document.querySelectorAll('#cart-list button')].map(b => r(b).height),
          rows: [...document.querySelectorAll('#cart-list li')].map(li => r(li)).map(x => x.right <= window.innerWidth + 1)};
      });
      check(order.sendBottom <= order.navTop + 1 && order.sendTop >= 0 && order.sendLeft >= 0 && order.sendRight <= width, `enviar no accesible ${JSON.stringify(order)}`);
      check(order.sendHeight >= 48 && Math.min(...order.buttons) >= 44, `botones de comanda pequeños ${JSON.stringify(order)}`);
      check(order.rows.every(Boolean), 'una línea de la comanda desborda');
      await shot('comanda');
      // Diálogo de nota
      await pda.locator('#cart-list li', {hasText: 'Jamón'}).locator('[data-note]').click();
      const dialog = await pda.evaluate(() => { const r = document.getElementById('note-dialog').getBoundingClientRect(); return {l: r.left, r: r.right, t: r.top, b: r.bottom}; });
      check(dialog.l >= 0 && dialog.r <= width && dialog.t >= 0 && dialog.b <= height, `diálogo de nota fuera de pantalla ${JSON.stringify(dialog)}`);
      await shot('nota');
      await pda.locator('#note-cancel').click();
      // Mesa
      check(await noOverflow('mesa'), 'desborda en horizontal (mesa)');
      await shot('mesa');
      report[label] = {columns: layout.columns, tile: Math.round(layout.minTile), header: Math.round(layout.header)};
    } catch (e) { fail.push(`${label}: ${String(e.message).split('\n')[0]}`); } finally { await context.close(); }
  }
  if (fail.length) throw Error(fail.join(' || '));
  return {result: 'PASS', sizes: report};
}
