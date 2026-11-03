// Lógica cliente de la PDA móvil en Node con DOM/red simulados: NO es navegador ni móvil físico.
const fs = require('fs'), vm = require('vm'), assert = require('assert');
const script = fs.readFileSync('index.html', 'utf8').split('<script>')[1].split('</script>')[0];
const nodes = new Map(), storage = new Map(), calls = [];
const node = () => ({style: {}, dataset: {}, classList: {toggle() {}, contains() { return false }}, append() {}, querySelectorAll() { return [] }, setAttribute() {}});
for (const id of ['view', 'connection', 'toast']) nodes.set(id, {...node(), textContent: ''});
const context = vm.createContext({URLSearchParams, location: {search: ''}, history: {replaceState() {}},
  document: {getElementById: id => nodes.get(id) || null, querySelectorAll: () => [], querySelector: () => node(), createElement: () => node(), body: node()},
  localStorage: {getItem: k => storage.get(k) || null, setItem: (k, v) => storage.set(k, v)},
  crypto: require('crypto').webcrypto, AbortController, Date, console, setTimeout: () => 0, clearTimeout() {}, setInterval() {}, window: {addEventListener() {}},
  fetch: async (path, options = {}) => {calls.push({path, ...options}); const body = JSON.parse(options.body); return {ok: true, status: 200, json: async () => ({ok: true, request_id: body.request_id})}}});
vm.runInContext(script.slice(0, script.indexOf("window.addEventListener('offline'")), context);
const run = s => vm.runInContext(s, context);
(async () => {
  run(`identity={username:'cam',role:'waiter',csrf:'c'};connected=true;lastSynced=Date.now();S={orders:[],batches:[],menu:[],sessions:[],table_versions:{1:0}};refresh=async()=>{};render=()=>{};table=1;`);
  // Un toque = una unidad; tocar otra vez suma; sin botones de más/menos en la carta.
  run(`addProduct('Boquerones');addProduct('Boquerones');addProduct('Cortado')`);
  assert.deepEqual(JSON.parse(run('JSON.stringify(cart)')), [{name: 'Boquerones', qty: 2, note: ''}, {name: 'Cortado', qty: 1, note: ''}]);
  // Quitar de uno en uno desde la comanda.
  run('removeOne(1)');
  assert.equal(run('cart.length'), 1);
  // Límite de 99.
  run(`cart[0].qty=99;addProduct('Boquerones')`);
  assert.equal(run('cart[0].qty'), 99);
  // Borrador antiguo (objeto nombre→cantidad) se convierte.
  assert.deepEqual(JSON.parse(run(`JSON.stringify(normalizeCart({Croquetas:2,Cortado:0}))`)), [{name: 'Croquetas', qty: 2, note: ''}]);
  // Comentario sobre una sola unidad: divide la línea. Los toques posteriores no mezclan unidades con nota.
  run(`cart=[{name:'Cortado',qty:3,note:''}]`);
  run(`(()=>{const l=cart[0];l.qty--;cart.splice(1,0,{name:l.name,qty:1,note:'sin azúcar'})})()`);
  run(`addProduct('Cortado')`);
  assert.deepEqual(JSON.parse(run('JSON.stringify(cart)')), [{name: 'Cortado', qty: 3, note: ''}, {name: 'Cortado', qty: 1, note: 'sin azúcar'}]);
  // Envío: los comentarios viajan en la línea; las líneas sin nota no llevan el campo.
  await run('sendOrder()');
  const body = JSON.parse(calls[0].body);
  assert.equal(calls[0].path, '/api/order');
  assert.deepEqual(body.items, [{name: 'Cortado', qty: 3}, {name: 'Cortado', qty: 1, note: 'sin azúcar'}]);
  assert.equal(run('cart.length'), 0);
  console.log('PASS: PDA táctil (un toque añade, quitar 1, límite 99, notas por línea, borrador antiguo, envío) en DOM simulado');
})().catch(e => {console.error(e); process.exit(1)});
