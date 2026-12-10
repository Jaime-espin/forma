import unittest
from unittest.mock import patch

from app import create_app


class SyncRouteTests(unittest.TestCase):

    def test_post_sync_ok_redirige_con_mensaje(self):
        app = create_app()
        client = app.test_client()

        with patch('app.routes.activities.sincronizar_incoming'), \
             patch('app.routes.activities.sincronizar_intervals', return_value=2):
            resp = client.post('/sync')

        self.assertEqual(resp.status_code, 302)
        self.assertIn('sync_status=ok', resp.location)
        self.assertIn('2+actividades', resp.location)

    def test_post_sync_error_redirige_con_estado_error(self):
        app = create_app()
        client = app.test_client()

        with patch('app.routes.activities.sincronizar_incoming'), \
             patch('app.routes.activities.sincronizar_intervals', side_effect=OSError('sin red')):
            resp = client.post('/sync')

        self.assertEqual(resp.status_code, 302)
        self.assertIn('sync_status=error', resp.location)
        self.assertIn('sin+red', resp.location)


if __name__ == '__main__':
    unittest.main()
