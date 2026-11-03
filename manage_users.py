"""Alta/cambio local de credenciales. No se ejecuta al importar."""
import argparse
import getpass
import server
import security


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--database', required=True)
    p.add_argument('--username', required=True)
    p.add_argument('--role', choices=['admin', 'waiter', 'cocina', 'montaditos', 'barra'], required=True)
    p.add_argument('--can-cancel', action='store_true')
    a = p.parse_args()
    password = getpass.getpass('Contraseña (12–128 caracteres): ')
    if password != getpass.getpass('Repetir contraseña: '):
        p.error('Las contraseñas no coinciden')
    server.DB = a.database
    server.init()
    security.provision(a.username, password, a.role, a.can_cancel)
    print('Usuario actualizado. Sus sesiones anteriores quedan revocadas.')


if __name__ == '__main__':
    main()
