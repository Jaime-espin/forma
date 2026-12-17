from contextlib import closing
from datetime import datetime
import gzip
import json
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from app.database import database
from app.ingesta import intervals_importer


class IntervalsImporterTests(unittest.TestCase):

    def test_cargar_api_key_desde_dotenv(self):
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, '.env'), 'w', encoding='utf-8') as f:
                f.write('# Comentario\nINTERVALS_API_KEY="clave-prueba-123"\n')

            with patch.object(intervals_importer, 'BASE_DIR', root), \
                 patch.dict(os.environ, {}, clear=True):
                self.assertEqual(intervals_importer.cargar_api_key(), 'clave-prueba-123')

    def test_obtener_actividades_nuevas_filtra_y_ordena(self):
        respuesta = json.dumps([
            {'id': 'i4', 'start_date': '2026-12-10T12:00:00+02:00'},
            {'id': 'i3', 'start_date': '2026-12-10T09:00:00Z'},
            {'id': 'i2', 'start_date': '2026-12-09T18:00:00Z'},
            {'id': 'i_local_only', 'start_date_local': '2026-12-10T15:00:00'},
            {'id': 'i1', 'start_date': '2026-12-07T15:22:51Z'},
        ]).encode('utf-8')

        with patch.object(intervals_importer, '_hacer_peticion', return_value=respuesta):
            nuevas = intervals_importer.obtener_actividades_nuevas('key', '2026-12-07T15:22:51')

        # Excluye i1 (ya existente) e i_local_only (sin start_date UTC), y ordena por UTC ascendente
        self.assertEqual([a['id'] for a in nuevas], ['i2', 'i3', 'i4'])

    def test_descargar_fit_bytes_soporta_raw_y_gzip(self):
        fit_falso = b'\x0e\x10\x00\x00\x00\x00\x00\x00.FIT\x00\x00'
        with patch.object(intervals_importer, '_hacer_peticion', return_value=fit_falso):
            self.assertEqual(intervals_importer.descargar_fit_bytes('i1', 'k'), fit_falso)

        with patch.object(intervals_importer, '_hacer_peticion', return_value=gzip.compress(fit_falso)):
            self.assertEqual(intervals_importer.descargar_fit_bytes('i1', 'k'), fit_falso)

        with patch.object(intervals_importer, '_hacer_peticion', return_value=b'<gpx></gpx>'):
            self.assertIsNone(intervals_importer.descargar_fit_bytes('i1', 'k'))

    def test_sincronizar_intervals_guarda_actividad_y_streams(self):
        fit_falso = b'\x0e\x10\x00\x00\x00\x00\x00\x00.FIT\x00\x00'
        lista_json = json.dumps([
            {
                'id': 'i99',
                'name': 'Rodaje Suave',
                'description': 'Test aerobico #benchmark',
                'start_date': '2026-12-10T08:00:00Z',
            }
        ]).encode('utf-8')
        actividad = {
            'id': 99,
            'name': 'Rodaje Suave',
            'activity_type': 'Carrera',
            'start_date': '2026-12-10T08:00:00',
            'elapsed_time': 1800,
            'moving_time': 1800,
            'stream_filename': 'i99.fit',
            'description': 'Test aerobico #benchmark',
            'tss': 45.0,
        }
        puntos = [(99, '2026-12-10T08:00:00', 145, 3.2, None, None, None, None, None)]

        with tempfile.TemporaryDirectory() as root:
            with patch.object(database, 'DB_PATH', os.path.join(root, 'test.db')):
                database.crear_tablas()
                with patch.object(intervals_importer, 'cargar_api_key', return_value='k'), \
                     patch.object(intervals_importer, '_hacer_peticion', side_effect=[lista_json, fit_falso]), \
                     patch.object(intervals_importer, 'parsear_fit_bytes', return_value=(actividad, puntos)) as mock_parse:
                    importadas = intervals_importer.sincronizar_intervals()

                self.assertEqual(importadas, 1)
                self.assertEqual(mock_parse.call_args.kwargs['descripcion'], 'Test aerobico #benchmark')
                with closing(sqlite3.connect(database.DB_PATH)) as conn:
                    fila = conn.execute('SELECT name, activity_type, description FROM activities WHERE id = 99').fetchone()
                    self.assertEqual(fila, ('Rodaje Suave', 'Carrera', 'Test aerobico #benchmark'))
                    self.assertEqual(conn.execute('SELECT COUNT(*) FROM streams WHERE activity_id = 99').fetchone()[0], 1)

    def test_sincronizar_intervals_persiste_benchmark_tag_desde_descripcion(self):
        fit_falso = b'\x0e\x10\x00\x00\x00\x00\x00\x00.FIT\x00\x00'
        lista_json = json.dumps([
            {
                'id': 'i101',
                'name': 'Series en pista',
                'description': 'Control de lactato #bench_umbral',
                'start_date': '2026-12-11T08:00:00Z',
            }
        ]).encode('utf-8')
        msg_mock = MagicMock()
        msg_mock.get_values.return_value = {
            'sport': 'running',
            'start_time': datetime(2026, 12, 11, 8, 0, 0),
            'total_elapsed_time': 2400,
            'total_timer_time': 2400,
            'avg_heart_rate': 168,
        }
        fit_mock = MagicMock()
        fit_mock.get_messages.return_value = [msg_mock]

        with tempfile.TemporaryDirectory() as root:
            with patch.object(database, 'DB_PATH', os.path.join(root, 'test.db')):
                database.crear_tablas()
                with patch.object(intervals_importer, 'cargar_api_key', return_value='k'), \
                     patch.object(intervals_importer, '_hacer_peticion', side_effect=[lista_json, fit_falso]), \
                     patch('app.ingesta.fit_importer.fitparse.FitFile', return_value=fit_mock), \
                     patch('app.ingesta.fit_importer.extraer_puntos_fit', return_value=[]):
                    importadas = intervals_importer.sincronizar_intervals()

                self.assertEqual(importadas, 1)
                with closing(sqlite3.connect(database.DB_PATH)) as conn:
                    tag = conn.execute('SELECT benchmark_tag FROM activities').fetchone()[0]
                    self.assertEqual(tag, 'bench_umbral')

    def test_transformar_wellness_convierte_sueno_y_nulos(self):
        raw = {
            'id': '2026-12-01',
            'hrv': 66.0,
            'restingHR': 57,
            'avgSleepingHR': 59.0,
            'sleepSecs': 32040,
            'comments': None,
        }
        res = intervals_importer.transformar_wellness(raw)
        self.assertEqual(res['date'], '2026-12-01')
        self.assertEqual(res['hrv'], 66.0)
        self.assertEqual(res['resting_hr'], 57)
        self.assertEqual(res['avg_sleeping_hr'], 59.0)
        self.assertEqual(res['sleep_hours'], 8.9)
        self.assertIsNone(res['notes'])

        vacio = intervals_importer.transformar_wellness({'id': '2026-12-02', 'sleepSecs': None})
        self.assertIsNone(vacio['sleep_hours'])

        sin_reloj = intervals_importer.transformar_wellness({'id': '2026-12-03', 'sleepSecs': 0})
        self.assertIsNone(sin_reloj['sleep_hours'])

    def test_sincronizar_wellness_filtra_vacios_y_hace_upsert(self):
        # Día 1 ya existía con una nota manual; llega actualizado sin comments (no debe borrar la nota)
        # Día 2 viene vacío (solo ctl/atl) -> debe ignorarse
        payload = json.dumps([
            {'id': '2026-12-10', 'hrv': 65.0, 'restingHR': 55, 'avgSleepingHR': 56.0, 'sleepSecs': 28800, 'comments': None},
            {'id': '2026-12-11', 'ctl': 50.0, 'hrv': None, 'restingHR': None, 'sleepSecs': None, 'comments': None},
        ]).encode('utf-8')

        with tempfile.TemporaryDirectory() as root:
            with patch.object(database, 'DB_PATH', os.path.join(root, 'test.db')):
                database.crear_tablas()
                database.upsert_wellness([{
                    'date': '2026-12-10',
                    'hrv': 60.0,
                    'resting_hr': 58,
                    'avg_sleeping_hr': 58.0,
                    'sleep_hours': 7.5,
                    'notes': 'Nota manual previa',
                }])

                with patch.object(intervals_importer, 'cargar_api_key', return_value='k'), \
                     patch.object(intervals_importer, '_hacer_peticion', return_value=payload) as mock_req:
                    actualizados = intervals_importer.sincronizar_wellness()

                self.assertEqual(actualizados, 1)
                # Debe pedir desde 2026-12-07 (3 días antes de 2026-12-10)
                self.assertIn('oldest=2026-12-07', mock_req.call_args[0][0])

                reciente = database.obtener_wellness_reciente(dias=5)
                self.assertEqual(len(reciente), 1)
                self.assertEqual(reciente[0]['hrv'], 65.0)
                self.assertEqual(reciente[0]['sleep_hours'], 8.0)
                self.assertEqual(reciente[0]['notes'], 'Nota manual previa')


if __name__ == '__main__':
    unittest.main()