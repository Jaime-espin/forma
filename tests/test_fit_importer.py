from contextlib import closing
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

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


if __name__ == '__main__':
    unittest.main()
