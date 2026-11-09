import json, sqlite3, threading, time, os, re, uuid
from flask import Flask, request, jsonify, send_file, g, has_request_context, current_app
from werkzeug.exceptions import HTTPException
from contextlib import contextmanager
from migrations import migrate, SCHEMA_VERSION
import security
ROOT=os.path.dirname(__file__); DB=os.path.join(ROOT,'guiti.db'); LOCK=threading.RLock()
from catalog import CATALOG
MENU=[(name,station) for _,name,station,_ in CATALOG]

def request_catalog(db=None):
 # En la simulación ERP la carta es editable: se lee de la base (productos activos).
 if has_request_context() and current_app.config.get('ERP_SIMULATION'):
  from erp_menu import active_catalog
  return active_catalog(db)
 return CATALOG

class RequestError(ValueError):
 def __init__(self,message,status=400):super().__init__(message);self.status=status

def integer(value,name,minimum,maximum=9223372036854775807):
 if type(value) is not int or not minimum<=value<=maximum:
  raise RequestError(f'{name}: entero entre {minimum} y {maximum}')
 return value

def boolean(value,name):
 if type(value) is not bool:raise RequestError(f'{name}: debe ser booleano')
 return value

def max_table():
 # Con ERP las mesas son dinámicas (registro erp_tables); sin ERP se mantiene 1..35.
 return 9999 if has_request_context() and current_app.config.get('ERP_SIMULATION') else 35

def validate(path,data):
 if not isinstance(data,dict):raise RequestError('Se requiere un objeto JSON')
 if path=='/api/order':
  integer(data.get('table'),'Mesa',1,max_table())
  items=data.get('items')
  if not isinstance(items,list) or not 1<=len(items)<=40:raise RequestError('Se requieren entre 1 y 40 productos')
  known={entry[1] for entry in request_catalog()}
  for item in items:
   if not isinstance(item,dict):raise RequestError('Producto no válido')
   name=item.get('name')
   if not isinstance(name,str) or name not in known:raise RequestError('Producto desconocido o retirado de la carta')
   integer(item.get('qty'),'Cantidad',1,99)
   note=item.get('note')
   if note is not None and (not isinstance(note,str) or len(note.strip())>120 or any(ord(ch)<32 for ch in note)):raise RequestError('Comentario: texto de hasta 120 caracteres')
   extras=item.get('supplements',[])
   if extras and not current_app.config.get('ERP_SIMULATION'):raise RequestError('Suplementos no disponibles')
   if not isinstance(extras,list) or len(extras)>6 or any(not isinstance(x,str) or not re.fullmatch('[a-z_]{1,30}',x) for x in extras) or len(set(extras))!=len(extras):raise RequestError('Suplementos inválidos')
  boolean(data.get('pause',False),'Pausa')
  if not isinstance(data.get('request_id'),str) or not re.fullmatch(r'[A-Za-z0-9_-]{16,100}',data['request_id']):
   raise RequestError('request_id: identificador de 16 a 100 caracteres alfanuméricos, guion o guion bajo')
  if data.get('session_id') is not None:integer(data['session_id'],'Visita',1)
  if 'table_version' in data:integer(data['table_version'],'Versión de mesa',0)
 elif path in ('/api/pick','/api/undo','/api/cancel'):
  integer(data.get('id'),'ID',1);integer(data.get('version'),'Version',0)
  if path=='/api/cancel':
   if data.get('reason') not in ('order_error','customer_cancel','sold_out','other'):raise RequestError('Selecciona un motivo valido')
   explanation=data.get('explanation','')
   if not isinstance(explanation,str) or len(explanation)>500 or (data['reason']=='other' and not explanation.strip()):raise RequestError('Otro requiere explicacion de 1 a 500 caracteres')
 elif path in ('/api/pick-ticket','/api/undo-ticket'):
  integer(data.get('command_id'),'Comanda',1)
  if 'destination' in data:
   if not current_app.config.get('ERP_SIMULATION'):raise RequestError('Destinos de barra no disponibles')
   if data['destination'] not in ('bebidas','tapas'):raise RequestError('Destino de barra inválido')
  lines=data.get('lines')
  if not isinstance(lines,list) or not 1<=len(lines)<=40:raise RequestError('Lineas del ticket: entre 1 y 40')
  for line in lines:
   if not isinstance(line,dict):raise RequestError('Linea no valida')
   integer(line.get('id'),'ID',1);integer(line.get('version'),'Version',0)
  if len({line['id'] for line in lines})!=len(lines):raise RequestError('Lineas repetidas')
 elif path in ('/api/pause','/api/activate'):
  integer(data.get('batch'),'Comanda',1)
  if path=='/api/pause':boolean(data.get('pause'),'Pausa')
 elif path=='/api/close-table':
  integer(data.get('table'),'Mesa',1,max_table());integer(data.get('session_id'),'Visita',1)
  if data['table']>=9000 and current_app.config.get('ERP_SIMULATION'):raise RequestError('Un pedido para llevar se cierra al entregarlo o cancelarlo (Para llevar)',409)
 elif path!='/api/reset':raise RequestError('Ruta desconocida',404)
 return data

def reject_constant(value):raise RequestError('Número JSON no válido')
@contextmanager
def conn():
 c=sqlite3.connect(DB,timeout=15);c.row_factory=sqlite3.Row
 c.execute('PRAGMA foreign_keys=ON')
 try:
  with c:yield c
 finally:c.close()
def init():
 with LOCK:migrate(DB)

def event(c,kind,info):
 actor=g.actor if has_request_context() and hasattr(g,'actor') else None
 if 'id' in info:
  row=c.execute('SELECT o.table_no AS \"table\",o.product,o.qty,o.command_id,h.session_id FROM orders o JOIN command_headers h ON h.id=o.command_id WHERE o.id=?',(info['id'],)).fetchone()
  if row:info={**dict(row),**info}
 elif info.get('batch'):
  row=c.execute('SELECT table_no AS \"table\",command_id,session_id FROM batches WHERE id=?',(info['batch'],)).fetchone()
  if row:info={**dict(row),**info}
 client=request.headers.get('X-Client') if has_request_context() else None
 if client in ('tpv','erp'):info={**info,'client':client}
 entity={k:info[k] for k in ('id','batch','table','session_id','command_id') if k in info}
 c.execute('INSERT INTO events(at,kind,info,actor,device,request_id,entity) VALUES(?,?,?,?,?,?,?)',
  (time.time(),kind,json.dumps(info,ensure_ascii=False),actor['username'] if actor else None,actor['device'] if actor else None,getattr(g,'request_id',None) if has_request_context() else None,json.dumps(entity)))
def reconcile(c):
 # A batch becomes active automatically once all non-montadito items of that table have been picked.
 # Once active, it never automatically deactivates. Manual pause always overrides readiness.
 rows=c.execute('SELECT * FROM batches WHERE picked IS NULL AND finished_at IS NULL AND activated=0 AND activation_blocked=0').fetchall()
 for b in rows:
  other=c.execute("SELECT COUNT(*) n FROM orders o JOIN command_headers h ON h.id=o.command_id WHERE h.session_id=? AND o.station='cocina' AND o.picked IS NULL AND o.cancelled IS NULL",(b['session_id'],)).fetchone()['n']
  if other==0:
   c.execute('UPDATE batches SET activated=1 WHERE id=?',(b['id'],));event(c,'activated',{'batch':b['id'],'table':b['table_no']})
LIVE_ORDERS="SELECT o.*,h.session_id FROM orders o JOIN command_headers h ON h.id=o.command_id JOIN table_sessions s ON s.id=h.session_id WHERE o.picked IS NULL AND o.cancelled IS NULL AND s.closed IS NULL ORDER BY o.id"

def erp_state_extra(c):
 labels=dict(c.execute('SELECT table_no,label FROM erp_tables WHERE active=1 ORDER BY sort_order,table_no'))
 take={}
 for t in c.execute("SELECT id,code,customer_name,pickup_at,slot,activated_late,activated_at FROM erp_takeaways WHERE slot IS NOT NULL AND status IN ('preparing','ready')"):
  take[t['slot']]={'id':t['id'],'code':t['code'],'name':t['customer_name'],'pickup_at':t['pickup_at'],'late':bool(t['activated_late']),'activated_at':t['activated_at'],
   'acks':[r[0] for r in c.execute('SELECT scope FROM erp_takeaway_acks WHERE takeaway_id=?',(t['id'],))]}
 from erp_crm import setting
 alerts={'sound':setting(c,'takeaway_alert_sound')=='1','repeat':int(setting(c,'takeaway_alert_repeat'))}
 return {'table_labels':labels,'takeaway':take,'alerts':alerts}

def state(*,history=False):
 with LOCK,conn() as c:
  c.execute('PRAGMA query_only=ON');c.execute('BEGIN')
  meta=dict(c.execute('SELECT key,value FROM app_meta'))
  orders='SELECT o.*,h.session_id FROM orders o JOIN command_headers h ON h.id=o.command_id ORDER BY o.id' if history else LIVE_ORDERS
  batches='SELECT * FROM batches ORDER BY id' if history else 'SELECT b.* FROM batches b JOIN table_sessions s ON s.id=b.session_id WHERE b.picked IS NULL AND b.finished_at IS NULL AND s.closed IS NULL ORDER BY b.id'
  commands='SELECT * FROM command_headers ORDER BY id' if history else 'SELECT h.* FROM command_headers h JOIN table_sessions s ON s.id=h.session_id WHERE s.closed IS NULL AND h.id IN (SELECT command_id FROM orders WHERE picked IS NULL AND cancelled IS NULL) ORDER BY h.id'
  sessions='SELECT * FROM table_sessions ORDER BY id' if history else 'SELECT * FROM table_sessions WHERE closed IS NULL ORDER BY id'
  extra=erp_state_extra(c) if has_request_context() and current_app.config.get('ERP_SIMULATION') else {}
  return {**extra,'schema_version':SCHEMA_VERSION,'table_versions':dict(c.execute('SELECT table_no,generation FROM table_epochs')),'sessions':[dict(x) for x in c.execute(sessions)],'commands':[dict(x) for x in c.execute(commands)],'revision':int(meta['revision']),'instance_id':meta['instance_id'],'orders':[dict(x) for x in c.execute(orders)], 'batches':[dict(x) for x in c.execute(batches)], 'menu':[{'id':i,'name':n,'station':s,'category':c} for i,n,s,c in request_catalog()], 'events':[dict(x) for x in c.execute('SELECT * FROM events ORDER BY id DESC LIMIT 20')], 'now':time.time()}

def ensure_open(c,command_id):
 session=c.execute('SELECT s.* FROM table_sessions s JOIN command_headers h ON h.session_id=s.id WHERE h.id=?',(command_id,)).fetchone()
 if not session or session['closed'] is not None:raise RequestError('La visita de esta mesa está cerrada',409)
 return session['id']

def cancel_operational_line(c,o,reason,explanation):
 """Anula una línea pendiente completa y aplica las reglas de estación T20."""
 session_id=ensure_open(c,o['command_id'])
 cancelled=time.time()
 c.execute('UPDATE orders SET cancelled=?,cancelled_by=?,cancel_reason=?,cancel_explanation=?,version=version+1 WHERE id=?',(cancelled,g.actor['id'],reason,explanation,o['id']))
 if o['station']=='cocina':
  remaining=c.execute("SELECT 1 FROM orders o JOIN command_headers h ON h.id=o.command_id WHERE h.session_id=? AND o.station='cocina' AND o.picked IS NULL AND o.cancelled IS NULL LIMIT 1",(session_id,)).fetchone()
  if not remaining:c.execute('UPDATE batches SET activation_blocked=1 WHERE session_id=? AND activated=0 AND picked IS NULL AND finished_at IS NULL',(session_id,))
 elif o['station']=='montaditos' and not c.execute("SELECT 1 FROM orders WHERE batch=? AND picked IS NULL AND cancelled IS NULL LIMIT 1",(o['batch'],)).fetchone():
  c.execute('UPDATE batches SET finished_at=? WHERE id=?',(cancelled,o['batch']))
 event(c,'cancel',{'id':o['id'],'table':o['table_no'],'session_id':session_id,'command_id':o['command_id'],'product':o['product'],'qty':o['qty'],'reason':reason,'explanation':explanation,'cancelled_at':cancelled,'version':o['version']+1})

def action(path,data):
 with LOCK,conn() as c:
  c.execute('BEGIN IMMEDIATE')
  # Revalidar tras adquirir la transacción: una revocación puede haber ocurrido
  # entre la autenticación HTTP y este turno de escritura.
  if not c.execute('SELECT 1 FROM auth_sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND s.expires>? AND u.enabled=1',(g.actor['token_hash'],time.time())).fetchone():raise RequestError('La sesión ha caducado o se ha revocado',401)
  payload_all=json.dumps({**data,'pause':data.get('pause',False)} if path=='/api/order' else data,sort_keys=True,ensure_ascii=False,separators=(',',':'))
  receipt=c.execute('SELECT * FROM action_receipts WHERE actor_id=? AND request_id=?',(g.actor['id'],g.request_id)).fetchone()
  if receipt:
   if receipt['path']!=path or receipt['payload']!=payload_all:raise RequestError('Identificador ya usado para otra acción',409)
   return json.loads(receipt['result'])
  if path=='/api/order':
   request_id=data['request_id']
   payload_data={'table':data['table'],'items':data['items'],'pause':data.get('pause',False),'session_id':data.get('session_id'),'table_version':data.get('table_version')}
   payload=json.dumps(payload_data,sort_keys=True,ensure_ascii=False,separators=(',',':'))
   previous=c.execute('SELECT payload,result,actor_id FROM requests WHERE request_id=?',(request_id,)).fetchone()
   if previous:
    if previous['actor_id']!=g.actor['id'] and not (previous['actor_id'] is None and g.actor['role']=='admin'):raise RequestError('La peticion pertenece a otro usuario',403)
    previous_data=json.loads(previous['payload']);previous_data.setdefault('session_id',None);previous_data.setdefault('table_version',None)
    if previous_data!=payload_data:raise RequestError('Ese identificador ya se usó con otra comanda',409)
    return json.loads(previous['result'])
   table=data['table'];items=data['items']
   if current_app.config.get('ERP_SIMULATION') and not c.execute('SELECT 1 FROM erp_tables WHERE table_no=? AND active=1',(table,)).fetchone():
    raise RequestError('Mesa no disponible: no existe o está retirada',409)
   if 'session_id' not in data:raise RequestError('Falta la visita esperada de la mesa')
   session=c.execute('SELECT id FROM table_sessions WHERE table_no=? AND closed IS NULL',(table,)).fetchone()
   current=session['id'] if session else None
   if 'table_version' not in data:raise RequestError('Falta la versión de la mesa')
   generation=c.execute('SELECT generation FROM table_epochs WHERE table_no=?',(table,)).fetchone()[0]
   if current!=data['session_id'] or generation!=data['table_version']:
    error=RequestError('La visita de esta mesa ha cambiado. Revisa la mesa antes de reenviar.',409);error.code='session_conflict';raise error
   if current is None:
    current=c.execute('INSERT INTO table_sessions(table_no,opened) VALUES(?,?)',(table,time.time())).lastrowid
    c.execute('UPDATE table_epochs SET generation=generation+1 WHERE table_no=?',(table,))
   command_id=c.execute('INSERT INTO command_headers(table_no,created,request_id,session_id) VALUES(?,?,?,?)',(table,time.time(),request_id,current)).lastrowid
   selected=[];stations={entry[1]:entry[2] for entry in request_catalog(c)}
   for item in items:
    name=item['name'];qty=item['qty']
    if name not in stations:raise RequestError('Producto retirado de la carta',409)
    station=stations[name]
    note=(item.get('note') or '').strip()
    extras=item.get('supplements',[])
    if extras:
     names=[]
     for extra_id in extras:
      extra=c.execute('SELECT name FROM erp_supplements WHERE id=? AND active=1',(extra_id,)).fetchone()
      if not extra:raise RequestError('Suplemento desconocido',400)
      names.append(extra['name'])
     note=' · '.join(filter(None,[note,', '.join(names)]))
     if len(note)>120:raise RequestError('Observación y suplementos superan 120 caracteres')
    selected.append((name,station,qty,note or None))
   has_m=any(s=='montaditos' for _,s,_,_ in selected)
   batch=None
   if has_m:
    c.execute('INSERT INTO batches(table_no,created,manual_pause,command_id,session_id) VALUES(?,?,?,?,?)',(table,time.time(),int(bool(data.get('pause',False))),command_id,current))
    batch=c.execute('SELECT last_insert_rowid()').fetchone()[0]
   order_ids=[]
   for name,station,qty,note in selected:
    c.execute('INSERT INTO orders(table_no,product,station,qty,created,batch,command_id,note) VALUES(?,?,?,?,?,?,?,?)',(table,name,station,qty,time.time(),batch or 0,command_id,note))
    order_ids.append(c.execute('SELECT last_insert_rowid()').fetchone()[0])
   if current_app.config.get('ERP_SIMULATION'):
    from erp import add_charges
    add_charges(c,current,order_ids,items)
    from erp_menu import assign_destinations
    from erp_printq import enqueue_chits
    assign_destinations(c,command_id)
    enqueue_chits(c,command_id,table,selected)
   event(c,'order',{'table':table,'items':selected,'batch':batch,'command_id':command_id,'session_id':current,'order_ids':order_ids})
   result={'ok':True,'request_id':request_id,'order_ids':order_ids,'batch':batch,'command_id':command_id}
   c.execute('INSERT INTO requests(request_id,payload,result,actor_id) VALUES(?,?,?,?)',(request_id,payload,json.dumps(result),g.actor['id']))
  elif path=='/api/pick':
   oid=int(data['id']);o=c.execute('SELECT * FROM orders WHERE id=? AND picked IS NULL AND cancelled IS NULL',(oid,)).fetchone()
   if not o:raise ValueError('Pedido inexistente o ya retirado')
   ensure_open(c,o['command_id'])
   if o['version']!=data['version']:raise RequestError('La linea ha cambiado en otra pantalla. Actualiza antes de continuar.',409)
   security.check_station(o['station'])
   if o['station']=='montaditos':
    b=c.execute('SELECT * FROM batches WHERE id=?',(o['batch'],)).fetchone()
    if not b or not b['activated'] or b['manual_pause']:raise ValueError('Montaditos todavía en espera o pausados')
    c.execute('UPDATE orders SET picked=? WHERE id=?',(time.time(),oid))
    remaining=c.execute("SELECT 1 FROM orders WHERE batch=? AND station='montaditos' AND picked IS NULL AND cancelled IS NULL LIMIT 1",(o['batch'],)).fetchone()
    if not remaining:c.execute('UPDATE batches SET picked=? WHERE id=?',(time.time(),o['batch']))
   elif o['station']=='barra':
    c.execute('UPDATE orders SET picked=? WHERE id=?',(time.time(),oid))
   else:
    c.execute('UPDATE orders SET picked=? WHERE id=?',(time.time(),oid))
    session_id=ensure_open(c,o['command_id'])
    c.execute('UPDATE batches SET activation_blocked=0 WHERE session_id=?',(session_id,))
   c.execute('UPDATE orders SET version=version+1,picked_by=?,picked_device=? WHERE id=?',(g.actor['id'],g.actor['device'],oid))
   result={'ok':True,'id':oid,'version':o['version']+1}
   event(c,'pick',{'id':oid,'table':o['table_no'],'version':o['version']+1})
  elif path in ('/api/pick-ticket','/api/undo-ticket'):
   undo=path=='/api/undo-ticket';now=time.time();wanted={l['id']:l['version'] for l in data['lines']}
   rows=c.execute("SELECT * FROM orders WHERE command_id=? AND station='barra' AND cancelled IS NULL AND picked IS %s NULL ORDER BY id"%('NOT' if undo else ''),(data['command_id'],)).fetchall()
   if data.get('destination'):rows=[r for r in rows if (r['destination'] or 'bebidas')==data['destination']]  # tablet de bebidas o de tapas
   if undo:rows=[r for r in rows if r['id'] in wanted]
   if not rows or {r['id'] for r in rows}!=set(wanted) or any(r['version']!=wanted[r['id']] for r in rows):
    raise RequestError('El ticket ha cambiado en otra pantalla. Actualiza antes de continuar.',409)
   ensure_open(c,data['command_id']);security.check_station('barra')
   if undo:
    if any(now-r['picked']>120 for r in rows):raise RequestError('Han pasado los 120 segundos para deshacer',409)
    if g.actor['role']!='admin' and any(r['picked_by']!=g.actor['id'] or r['picked_device']!=g.actor['device'] for r in rows):raise RequestError('Solo puedes deshacer una recogida propia de este dispositivo',403)
   for r in rows:
    if undo:c.execute('UPDATE orders SET picked=NULL,version=version+1,picked_by=NULL,picked_device=NULL WHERE id=?',(r['id'],))
    else:c.execute('UPDATE orders SET picked=?,version=version+1,picked_by=?,picked_device=? WHERE id=?',(now,g.actor['id'],g.actor['device'],r['id']))
    event(c,'undo' if undo else 'pick',{'id':r['id'],'table':r['table_no'],'version':r['version']+1,'ticket':True})
   result={'ok':True,'command_id':data['command_id'],'lines':[{'id':r['id'],'version':r['version']+1} for r in rows]}
  elif path=='/api/pause':
   bid=int(data['batch']);b=c.execute('SELECT * FROM batches WHERE id=? AND picked IS NULL AND finished_at IS NULL',(bid,)).fetchone()
   if not b:raise ValueError('Comanda no encontrada')
   ensure_open(c,b['command_id'])
   c.execute('UPDATE batches SET manual_pause=? WHERE id=?',(int(bool(data['pause'])),bid))
   event(c,'pause',{'batch':bid,'pause':bool(data['pause'])})
  elif path=='/api/activate':
   bid=int(data['batch']);b=c.execute('SELECT * FROM batches WHERE id=? AND picked IS NULL AND finished_at IS NULL',(bid,)).fetchone()
   if not b:raise ValueError('Comanda no encontrada')
   ensure_open(c,b['command_id'])
   c.execute('UPDATE batches SET activated=1,manual_pause=0,activation_blocked=0 WHERE id=?',(bid,))
   event(c,'activate_manual',{'batch':bid})
  elif path=='/api/undo':
   oid=int(data['id']);o=c.execute('SELECT * FROM orders WHERE id=? AND picked IS NOT NULL AND cancelled IS NULL',(oid,)).fetchone()
   if not o:raise RequestError('La recogida ya ha cambiado. Actualiza la pantalla.',409)
   ensure_open(c,o['command_id'])
   if o['version']!=data['version']:raise RequestError('La linea ha cambiado en otra pantalla. Actualiza antes de continuar.',409)
   security.check_station(o['station'])
   if time.time()-o['picked']>120:raise RequestError('Han pasado los 120 segundos para deshacer',409)
   if g.actor['role']!='admin' and (o['picked_by']!=g.actor['id'] or o['picked_device']!=g.actor['device']):raise RequestError('Solo puedes deshacer una recogida propia de este dispositivo',403)
   if o['station']=='montaditos':
    c.execute('UPDATE orders SET picked=NULL WHERE id=?',(oid,))
    c.execute('UPDATE batches SET picked=NULL,finished_at=NULL WHERE id=?',(o['batch'],))
   else:c.execute('UPDATE orders SET picked=NULL WHERE id=?',(oid,))
   c.execute('UPDATE orders SET version=version+1,picked_by=NULL,picked_device=NULL WHERE id=?',(oid,))
   result={'ok':True,'id':oid,'version':o['version']+1}
   event(c,'undo',{'id':oid,'version':o['version']+1})
  elif path=='/api/cancel':
   o=c.execute('SELECT * FROM orders WHERE id=?',(data['id'],)).fetchone()
   if not o or o['cancelled'] is not None or o['picked'] is not None or o['version']!=data['version']:raise RequestError('La linea ya ha cambiado. Revisa antes de anular.',409)
   session_id=ensure_open(c,o['command_id'])
   if current_app.config.get('ERP_SIMULATION'):
    from erp import cancel_pending_charge
    cancel_pending_charge(c,o['id'],g.actor['id'])
   cancel_operational_line(c,o,data['reason'],data.get('explanation','').strip())
   result={'ok':True,'id':o['id'],'version':o['version']+1}
  elif path=='/api/close-table':
   session=c.execute('SELECT * FROM table_sessions WHERE id=? AND table_no=?',(data['session_id'],data['table'])).fetchone()
   if not session or session['closed'] is not None:raise RequestError('La visita ya no está abierta',409)
   if current_app.config.get('ERP_SIMULATION'):
    from erp import debt_block
    blocked=debt_block(c,session['id'])
    if blocked:
     error=RequestError(blocked,409);error.code='debt_pending';raise error
   if c.execute('SELECT 1 FROM orders o JOIN command_headers h ON h.id=o.command_id WHERE h.session_id=? AND o.picked IS NULL AND o.cancelled IS NULL LIMIT 1',(session['id'],)).fetchone():raise RequestError('No se puede cerrar: quedan productos pendientes',409)
   c.execute('UPDATE table_sessions SET closed=? WHERE id=?',(time.time(),session['id']))
   c.execute('UPDATE table_epochs SET generation=generation+1 WHERE table_no=?',(data['table'],))
   event(c,'close_table',{'table':data['table'],'session_id':session['id']})
  elif path=='/api/reset':
   raise RequestError('Reset retirado: el historial no se borra por HTTP',410)
  else:raise RequestError('Ruta desconocida',404)
  reconcile(c)
  c.execute("UPDATE app_meta SET value=CAST(value AS INTEGER)+1 WHERE key='revision'")
  result=result if path in ('/api/order','/api/pick','/api/undo','/api/cancel','/api/pick-ticket','/api/undo-ticket') else {'ok':True}
  c.execute('INSERT INTO action_receipts VALUES(?,?,?,?,?)',(g.actor['id'],g.request_id,path,payload_all,json.dumps(result)))
 return result

def create_app():
 app=Flask(__name__,static_folder=None)
 app.config['MAX_CONTENT_LENGTH']=100000
 app.config['COOKIE_SECURE']=True
 app.config['LOCAL_DEMO_TOKEN_HASH']=None
 app.config['ERP_SIMULATION']=False
 from erp import blueprint as erp_blueprint
 app.register_blueprint(erp_blueprint)
 from werkzeug.security import generate_password_hash
 app.config['DUMMY_PASSWORD_HASH']=generate_password_hash(uuid.uuid4().hex)
 @app.before_request
 def protect():
  if app.config['LOCAL_DEMO_TOKEN_HASH'] or app.config['ERP_SIMULATION']:security.require_local_demo_request()
  if request.path.startswith('/api/'):
   origin=request.headers.get('Origin')
   if origin and origin!=request.host_url.rstrip('/') :raise RequestError('Origen no permitido',403)
   if request.method=='POST' and request.mimetype!='application/json':raise RequestError('Se requiere application/json',415)
   if request.path!='/api/login':
    security.authenticate()
    if request.method=='POST':security.check_csrf()
 @app.post('/api/login')
 def login():
  data=json.loads(request.get_data().decode('utf-8'),parse_constant=reject_constant)
  if not isinstance(data,dict):raise RequestError('Se requiere un objeto JSON')
  token,identity=security.login(data)
  response=jsonify(identity)
  response.set_cookie(security.COOKIE,token,httponly=True,secure=app.config['COOKIE_SECURE'],samesite='Strict',max_age=8*3600)
  return response
 @app.get('/api/me')
 def me():return jsonify({**{k:g.actor[k] for k in ('username','role','can_cancel','csrf')},'demo':bool(app.config['LOCAL_DEMO_TOKEN_HASH'])})
 @app.post('/api/logout')
 def logout():
  if app.config['LOCAL_DEMO_TOKEN_HASH']:raise RequestError('DEMO local: salir cerrando el servidor',409)
  with LOCK,conn() as c:c.execute('DELETE FROM auth_sessions WHERE token_hash=?',(g.actor['token_hash'],))
  response=jsonify(ok=True);response.delete_cookie(security.COOKIE);return response
 @app.after_request
 def headers(response):
  response.headers['Cache-Control']='no-store'
  response.headers['X-Content-Type-Options']='nosniff'
  response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"
  return response
 @app.errorhandler(Exception)
 def errors(error):
  if isinstance(error,RequestError):return jsonify(error=str(error),code=getattr(error,'code',None)),error.status
  if isinstance(error,RecursionError):return jsonify(error='JSON demasiado anidado'),400
  if isinstance(error,(ValueError,KeyError,TypeError)):return jsonify(error=str(error) or 'Datos no válidos'),400
  if isinstance(error,HTTPException):return jsonify(error=error.description),error.code
  app.logger.exception('Error interno')
  return jsonify(error='Error interno del servidor'),500
 @app.route('/')
 @app.route('/index.html')
 def index():
  root=os.path.realpath(ROOT);filename=os.path.join(root,'index.html')
  if os.path.normcase(os.path.realpath(filename))!=os.path.normcase(filename):raise RequestError('Archivo no publicado',404)
  return send_file(filename,mimetype='text/html',conditional=False)
 @app.get('/erp')
 @app.get('/erp/<asset>')
 def erp_frontend(asset='index.html'):
  if not app.config['ERP_SIMULATION']:raise RequestError('ERP no disponible',404)
  types={'index.html':'text/html','erp.css':'text/css','erp.js':'text/javascript','erp_menu.js':'text/javascript','erp_floor.js':'text/javascript','erp_ops.js':'text/javascript','erp_ops.css':'text/css'}
  if asset not in types:raise RequestError('Archivo no publicado',404)
  filename=os.path.join(ROOT,'erp_ui',asset)
  return send_file(filename,mimetype=types[asset],conditional=False)
 @app.get('/pda')
 def pda_frontend():
  # Comandero nuevo (estilo comandero digital). La PDA clásica sigue en /?view=pda.
  if not app.config['ERP_SIMULATION']:raise RequestError('Comandero no disponible',404)
  return send_file(os.path.join(ROOT,'pos_ui','pda.html'),mimetype='text/html',conditional=False)
 @app.get('/pos/<asset>')
 def pos_assets(asset):
  if not app.config['ERP_SIMULATION']:raise RequestError('No disponible',404)
  types={'core.js':'text/javascript','pda.js':'text/javascript','pda.css':'text/css','takeaway.js':'text/javascript','alerts.js':'text/javascript'}
  if asset not in types:raise RequestError('Archivo no publicado',404)
  return send_file(os.path.join(ROOT,'pos_ui',asset),mimetype=types[asset],conditional=False)
 @app.get('/kds/<destination>')
 def kds_frontend(destination):
  # Tablets de barra: una por destino. Mismo servidor y mismo estado que el resto.
  if not app.config['ERP_SIMULATION']:raise RequestError('KDS de barra por destino no disponible',404)
  if destination not in ('bebidas','tapas'):raise RequestError('Destino desconocido',404)
  return send_file(os.path.join(ROOT,'kds_ui','index.html'),mimetype='text/html',conditional=False)
 @app.get('/kds/assets/<asset>')
 def kds_assets(asset):
  if not app.config['ERP_SIMULATION']:raise RequestError('No disponible',404)
  types={'kds.css':'text/css','kds.js':'text/javascript'}
  if asset not in types:raise RequestError('Archivo no publicado',404)
  return send_file(os.path.join(ROOT,'kds_ui',asset),mimetype=types[asset],conditional=False)
 @app.get('/tpv')
 @app.get('/tpv/<asset>')
 def tpv_frontend(asset='index.html'):
  if not app.config['ERP_SIMULATION']:raise RequestError('TPV no disponible',404)
  types={'index.html':'text/html','tpv.css':'text/css','tpv.js':'text/javascript'}
  if asset not in types:raise RequestError('Archivo no publicado',404)
  return send_file(os.path.join(ROOT,'tpv_ui',asset),mimetype=types[asset],conditional=False)
 @app.get('/api/state')
 def get_state():return jsonify(state())
 @app.get('/api/history')
 def history():
  if g.actor['role'] not in ('admin','waiter'):raise RequestError('Sin permiso de historial',403)
  try:
   table=int(request.args.get('table','0'));after=int(request.args.get('after','0'))
  except ValueError:raise RequestError('Mesa o cursor invalido')
  integer(table,'Mesa',1,max_table());integer(after,'Cursor',0)
  with conn() as c:
   rows=[dict(r) for r in c.execute('SELECT o.*,h.session_id,u.username AS cancelled_by_name FROM orders o JOIN command_headers h ON h.id=o.command_id LEFT JOIN users u ON u.id=o.cancelled_by WHERE o.table_no=? AND o.id>? ORDER BY o.id LIMIT 200',(table,after))]
  return jsonify(orders=rows,next_after=rows[-1]['id'] if rows else after)
 @app.get('/api/bar-history')
 def bar_history():
  if g.actor['role'] not in ('admin','barra'):raise RequestError('Sin permiso de historial de barra',403)
  try:before=int(request.args.get('before','0'))
  except ValueError:raise RequestError('Cursor invalido')
  integer(before,'Cursor',0)
  with conn() as c:
   commands=[r['command_id'] for r in c.execute("SELECT DISTINCT command_id FROM orders WHERE station='barra' AND (picked IS NOT NULL OR cancelled IS NOT NULL) AND (?=0 OR command_id<?) ORDER BY command_id DESC LIMIT 41",(before,before))]
   page=commands[:40]
   rows=[dict(r) for r in c.execute("SELECT o.*,h.session_id FROM orders o JOIN command_headers h ON h.id=o.command_id WHERE o.station='barra' AND o.command_id IN (%s) ORDER BY o.command_id,o.id" % ','.join('?' for _ in page),page)] if page else []
  return jsonify(orders=rows,next_before=page[-1] if len(commands)>40 else None)
 @app.get('/api/undo-candidate')
 def undo_candidate():
  security.authorize('undo')
  with conn() as c:
   row=c.execute('SELECT o.id,o.version,o.station,o.command_id,o.picked,h.session_id FROM orders o JOIN command_headers h ON h.id=o.command_id JOIN table_sessions s ON s.id=h.session_id WHERE o.picked>? AND o.picked_by=? AND o.picked_device=? AND s.closed IS NULL ORDER BY o.picked DESC LIMIT 1',(time.time()-120,g.actor['id'],g.actor['device'])).fetchone()
   if not row:return jsonify(candidate=None)
   candidate=dict(row)
   if row['station']=='barra':
    candidate['lines']=[dict(x) for x in c.execute("SELECT o.id,o.version FROM orders o WHERE o.command_id=? AND o.station='barra' AND o.picked=? AND o.picked_by=? AND o.picked_device=? ORDER BY o.id",(row['command_id'],row['picked'],g.actor['id'],g.actor['device']))]
  return jsonify(candidate=candidate)
 @app.get('/api/audit')
 def audit():
  if g.actor['role']!='admin':raise RequestError('Solo administracion',403)
  try:after=int(request.args.get('after','0'))
  except ValueError:raise RequestError('Cursor invalido')
  integer(after,'Cursor',0)
  with conn() as c:rows=[dict(r) for r in c.execute('SELECT * FROM events WHERE id>? ORDER BY id LIMIT 200',(after,))]
  return jsonify(events=rows,next_after=rows[-1]['id'] if rows else after)
 @app.post('/api/takeaway-ack')
 def takeaway_ack():
  # Acuse del aviso de «pedido para llevar activado», por puesto: lo silencia en todos los dispositivos de ese puesto.
  if not app.config['ERP_SIMULATION']:raise RequestError('No disponible',404)
  data=request.get_json(silent=True)
  if not isinstance(data,dict) or set(data)!={'takeaway','scope'}:raise RequestError('Acuse inválido')
  integer(data['takeaway'],'Pedido',1)
  allowed={'admin':{'front','cocina','montaditos','barra'},'waiter':{'front'},'cocina':{'cocina'},'montaditos':{'montaditos'},'barra':{'barra'}}.get(g.actor['role'],set())
  if data['scope'] not in allowed:raise RequestError('Sin permiso para este puesto',403)
  with LOCK,conn() as c:
   c.execute('BEGIN IMMEDIATE')
   if not c.execute('SELECT 1 FROM erp_takeaways WHERE id=?',(data['takeaway'],)).fetchone():raise RequestError('Pedido no encontrado',404)
   if c.execute('INSERT OR IGNORE INTO erp_takeaway_acks VALUES(?,?,?,?)',(data['takeaway'],data['scope'],time.time(),g.actor['id'])).rowcount:
    c.execute("UPDATE app_meta SET value=CAST(value AS INTEGER)+1 WHERE key='revision'")
  return jsonify(ok=True)
 @app.post('/api/<operation>')
 def post_action(operation):
  security.authorize(operation)
  if request.headers.get('Transfer-Encoding'):raise RequestError('Transfer-Encoding no admitido')
  if request.content_length is None:raise RequestError('Falta Content-Length',411)
  body=request.get_data()
  data=validate(request.path,json.loads(body.decode('utf-8'),parse_constant=reject_constant))
  g.request_id=data['request_id'] if operation=='order' else request.headers.get('X-Request-ID')
  if not isinstance(g.request_id,str) or not re.fullmatch(r'[A-Za-z0-9_-]{16,100}',g.request_id):raise RequestError('Falta identificador de accion valido')
  result=action(request.path,data)
  if operation=='order' and app.config['ERP_SIMULATION']:
   from erp_menu import dispatch
   dispatch()  # comandas impresas, después del commit
  return jsonify(result)
 return app

if __name__=='__main__':
 from transport import HTTPServer
 httpd=HTTPServer(create_app(),host='127.0.0.1',port=8765)
 try:
  init()
  print('El Guiti: http://127.0.0.1:8765',flush=True)
  httpd.serve_forever()
 finally:httpd.server_close()
