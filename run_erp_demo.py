"""ERP de simulación local, con base temporal y datos ficticios."""
import argparse
import gc
from erp_simulation import SimulationWorkspace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8876)
    parser.add_argument('--keep', action='store_true', help='Conservar la simulación temporal para reabrirla')
    parser.add_argument('--resume', help='Reabrir una carpeta de simulación creada con --keep')
    args = parser.parse_args()
    with SimulationWorkspace(keep=args.keep, resume=args.resume) as simulation:
        httpd = simulation.create_server(port=args.port, local_demo=True)
        base = f'http://127.0.0.1:{httpd.server_port}'
        print('INTERFACES (abrir cada una en su pestaña o ventana):', flush=True)
        for label, path in [('PDA comandero', '/pda'), ('PDA clásica', '/?view=pda'), ('TPV de barra', '/tpv'), ('KDS cocina', '/?view=cocina'),
                            ('KDS montaditos', '/?view=montaditos'), ('Tablet bebidas', '/kds/bebidas'), ('Tablet tapas', '/kds/tapas'),
                            ('KDS barra (todo)', '/?view=barra'), ('ERP / dashboard', '/erp')]:
            print(f'  {label:<16} {base}{path}', flush=True)
        print('Base temporal, importes ficticios.', flush=True)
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
