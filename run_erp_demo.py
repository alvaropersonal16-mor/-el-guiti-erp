"""ERP de simulación local, con base temporal y datos ficticios.

Modos:
  (por defecto)  solo este PC (127.0.0.1) y acceso DEMO sin login.
  --lan          también escucha en la red local del bar para probar el ERP desde un móvil. EXIGE inicio de
                 sesión (usuarios temporales con contraseña aleatoria), solo acepta clientes de redes privadas
                 y NO es acceso desde Internet. Para el acceso remoto, ver ACCESO_REMOTO_VPN.md.
"""
import argparse
import gc
import json
import secrets
from pathlib import Path

from erp_simulation import SimulationWorkspace


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--port', type=int, default=8876)
    parser.add_argument('--keep', action='store_true', help='Conservar la simulación temporal para reabrirla')
    parser.add_argument('--resume', help='Reabrir una carpeta de simulación creada con --keep')
    parser.add_argument('--lan', action='store_true', help='Escuchar en la red local (con login) para probar desde el móvil')
    parser.add_argument('--lan-host', default='0.0.0.0', help='IP local donde escuchar en modo --lan (por defecto todas las interfaces)')
    parser.add_argument('--lan-network', action='append', help='Red autorizada (repetible). Por defecto 192.168.0.0/16, 10.0.0.0/8, 172.16.0.0/12')
    args = parser.parse_args()
    with SimulationWorkspace(keep=args.keep, resume=args.resume) as simulation:
        if args.lan:
            networks = args.lan_network or ['127.0.0.0/8', '192.168.0.0/16', '10.0.0.0/8', '172.16.0.0/12']
            httpd = simulation.create_server(port=args.port, lan_networks=networks, host=args.lan_host)
            import security
            accesses = []
            for username, role in [('admin', 'admin'), ('encargado', 'waiter'), ('camarero1', 'waiter'), ('cocina', 'cocina'), ('montaditos', 'montaditos'), ('barra', 'barra')]:
                password = secrets.token_urlsafe(18)
                security.provision(username, password, role, can_cancel=role in ('admin', 'waiter'))
                accesses.append({'username': username, 'password': password, 'role': role})
            access_file = Path(simulation.path.parent) / 'accesos-lan.json'
            access_file.write_text(json.dumps(accesses, ensure_ascii=False, indent=2), encoding='utf-8')
            base = f'http://<IP-DEL-PC>:{httpd.server_port}'
            print(f'MODO LAN (solo redes privadas, con login). Accesos temporales: {access_file}', flush=True)
            print('Averigua la IP del PC con ipconfig y abre desde el móvil (misma Wi-Fi):', flush=True)
        else:
            httpd = simulation.create_server(port=args.port, local_demo=True)
            base = f'http://127.0.0.1:{httpd.server_port}'
        print('INTERFACES (abrir cada una en su pestaña o ventana):', flush=True)
        for label, path in [('PDA comandero', '/pda'), ('PDA clásica', '/?view=pda'), ('TPV de barra', '/tpv'), ('KDS cocina', '/?view=cocina'),
                            ('KDS montaditos', '/?view=montaditos'), ('Tablet bebidas', '/kds/bebidas'), ('Tablet tapas', '/kds/tapas'),
                            ('KDS barra (todo)', '/?view=barra'), ('ERP / dashboard', '/erp')]:
            print(f'  {label:<16} {base}{path}', flush=True)
        print('Base temporal, importes ficticios. No se envían mensajes ni se usan impresoras reales.', flush=True)
        if args.keep or args.resume:
            print(f'Para reabrir: --resume "{simulation.path.parent}"', flush=True)
        else:
            print('La base se elimina al terminar normalmente.', flush=True)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            httpd.server_close()
            gc.collect()


if __name__ == '__main__':
    main()
