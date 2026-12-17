from contextlib import closing
from datetime import datetime, timedelta, timezone
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from app.database import database
from app.ingesta import fit_importer


class IncomingImportTests(unittest.TestCase):
    def test_numeric_and_missing_sport_values(self):
        self.assertEqual(fit_importer.deducir_tipo_deporte(64, 85), 'Pádel')
        self.assertEqual(fit_importer.deducir_tipo_deporte(999, None), 'Deporte desconocido (999)')
        self.assertEqual(fit_importer.deducir_tipo_deporte('cycling', 85), 'Ciclismo')
        self.assertEqual(fit_importer.deducir_tipo_deporte(None, None), 'Deporte desconocido')
        self.assertEqual(fit_importer.deducir_tipo_deporte('cycling', 'GRAVEL_CYCLING'), 'Gravel')
        self.assertEqual(fit_importer.deducir_tipo_deporte('cycling', 'mountain'), 'MTB')
        self.assertEqual(fit_importer.deducir_tipo_deporte('running', 'trail'), 'Trail Running')
        self.assertEqual(fit_importer.deducir_tipo_deporte('hiking', None), 'Senderismo')
        self.assertEqual(fit_importer.deducir_tipo_deporte('training', 'strength_training'), 'Entrenamiento con pesas')

    def test_existing_archive_and_retry_do_not_duplicate_streams(self):
        with tempfile.TemporaryDirectory() as root:
            incoming = os.path.join(root, 'data', 'incoming')
            archive = os.path.join(incoming, 'procesados')
            os.makedirs(archive)
            source = os.path.join(incoming, 'activity.fit')
            archived = os.path.join(archive, 'activity.fit')
            with open(archived, 'wb') as file:
                file.write(b'original')
            with open(source, 'wb') as file:
                file.write(b'new')

            activity = {'id': 42, 'name': 'activity', 'activity_type': 'Ciclismo',
                        'start_date': '2026-01-01', 'elapsed_time': 1, 'moving_time': 1,
                        'stream_filename': 'activity.fit'}
            points = [(42, '2026-01-01', 100, None, None, None, None, None, None)]
            with patch.object(database, 'DB_PATH', os.path.join(root, 'test.db')):
                database.crear_tablas()
                # Simula una importación que guardó los datos antes de fallar.
                database.insertar_actividades([activity], streams=points)
                with patch.object(fit_importer, 'BASE_DIR', root), \
                     patch.object(fit_importer, 'parsear_fit', return_value=(activity, points)):
                    fit_importer.sincronizar_incoming()
                with closing(sqlite3.connect(database.DB_PATH)) as conn:
                    self.assertEqual(conn.execute('SELECT COUNT(*) FROM streams').fetchone()[0], 1)
                    self.assertEqual(conn.execute('SELECT COUNT(*) FROM activities').fetchone()[0], 1)

            with open(archived, 'rb') as file:
                self.assertEqual(file.read(), b'original')
            with open(os.path.join(archive, 'activity_1.fit'), 'rb') as file:
                self.assertEqual(file.read(), b'new')
            self.assertFalse(os.path.exists(source))

    def test_parsear_fit_bytes_extrae_elevation_loss(self):
        msg_mock = MagicMock()
        msg_mock.get_values.return_value = {
            'sport': 'running',
            'sub_sport': 'trail',
            'start_time': datetime(2026, 12, 1, 9, 0, 0),
            'total_elapsed_time': 3600,
            'total_timer_time': 3500,
            'total_distance': 15000.0,
            'total_ascent': 680.0,
            'total_descent': 675.0,
            'avg_heart_rate': 155,
        }
        fit_mock = MagicMock()
        fit_mock.get_messages.return_value = [msg_mock]

        with patch('app.ingesta.fit_importer.fitparse.FitFile', return_value=fit_mock), \
             patch('app.ingesta.fit_importer.extraer_puntos_fit', return_value=[]):
            actividad, _ = fit_importer.parsear_fit_bytes(
                b'fake-fit',
                'trail.fit',
                descripcion='Bloque base #benchmark',
            )

        self.assertEqual(actividad['activity_type'], 'Trail Running')
        self.assertEqual(actividad['elevation_gain'], 680.0)
        self.assertEqual(actividad['elevation_loss'], 675.0)
        self.assertEqual(actividad['description'], 'Bloque base #benchmark')
        self.assertIsNone(actividad['benchmark_tag'])

    def test_parsear_fit_bytes_extrae_benchmark_tag(self):
        msg_mock = MagicMock()
        msg_mock.get_values.return_value = {
            'sport': 'running',
            'start_time': datetime(2026, 12, 2, 9, 0, 0),
            'total_elapsed_time': 1800,
            'total_timer_time': 1800,
        }
        fit_mock = MagicMock()
        fit_mock.get_messages.return_value = [msg_mock]

        with patch('app.ingesta.fit_importer.fitparse.FitFile', return_value=fit_mock), \
             patch('app.ingesta.fit_importer.extraer_puntos_fit', return_value=[]):
            act_desc, _ = fit_importer.parsear_fit_bytes(
                b'fake-fit',
                'run.fit',
                nombre_actividad='Rodaje suave #carrera',
                descripcion='Test aerobico #Bench_Z2',
            )
            act_nombre, _ = fit_importer.parsear_fit_bytes(
                b'fake-fit',
                'run.fit',
                nombre_actividad='Test #bench_subida-1k',
                descripcion=None,
            )

        self.assertEqual(act_desc['benchmark_tag'], 'bench_z2')
        self.assertEqual(act_nombre['benchmark_tag'], 'bench_subida-1k')

    def test_parsear_fit_bytes_normaliza_start_time_con_zona_a_utc_naive(self):
        tz_madrid = timezone(timedelta(hours=2))
        msg_mock = MagicMock()
        msg_mock.get_values.return_value = {
            'sport': 'running',
            'start_time': datetime(2026, 7, 1, 10, 0, 0, tzinfo=tz_madrid),
            'total_elapsed_time': 1800,
            'total_timer_time': 1800,
        }
        fit_mock = MagicMock()
        fit_mock.get_messages.return_value = [msg_mock]

        with patch('app.ingesta.fit_importer.fitparse.FitFile', return_value=fit_mock), \
             patch('app.ingesta.fit_importer.extraer_puntos_fit', return_value=[]):
            actividad, _ = fit_importer.parsear_fit_bytes(b'fake-fit', 'run.fit')

        self.assertEqual(actividad['start_date'], '2026-07-01T08:00:00')

    def test_crear_tablas_migra_elevation_loss_en_bd_existente(self):
        with tempfile.TemporaryDirectory() as root:
            db_path = os.path.join(root, 'legacy.db')
            with closing(sqlite3.connect(db_path)) as conn:
                conn.execute('''
                    CREATE TABLE activities (
                        id INTEGER PRIMARY KEY NOT NULL,
                        name TEXT NOT NULL,
                        activity_type TEXT NOT NULL,
                        start_date TEXT NOT NULL,
                        elapsed_time INTEGER NOT NULL,
                        moving_time INTEGER NOT NULL,
                        distance REAL,
                        elevation_gain REAL,
                        avg_speed REAL,
                        max_speed REAL,
                        avg_heart_rate REAL,
                        max_heart_rate REAL,
                        calories REAL,
                        relative_effort REAL,
                        tss REAL,
                        stream_filename TEXT,
                        description TEXT,
                        imported_at TEXT NOT NULL
                    )
                ''')
                conn.execute(
                    "INSERT INTO activities (id, name, activity_type, start_date, elapsed_time, moving_time, imported_at) "
                    "VALUES (1, 'Legacy Run', 'Carrera', '2025-01-01', 1800, 1800, '2025-01-01')"
                )
                conn.commit()

            with patch.object(database, 'DB_PATH', db_path):
                database.crear_tablas()

            with closing(sqlite3.connect(db_path)) as conn:
                cols = {row[1] for row in conn.execute('PRAGMA table_info(activities)').fetchall()}
                self.assertIn('elevation_loss', cols)
                self.assertEqual(conn.execute('SELECT name FROM activities WHERE id = 1').fetchone()[0], 'Legacy Run')


if __name__ == '__main__':
    unittest.main()
