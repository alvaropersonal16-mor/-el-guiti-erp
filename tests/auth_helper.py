"""Credenciales exclusivas de bases temporales de tests; sin bypass HTTP."""
import json
from urllib.request import Request, urlopen
import security

PASSWORD = 'test-only-password-12345'


def identity(base, username='testadmin', role='admin', can_cancel=False, create=True, device='test-device-0001'):
    if create:
        security.provision(username, PASSWORD, role, can_cancel)
    r = Request(base + '/api/login', data=json.dumps(dict(username=username,password=PASSWORD,device=device)).encode(),headers={'Content-Type':'application/json'})
    with urlopen(r, timeout=5) as response:
        cookie = response.headers['Set-Cookie'].split(';')[0]
        data = json.load(response)
    return {'Content-Type':'application/json','Cookie':cookie,'X-CSRF-Token':data['csrf']}
