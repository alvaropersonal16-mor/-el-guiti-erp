"""Offline structural review only: no Docker, network, secrets or deployment."""
import ast
import configparser
import json
from pathlib import Path


def check():
    root = Path(__file__).resolve().parent
    compose = json.loads((root / 'compose.yaml').read_text(encoding='utf-8'))
    services = compose['services']
    for name, service in services.items():
        if service.get('profiles') != ['lab']:
            raise ValueError('Services must require the explicit lab profile')
        if ':?' not in service['image']:
            raise ValueError('Image selection must have no implicit default')
        if name != 'https' and ('ports' in service or 'network_mode' in service):
            raise ValueError('Database/Odoo must have no host port or host network')
    if services['https']['ports'] != ['443:8443']:
        raise ValueError('Only the HTTPS proxy may publish a port in the future VPS')
    if not all(compose['networks'][n]['internal'] for n in ('database', 'application')):
        raise ValueError('Backend networks must be private')
    if services['db']['networks'] != ['database'] or services['odoo']['networks'] != ['database', 'application']:
        raise ValueError('Backend egress must remain isolated')
    if any(':?' not in secret['file'] for secret in compose['secrets'].values()):
        raise ValueError('Secrets must require external host paths')
    config = configparser.ConfigParser(interpolation=None)
    config.read(root / 'odoo.conf.template')
    expected = {'list_db': 'False', 'proxy_mode': 'True', 'max_cron_threads': '0',
                'db_user': 'odoo', 'workers': '0', 'db_name': 'guiti_spike_f1'}
    if any(config['options'][k] != v for k, v in expected.items()):
        raise ValueError('Unexpected lab configuration')
    if 'db_password' in config['options'] or 'admin_passwd' in config['options']:
        raise ValueError('Repository configuration must contain no passwords')
    ast.parse((root / 'launch-odoo.py').read_text(encoding='utf-8'))
    nginx = (root / 'nginx.conf').read_text(encoding='utf-8')
    for required in ('deny all;', 'ssl_protocols TLSv1.2 TLSv1.3;', 'location ^~ /web/database',
                     'X-Forwarded-For $remote_addr', 'odoo-lab.example.invalid'):
        if required not in nginx:
            raise ValueError('Missing expected edge restriction: ' + required)
    sql = (root / 'init-db.sh').read_text(encoding='utf-8')
    if b'\r' in (root / 'init-db.sh').read_bytes():
        raise ValueError('Container shell scripts must use LF line endings')
    if 'NOSUPERUSER NOCREATEDB NOCREATEROLE' not in sql:
        raise ValueError('Application database role must not be privileged')
    return {'result': 'PASS', 'scope': 'offline structural checks only',
            'services': list(services), 'future_published_ports': ['443'],
            'docker_executed': False, 'network_used': False,
            'runtime_schema_tls_and_database_tests': 'NOT EXECUTED'}


if __name__ == '__main__':
    print(json.dumps(check(), indent=2))
