'use strict';
// Aviso visual y sonoro cuando un pedido para llevar se activa (entra en preparación).
// - Visual: una franja COMPACTA de una línea al principio de la página (no flota sobre nada): empuja el contenido
//   hacia abajo en vez de taparlo, se queda arriba al desplazarse y «Entendido» está siempre a la vista. El resto de
//   barras fijas de cada pantalla (PDA, TPV, KDS, ERP) se desplazan lo que mide la franja (variable --tk-h).
//   Muestra el aviso más antiguo y «+N» si hay más. El acuse lo guarda el servidor por puesto, así que silencia el
//   aviso en todos los dispositivos de ese puesto. La franja sale del ESTADO, no de eventos: tras una reconexión o
//   un refresco aparece lo mismo, nunca duplicado.
// - Sonoro: configurable (ERP › Mensajes y cola: activar y nº de pitidos) y silenciable en cada dispositivo. Los pitidos
//   ya emitidos se recuerdan por pedido en el dispositivo, así que recargar o perder la red no los repite.
// - Cada pantalla solo avisa de lo suyo: cocina, montaditos, barra (bebidas / tapas) o «front» (PDA, TPV, ERP).
window.GuitiAlerts = (() => {
  const params = new URLSearchParams(location.search), view = params.get('view');
  let scope = 'front', station = null, destination = null;
  if (location.pathname.startsWith('/kds/')) { scope = station = 'barra'; destination = location.pathname.split('/')[2]; }
  else if (['cocina', 'montaditos', 'barra'].includes(view)) scope = station = view;
  const STORE = 'guiti_alert_beeps_v1', MUTE = 'guiti_alert_mute';
  let beeps = {}, csrf = null, ctx = null, lastBeep = 0, muted = false, strip = null, acking = new Set();
  try { beeps = JSON.parse(localStorage.getItem(STORE) || '{}'); } catch (_) { beeps = {}; }
  try { muted = localStorage.getItem(MUTE) === '1'; } catch (_) { muted = false; }
  window.GUITI_BEEPS = 0;     // pitidos emitidos en esta página (comprobable en pruebas)
  window.GUITI_ALERT_SCOPE = scope;
  const save = () => { const keys = Object.keys(beeps).slice(-200); const out = {}; keys.forEach(k => out[k] = beeps[k]); beeps = out; try { localStorage.setItem(STORE, JSON.stringify(out)); } catch (_) {} };
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));

  // Las barras fijas de cada pantalla bajan lo que mide la franja; así nada queda debajo de ella.
  const css = document.createElement('style');
  css.textContent = `#tk-alert{position:sticky;top:0;z-index:10000;display:flex;align-items:center;gap:8px;box-sizing:border-box;width:100%;min-height:48px;padding:4px 8px 4px 12px;
      background:#c2410c;color:#fff;font:700 15px/1.2 system-ui,sans-serif;box-shadow:0 2px 6px #0004}
    #tk-alert .tk-text{flex:1 1 auto;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
    #tk-alert .tk-more{background:#fff;color:#c2410c;border-radius:10px;padding:1px 7px;margin-right:6px;font-size:13px}
    #tk-alert button{flex:0 0 auto;min-height:40px;border:0;border-radius:8px;font:inherit;cursor:pointer}
    #tk-alert [data-ack]{min-width:96px;padding:0 14px;background:#fff;color:#7c2d12}
    #tk-alert .tk-mute{width:40px;background:#ffffff26;color:#fff}
    @media (pointer:coarse){#tk-alert{min-height:56px}#tk-alert button{min-height:48px}#tk-alert .tk-mute{width:48px}}
    html.tk-on .bar,html.tk-on #bar{top:var(--tk-h,0px)}
    html.tk-on body>header,html.tk-on body>.top,html.tk-on main>header,html.tk-on .topbar{top:var(--tk-h,0px)}
    html.tk-on .pdabar{top:calc(44px + var(--tk-h,0px))}
    html.tk-on .prodname>span{top:calc(84px + var(--tk-h,0px))}
    html.tk-on .app{height:calc(100vh - var(--tk-h,0px))}
    html.tk-on .tkv-fixed{top:var(--tk-h,0px)}`;
  document.head.appendChild(css);

  function beep() {
    window.GUITI_BEEPS++;
    try {
      ctx = ctx || new (window.AudioContext || window.webkitAudioContext)();
      if (ctx.state === 'suspended') ctx.resume();
      [0, 0.28].forEach(offset => {
        const osc = ctx.createOscillator(), gain = ctx.createGain();
        osc.type = 'square'; osc.frequency.value = 880; gain.gain.value = 0.15;
        osc.connect(gain); gain.connect(ctx.destination);
        osc.start(ctx.currentTime + offset); osc.stop(ctx.currentTime + offset + 0.18);
      });
    } catch (_) { /* sin audio: el aviso visual sigue */ }
  }

  async function ack(takeaway) {
    if (acking.has(takeaway)) return;
    acking.add(takeaway);
    let ok = false;
    try {
      if (!csrf) csrf = (await (await fetch('/api/me', {cache: 'no-store'})).json()).csrf;
      const r = await fetch('/api/takeaway-ack', {method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRF-Token': csrf}, body: JSON.stringify({takeaway, scope})});
      ok = r.ok;
    } catch (_) { ok = false; }      // se reintenta al pulsar de nuevo
    acking.delete(takeaway);
    const st = window.__lastAlertState;      // se refleja al instante; el servidor ya lo tiene guardado
    if (ok && st) { Object.values(st.takeaway || {}).filter(t => t.id === takeaway).forEach(t => t.acks = [...(t.acks || []), scope]); feed(st, true); }
  }

  function render(list) {
    const root = document.documentElement;
    if (!list.length) { if (strip) strip.remove(); strip = null; root.classList.remove('tk-on'); root.style.removeProperty('--tk-h'); return; }
    if (!strip) { strip = document.createElement('div'); strip.id = 'tk-alert'; strip.setAttribute('role', 'alert'); strip.setAttribute('aria-live', 'assertive'); document.body.prepend(strip); }
    const t = list[0], hour = new Date(t.pickup_at * 1000).toLocaleTimeString('es-ES', {hour: '2-digit', minute: '2-digit'});
    strip.innerHTML = `<span class="tk-text" title="Nuevo pedido para llevar">${list.length > 1 ? `<span class="tk-more">+${list.length - 1}</span>` : ''}🥡 ${t.late ? '⚠ ' : ''}${esc(t.name)} · ${hour} · ${esc(t.code)}</span>
      <button type="button" class="tk-mute" aria-label="${muted ? 'Activar sonido' : 'Silenciar sonido'}" title="${muted ? 'Sonido silenciado en este dispositivo' : 'Silenciar sonido en este dispositivo'}">${muted ? '🔕' : '🔔'}</button>
      <button type="button" data-ack="${t.id}">Entendido</button>`;
    strip.querySelector('[data-ack]').onclick = () => ack(t.id);
    strip.querySelector('.tk-mute').onclick = () => { muted = !muted; try { localStorage.setItem(MUTE, muted ? '1' : '0'); } catch (_) {} render(list); };
    root.classList.add('tk-on');
    root.style.setProperty('--tk-h', strip.offsetHeight + 'px');
  }
  window.addEventListener('resize', () => { if (strip) document.documentElement.style.setProperty('--tk-h', strip.offsetHeight + 'px'); });

  function feed(state, silent = false) {
    window.__lastAlertState = state;
    const cfg = state.alerts || {sound: true, repeat: 3}, now = state.now || Date.now() / 1000, list = [];
    for (const [slot, t] of Object.entries(state.takeaway || {})) {
      if ((t.acks || []).includes(scope)) continue;
      if (station) {
        const mine = (state.orders || []).some(o => String(o.table_no) === slot && o.station === station && (!destination || (o.destination || 'bebidas') === destination));
        if (!mine) continue;
      }
      list.push(t);
    }
    list.sort((a, b) => a.activated_at - b.activated_at);
    render(list);
    if (silent || !cfg.sound || muted) return;
    for (const t of list) {
      const key = `${t.code}:${t.activated_at}`, done = beeps[key] || 0;
      // Solo suena si la activación es reciente (no al abrir un dispositivo nuevo horas después), con pausa entre pitidos.
      if (done < cfg.repeat && now - t.activated_at < 300 && Date.now() - lastBeep > 8000) {
        beeps[key] = done + 1; lastBeep = Date.now(); save(); beep();
      }
    }
  }

  async function poll() {
    if (document.hidden) return;
    try { const r = await fetch('/api/state', {cache: 'no-store'}); if (r.ok) feed(await r.json()); } catch (_) { /* sin red: se conserva lo mostrado */ }
  }
  document.addEventListener('click', () => { if (ctx && ctx.state === 'suspended') ctx.resume(); }, {passive: true});
  if (!window.GUITI_ALERTS_NOPOLL) { poll(); setInterval(poll, 3000); }
  return {feed, scope, beeps: () => ({...beeps})};
})();
