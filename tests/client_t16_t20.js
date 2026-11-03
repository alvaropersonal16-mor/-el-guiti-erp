// Prueba de lógica cliente en Node con DOM/red simulados: NO es navegador físico.
const fs = require('fs'), vm = require('vm'), assert = require('assert');
const html = fs.readFileSync('index.html', 'utf8');
const script = html.split('<script>')[1].split('</script>')[0];
new vm.Script(script); // comprobar todo el script, incluido arranque.
const nodes = new Map();
function node(id='') {
  const n = {id, style:{}, dataset:{}, classList:{toggle(){},contains(){return false}}, textContent:'',value:'',disabled:false,
    append(child){if(child.id)nodes.set(child.id,child)},querySelectorAll(){return []},
    querySelector(){return node()},setAttribute(){},insertAdjacentHTML(){},showModal(){this.open=true},close(){this.open=false}};
  Object.defineProperty(n,'innerHTML',{get(){return this.html||''},set(s){this.html=s;for(const match of s.matchAll(/id="([^"]+)"/g))nodes.set(match[1],node(match[1]))}});
  return n;
}
for(const id of ['view','connection','toast'])nodes.set(id,node(id));
const header=node(), storage=new Map(), calls=[];
const context = vm.createContext({URLSearchParams,location:{search:''},history:{replaceState(){}},
  document:{getElementById:id=>nodes.get(id)||null,querySelectorAll:()=>[],querySelector:()=>header,createElement:()=>node(),body:header},
  localStorage:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v)},
  crypto:require('crypto').webcrypto, AbortController,Date,console,
  setTimeout:()=>0,clearTimeout(){},setInterval(){},window:{addEventListener(){}},
  fetch:async(path,options={})=>{calls.push({path,...options});return {ok:true,status:200,json:async()=>({ok:true,id:17,version:5})}}
});
vm.runInContext(script.slice(0,script.indexOf("window.addEventListener('offline'")),context);
const run=s=>vm.runInContext(s,context);
(async()=>{
  run(`identity={username:'cook',role:'cocina',csrf:'csrf-value'};connected=true;lastSynced=Date.now();S={orders:[{id:17,version:4,session_id:3}],batches:[],menu:[],sessions:[{id:3,closed:null}]};refresh=async()=>{};render=()=>{};`);
  await run('pick(17)');
  assert.equal(calls[0].headers['X-CSRF-Token'],'csrf-value');
  assert.match(calls[0].headers['X-Request-ID'],/^[a-f0-9]{32}$/);
  assert.deepEqual(JSON.parse(calls[0].body),{id:17,version:4});
  assert.equal(run('lastPickedVersion'),5);
  nodes.set('undo',node('undo'));run('bindUndo()');run('connected=true;lastSynced=Date.now()');
  await nodes.get('undo').onclick();
  assert.deepEqual(JSON.parse(calls[1].body),{id:17,version:5});
  assert.equal(run('lastPicked'),null);
  run(`identity={role:'waiter',can_cancel:false}`);assert.equal(run('canCancel()'),false);
  run('identity.can_cancel=true');assert.equal(run('canCancel()'),true);
  run(`identity={role:'cocina'}`);assert.equal(run('canCancel()'),false);
  run(`identity={role:'admin',csrf:'token'};connected=true;lastSynced=Date.now();S.orders=[{id:17,version:8,table_no:7,session_id:3,product:'Almeja Chirla (Ración)',qty:2}];`);
  run('openCancel(17)');assert.equal(nodes.get('cancel-dialog').open,true);
  nodes.get('cancel-reason').value='other';nodes.get('cancel-explanation').value='Error explicado';
  await nodes.get('cancel-form').onsubmit({preventDefault(){}});
  assert.deepEqual(JSON.parse(calls[2].body),{id:17,version:8,reason:'other',explanation:'Error explicado'});
  assert.equal(nodes.get('cancel-dialog').open,false);
  console.log('PASS: sintaxis completa, CSRF/ID, recogida/deshacer con versión y permiso/formulario de anulación (DOM simulado)');
})().catch(e=>{console.error(e);process.exitCode=1});
