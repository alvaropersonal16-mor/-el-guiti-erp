"""Cola de impresión persistente (simulación ERP).

Estados de un trabajo:
  pending    en cola, aún no enviado.
  sending    reclamado por un único proceso; se está enviando.
  printed    la impresora aceptó todo el ticket.
  error      NO se pudo abrir la conexión: nada salió. Reintento seguro, automático con espera.
  failed     agotados los reintentos automáticos. Requiere decisión de una persona.
  uncertain  la conexión se abrió y el envío se cortó (o el servidor cayó enviando): quizá se imprimió.
             NUNCA se reenvía solo: una persona mira el papel y resuelve («impreso» / «no impreso»)
             o reimprime asumiendo el posible duplicado, con motivo y auditoría.
  cancelled  sustituido por una reimpresión o resuelto sin imprimir.

Duplicados: cada ticket de comanda tiene una clave única (comanda + impresora + estación); repetir una
comanda con el mismo request_id no genera otro ticket.
Persistencia: la cola vive en SQLite. Tras un reinicio, `recover()` marca como inciertos los envíos
interrumpidos y el ciclo reintenta los errores seguros.
"""
import time

from flask import g, jsonify, request

import printing
from erp import blueprint
from erp_menu import write, text, print_folder, job_status

MAX_AUTO_ATTEMPTS = 5
SENDING_TIMEOUT = 60
BACKOFF = (5, 15, 45, 120, 300)


def migrate_v19(db):
    if any(r[1] == 'destinations' for r in db.execute('PRAGMA table_info(erp_printers)')):   # ya aplicada (p. ej. base reabierta con la versión retrocedida a mano)
        db.execute("UPDATE erp_meta SET value='19' WHERE key='version'")
        return
    db.execute("ALTER TABLE erp_printers ADD COLUMN destinations TEXT NOT NULL DEFAULT ''")
    db.execute("ALTER TABLE erp_printers ADD COLUMN simulate TEXT NOT NULL DEFAULT 'ok'")
    db.execute('''CREATE TABLE erp_print_jobs_new (
        id INTEGER PRIMARY KEY, printer_id INTEGER NOT NULL REFERENCES erp_printers(id),
        kind TEXT NOT NULL CHECK(kind IN ('bill','chit','notice')), title TEXT NOT NULL, content TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','sending','printed','error','failed','uncertain','cancelled')),
        attempts INTEGER NOT NULL DEFAULT 0, error TEXT, created REAL NOT NULL, printed_at REAL,
        actor_id INTEGER REFERENCES users(id), dedupe_key TEXT UNIQUE, command_id INTEGER, reprint_of INTEGER,
        next_attempt REAL, sending_since REAL, resolution TEXT, resolved_by INTEGER REFERENCES users(id))''')
    db.execute('''INSERT INTO erp_print_jobs_new(id,printer_id,kind,title,content,status,attempts,error,created,printed_at,actor_id)
                  SELECT id,printer_id,kind,title,content,status,attempts,error,created,printed_at,actor_id FROM erp_print_jobs''')
    db.execute('DROP TABLE erp_print_jobs')
    db.execute('ALTER TABLE erp_print_jobs_new RENAME TO erp_print_jobs')
    db.execute('CREATE INDEX erp_print_jobs_status ON erp_print_jobs(status)')
    # Las dos impresoras de barra se preparan INACTIVAS y virtuales: se activan y se cambian a red
    # (IP real) cuando se instalen. No se conecta ninguna impresora real.
    db.execute("INSERT INTO erp_printers(name,kind,width,stations,destinations,active) VALUES('Barra 1 · Bebidas (virtual)','virtual',48,'barra','bebidas',0)")
    db.execute("INSERT INTO erp_printers(name,kind,width,stations,destinations,active) VALUES('Barra 2 · Tapas (virtual)','virtual',48,'barra','tapas',0)")
    db.execute("UPDATE erp_meta SET value='19' WHERE key='version'")


def add_job(db, printer, kind, title, content, *, dedupe=None, command_id=None, reprint_of=None):
    """Alta idempotente: con `dedupe` repetido devuelve el trabajo existente."""
    actor = g.actor['id'] if hasattr(g, 'actor') else None
    cursor = db.execute('''INSERT OR IGNORE INTO erp_print_jobs(printer_id,kind,title,content,created,actor_id,dedupe_key,command_id,reprint_of)
                           VALUES(?,?,?,?,?,?,?,?,?)''', (printer['id'], kind, title, content, time.time(), actor, dedupe, command_id, reprint_of))
    if cursor.rowcount:
        return cursor.lastrowid
    return db.execute('SELECT id FROM erp_print_jobs WHERE dedupe_key=?', (dedupe,)).fetchone()['id']


def enqueue_chits(db, command_id, table, selected=None, takeaway=None):
    """Tickets de preparación de una comanda, dentro de su transacción. `table` es el número o la etiqueta.

    Cada impresora recibe las líneas de sus estaciones y, si es de barra, solo de sus destinos."""
    label, zone = str(table), None
    if isinstance(table, int):
        row = db.execute('SELECT label,zone FROM erp_tables WHERE table_no=?', (table,)).fetchone()
        label, zone = (row['label'], row['zone']) if row else (str(table), None)
    lines = db.execute('SELECT product,qty,note,station,destination FROM orders WHERE command_id=? AND cancelled IS NULL ORDER BY id', (command_id,)).fetchall()
    for printer in db.execute("SELECT * FROM erp_printers WHERE active=1 AND stations<>'' ORDER BY id").fetchall():
        wanted = [d for d in printer['destinations'].split(',') if d]
        for station in printer['stations'].split(','):
            items = [{'name': l['product'], 'qty': l['qty'], 'note': l['note']} for l in lines
                     if l['station'] == station and (station != 'barra' or not wanted or (l['destination'] or 'bebidas') in wanted)]
            if not items:
                continue
            destination = ','.join(wanted) if station == 'barra' and wanted else None
            content = printing.command_text({'station': station, 'destination': destination, 'table': label, 'zone': zone, 'command_id': command_id,
                                             'items': items, 'now': time.time(), 'takeaway': takeaway}, printer['width'])
            title = f'Comanda {command_id} · {station} · ' + (f'LLEVAR {label}' if takeaway else f'mesa {label}')
            add_job(db, printer, 'chit', title, content, dedupe=f'chit:{command_id}:{printer["id"]}:{station}', command_id=command_id)


def enqueue_notice(db, takeaway, headline):
    for printer in db.execute("SELECT * FROM erp_printers WHERE active=1 AND stations<>'' ORDER BY id").fetchall():
        content = printing.notice_text({'headline': headline, 'customer_name': takeaway['customer_name'], 'code': takeaway['code'], 'now': time.time()}, printer['width'])
        add_job(db, printer, 'notice', f'{headline} · {takeaway["code"]}', content, dedupe=f'notice:{takeaway["id"]}:{headline}:{printer["id"]}')


# ---------------------------------------------------------------- envío
def recover(now=None):
    """Envíos que quedaron a medias (corte, reinicio): inciertos, nunca reenviados solos."""
    from server import conn, LOCK
    now = time.time() if now is None else now
    with LOCK, conn() as db:
        db.execute('BEGIN IMMEDIATE')
        n = db.execute("""UPDATE erp_print_jobs SET status='uncertain',error='Envío interrumpido: comprueba si salió el ticket'
                          WHERE status='sending' AND sending_since<=?""", (now - SENDING_TIMEOUT,)).rowcount
        if n:
            db.execute("UPDATE app_meta SET value=CAST(value AS INTEGER)+1 WHERE key='revision'")
    return n


def dispatch(include_retries=False, now=None):
    """Envía los trabajos pendientes (y, en el ciclo automático, los errores seguros vencidos)."""
    from server import conn, LOCK
    now = time.time() if now is None else now
    sent = 0
    while True:
        with LOCK, conn() as db:
            db.execute('BEGIN IMMEDIATE')
            condition = "j.status='pending'"
            params = ()
            if include_retries:
                condition = "(j.status='pending' OR (j.status='error' AND j.attempts<? AND COALESCE(j.next_attempt,0)<=?))"
                params = (MAX_AUTO_ATTEMPTS, now)
            job = db.execute(f'''SELECT j.*,p.kind AS printer_kind,p.host,p.port,p.simulate FROM erp_print_jobs j JOIN erp_printers p ON p.id=j.printer_id
                                 WHERE {condition} AND p.active=1 ORDER BY j.id LIMIT 1''', params).fetchone()
            if job is None:
                return sent
            db.execute("UPDATE erp_print_jobs SET status='sending',attempts=attempts+1,sending_since=? WHERE id=?", (time.time(), job['id']))
        status, error = 'printed', None
        try:
            printing.deliver({'kind': job['printer_kind'], 'host': job['host'], 'port': job['port'], 'simulate': job['simulate']},
                             job['id'], job['content'], print_folder())
        except printing.Uncertain as exc:
            status, error = 'uncertain', 'Se perdió la conexión al enviar: puede que el ticket haya salido (%s)' % exc.__class__.__name__
        except (OSError, ValueError) as exc:
            status, error = 'error', 'La impresora no responde: %s' % exc.__class__.__name__
        with LOCK, conn() as db:
            attempts = job['attempts'] + 1
            if status == 'error' and attempts >= MAX_AUTO_ATTEMPTS and include_retries:
                status = 'failed'
            next_attempt = time.time() + BACKOFF[min(attempts - 1, len(BACKOFF) - 1)] if status == 'error' else None
            db.execute('UPDATE erp_print_jobs SET status=?,error=?,printed_at=?,next_attempt=?,sending_since=NULL WHERE id=?',
                       (status, error, time.time() if status == 'printed' else None, next_attempt, job['id']))
            db.execute("UPDATE app_meta SET value=CAST(value AS INTEGER)+1 WHERE key='revision'")
        sent += 1


def cycle(now=None):
    recover(now)
    return dispatch(include_retries=True, now=now)


# ---------------------------------------------------------------- consulta y decisión humana
@blueprint.get('/print/queue')
def queue():
    from server import conn
    with conn() as db:
        counts = {r['status']: r['n'] for r in db.execute('SELECT status,COUNT(*) n FROM erp_print_jobs GROUP BY status')}
        jobs = [dict(r) for r in db.execute('''SELECT j.id,p.name AS printer,j.kind,j.title,j.status,j.attempts,j.error,j.created,j.printed_at,j.next_attempt,j.reprint_of,j.resolution
                                              FROM erp_print_jobs j JOIN erp_printers p ON p.id=j.printer_id ORDER BY j.id DESC LIMIT 60''')]
    return jsonify(counts=counts, jobs=jobs, attention=counts.get('uncertain', 0) + counts.get('failed', 0) + counts.get('error', 0))


@blueprint.post('/print/jobs/<int:job_id>/resolve')
def resolve(job_id):
    """Resuelve un trabajo incierto o fallido SIN reenviar: lo que dice el papel."""
    from server import RequestError, event

    def build(db, data):
        if set(data) != {'outcome', 'reason'} or data['outcome'] not in ('printed', 'not_printed'):
            raise RequestError('Indica el resultado (printed / not_printed) y el motivo')
        reason = text(data['reason'], 'Motivo', 200)
        job = db.execute('SELECT * FROM erp_print_jobs WHERE id=?', (job_id,)).fetchone()
        if not job:
            raise RequestError('Trabajo no encontrado', 404)
        if job['status'] not in ('uncertain', 'failed', 'error'):
            raise RequestError('Solo se resuelven trabajos inciertos o con error', 409)
        status = 'printed' if data['outcome'] == 'printed' else 'failed'
        db.execute('UPDATE erp_print_jobs SET status=?,resolution=?,resolved_by=?,error=?,printed_at=? WHERE id=?',
                   (status, f'{data["outcome"]}: {reason}', g.actor['id'], None if status == 'printed' else job['error'],
                    time.time() if status == 'printed' else None, job_id))
        event(db, 'print_resolved', {'job_id': job_id, 'outcome': data['outcome'], 'reason': reason})
        return {'ok': True, 'status': status}
    return jsonify(write(build, manager=False))


@blueprint.post('/print/jobs/<int:job_id>/reprint')
def reprint(job_id):
    """Reimpresión controlada: motivo obligatorio y auditoría. Un ticket ya impreso o incierto
    puede salir duplicado, así que lo confirma una persona (y un encargado si ya estaba impreso)."""
    from server import RequestError, event
    from erp import require_manager

    def build(db, data):
        if set(data) - {'reason', 'confirm_duplicate', 'printer_id'} or 'reason' not in data:
            raise RequestError('Indica el motivo de la reimpresión')
        reason = text(data['reason'], 'Motivo', 200)
        job = db.execute('SELECT * FROM erp_print_jobs WHERE id=?', (job_id,)).fetchone()
        if not job:
            raise RequestError('Trabajo no encontrado', 404)
        if job['status'] in ('pending', 'sending'):
            raise RequestError('El trabajo sigue en cola o enviándose', 409)
        if job['status'] in ('uncertain', 'printed') and data.get('confirm_duplicate') is not True:
            raise RequestError('Puede salir duplicado: confirma que lo has comprobado (confirm_duplicate)', 409)
        if job['status'] == 'printed':
            require_manager(db)
        printer = db.execute('SELECT * FROM erp_printers WHERE id=? AND active=1', (data.get('printer_id', job['printer_id']),)).fetchone()
        if not printer:
            raise RequestError('Impresora no disponible', 409)
        new_id = add_job(db, printer, job['kind'], job['title'] + ' (reimpresión)', job['content'], reprint_of=job_id, command_id=job['command_id'])
        if job['status'] != 'printed':
            db.execute("UPDATE erp_print_jobs SET status='cancelled',resolution=? WHERE id=?", (f'sustituido por #{new_id}: {reason}', job_id))
        event(db, 'print_reprint', {'job_id': job_id, 'new_job_id': new_id, 'reason': reason, 'was': job['status']})
        return {'ok': True, 'job_id': new_id}
    result = write(build, manager=False)
    dispatch()
    return jsonify({**result, **job_status(result['job_id'])})
