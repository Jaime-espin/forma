from contextlib import closing
from datetime import datetime, timedelta
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from app import create_app
from app.database import database


def _puntos_carrera_prueba(act_id, inicio_iso, minutos=25, vel=3.5, hr=150):
    t0 = datetime.fromisoformat(inicio_iso)
    return [
        (act_id, (t0 + timedelta(seconds=s)).isoformat(), hr, vel, None, None, 100.0, None, None)
        for s in range(minutos * 60 + 1)
    ]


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

    def test_post_benchmark_tag_guarda_normaliza_borra_y_valida(self):
        app = create_app()
        client = app.test_client()

        with tempfile.TemporaryDirectory() as root:
            with patch.object(database, 'DB_PATH', os.path.join(root, 'test.db')):
                database.crear_tablas()
                database.insertar_actividades([{
                    'id': 42,
                    'name': 'Rodaje Control',
                    'activity_type': 'Carrera',
                    'start_date': '2026-12-10T08:00:00',
                    'elapsed_time': 1800,
                    'moving_time': 1800,
                }])

                resp_ok = client.post('/activities/42/benchmark', data={'benchmark_tag': '#bench_Umbral'})
                self.assertEqual(resp_ok.status_code, 302)
                self.assertIn('sync_status=ok', resp_ok.location)
                self.assertIn('bench_umbral', resp_ok.location)
                self.assertEqual(database.obtener_actividad_por_id(42)['benchmark_tag'], 'bench_umbral')

                resp_err = client.post('/activities/42/benchmark', data={'benchmark_tag': 'tag invalido'})
                self.assertEqual(resp_err.status_code, 302)
                self.assertIn('sync_status=error', resp_err.location)
                self.assertEqual(database.obtener_actividad_por_id(42)['benchmark_tag'], 'bench_umbral')

                resp_clear = client.post('/activities/42/benchmark', data={'benchmark_tag': ''})
                self.assertEqual(resp_clear.status_code, 302)
                self.assertIn('sync_status=ok', resp_clear.location)
                self.assertIn('eliminada', resp_clear.location)
                self.assertIsNone(database.obtener_actividad_por_id(42)['benchmark_tag'])

                resp_404 = client.post('/activities/99999/benchmark', data={'benchmark_tag': 'bench_z2'})
                self.assertEqual(resp_404.status_code, 404)

    def test_get_benchmarks_vacio_y_con_repeticiones(self):
        app = create_app()
        client = app.test_client()

        with tempfile.TemporaryDirectory() as root:
            with patch.object(database, 'DB_PATH', os.path.join(root, 'test.db')):
                database.crear_tablas()

                # Base sin etiquetas -> debe responder 200 sin IndexError
                resp_vacio = client.get('/benchmarks')
                self.assertEqual(resp_vacio.status_code, 200)
                self.assertIn('Todavía no tienes sesiones etiquetadas', resp_vacio.get_data(as_text=True))

                database.insertar_actividades([{
                    'id': 1,
                    'name': 'Control Z2 Uno',
                    'activity_type': 'Carrera',
                    'start_date': '2026-12-01T08:00:00',
                    'elapsed_time': 1500,
                    'moving_time': 1500,
                    'benchmark_tag': 'bench_z2',
                }], streams=_puntos_carrera_prueba(1, '2026-12-01T08:00:00', minutos=25, vel=3.0, hr=150))

                database.insertar_actividades([{
                    'id': 2,
                    'name': 'Control Z2 Dos',
                    'activity_type': 'Trail Running',
                    'start_date': '2026-12-10T08:00:00',
                    'elapsed_time': 1500,
                    'moving_time': 1500,
                    'benchmark_tag': 'bench_z2',
                }], streams=_puntos_carrera_prueba(2, '2026-12-10T08:00:00', minutos=25, vel=3.5, hr=150))

                database.insertar_actividades([{
                    'id': 3,
                    'name': 'Rodillo Bici Excluido',
                    'activity_type': 'Ciclismo',
                    'start_date': '2026-12-11T08:00:00',
                    'elapsed_time': 1800,
                    'moving_time': 1800,
                    'benchmark_tag': 'bench_z2',
                }])
                database.actualizar_feedback_actividad(2, 6, 1, 'Gemelo cargado')
                database.upsert_wellness([{
                    'date': '2026-12-11',
                    'hrv': 71.0,
                    'resting_hr': 52,
                    'avg_sleeping_hr': 54.0,
                    'sleep_hours': 8.4,
                    'notes': None,
                }])

                resp = client.get('/benchmarks?tag=bench_z2&warmup=0&limite=6')
                html = resp.get_data(as_text=True)
                self.assertEqual(resp.status_code, 200)
                self.assertIn('Control Z2 Uno', html)
                self.assertIn('Control Z2 Dos', html)
                self.assertIn('1.40', html)
                self.assertIn('RPE 6/10', html)
                self.assertIn('Gemelo cargado', html)
                self.assertIn('HRV: 71', html)
                self.assertNotIn('Rodillo Bici Excluido', html)

    def test_detalle_actividad_muestra_eficiencia_y_formulario_benchmark(self):
        app = create_app()
        client = app.test_client()

        with tempfile.TemporaryDirectory() as root:
            with patch.object(database, 'DB_PATH', os.path.join(root, 'test.db')):
                database.crear_tablas()
                database.insertar_actividades([{
                    'id': 77,
                    'name': 'Test Umbral',
                    'activity_type': 'Carrera',
                    'start_date': '2026-12-12T08:00:00',
                    'elapsed_time': 1500,
                    'moving_time': 1500,
                    'avg_heart_rate': 150,
                    'max_heart_rate': 160,
                    'benchmark_tag': 'bench_umbral',
                }], streams=_puntos_carrera_prueba(77, '2026-12-12T08:00:00', minutos=25, vel=3.5, hr=150))

                resp = client.get('/activities/77')
                html = resp.get_data(as_text=True)
                self.assertEqual(resp.status_code, 200)
                self.assertIn('Factor de Eficiencia (EF)', html)
                self.assertIn('1.40', html)
                self.assertIn('#bench_umbral', html)
                self.assertIn('/activities/77/benchmark', html)


if __name__ == '__main__':
    unittest.main()
