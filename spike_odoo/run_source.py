"""El Guiti original, login obligatorio, SQLite ficticio persistente y loopback."""
import argparse
import json
from pathlib import Path
import secrets
import shutil
import threading
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--lab-root', type=Path, required=True)
    parser.add_argument('--limited-session', action='store_true')
    args = parser.parse_args()
    root = args.lab_root.resolve()
    if root != Path('C:/Users/Usuario/odoo-spike-local').resolve():
        parser.error('Raíz de laboratorio distinta')
    from spike_odoo.session import allowed
    if not allowed(root, args.limited_session, starting=True):
        parser.error('No iniciar bajo los límites normales; no amplía excepciones')
    from run_demo import create_server
    import server
    import security
    path = root / 'config/bridge.json'
    cfg = json.loads(path.read_text()) if path.exists() else {'lab_only': True,
            'username': 'lab_bridge', 'password': secrets.token_urlsafe(24),
            'pda_username': 'lab_pda', 'pda_password': secrets.token_urlsafe(24)}
    for key, value in [('username', 'lab_bridge'), ('password', secrets.token_urlsafe(24)),
                       ('pda_username', 'lab_pda'), ('pda_password', secrets.token_urlsafe(24))]:
        cfg.setdefault(key, value)
    if cfg.get('lab_only') is not True:
        parser.error('No confirmado como laboratorio')
    httpd = create_server(root / 'data/guiti-spike.db', host='127.0.0.1', port=18876)
    instance = server.state()['instance_id']
    if cfg.get('instance_id', instance) != instance:
        httpd.server_close()
        parser.error('No reutilizar credenciales con otra instancia')
    cfg['instance_id'] = instance
    control = root / 'logs/integration-control.txt'
    if not control.exists():
        control.write_text('run')
    # Solo se aprovisionan al crear el laboratorio; reiniciar no revoca sesiones.
    with server.conn() as c:
        names = {r[0] for r in c.execute('SELECT username FROM users')}
    for username, password, role in [(cfg['username'], cfg['password'], 'waiter'),
                                     (cfg['pda_username'], cfg['pda_password'], 'admin')]:
        if username not in names:
            security.provision(username, password, role)
    path.write_text(json.dumps(cfg, indent=2))
    def guard():
        while not httpd._stop.wait(1):
            if not allowed(root, args.limited_session) or control.read_text().strip() == 'stop':
                httpd.shutdown()
    threading.Thread(target=guard, daemon=True).start()
    print('PDA y tres pantallas: http://127.0.0.1:18876 — login obligatorio', flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == '__main__':
    main()
