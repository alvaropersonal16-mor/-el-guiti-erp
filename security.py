"""Identidad y autorización en servidor; ninguna credencial predefinida."""
import hashlib
import ipaddress
import re
import secrets
import time
from urllib.parse import urlsplit

from flask import g, request, current_app
from werkzeug.security import generate_password_hash, check_password_hash

COOKIE = 'guiti_session'
PERMISSIONS = {
    'order': {'admin', 'waiter'}, 'pause': {'admin', 'waiter'},
    'activate': {'admin', 'waiter'}, 'close-table': {'admin', 'waiter'},
    'pick': {'admin', 'cocina', 'montaditos', 'barra'},
    'undo': {'admin', 'cocina', 'montaditos', 'barra'}, 'reset': {'admin'},
    'pick-ticket': {'admin', 'barra'}, 'undo-ticket': {'admin', 'barra'},
    'cancel': {'admin', 'waiter'},
}


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def prepare_local_demo():
    """Solo el lanzador temporal lo invoca por opción explícita, nunca por HTTP."""
    from server import conn, LOCK
    provision('DEMO', secrets.token_urlsafe(32), 'admin', can_cancel=True)
    token_hash, csrf = digest(secrets.token_urlsafe(32)), secrets.token_urlsafe(32)
    with LOCK, conn() as c:
        user_id = c.execute("SELECT id FROM users WHERE username='DEMO'").fetchone()[0]
        c.execute('INSERT INTO auth_sessions VALUES(?,?,?,?,?)',
                  (token_hash, user_id, 'DEMO-local', csrf, time.time()+8*3600))
    return token_hash


def lan_networks():
    """Redes autorizadas del modo LAN (ERP en el móvil dentro del bar), o None si solo localhost."""
    return current_app.config.get('LAN_NETWORKS')


def require_local_demo_request():
    from server import RequestError
    host = urlsplit(request.host_url).hostname
    networks = lan_networks()
    if networks:
        # Modo LAN: solo clientes de redes privadas autorizadas y un Host que sea una IP literal de esas
        # redes (o un nombre autorizado). Evita exposición a Internet y ataques de «DNS rebinding».
        try:
            client = ipaddress.ip_address(request.remote_addr or '')
        except ValueError:
            raise RequestError('Dirección de cliente no válida', 403)
        if not any(client in net for net in networks):
            raise RequestError('Acceso solo desde la red local autorizada', 403)
        try:
            ok_host = any(ipaddress.ip_address(host) in net for net in networks)
        except ValueError:
            ok_host = host in ('localhost', *current_app.config.get('LAN_HOSTNAMES', ()))
        if not ok_host:
            raise RequestError('Dirección de acceso no autorizada', 403)
    elif request.remote_addr != '127.0.0.1' or host not in ('127.0.0.1', 'localhost'):
        raise RequestError('DEMO solo está disponible en localhost', 403)
    if request.headers.get('Sec-Fetch-Site') == 'cross-site':
        raise RequestError('DEMO no admite acceso desde otra web', 403)
    if any(h.lower() == 'forwarded' or h.lower().startswith('x-forwarded-')
           for h in request.headers.keys()):
        raise RequestError('DEMO no admite proxies', 403)
    origin = request.headers.get('Origin')
    if origin and origin != request.host_url.rstrip('/'):
        raise RequestError('Origen no permitido', 403)


def provision(username, password, role, can_cancel=False):
    from server import conn, LOCK
    if not re.fullmatch(r'[A-Za-z0-9_-]{3,40}', username):
        raise ValueError('Usuario: 3–40 letras ASCII, cifras, guion o guion bajo')
    if role not in ('admin', 'waiter', 'cocina', 'montaditos', 'barra') or len(password) < 12 or len(password) > 128:
        raise ValueError('Rol inválido o contraseña fuera de 12–128 caracteres')
    hashed = generate_password_hash(password)
    with LOCK, conn() as c:
        c.execute('INSERT INTO users(username,password_hash,role,can_cancel) VALUES(?,?,?,?) ON CONFLICT(username) DO UPDATE SET password_hash=excluded.password_hash,role=excluded.role,can_cancel=excluded.can_cancel,enabled=1',
                  (username, hashed, role, int(can_cancel)))
        c.execute('DELETE FROM auth_sessions WHERE user_id=(SELECT id FROM users WHERE username=?)', (username,))


def login(data):
    from server import conn, LOCK, RequestError
    username, password, device = (data.get(k) for k in ('username', 'password', 'device'))
    if not isinstance(username, str) or len(username) > 40 or not isinstance(password, str) or len(password) > 128 or not isinstance(device, str) or not re.fullmatch(r'[A-Za-z0-9_-]{8,100}', device):
        raise RequestError('Credenciales o dispositivo no válidos')
    now = time.time()
    # Clave por IP y nombre: no guardar contraseñas ni tokens en registros.
    key = digest((request.remote_addr or '') + ':' + username)
    with LOCK, conn() as c:
        c.execute('DELETE FROM login_limits WHERE until<=?', (now,))
        limit = c.execute('SELECT * FROM login_limits WHERE key=?', (key,)).fetchone()
        if limit and limit['failures'] >= 5 and limit['until'] > now:
            raise RequestError('Demasiados intentos. Espera 60 segundos.', 429)
        user = c.execute('SELECT * FROM users WHERE username=? AND enabled=1', (username,)).fetchone()
        valid = check_password_hash(user['password_hash'] if user else current_app.config['DUMMY_PASSWORD_HASH'], password)
        if not user or not valid:
            failures = limit['failures'] + 1 if limit and limit['until'] > now else 1
            c.execute('INSERT OR REPLACE INTO login_limits VALUES(?,?,?)', (key, failures, now + 60))
        else:
            c.execute('DELETE FROM login_limits WHERE key=?', (key,))
            c.execute('DELETE FROM auth_sessions WHERE expires<=?', (now,))
            token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
            c.execute('INSERT INTO auth_sessions VALUES(?,?,?,?,?)', (digest(token), user['id'], device, csrf, now + 8*3600))
            return token, {'username': user['username'], 'role': user['role'], 'can_cancel': bool(user['can_cancel']), 'csrf': csrf}
    raise RequestError('Usuario o contraseña incorrectos', 401)


def authenticate():
    from server import conn, RequestError
    demo_token_hash = current_app.config.get('LOCAL_DEMO_TOKEN_HASH')
    if demo_token_hash:
        require_local_demo_request()
    token_hash = demo_token_hash or digest(request.cookies.get(COOKIE, ''))
    with conn() as c:
        user = c.execute('SELECT u.id,u.username,u.role,u.can_cancel,s.device,s.csrf,s.token_hash FROM auth_sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND s.expires>? AND u.enabled=1', (token_hash, time.time())).fetchone()
    if not user:
        raise RequestError('Inicia sesión para continuar', 401)
    g.actor = dict(user)


def authorize(operation):
    from server import RequestError
    if g.actor['role'] not in PERMISSIONS.get(operation, set()):
        raise RequestError('No tienes permiso para esta acción', 403)
    if operation == 'cancel' and g.actor['role'] != 'admin' and not g.actor['can_cancel']:
        raise RequestError('No tienes permiso de anulación', 403)


def check_csrf():
    from server import RequestError
    supplied = request.headers.get('X-CSRF-Token', '')
    if not secrets.compare_digest(supplied, g.actor['csrf']):
        raise RequestError('La sesión necesita actualizarse', 403)


def check_station(station):
    from server import RequestError
    if g.actor['role'] != 'admin' and g.actor['role'] != station:
        raise RequestError('Esta línea pertenece a otra cocina', 403)
