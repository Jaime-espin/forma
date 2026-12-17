import unittest
from datetime import datetime, timedelta

from app.models.benchmarks import (
    _dividir_por_tiempo,
    _resolver_warmup_seg,
    analizar_sesion_benchmark,
    calcular_factor_minetti,
    comparar_benchmarks,
    extraer_benchmark_tag,
    normalizar_benchmark_tag,
    segmentar_stream_gap,
)


def _crear_stream_sintetico(bloques, inicio='2026-12-01T08:00:00'):
    """
    Construye un stream cronológico a partir de bloques:
    cada tupla es (num_puntos, dt_seg, vel_mps, hr, alt_inicial, alt_paso).
    """
    t = datetime.fromisoformat(inicio)
    puntos = [{
        'timestamp': t.isoformat(),
        'velocity': bloques[0][2],
        'heart_rate': bloques[0][3],
        'altitude': bloques[0][4],
    }]
    for num_puntos, dt_seg, vel, hr, alt_inicial, alt_paso in bloques:
        alt = alt_inicial
        for idx in range(num_puntos):
            t += timedelta(seconds=dt_seg)
            if alt is not None and alt_paso:
                alt = alt_inicial + (idx + 1) * alt_paso
            puntos.append({
                'timestamp': t.isoformat(),
                'velocity': vel,
                'heart_rate': hr,
                'altitude': alt,
            })
    return puntos


class TestBenchmarks(unittest.TestCase):

    def test_extraer_y_normalizar_benchmark_tag(self):
        self.assertEqual(
            extraer_benchmark_tag('Rodaje #carrera', 'Control en pista #Bench_Z2'),
            'bench_z2',
        )
        self.assertEqual(
            extraer_benchmark_tag('Test #bench_subida-1k', None),
            'bench_subida-1k',
        )
        # Hashtags genéricos sin prefijo #bench_ deben ignorarse
        self.assertIsNone(extraer_benchmark_tag('Carrera #benchmark', 'Rodaje #umbral'))
        self.assertIsNone(extraer_benchmark_tag(None, None))

        # Normalización manual en formulario (sin que lstrip se coma letras del slug)
        self.assertEqual(normalizar_benchmark_tag('#bench_Umbral'), 'bench_umbral')
        self.assertEqual(normalizar_benchmark_tag('bench_bajada'), 'bench_bajada')
        self.assertEqual(normalizar_benchmark_tag('enlace'), 'bench_enlace')
        self.assertIsNone(normalizar_benchmark_tag(None))
        self.assertIsNone(normalizar_benchmark_tag('   '))
        self.assertIsNone(normalizar_benchmark_tag('#'))

        for invalida in ('#bench_', 'bench con espacios', 'bad@tag'):
            with self.assertRaises(ValueError):
                normalizar_benchmark_tag(invalida)

    def test_calcular_factor_minetti_limites_y_suelo(self):
        self.assertAlmostEqual(calcular_factor_minetti(0.0), 1.0, places=6)
        self.assertAlmostEqual(calcular_factor_minetti(0.10), 5.968214 / 3.6, places=4)

        # Clamp estricto en [-0.30, +0.30] sin explosión polinómica
        self.assertAlmostEqual(
            calcular_factor_minetti(0.80),
            calcular_factor_minetti(0.30),
            places=6,
        )
        # Suelo en bajada: 0.85
        self.assertEqual(calcular_factor_minetti(-0.15), 0.85)
        self.assertEqual(calcular_factor_minetti(-0.80), 0.85)

    def test_segmentar_stream_gap_suavizado_pausas_y_sin_altitud(self):
        # 14s a 3.0 m/s = 42m (cierra un tramo de ~40m); el escalón de 1m ocurre en sec=10
        t0 = datetime(2026, 12, 1, 9, 0, 0)
        stream_escalon = [{'timestamp': t0.isoformat(), 'velocity': 3.0, 'heart_rate': 145, 'altitude': 500.0}]
        for sec in range(1, 15):
            alt = 501.0 if sec >= 10 else 500.0
            stream_escalon.append({
                'timestamp': (t0 + timedelta(seconds=sec)).isoformat(),
                'velocity': 3.0,
                'heart_rate': 145,
                'altitude': alt,
            })

        intervalos = segmentar_stream_gap(stream_escalon, tramo_metros=40.0)
        self.assertEqual(len(intervalos), 14)
        # Pendiente suavizada sobre los 42m = 1 / 42 = 0.0238 (no 1 / 3 = 0.333 en sec=10)
        factor_esperado = calcular_factor_minetti(1.0 / 42.0)
        for it in intervalos:
            self.assertAlmostEqual(it['v_gap'], 3.0 * factor_esperado, places=4)

        # Pausa larga (dt=25s > 5s) con deriva de altitud (+30m) + parada (vel=0.2 < 0.5):
        # No debe sumar tiempo parado ni contaminar pendiente entre antes y después de la pausa
        t = t0
        stream_pausa = [
            {'timestamp': t.isoformat(), 'velocity': 3.0, 'heart_rate': 140, 'altitude': 500.0},
            {'timestamp': (t + timedelta(seconds=1)).isoformat(), 'velocity': 3.0, 'heart_rate': 140, 'altitude': 500.0},
            {'timestamp': (t + timedelta(seconds=2)).isoformat(), 'velocity': 3.0, 'heart_rate': 140, 'altitude': 500.0},
            # Parada explícita por velocidad baja
            {'timestamp': (t + timedelta(seconds=3)).isoformat(), 'velocity': 0.2, 'heart_rate': 135, 'altitude': 500.0},
            # Pausa de 25s y salto de altitud a 530m
            {'timestamp': (t + timedelta(seconds=28)).isoformat(), 'velocity': 3.0, 'heart_rate': 140, 'altitude': 530.0},
            {'timestamp': (t + timedelta(seconds=29)).isoformat(), 'velocity': 3.0, 'heart_rate': 140, 'altitude': 530.0},
        ]
        ints_pausa = segmentar_stream_gap(stream_pausa, tramo_metros=40.0, max_dt=5.0, min_vel=0.5)
        self.assertEqual(len(ints_pausa), 3)  # solo t=1, t=2 y t=29 son intervalos activos válidos
        self.assertTrue(all(it['v_gap'] == 3.0 for it in ints_pausa))

        # Stream sin altitud -> factor 1.0 (v_gap == vel)
        stream_sin_alt = _crear_stream_sintetico([(10, 1, 4.0, 160, None, 0)])
        ints_sin_alt = segmentar_stream_gap(stream_sin_alt)
        self.assertEqual(len(ints_sin_alt), 10)
        self.assertEqual(ints_sin_alt[0]['v_gap'], 4.0)

    def test_warmup_automatico_y_division_estricta_por_tiempo(self):
        self.assertEqual(_resolver_warmup_seg(14 * 60), 0.0)
        self.assertEqual(_resolver_warmup_seg(15 * 60), 300.0)
        self.assertEqual(_resolver_warmup_seg(29 * 60), 300.0)
        self.assertEqual(_resolver_warmup_seg(30 * 60), 600.0)
        self.assertEqual(_resolver_warmup_seg(45 * 60, warmup_min=0), 0.0)
        self.assertEqual(_resolver_warmup_seg(45 * 60, warmup_min=-3), 0.0)

        # Corte en medio de un intervalo de dt=4s debe dividir proporcionalmente
        antes, despues = _dividir_por_tiempo(
            [{'dt': 4.0, 'vel': 3.0, 'v_gap': 3.0, 'hr': 150}, {'dt': 2.0, 'vel': 3.0, 'v_gap': 3.0, 'hr': 150}],
            corte_seg=2.5,
        )
        self.assertEqual(sum(x['dt'] for x in antes), 2.5)
        self.assertEqual(sum(x['dt'] for x in despues), 3.5)

        # Muestreo irregular: 300 ptos a 2s (600s, HR 140) + 600 ptos a 1s (600s, HR 160)
        # Si dividiera por índice quedarían mezclados; por tiempo real EF1=180/140, EF2=180/160 -> Pa:Hr = 12.5%
        stream_irregular = _crear_stream_sintetico([
            (300, 2, 3.0, 140, 100.0, 0.0),
            (600, 1, 3.0, 160, 100.0, 0.0),
        ])
        res = analizar_sesion_benchmark(
            {'activity_type': 'Carrera'},
            stream_irregular,
            warmup_min=0,
        )
        self.assertTrue(res['soportado'])
        self.assertAlmostEqual(res['pa_hr'], 12.5, places=2)

    def test_analizar_sesion_benchmark_estable_corta_vacia_y_ciclismo(self):
        # 35 min estables en llano -> warmup automático 10 min, 25 min analizados, Pa:Hr = 0.0
        stream_estable = _crear_stream_sintetico([(35 * 60, 1, 3.5, 150, 100.0, 0.0)])
        res_ok = analizar_sesion_benchmark({'activity_type': 'Trail Running'}, stream_estable)
        self.assertTrue(res_ok['soportado'])
        self.assertFalse(res_ok['sin_streams'])
        self.assertEqual(res_ok['warmup_aplicado_min'], 10.0)
        self.assertEqual(res_ok['tiempo_mov_total_seg'], 2100.0)
        self.assertEqual(res_ok['tiempo_analizado_seg'], 1500.0)
        self.assertEqual(res_ok['ef'], 1.4)  # (3.5 * 60) / 150 = 1.40
        self.assertEqual(res_ok['pa_hr'], 0.0)
        self.assertEqual(res_ok['ritmo_real_seg_km'], 286)

        # Sesión corta (8 min): EF válido pero Pa:Hr None (< 10 min mínimos)
        stream_corto = _crear_stream_sintetico([(8 * 60, 1, 4.0, 160, 50.0, 0.0)])
        res_corto = analizar_sesion_benchmark({'activity_type': 'Carrera'}, stream_corto)
        self.assertEqual(res_corto['warmup_aplicado_min'], 0.0)
        self.assertEqual(res_corto['ef'], 1.5)
        self.assertIsNone(res_corto['pa_hr'])

        # Sin streams válidos
        res_vacio = analizar_sesion_benchmark({'activity_type': 'Carrera'}, [])
        self.assertTrue(res_vacio['sin_streams'])
        self.assertIsNone(res_vacio['ef'])

        # Ciclismo no soportado en Fase 3 aunque tenga streams
        res_bici = analizar_sesion_benchmark({'activity_type': 'Ciclismo'}, stream_estable)
        self.assertFalse(res_bici['soportado'])
        self.assertIsNone(res_bici['ef'])
        self.assertIsNone(res_bici['pa_hr'])

    def test_comparar_benchmarks_limite_y_wellness_dia_siguiente(self):
        stream_ok = _crear_stream_sintetico([(20 * 60, 1, 3.0, 150, 100.0, 0.0)])
        repeticiones = [
            {
                'actividad': {
                    'id': i,
                    'name': f'Bench {i}',
                    'start_date': f'2026-12-0{i}T09:00:00',
                    'activity_type': 'Carrera',
                    'distance': 4000.0,
                    'rpe': 5 + (i % 3),
                    'soreness': 0,
                    'soreness_note': None,
                },
                'streams': stream_ok,
            }
            for i in range(1, 8)
        ]
        wellness = {
            '2026-12-07': {'date': '2026-12-07', 'hrv': 68.0, 'resting_hr': 53, 'sleep_hours': 8.3},
            '2026-12-08': {'date': '2026-12-08', 'hrv': 61.0, 'resting_hr': 56, 'sleep_hours': 7.1},
        }

        self.assertEqual(comparar_benchmarks([], wellness), [])
        self.assertEqual(comparar_benchmarks(repeticiones, wellness, limite=0), [])

        filas = comparar_benchmarks(repeticiones, wellness, limite=6)
        self.assertEqual([f['id'] for f in filas], [2, 3, 4, 5, 6, 7])
        # Repetición del día 2026-12-06 cruza con wellness del 2026-12-07
        rep6 = next(f for f in filas if f['id'] == 6)
        self.assertEqual(rep6['wellness_siguiente']['hrv'], 68.0)
        # Repetición del día 2026-12-02 sin wellness al día siguiente -> None
        rep2 = next(f for f in filas if f['id'] == 2)
        self.assertIsNone(rep2['wellness_siguiente'])


if __name__ == '__main__':
    unittest.main()
