import gzip
import io
import os
import tempfile
import unittest
import zipfile
from unittest.mock import MagicMock, patch

from app.ingesta import csv_importer


class CsvImporterTests(unittest.TestCase):

    def test_transformar_fila_normaliza_tipos_y_numeros(self):
        fila = {
            'ID de actividad': '12345',
            'Nombre de la actividad': 'Trail Sierra',
            'Tipo de actividad': 'Carrera',
            'Etiqueta': 'offroad|running',
            'Fecha de la actividad': '15 nov 2026, 09:04:15',
            'Tiempo transcurrido': '3600',
            'Tiempo en movimiento': '3500',
            'Distancia': '12500,5',
            'Desnivel positivo': '420,0',
            'Desnivel negativo': '410,5',
            'Velocidad promedio': '3,5',
            'Velocidad máxima': '4,8',
            'Frecuencia cardiaca promedio': '155',
            'Frecuencia cardiaca máxima': '178',
            'Calorías': '750',
            'Esfuerzo Relativo': '95',
            'Nombre del archivo': 'activities/123.fit.gz',
            'Descripción de la actividad': '',
        }

        act = csv_importer.transformar_fila(fila)
        self.assertEqual(act['id'], 12345)
        self.assertEqual(act['activity_type'], 'Trail Running')
        self.assertEqual(act['start_date'], '2026-11-15T09:04:15')
        self.assertEqual(act['distance'], 12500.5)
        self.assertEqual(act['elevation_loss'], 410.5)

    def test_deducir_offroad_desde_zip_fit_y_fallback_nombre(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as zw:
            zw.writestr('activities/gravel.fit.gz', gzip.compress(b'fake-fit'))
            zw.writestr('activities/old.gpx', b'<gpx/>')
        buf.seek(0)

        msg_mock = MagicMock()
        msg_mock.get_value.return_value = 'gravel_cycling'
        fit_mock = MagicMock()
        fit_mock.get_messages.return_value = [msg_mock]

        with zipfile.ZipFile(buf, 'r') as zr:
            with patch('app.ingesta.csv_importer.fitparse.FitFile', return_value=fit_mock):
                self.assertEqual(
                    csv_importer.deducir_offroad_desde_zip(zr, 'activities/gravel.fit.gz', 'Bici'),
                    'Gravel',
                )

            self.assertEqual(
                csv_importer.deducir_offroad_desde_zip(zr, 'activities/old.gpx', 'Ruta gravel tarde'),
                'Gravel',
            )
            self.assertEqual(
                csv_importer.deducir_offroad_desde_zip(zr, 'activities/old.gpx', 'Intento Cumbres Verdes'),
                'MTB',
            )

    def test_leer_zip_no_altera_otros_deportes_y_separa_gravel_mtb(self):
        csv_contenido = (
            'ID de actividad,Fecha de la actividad,Nombre de la actividad,Tipo de actividad,Etiqueta,'
            'Tiempo transcurrido,Distancia,Frecuencia cardiaca máxima,Esfuerzo Relativo,Nombre del archivo,'
            'Tiempo en movimiento,Velocidad máxima,Velocidad promedio,Desnivel positivo,'
            'Frecuencia cardiaca promedio,Calorías,Descripción de la actividad\n'
            '1,"15 nov 2026, 09:00:00",Rodaje,Carrera,running,1800,"5000,0",170,40,activities/1.fit.gz,1800,"4,0","2,8",20,145,300,\n'
            '2,"16 nov 2026, 10:00:00",Puerto,Bicicleta,riding,3600,"30000,0",165,70,activities/2.fit.gz,3600,"12,0","8,3",500,138,600,\n'
            '3,"17 nov 2026, 11:00:00",Sendero,Bicicleta,riding|offroad,2400,"15000,0",160,50,activities/3.gpx,2400,"8,0","6,2",350,135,450,\n'
        )

        with tempfile.TemporaryDirectory() as tmp:
            zip_path = os.path.join(tmp, 'export.zip')
            with zipfile.ZipFile(zip_path, 'w') as zw:
                zw.writestr('activities.csv', csv_contenido)

            with patch.object(csv_importer, 'ZIP_PATH', zip_path), \
                 patch('app.ingesta.csv_importer.insertar_actividades') as mock_insert:
                csv_importer.leer_zip()

            actividades = mock_insert.call_args[0][0]
            self.assertEqual([a['activity_type'] for a in actividades], ['Carrera', 'Ciclismo', 'MTB'])


if __name__ == '__main__':
    unittest.main()
