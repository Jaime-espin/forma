import os
import sqlite3
import tempfile
import unittest
from datetime import datetime
from unittest.mock import patch

from app.database import database as db


def _actividad_prueba(
    act_id,
    start_date,
    activity_type='Carrera',
    distance=10000.0,
    moving_time=3000,
    elevation_gain=100.0,
    benchmark_tag=None,
):
    return {
        'id': act_id,
        'name': f'Sesión {act_id}',
        'activity_type': activity_type,
        'start_date': start_date,
        'elapsed_time': moving_time,
        'moving_time': moving_time,
        'distance': distance,
        'elevation_gain': elevation_gain,
        'elevation_loss': 0.0,
        'avg_speed': distance / moving_time if moving_time else 0.0,
        'max_speed': 5.0,
        'avg_heart_rate': 150.0,
        'max_heart_rate': 170.0,
        'calories': 500.0,
        'relative_effort': None,
        'stream_filename': None,
        'description': None,
        'tss': 60.0,
        'benchmark_tag': benchmark_tag,
    }


class TestDatabase(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, 'test.db')
        self.patcher = patch.object(db, 'DB_PATH', self.db_path)
        self.patcher.start()
        db.crear_tablas()

    def tearDown(self):
        self.patcher.stop()
        self.tmpdir.cleanup()

    def test_obtener_resumen_volumen_usa_fecha_referencia_y_decae_sin_entrenar(self):
        db.insertar_actividades([
            _actividad_prueba(1, '2026-01-01T10:00:00', 'Carrera', 10000.0, 3000, 100.0),
            _actividad_prueba(2, '2026-01-25T10:00:00', 'Ciclismo', 30000.0, 3600, 400.0),
        ])

        resumen_enero = db.obtener_resumen_volumen(dias=28, fecha_referencia='2026-01-25')
        self.assertEqual(
            {r['activity_type']: r['sesiones'] for r in resumen_enero},
            {'Carrera': 1, 'Ciclismo': 1},
        )

        # Con fecha de referencia en febrero la actividad del 1 de enero sale de la ventana
        resumen_febrero = db.obtener_resumen_volumen(dias=28, fecha_referencia='2026-02-15')
        self.assertEqual(len(resumen_febrero), 1)
        self.assertEqual(resumen_febrero[0]['activity_type'], 'Ciclismo')

        # Si se pasa un datetime también se normaliza a YYYY-MM-DD
        resumen_dt = db.obtener_resumen_volumen(
            dias=28,
            fecha_referencia=datetime(2026, 2, 15, 22, 30, 0),
        )
        self.assertEqual(len(resumen_dt), 1)
        self.assertEqual(resumen_dt[0]['activity_type'], 'Ciclismo')

        # Tras más de 28 días sin entrenar, la ventana se vacía en lugar de congelarse
        resumen_marzo = db.obtener_resumen_volumen(dias=28, fecha_referencia='2026-03-01')
        self.assertEqual(resumen_marzo, [])

    def test_obtener_resumen_volumen_sin_fecha_ref_ancla_a_hoy(self):
        db.insertar_actividades([
            _actividad_prueba(10, '2020-01-01T10:00:00', 'Carrera'),
        ])
        # Si se anclara a MAX(start_date), devolvería la actividad de 2020
        self.assertEqual(db.obtener_resumen_volumen(dias=28), [])
        self.assertEqual(db.obtener_volumen_semanal(num_semanas=16), [])

    def test_obtener_volumen_semanal_ventana_y_agrupacion(self):
        db.insertar_actividades([
            _actividad_prueba(1, '2026-01-05T10:00:00', 'Carrera', 10000.0, 3600, 120.0),
            _actividad_prueba(2, '2026-01-12T10:00:00', 'Gravel', 20000.0, 3600, 300.0),
            _actividad_prueba(3, '2026-01-13T10:00:00', 'MTB', 15000.0, 3600, 400.0),
        ])

        semanas = db.obtener_volumen_semanal(num_semanas=2, fecha_referencia='2026-01-15')
        self.assertEqual(len(semanas), 2)
        ciclismo = next(s for s in semanas if s['deporte'] == 'Ciclismo')
        self.assertEqual(ciclismo['sesiones'], 2)
        self.assertEqual(ciclismo['km'], 35.0)
        self.assertEqual(ciclismo['horas'], 2.0)

        # Ventana posterior sin actividades: debe quedar vacía
        semanas_vacias = db.obtener_volumen_semanal(num_semanas=2, fecha_referencia='2026-03-01')
        self.assertEqual(semanas_vacias, [])

    def test_upsert_wellness_coalesce_preserva_campos_validos(self):
        db.upsert_wellness([{
            'date': '2026-12-10',
            'hrv': 65.0,
            'resting_hr': 54,
            'avg_sleeping_hr': 56.0,
            'sleep_hours': 8.2,
            'notes': 'Bien descansado',
        }])

        # Resincronización parcial con campos a None no debe sobrescribir datos previos
        db.upsert_wellness([{
            'date': '2026-12-10',
            'hrv': None,
            'resting_hr': 55,
            'avg_sleeping_hr': None,
            'sleep_hours': None,
            'notes': None,
        }])

        registros = db.obtener_wellness_reciente(dias=5)
        self.assertEqual(len(registros), 1)
        fila = registros[0]
        self.assertEqual(fila['hrv'], 65.0)
        self.assertEqual(fila['resting_hr'], 55)
        self.assertEqual(fila['avg_sleeping_hr'], 56.0)
        self.assertEqual(fila['sleep_hours'], 8.2)
        self.assertEqual(fila['notes'], 'Bien descansado')

        # Un valor no nulo posterior sí actualiza el campo correspondiente
        db.upsert_wellness([{
            'date': '2026-12-10',
            'hrv': None,
            'resting_hr': None,
            'avg_sleeping_hr': None,
            'sleep_hours': 7.5,
            'notes': 'Actualizado',
        }])
        fila_actualizada = db.obtener_wellness_reciente(dias=5)[0]
        self.assertEqual(fila_actualizada['hrv'], 65.0)
        self.assertEqual(fila_actualizada['resting_hr'], 55)
        self.assertEqual(fila_actualizada['avg_sleeping_hr'], 56.0)
        self.assertEqual(fila_actualizada['sleep_hours'], 7.5)
        self.assertEqual(fila_actualizada['notes'], 'Actualizado')

    def test_benchmark_tag_migracion_y_consultas(self):
        # Simular tabla antigua sin benchmark_tag y verificar ALTER TABLE al migrar
        tmpdir_mig = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir_mig.cleanup)
        legacy_db = os.path.join(tmpdir_mig.name, 'legacy.db')
        conn = sqlite3.connect(legacy_db)
        conn.execute('''
            CREATE TABLE activities (
                id INTEGER PRIMARY KEY NOT NULL,
                name TEXT NOT NULL,
                activity_type TEXT NOT NULL,
                start_date TEXT NOT NULL,
                elapsed_time INTEGER NOT NULL,
                moving_time INTEGER NOT NULL
            )
        ''')
        conn.execute(
            "INSERT INTO activities VALUES (1, ' Antigua ', 'Carrera', '2026-01-01T10:00:00', 1800, 1800)"
        )
        conn.commit()
        conn.close()

        with patch.object(db, 'DB_PATH', legacy_db):
            db.crear_tablas()
            conn = sqlite3.connect(legacy_db)
            cols = {fila[1] for fila in conn.execute('PRAGMA table_info(activities)').fetchall()}
            conn.close()
            self.assertIn('benchmark_tag', cols)

        # Consultas sobre DB de prueba
        db.insertar_actividades([
            _actividad_prueba(1, '2026-10-01T10:00:00', 'Carrera', benchmark_tag='bench_umbral'),
            _actividad_prueba(2, '2026-10-15T10:00:00', 'Trail Running', benchmark_tag='bench_umbral'),
            _actividad_prueba(3, '2026-11-01T10:00:00', 'Ciclismo', benchmark_tag='bench_umbral'),
            _actividad_prueba(4, '2026-11-10T10:00:00', 'Carrera', benchmark_tag='bench_umbral'),
            _actividad_prueba(5, '2026-11-12T10:00:00', 'Carrera', benchmark_tag='bench_z2'),
            _actividad_prueba(6, '2026-11-14T10:00:00', 'Carrera', benchmark_tag=None),
        ])

        self.assertEqual(db.obtener_tags_benchmark(), ['bench_umbral', 'bench_z2'])

        # Debe excluir Ciclismo, tomar las 2 más recientes y devolverlas en orden cronológico
        umbral_top2 = db.obtener_actividades_benchmark('bench_umbral', limite=2)
        self.assertEqual([a['id'] for a in umbral_top2], [2, 4])
        self.assertEqual(db.obtener_actividades_benchmark('bench_umbral', deportes=()), [])

        db.actualizar_benchmark_tag(6, 'bench_subida')
        self.assertEqual(db.obtener_actividad_por_id(6)['benchmark_tag'], 'bench_subida')
        db.actualizar_benchmark_tag(6, None)
        self.assertIsNone(db.obtener_actividad_por_id(6)['benchmark_tag'])

    def test_obtener_wellness_por_fechas(self):
        self.assertEqual(db.obtener_wellness_por_fechas([]), {})
        self.assertEqual(db.obtener_wellness_por_fechas([None]), {})

        db.upsert_wellness([
            {'date': '2026-12-10', 'hrv': 62.0, 'resting_hr': 55, 'avg_sleeping_hr': 56.0, 'sleep_hours': 7.8, 'notes': None},
            {'date': '2026-12-12', 'hrv': 70.0, 'resting_hr': 52, 'avg_sleeping_hr': 54.0, 'sleep_hours': 8.5, 'notes': None},
        ])

        mapa = db.obtener_wellness_por_fechas(['2026-12-10', '2026-12-11', '2026-12-10'])
        self.assertEqual(set(mapa.keys()), {'2026-12-10'})
        self.assertEqual(mapa['2026-12-10']['hrv'], 62.0)


if __name__ == '__main__':
    unittest.main()
