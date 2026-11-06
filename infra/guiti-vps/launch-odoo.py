"""Container-only launcher. Never run on the corporate Windows PC.

Build a private configuration in tmpfs, avoiding passwords in process arguments.
This infrastructure template has not been executed against Odoo.
"""
import configparser
import os
from pathlib import Path
import sys
import tempfile


def main():
    config = configparser.ConfigParser(interpolation=None)
    config.read('/opt/lab/odoo.conf.template')
    for setting, secret in [('db_password', 'odoo_db_password'),
                            ('admin_passwd', 'odoo_master_password')]:
        value = Path('/run/secrets', secret).read_text().strip()
        if len(value) < 32 or '\n' in value or '\r' in value:
            raise ValueError('A long single-line lab secret is required')
        config['options'][setting] = value
    descriptor, filename = tempfile.mkstemp(prefix='odoo-', suffix='.conf', dir='/run/odoo')
    with os.fdopen(descriptor, 'w') as stream:
        config.write(stream)
    os.execvp('odoo', ['odoo', '--config', filename, *sys.argv[1:]])


if __name__ == '__main__':
    main()
