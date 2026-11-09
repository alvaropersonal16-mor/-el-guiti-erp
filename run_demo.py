"""Arranque aislado del prototipo: nunca abre guiti.db del proyecto."""
import argparse
import gc
import os
import socket
import signal
import tempfile
from pathlib import Path

import server


def lan_config(networks):
    """Valida las redes del modo LAN: solo privadas o loopback, nunca públicas."""
    import ipaddress
    parsed = [ipaddress.ip_network(n, strict=False) for n in networks]
    for net in parsed:
        if not (net.is_private or net.is_loopback) or net.prefixlen < 8:
            raise ValueError(f'Red no permitida en modo LAN: {net} (solo redes privadas)')
    return parsed


def create_server(db_path, host="127.0.0.1", port=8765, *, local_demo=False, erp_workspace=None, lan_networks=None, lan_hostnames=()):
    """Un ?nico proceso/base; reservar el puerto antes de crear SQLite."""
    from transport import HTTPServer
    if local_demo and host not in ('127.0.0.1', 'localhost'):
        raise ValueError('DEMO sin login solo admite --host 127.0.0.1 o localhost')
    if lan_networks:
        # Modo LAN: el ERP escucha en la red local y EXIGE inicio de sesión (nunca el acceso DEMO sin login).
        if local_demo or erp_workspace is None:
            raise ValueError('El modo LAN exige ERP con inicio de sesión (sin --demo-local)')
        lan_networks = lan_config(lan_networks)
    if erp_workspace is not None:
        if (host != '127.0.0.1' and not lan_networks) or Path(db_path).resolve() != erp_workspace.path.resolve():
            raise ValueError('ERP de simulación exige su base propia y localhost')
        erp_workspace.verify()
    app = server.create_app()
    app.config['ERP_SIMULATION'] = erp_workspace is not None
    app.config['COOKIE_SECURE'] = host not in ('127.0.0.1', 'localhost') and not lan_networks   # LAN por HTTP: ver ACCESO_REMOTO_VPN.md
    app.config['LAN_NETWORKS'] = lan_networks or None
    app.config['LAN_HOSTNAMES'] = tuple(lan_hostnames)
    httpd = HTTPServer(app, host=host, port=port, local_demo=local_demo or erp_workspace is not None)
    server.DB = str(Path(db_path).resolve())
    try:
        server.init()
        if erp_workspace is not None:
            from erp import initialize
            initialize()
        if local_demo:
            import security
            app.config['LOCAL_DEMO_TOKEN_HASH'] = security.prepare_local_demo()
    except BaseException:
        httpd.server_close()
        raise
    return httpd


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1", help="Usar 0.0.0.0 para pruebas LAN")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--demo-local", action="store_true", help="Acceso visual sin login, solo localhost y base temporal")
    args = parser.parse_args()
    if args.demo_local and args.host not in ('127.0.0.1', 'localhost'):
        parser.error('--demo-local solo admite localhost; no se abre a la LAN')
    if os.name == "nt":
        signal.signal(signal.SIGBREAK, signal.default_int_handler)
    with tempfile.TemporaryDirectory(prefix="el-guiti-demo-") as directory:
        db_path = Path(directory) / "pruebas.db"
        httpd = create_server(db_path, args.host, args.port, local_demo=args.demo_local)
        port = httpd.server_address[1]
        print(f"Base TEMPORAL: {db_path}", flush=True)
        print("Se elimina al salir normalmente con Ctrl+C. No usa guiti.db.", flush=True)
        display_host = "127.0.0.1" if args.host == "0.0.0.0" else args.host
        for view in ("pda", "cocina", "montaditos", "barra"):
            print(f"http://{display_host}:{port}/?view={view}", flush=True)
        import security, secrets, json
        credentials=[]
        for username,role in [('admin','admin'), *[(f'camarero{i}','waiter') for i in range(1,6)], ('cocina','cocina'), ('montaditos','montaditos'), ('barra','barra')]:
            if args.demo_local:
                break
            password=secrets.token_urlsafe(18)
            security.provision(username,password,role,can_cancel=role=='waiter')
            credentials.append({'username':username,'password':password,'role':role})
        if args.demo_local:
            print('DEMO LOCAL SIN LOGIN: actor ficticio DEMO; solo datos temporales. Duración máxima: 8 horas.',flush=True)
        else:
            credentials_path=Path(directory)/'accesos-demo.json'
            credentials_path.write_text(json.dumps(credentials,ensure_ascii=False,indent=2),encoding='utf-8')
            print(f'Accesos TEMPORALES: {credentials_path}',flush=True)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nPrueba finalizada.", flush=True)
        finally:
            httpd.server_close()
            # Limpieza complementaria; server.conn cierra SQLite explicitamente.
            gc.collect()


if __name__ == "__main__":
    main()
