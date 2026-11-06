"""Límite compartido y explícito de la sesión temporal autorizada."""
import json
import shutil
import time


def allowed(root, limited=False, starting=False):
    if limited:
        cfg = json.loads((root / 'config/integration-session.json').read_text())
        if cfg.get('authorized') is not True or not 0 < cfg['expires_at'] - time.time() <= 901:
            return False
        minimum = 4.65 if starting else 4.5
    else:
        minimum = 7.5 if starting else 7.1
    return shutil.disk_usage('C:/').free > minimum * 2**30
