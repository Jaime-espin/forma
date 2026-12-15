import math
from datetime import date, datetime, timedelta

def calcular_tss_actividad(actividad, lthr = 175):
    """
    Calcula el hrTSS (Heart Rate Training Stress Score) de una actividad.
    
    Fórmula: (tiempo_segundos * (FC_media / LTHR)^2 * 100) / 3600
    - LTHR: Lactate Threshold Heart Rate (pulso en umbral de lactato, ~175 bpm).
    - Una sesión de 1h exactamente a ritmo de umbral equivale a 100 TSS.
    - Si no hay datos de pulso o tiempo, se asigna 0.0 TSS.
    """

    avg_heart_rate = actividad.get('avg_heart_rate')
    if not avg_heart_rate:
        return 0.0
    moving_time = actividad.get('moving_time')
    if not moving_time:
        return 0.0
    
    return round((moving_time * math.pow(avg_heart_rate / lthr, 2)*100)/3600,1)

def calcular_curvas_entrenamiento(actividades, lthr=175, ctl_minimo=10.0, hasta_fecha=None):
    """
    Modela las curvas de Banister / Coggan (CTL, ATL, TSB) día a día.
    
    Conceptos clave:
    - CTL (Chronic Training Load / Fitness): media exponencial de ~42 días.
    - ATL (Acute Training Load / Fatiga): media exponencial de ~7 días.
    - TSB (Training Stress Balance / Forma): CTL - ATL.
      * TSB > 0: Estado descansado / frescura (ideal para competir: +5 a +20).
      * TSB < 0: Estado de fatiga / acumulación de carga.
    - TSS (Training Stress Score): carga de entrenamiento de una actividad.

    - ACWR (Acute:Chronic Workload Ratio): ATL / CTL, usado en prevención de lesiones.
    """

    if not actividades:
        return []

    # 1. Agrupar TSS por fecha (un día puede tener 0, 1 o varias actividades)
    tss_por_dia = {}
    
    for actividad in actividades:
        tss = calcular_tss_actividad(actividad, lthr)
        fecha = actividad.get('start_date')[:10] # 'YYYY-MM-DD'
        tss_por_dia[fecha] = tss_por_dia.get(fecha, 0.0) + tss
    fecha_ultima = datetime.strptime(actividades[-1]['start_date'][:10], '%Y-%m-%d').date()

    # 2. Definir el rango continuo desde el primer hasta el último día
    dia_actual = datetime.strptime(actividades[0]['start_date'][:10], '%Y-%m-%d').date()
    dia_fin = _resolver_fecha_fin(fecha_ultima, hasta_fecha)

    # 3. Constantes de decaimiento diario (EMA):
    # decay = e^(-1 / constante_dias)
    decay_ctl = math.exp(-1.0 / 42.0) # ~0.976 (el fitness decae despacio)

    decay_atl = math.exp(-1.0 / 7.0) # ~0.867 (la fatiga decae rápido)
    ctl = 0.0
    atl = 0.0
    curvas = []


    # 4. Iterar día a día para que los días de descanso (TSS=0) decaigan la carga
    while dia_actual <= dia_fin:
        dia_str = dia_actual.strftime('%Y-%m-%d')
        tss_hoy = tss_por_dia.get(dia_str, 0.0)
        ctl = ctl*decay_ctl + tss_hoy * (1.0 - decay_ctl)
        atl = atl * decay_atl + tss_hoy * (1.0 - decay_atl)

        tsb = ctl - atl

        curvas.append({
            'date': dia_str, 
            'tss': round(tss_hoy, 1), 
            'ctl': round(ctl, 1), 
            'atl': round(atl, 1), 
            'tsb': round(tsb, 1),
            'acwr': round(atl / ctl, 2) if ctl >= ctl_minimo else None
        })
        dia_actual += timedelta(days=1)

    return curvas

def calcular_carga_mecanica_actividad(actividad, k_bajada=0.5, deportes_impacto=('Carrera', 'Trail Running')):
    if actividad.get('activity_type') not in deportes_impacto:
        return 0.0
    distance_km = (actividad.get('distance') or 0.0) / 1000.0
    bajada = actividad.get('elevation_loss')
    if bajada is None:
        bajada = actividad.get('elevation_gain') or 0.0
    return round(distance_km + k_bajada * (bajada / 100.0), 2)

def calcular_curvas_mecanicas(actividades, k_bajada=0.5, dias_agudo=7, dias_cronico=28, cronico_minimo=2.0, deportes_impacto=('Carrera', 'Trail Running'), hasta_fecha=None):
    if not actividades:
        return []

    carga_por_dia = {}
        
    for actividad in actividades:
        carga = calcular_carga_mecanica_actividad(actividad, k_bajada, deportes_impacto)
        fecha = actividad.get('start_date')[:10] # 'YYYY-MM-DD'
        carga_por_dia[fecha] = carga_por_dia.get(fecha, 0.0) + carga

    fecha_ultima = datetime.strptime(actividades[-1]['start_date'][:10], '%Y-%m-%d').date()

    dia_actual = datetime.strptime(actividades[0]['start_date'][:10], '%Y-%m-%d').date()
    dia_fin = _resolver_fecha_fin(fecha_ultima, hasta_fecha)

    lambda_aguda = 2.0 / (dias_agudo + 1)
    lambda_cronica = 2.0 / (dias_cronico + 1)

    aguda = 0.0
    cronica = 0.0
    curvas = []


    # 4. Iterar día a día para que los días de descanso (TSS=0) decaigan la carga
    while dia_actual <= dia_fin:
        dia_str = dia_actual.strftime('%Y-%m-%d')
        carga_hoy = carga_por_dia.get(dia_str, 0.0)
        aguda = carga_hoy * lambda_aguda + aguda * (1.0 - lambda_aguda)
        cronica = carga_hoy * lambda_cronica + cronica * (1.0 - lambda_cronica)
        acwr = round(aguda / cronica, 2) if cronica > 0 and cronica >= cronico_minimo else None

        curvas.append({
            'date': dia_str, 
            'carga_mecanica': round(carga_hoy, 2), 
            'mecanica_aguda': round(aguda, 2), 
            'mecanica_cronica': round(cronica, 2), 
            'acwr_mecanico': acwr
        })
        dia_actual += timedelta(days=1)

    return curvas
            
def calcular_monotonia_y_strain(cargas_diarias, tope_sin_variacion=10.0):
    carga_semanal = sum(cargas_diarias)
    n = len(cargas_diarias)
    if n == 0 or carga_semanal <= 0:
        return {'carga_semanal': 0.0, 'monotonia': 0.0, 'strain': 0.0}
    elif n == 1:
        monotonia = tope_sin_variacion
    elif n > 1:
        media = carga_semanal / n
        varianza = sum((carga - media) ** 2 for carga in cargas_diarias)/(n-1)
        desviacion = math.sqrt(varianza)
        if desviacion == 0:
            monotonia = tope_sin_variacion
        else:
            monotonia = min(media / desviacion, tope_sin_variacion)

    strain = carga_semanal * monotonia

    return {'carga_semanal': round(carga_semanal, 2), 'monotonia': round(monotonia, 2), 'strain': round(strain, 1)}

def agregar_monotonia_semanal(curvas, clave_carga='tss'):
    resultado = []
    for i, dia in enumerate(curvas):
        if i<6:
            resultado.append({
                **dia,
                'carga_7d': None, 
                'monotonia': None, 
                'strain': None
            })
        elif i>=6:
            cargas_semanales = [(curvas[j].get(clave_carga) or 0.0) for j in range(i-6, i+1)]
            monotonia_semanal = calcular_monotonia_y_strain(cargas_semanales)
            resultado.append({
                **dia,
                'carga_7d': monotonia_semanal['carga_semanal'],
                'monotonia': monotonia_semanal['monotonia'],
                'strain': monotonia_semanal['strain']
            })
    return resultado

def _resolver_fecha_fin(fecha_ultima_act, hasta_fecha = None):
    if hasta_fecha is None:
        fecha_objetivo = date.today()
    elif isinstance(hasta_fecha, datetime):
        fecha_objetivo = hasta_fecha.date()
    elif isinstance(hasta_fecha, date):
        fecha_objetivo = hasta_fecha
    elif isinstance(hasta_fecha, str):
        fecha_objetivo = datetime.strptime(hasta_fecha[:10], '%Y-%m-%d').date()
    
    return max(fecha_ultima_act, fecha_objetivo)