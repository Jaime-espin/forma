from contextlib import closing
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from app import create_app
from app.database import database


class SyncAndFeedbackRouteTests(unittest.TestCase):

    def test_post_sync_ok_redirige_con_mensaje(self):
        app = create_app()
        client = app.test_client()

        with patch('app.routes.activities.sincronizar_incoming'), \
             patch('app.routes.activities.sincronizar_intervals', return_value=2), \
             patch('app.routes.activities.sincronizar_wellness', return_value=5):
            resp = client.post('/sync')

        self.assertEqual(resp.status_code, 302)
        self.assertIn('sync_status=ok', resp.location)
        self.assertIn('2+actividades', resp.location)
        self.assertIn('5+registros+de+wellness', resp.location)

    def test_post_sync_error_redirige_con_estado_error(self):
        app = create_app()
        client = app.test_client()

        with patch('app.routes.activities.sincronizar_incoming'), \
             patch('app.routes.activities.sincronizar_intervals', side_effect=OSError('sin red')):
            resp = client.post('/sync')

        self.assertEqual(resp.status_code, 302)
        self.assertIn('sync_status=error', resp.location)
        self.assertIn('sin+red', resp.location)

    def test_post_feedback_guarda_y_permite_parciales(self):
        app = create_app()
        client = app.test_client()

        with tempfile.TemporaryDirectory() as root:
            with patch.object(database, 'DB_PATH', os.path.join(root, 'test.db')):
                database.crear_tablas()
                database.insertar_actividades([{
                    'id': 42,
                    'name': 'Rodaje Trail',
                    'activity_type': 'Trail Running',
                    'start_date': '2026-12-14T08:00:00',
                    'elapsed_time': 2400,
                    'moving_time': 2400,
                }])

                # Guardado completo
                resp = client.post('/activities/42/feedback', data={
                    'rpe': '7',
                    'soreness': '1',
                    'soreness_note': 'Aquiles izq leve',
                })
                self.assertEqual(resp.status_code, 302)
                self.assertIn('sync_status=ok', resp.location)
                with closing(sqlite3.connect(database.DB_PATH)) as conn:
                    fila = conn.execute('SELECT rpe, soreness, soreness_note FROM activities WHERE id = 42').fetchone()
                    self.assertEqual(fila, (7, 1, 'Aquiles izq leve'))

                # Guardado parcial (sin RPE -> None)
                resp_parcial = client.post('/activities/42/feedback', data={'soreness': '2'})
                self.assertEqual(resp_parcial.status_code, 302)
                self.assertIn('sync_status=ok', resp_parcial.location)
                with closing(sqlite3.connect(database.DB_PATH)) as conn:
                    fila = conn.execute('SELECT rpe, soreness, soreness_note FROM activities WHERE id = 42').fetchone()
                    self.assertEqual(fila, (None, 2, None))

                # Valores fuera de rango -> error sin sobrescribir
                resp_err = client.post('/activities/42/feedback', data={'rpe': '15', 'soreness': '0'})
                self.assertEqual(resp_err.status_code, 302)
                self.assertIn('sync_status=error', resp_err.location)
                with closing(sqlite3.connect(database.DB_PATH)) as conn:
                    fila = conn.execute('SELECT rpe, soreness FROM activities WHERE id = 42').fetchone()
                    self.assertEqual(fila, (None, 2))

                # Actividad inexistente -> 404
                resp_404 = client.post('/activities/99999/feedback', data={'rpe': '5'})
                self.assertEqual(resp_404.status_code, 404)


if __name__ == '__main__':
    unittest.main()
