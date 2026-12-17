import re
from datetime import date, datetime, timedelta

def extraer_benchmark_tag(nombre, descripcion=None):
    # Implement the logic to extract benchmark tag from nombre and descripcion
    for texto in (descripcion, nombre):
        match = re.search(r'#bench_([a-zA-Z0-9_-]+)', texto or '', re.IGNORECASE)
        if match:
            return f'bench_{match.group(1).lower()}'
    return None

def normalizar_benchmark_tag(valor):
    # Implement the logic to normalize benchmark tag
    if valor is None:
        return None
    limpio = valor.strip().lstrip('#').lower()
    if not limpio: 
        return None
    if limpio.startswith('bench_'): 
        slug = limpio[len('bench_'):]
    else:
        slug = limpio
    if re.fullmatch(r'[a-z0-9_-]+', slug):
        return f'bench_{slug}'
    else:
        raise ValueError("Invalid benchmark tag")

def calcular_factor_minetti(pendiente):
    # Implement the logic to calculate Minetti's factor
    g = max(-0.30, min(0.30, pendiente))
    coste = 155.4 * (g ** 5) - 30.4 * (g ** 4) - 43.3 * (g ** 3) + 46.3 * (g ** 2) + 19.5 * g + 3.6
    ratio = coste / 3.6
    return max(ratio, 0.85)

def _cerrar_tramo(tramo_actual, dist_tramo, alt_inicio, alt_fin, min_dist_pendiente=15.0):
    factor = 1.0
    if not tramo_actual:
        return []
    if dist_tramo >= min_dist_pendiente and alt_inicio is not None and alt_fin is not None:
        pendiente = (alt_fin - alt_inicio) / dist_tramo
        factor = calcular_factor_minetti(pendiente)
    return [{'dt': it['dt'], 'vel': it['vel'], 'v_gap': it['vel'] * factor, 'hr': it['hr']} for it in tramo_actual]

def segmentar_stream_gap(streams, tramo_metros=40.0, max_dt=5.0, min_vel=0.5):
    # Implement the logic to segment stream gaps
    if len(streams) < 2:
        return []
    t_anterior = datetime.fromisoformat(streams[0]['timestamp'])
    intervalos = []
    tramo_actual = []
    dist_tramo = 0.0
    alt_inicio = streams[0].get('altitude')
    alt_fin = streams[0].get('altitude')
    for p in streams[1:]:
        t_actual = datetime.fromisoformat(p['timestamp'])
        dt = (t_actual - t_anterior).total_seconds()
        t_anterior = t_actual
        vel = p.get('velocity')
        hr = p.get('heart_rate')
        alt = p.get('altitude')
        if dt <= 0 or dt > max_dt or vel is None or vel < min_vel or hr is None or hr <= 0:
            intervalos.extend(_cerrar_tramo(tramo_actual, dist_tramo, alt_inicio, alt_fin))
            tramo_actual = []
            dist_tramo = 0.0
            alt_inicio = alt
            alt_fin = None
            continue
        if alt_inicio is None and alt is not None:
            alt_inicio = alt
        if alt is not None:
            alt_fin = alt
        tramo_actual.append({'dt': dt, 'vel': vel, 'hr': hr})
        dist_tramo += vel * dt
        if dist_tramo >= tramo_metros:
            intervalos.extend(_cerrar_tramo(tramo_actual, dist_tramo, alt_inicio, alt_fin))
            tramo_actual = []
            dist_tramo = 0.0
            alt_inicio = alt_fin
            alt_fin = None
    if tramo_actual:
        intervalos.extend(_cerrar_tramo(tramo_actual, dist_tramo, alt_inicio, alt_fin))
    return intervalos

def _resolver_warmup_seg(duracion_mov_seg, warmup_min=None):
    if warmup_min is None:
        if duracion_mov_seg >= 30*60:
            warmup_min = 10
        elif duracion_mov_seg >= 15*60:
            warmup_min = 5
        elif duracion_mov_seg < 15*60:
            warmup_min = 0
    return max(0.0, warmup_min) * 60

def _dividir_por_tiempo(intervalos, corte_seg):
    if corte_seg <= 0:
        return ([], list(intervalos))
    acumulado = 0.0
    antes = []
    despues = []
    for i in intervalos:
        dt = i['dt']
        if acumulado >= corte_seg:
            despues.append(i)
        elif acumulado + dt <= corte_seg:
            antes.append(i)
        elif acumulado < corte_seg < acumulado + dt:
            dt_antes = corte_seg - acumulado
            dt_despues = dt - dt_antes
            antes.append({**i, 'dt': dt_antes})
            despues.append({**i, 'dt': dt_despues})
        acumulado += dt
    return (antes, despues)

def _calcular_metricas_bloque(intervalos):
    tiempo = sum(it['dt'] for it in intervalos)
    if not intervalos or tiempo <= 0:
        return None
    vel_media = sum(it['vel'] * it['dt'] for it in intervalos) / tiempo
    v_gap_media = sum(it['v_gap'] * it['dt'] for it in intervalos) / tiempo
    fc_media = sum(it['hr'] * it['dt'] for it in intervalos) / tiempo
    if fc_media <= 0:
        return None
    ef = (v_gap_media * 60.0) / fc_media
    return {
        'tiempo_seg': tiempo,
        'vel_media': vel_media,
        'v_gap_media': v_gap_media,
        'fc_media': fc_media,
        'ef': ef
    }

def analizar_sesion_benchmark(actividad, streams, warmup_min=None, min_min_pahr=10):
    if actividad.get('activity_type') not in ('Carrera', 'Trail Running'):
        return {'soportado': False, 'sin_streams': False, 'ef': None, 'pa_hr': None}
    intervalos = segmentar_stream_gap(streams)
    duracion_mov_seg = sum(it['dt'] for it in intervalos)
    warmup_seg = _resolver_warmup_seg(duracion_mov_seg, warmup_min)
    _, bloque_estable = _dividir_por_tiempo(intervalos, warmup_seg)
    metricas = _calcular_metricas_bloque(bloque_estable)

    if metricas is None:
        return {'soportado': True, 'sin_streams': duracion_mov_seg <= 0, 'ef': None, 'pa_hr': None, 'warmup_aplicado_min': round(warmup_seg / 60.0, 1)}
    pa_hr = None
    if metricas['tiempo_seg'] >= min_min_pahr * 60:
        mitad1, mitad2 = _dividir_por_tiempo(bloque_estable, metricas['tiempo_seg'] / 2.0)
        m1 = _calcular_metricas_bloque(mitad1) 
        m2 = _calcular_metricas_bloque(mitad2)
        if m1 and m2 and m1['ef'] > 0:
            pa_hr = round(((m1['ef'] - m2['ef']) / m1['ef']) * 100.0, 2)
            
    return {
        'soportado': True, 
        'sin_streams': False, 
        'ef': round(metricas['ef'], 2), 
        'pa_hr': pa_hr, 
        'fc_media': round(metricas['fc_media'], 1), 
        'ritmo_real_seg_km': round(1000.0 / metricas['vel_media']), 
        'ritmo_gap_seg_km': round(1000.0 / metricas['v_gap_media']),
        'tiempo_mov_total_seg': round(duracion_mov_seg, 1),
        'tiempo_analizado_seg': round(metricas['tiempo_seg'], 1),
        'warmup_aplicado_min': round(warmup_seg / 60.0, 1)
        }

def comparar_benchmarks(repeticiones, wellness_por_fecha, limite=6, warmup_min=None):
    if not repeticiones or limite <= 0: 
        return []
    filas = []
    repeticiones = repeticiones[-limite:]
    for r in repeticiones:
        act = r['actividad']
        streams = r['streams'] 
        analisis = analizar_sesion_benchmark(act, streams, warmup_min=warmup_min)
        fecha_act = act['start_date'][:10]
        fecha_sig = (date.fromisoformat(fecha_act) + timedelta(days=1)).isoformat()
        wellness_sig = wellness_por_fecha.get(fecha_sig) if wellness_por_fecha else None
        filas.append({ 
            'id': act.get('id'), 
            'name': act.get('name'), 
            'date': fecha_act, 
            'activity_type': act.get('activity_type'), 
            'distance': act.get('distance'), 
            'rpe': act.get('rpe'), 
            'soreness': act.get('soreness'), 
            'soreness_note': act.get('soreness_note'), 
            **analisis, 
            'wellness_siguiente': wellness_sig })
    return filas