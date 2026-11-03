import time

import server
from auth_helper import identity
from http_fixture import IsolatedHTTPCase


class SafeUndo(IsolatedHTTPCase):
    def test_stale_version_after_other_screen_undo_and_repick(self):
        line,=self.order(7,('Almeja Chirla (Ración)',2))
        picked=self.action('pick',dict(id=line['id'],version=0))
        self.action('undo',dict(id=line['id'],version=picked['version']))
        picked2=self.action('pick',dict(id=line['id'],version=2))
        self.action('undo',dict(id=line['id'],version=picked['version']),expected=409)
        self.assertEqual(self.line(line)['version'],picked2['version'])
        self.assertIsNotNone(self.line(line)['picked'])

    def test_owner_device_window_and_missing_version(self):
        line,=self.order(7,('Almeja Chirla (Ración)',1))
        self.auth_headers=identity(self.base,'cook1','cocina',device='device-number-01')
        picked=self.action('pick',dict(id=line['id'],version=0))
        self.auth_headers=identity(self.base,'cook2','cocina')
        self.action('undo',dict(id=line['id'],version=picked['version']),expected=403)
        self.auth_headers=identity(self.base,'cook1','cocina',create=False,device='device-number-02')
        self.action('undo',dict(id=line['id'],version=picked['version']),expected=403)
        self.auth_headers=identity(self.base,'cook1','cocina',create=False,device='device-number-01')
        with server.conn() as c:
            c.execute('UPDATE orders SET picked=? WHERE id=?',(time.time()-121,line['id']))
        self.action('undo',dict(id=line['id'],version=picked['version']),expected=409)
        self.request('/api/undo',dict(id=line['id']),expected=400)

    def test_candidate_survives_reload_and_undo_preserves_activation(self):
        import json
        kitchen,mont=self.order(7,('Almeja Chirla (Ración)',1),('Montadito de lomo (Solo)',2))
        result=self.action('pick',dict(id=kitchen['id'],version=0))
        candidate=json.loads(self.request('/api/undo-candidate')[0])['candidate']
        self.assertEqual((candidate['id'],candidate['version']),(kitchen['id'],result['version']))
        self.action('undo',dict(id=kitchen['id'],version=result['version']))
        self.assertEqual(self.batch(mont)['activated'],1)
