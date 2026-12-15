import math
import unittest
from datetime import date, datetime, timedelta
from app.models.training_load import (
    agregar_monotonia_semanal,
    calcular_carga_mecanica_actividad,
    calcular_curvas_entrenamiento,
    calcular_curvas_mecanicas,
    calcular_monotonia_y_strain,
    calcular_tss_actividad,
)


class TestTrainingLoad(unittest.TestCase):

    def test_calcular_tss_actividad_estandar(self):
        # 1 hora exacta al 100% de LTHR debe producir exactamente 100 TSS
        actividad = {'moving_time': 3600, 'avg_heart_rate': 175}
        tss = calcular_tss_actividad(actividad, lthr=175)
        self.assertEqual(tss, 100.0)

    def test_calcular_tss_media_hora(self):
        actividad = {'moving_time': 1800, 'avg_heart_rate': 175}
        tss = calcular_tss_actividad(actividad, lthr=175)
        self.assertEqual(tss, 50.0)

    def test_calcular_tss_sin_frecuencia_cardiaca(self):
        actividad = {'moving_time': 3600, 'avg_heart_rate': None}
        self.assertEqual(calcular_tss_actividad(actividad), 0.0)

    def test_calcular_tss_tiempo_cero(self):
        actividad = {'moving_time': 0, 'avg_heart_rate': 160}
        self.assertEqual(calcular_tss_actividad(actividad), 0.0)

    def test_curvas_vacias(self):
        self.assertEqual(calcular_curvas_entrenamiento([]), [])

    def test_curvas_continuidad_y_decaimiento(self):
        # Actividad el día 1 y otra el día 4 (días 2 y 3 de descanso)
        actividades = [
            {'start_date': '2026-01-01T10:00:00', 'moving_time': 3600, 'avg_heart_rate': 175},
            {'start_date': '2026-01-04T10:00:00', 'moving_time': 1800, 'avg_heart_rate': 175}
        ]
        curvas = calcular_curvas_entrenamiento(actividades, lthr=175, hasta_fecha='2026-01-04')

        # Debe generar los 4 días consecutivos sin saltos
        self.assertEqual(len(curvas), 4)

        dia1 = curvas[0]
        dia2 = curvas[1]

        # Día 1: TSS = 100
        self.assertEqual(dia1['tss'], 100.0)
        self.assertGreater(dia1['atl'], dia1['ctl'])  # Fatiga sube más rápido que fitness
        self.assertLess(dia1['tsb'], 0.0)             # Forma negativa por fatiga aguda

        # Día 2 (descanso): TSS = 0
        self.assertEqual(dia2['tss'], 0.0)
        self.assertLess(dia2['atl'], dia1['atl'])     # Fatiga decae
        self.assertLess(dia2['ctl'], dia1['ctl'])     # Fitness decae ligeramente
        self.assertGreater(dia2['tsb'], dia1['tsb'])  # TSB se recupera hacia valores positivos

    def test_acwr_none_cuando_ctl_bajo_umbral(self):
        actividades = [
            {'start_date': '2026-01-01T10:00:00', 'moving_time': 3600, 'avg_heart_rate': 175},
        ]
        curvas = calcular_curvas_entrenamiento(actividades, lthr=175, ctl_minimo=10.0, hasta_fecha='2026-01-01')
        self.assertIsNone(curvas[0]['acwr'])

    def test_acwr_calculado_y_decaimiento(self):
        # 10 días seguidos de 1h al LTHR para superar ctl_minimo=10.0
        actividades = [
            {'start_date': f'2026-01-{dia:02d}T10:00:00', 'moving_time': 3600, 'avg_heart_rate': 175}
            for dia in range(1, 11)
        ]
        # Añadimos dos días después para observar descenso en descanso
        actividades.append({'start_date': '2026-01-12T10:00:00', 'moving_time': 600, 'avg_heart_rate': 140})

        curvas = calcular_curvas_entrenamiento(actividades, lthr=175, ctl_minimo=10.0, hasta_fecha='2026-01-12')
        dia_pico = curvas[9]   # día 10 tras carga intensa continua
        dia_descanso = curvas[10]  # día 11 sin entrenar

        self.assertIsNotNone(dia_pico['acwr'])
        self.assertGreater(dia_pico['acwr'], 1.3)
        self.assertEqual(dia_pico['acwr'], round(dia_pico['acwr'], 2))
        self.assertLess(dia_descanso['acwr'], dia_pico['acwr'])

    def test_carga_mecanica_filtra_deportes_y_pondera_bajada(self):
        # Deportes sin impacto de carrera deben aportar 0.0
        for deporte in ('Ciclismo', 'Gravel', 'MTB', 'Natación', 'Senderismo', 'Caminata', 'Entrenamiento con pesas'):
            self.assertEqual(
                calcular_carga_mecanica_actividad({'activity_type': deporte, 'distance': 20000, 'elevation_loss': 500}),
                0.0,
            )

        # Trail Running: 10 km + 0.5 * (600 / 100) = 13.0
        trail = {'activity_type': 'Trail Running', 'distance': 10000.0, 'elevation_loss': 600.0, 'elevation_gain': 650.0}
        self.assertEqual(calcular_carga_mecanica_actividad(trail, k_bajada=0.5), 13.0)

        # Carrera llana con elevation_loss = 0.0 explícito NO debe usar elevation_gain
        llano = {'activity_type': 'Carrera', 'distance': 8000.0, 'elevation_loss': 0.0, 'elevation_gain': 50.0}
        self.assertEqual(calcular_carga_mecanica_actividad(llano, k_bajada=0.5), 8.0)

        # Fallback a elevation_gain si elevation_loss es None o falta la clave
        sin_loss_none = {'activity_type': 'Carrera', 'distance': 6000.0, 'elevation_loss': None, 'elevation_gain': 200.0}
        sin_loss_key = {'activity_type': 'Carrera', 'distance': 6000.0, 'elevation_gain': 200.0}
        self.assertEqual(calcular_carga_mecanica_actividad(sin_loss_none, k_bajada=0.5), 7.0)
        self.assertEqual(calcular_carga_mecanica_actividad(sin_loss_key, k_bajada=0.5), 7.0)

        # Distancia None segura
        self.assertEqual(calcular_carga_mecanica_actividad({'activity_type': 'Carrera', 'distance': None, 'elevation_loss': 0.0}), 0.0)

    def test_curvas_mecanicas_aisladas_y_hasta_ultima_fecha_global(self):
        self.assertEqual(calcular_curvas_mecanicas([]), [])

        actividades = [
            # Base pequeña inicial de carrera
            {'activity_type': 'Carrera', 'start_date': '2026-01-01T09:00:00', 'distance': 10000.0, 'elevation_loss': 0.0},
            # Mucho ciclismo en medio (no debe subir la carga mecánica)
            {'activity_type': 'Ciclismo', 'start_date': '2026-01-05T09:00:00', 'distance': 90000.0, 'elevation_loss': 1500.0},
            # Pico de trail el día 10 tras 9 días sin correr (sobrepasa cronico_minimo si se acumula)
            {'activity_type': 'Trail Running', 'start_date': '2026-01-10T09:00:00', 'distance': 25000.0, 'elevation_loss': 1200.0},
            # Actividad de pesas el día 12: la curva debe avanzar y decaer hasta el día 12
            {'activity_type': 'Entrenamiento con pesas', 'start_date': '2026-01-12T18:00:00', 'distance': 0.0, 'elevation_loss': 0.0},
        ]
        curvas = calcular_curvas_mecanicas(actividades, k_bajada=0.5, cronico_minimo=2.0, hasta_fecha='2026-01-12')

        self.assertEqual(len(curvas), 12)
        self.assertEqual(curvas[-1]['date'], '2026-01-12')
        # El día de ciclismo no genera carga mecánica
        self.assertEqual(curvas[4]['carga_mecanica'], 0.0)
        # El día 1 solo tenía crónica 10*(2/29)=0.69 < 2.0 -> acwr_mecanico debe ser None
        self.assertIsNone(curvas[0]['acwr_mecanico'])
        # El día del trail (10 ene): 25 + 6 = 31 unidades, pico claro > 1.5
        self.assertEqual(curvas[9]['carga_mecanica'], 31.0)
        self.assertGreater(curvas[9]['acwr_mecanico'], 1.5)
        # Del día 10 al día 12 sin impacto, la aguda y el ACWR decaen
        self.assertLess(curvas[11]['mecanica_aguda'], curvas[9]['mecanica_aguda'])

    def test_monotonia_y_strain_casos_y_ventana(self):
        # Semana vacía o nula
        self.assertEqual(calcular_monotonia_y_strain([]), {'carga_semanal': 0.0, 'monotonia': 0.0, 'strain': 0.0})
        self.assertEqual(calcular_monotonia_y_strain([0.0] * 7), {'carga_semanal': 0.0, 'monotonia': 0.0, 'strain': 0.0})

        # Semana variada con descansos -> monotonía baja (< 2.0)
        variada = calcular_monotonia_y_strain([12.0, 0.0, 15.0, 0.0, 10.0, 0.0, 20.0])
        self.assertLess(variada['monotonia'], 2.0)
        self.assertAlmostEqual(variada['carga_semanal'], 57.0)

        # Semana sin descansos y muy uniforme -> monotonía > 2.0
        monotona = calcular_monotonia_y_strain([10.0, 11.0, 10.0, 10.0, 11.0, 10.0, 10.0])
        self.assertGreater(monotona['monotonia'], 2.0)
        self.assertGreater(monotona['strain'], monotona['carga_semanal'])

        # 7 días idénticos > 0 (desviación 0) -> no falla y usa el tope
        identica = calcular_monotonia_y_strain([10.0] * 7, tope_sin_variacion=10.0)
        self.assertEqual(identica['monotonia'], 10.0)
        self.assertEqual(identica['strain'], 700.0)

    def test_agregar_monotonia_semanal_preserva_claves_y_maneja_none(self):
        serie = [{'date': f'2026-01-0{d}', 'carga_mecanica': 10.0 if d != 3 else None} for d in range(1, 8)]
        con_monotonia = agregar_monotonia_semanal(serie, clave_carga='carga_mecanica')

        self.assertEqual(len(con_monotonia), 7)
        for i in range(6):
            self.assertIsNone(con_monotonia[i]['monotonia'])
            self.assertEqual(con_monotonia[i]['date'], f'2026-01-0{i + 1}')

        self.assertEqual(con_monotonia[6]['carga_7d'], 60.0)
        self.assertIsNotNone(con_monotonia[6]['monotonia'])
        self.assertIsNotNone(con_monotonia[6]['strain'])

    def test_curvas_extiende_hasta_hoy_y_acepta_tipos_hasta_fecha(self):
        hoy = date.today()
        inicio = hoy - timedelta(days=4)
        acts_hoy = [{
            'activity_type': 'Carrera',
            'start_date': f'{inicio.isoformat()}T09:00:00',
            'moving_time': 3600,
            'avg_heart_rate': 175,
            'distance': 10000.0,
            'elevation_loss': 0.0,
        }]

        curva_cardio = calcular_curvas_entrenamiento(acts_hoy, lthr=175)
        curva_mecanica = calcular_curvas_mecanicas(acts_hoy)

        self.assertEqual(len(curva_cardio), 5)
        self.assertEqual(curva_cardio[-1]['date'], hoy.isoformat())
        self.assertLess(curva_cardio[-1]['atl'], curva_cardio[0]['atl'])

        self.assertEqual(len(curva_mecanica), 5)
        self.assertEqual(curva_mecanica[-1]['date'], hoy.isoformat())
        self.assertLess(curva_mecanica[-1]['mecanica_aguda'], curva_mecanica[0]['mecanica_aguda'])

        # Soporte para date, datetime, cadena ISO y no recorte si hasta_fecha < última actividad
        acts_enero = [
            {'activity_type': 'Carrera', 'start_date': '2026-01-01T09:00:00', 'moving_time': 3600, 'avg_heart_rate': 175, 'distance': 10000.0, 'elevation_loss': 0.0},
            {'activity_type': 'Carrera', 'start_date': '2026-01-05T09:00:00', 'moving_time': 1800, 'avg_heart_rate': 160, 'distance': 5000.0, 'elevation_loss': 0.0},
        ]
        self.assertEqual(len(calcular_curvas_entrenamiento(acts_enero, hasta_fecha=date(2026, 1, 7))), 7)
        self.assertEqual(len(calcular_curvas_mecanicas(acts_enero, hasta_fecha=datetime(2026, 1, 7, 18, 0))), 7)
        self.assertEqual(len(calcular_curvas_entrenamiento(acts_enero, hasta_fecha='2026-01-07T22:00:00')), 7)
        self.assertEqual(len(calcular_curvas_entrenamiento(acts_enero, hasta_fecha='2026-01-02')), 5)

    def test_monotonia_desviacion_muestral_tope_y_un_dia(self):
        # Desviación muestral (n - 1 = 6): media=20, varianza=400/6 -> monotonía=2.45 (vs 2.65 poblacional)
        cargas = [10.0, 20.0, 30.0, 10.0, 20.0, 30.0, 20.0]
        res = calcular_monotonia_y_strain(cargas)
        self.assertEqual(res['carga_semanal'], 140.0)
        self.assertEqual(res['monotonia'], 2.45)
        self.assertEqual(res['strain'], round(140.0 * (20.0 / math.sqrt(400.0 / 6.0)), 1))

        # Desviación muy pequeña distinta de cero -> debe acotarse al tope
        casi_identica = calcular_monotonia_y_strain([10.0] * 6 + [10.01], tope_sin_variacion=10.0)
        self.assertEqual(casi_identica['monotonia'], 10.0)
        self.assertEqual(casi_identica['strain'], 700.1)

        # Un único dato (n == 1) con carga > 0 -> no divide por (n - 1 = 0)
        un_dia = calcular_monotonia_y_strain([50.0], tope_sin_variacion=10.0)
        self.assertEqual(un_dia, {'carga_semanal': 50.0, 'monotonia': 10.0, 'strain': 500.0})

    def test_agregar_monotonia_semanal_usa_tss_por_defecto(self):
        cargas_tss = [100.0, 0.0, 80.0, 0.0, 90.0, 0.0, 110.0]
        serie = [
            {'date': f'2026-01-0{i + 1}', 'tss': tss, 'carga_mecanica': 0.0}
            for i, tss in enumerate(cargas_tss)
        ]
        resultado = agregar_monotonia_semanal(serie)
        self.assertEqual(resultado[-1]['carga_7d'], 380.0)
        self.assertGreater(resultado[-1]['monotonia'], 0.0)
        self.assertLess(resultado[-1]['monotonia'], 2.0)


if __name__ == '__main__':
    unittest.main()