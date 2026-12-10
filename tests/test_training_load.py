import unittest
from app.models.training_load import calcular_tss_actividad, calcular_curvas_entrenamiento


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
        curvas = calcular_curvas_entrenamiento(actividades, lthr=175)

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
        curvas = calcular_curvas_entrenamiento(actividades, lthr=175, ctl_minimo=10.0)
        self.assertIsNone(curvas[0]['acwr'])

    def test_acwr_calculado_y_decaimiento(self):
        # 10 días seguidos de 1h al LTHR para superar ctl_minimo=10.0
        actividades = [
            {'start_date': f'2026-01-{dia:02d}T10:00:00', 'moving_time': 3600, 'avg_heart_rate': 175}
            for dia in range(1, 11)
        ]
        # Añadimos dos días después para observar descenso en descanso
        actividades.append({'start_date': '2026-01-12T10:00:00', 'moving_time': 600, 'avg_heart_rate': 140})

        curvas = calcular_curvas_entrenamiento(actividades, lthr=175, ctl_minimo=10.0)
        dia_pico = curvas[9]   # día 10 tras carga intensa continua
        dia_descanso = curvas[10]  # día 11 sin entrenar

        self.assertIsNotNone(dia_pico['acwr'])
        self.assertGreater(dia_pico['acwr'], 1.3)
        self.assertEqual(dia_pico['acwr'], round(dia_pico['acwr'], 2))
        self.assertLess(dia_descanso['acwr'], dia_pico['acwr'])


if __name__ == '__main__':
    unittest.main()