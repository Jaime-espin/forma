from flask import Blueprint, render_template, request, redirect, url_for
from datetime import date, datetime, timedelta
from app.database.database import actualizar_feedback_actividad, obtener_actividades, obtener_actividad_por_id, obtener_streams_actividad, actualizar_benchmark_tag, obtener_actividades_benchmark, obtener_tags_benchmark, obtener_wellness_por_fechas
from app.ingesta.stream_importer import importar_stream_actividad
from app.database.database import obtener_actividades_cronologicas, obtener_resumen_volumen, obtener_volumen_semanal
from app.models.training_load import calcular_curvas_entrenamiento
from app.ingesta.fit_importer import sincronizar_incoming
from app.ingesta.intervals_importer import sincronizar_intervals, sincronizar_wellness
from app.models.benchmarks import analizar_sesion_benchmark, comparar_benchmarks, normalizar_benchmark_tag

# 1. Definimos el Blueprint
# 'activities': nombre interno del blueprint
# __name__: para ubicar el módulo
activities_bp = Blueprint('activities', __name__)

# 2. Asignamos rutas con @activities_bp.route
@activities_bp.route('/')
def index():
    sincronizar_incoming()
    actividades = obtener_actividades_cronologicas()
    curvas = calcular_curvas_entrenamiento(actividades)
    dias = request.args.get('dias', default=28, type=int)
    volumen = obtener_resumen_volumen(dias)
    volumen_semanal = obtener_volumen_semanal(num_semanas=16)

    metrics = curvas[-1] if curvas else {'ctl': 0, 'atl': 0, 'tsb': 0, 'tss': 0, 'date': '-', 'acwr': None}

    return render_template('dashboard.html', metrics=metrics, chart_data=curvas, lthr=175, volumen=volumen, dias_volumen=dias, volumen_semanal=volumen_semanal)

@activities_bp.route('/activities')
def ver_actividades():
    # Esta función se ejecutará CADA VEZ que alguien visite /activities
    sincronizar_incoming()
    actividades = obtener_actividades()
    return render_template('activities.html', actividades=actividades)

@activities_bp.route('/sync', methods=['POST'])
def sincronizar():
    try:
        sincronizar_incoming()
        importadas = sincronizar_intervals()
        wellness_importadas = sincronizar_wellness()
        mensaje = f'Sincronización completada: {importadas} actividades y {wellness_importadas} registros de wellness desde Intervals.icu.'
        estado = 'ok'
    except Exception as e:
        mensaje = f'Error al sincronizar: {e}'
        estado = 'error'
    return redirect(url_for('activities.index', sync_msg=mensaje, sync_status=estado))

#Usuario hace clic en /activities/20995501852
#                       │
#                       ▼
#Flask ejecuta detalle_actividad(id=20995501852)
#                       │
#  1. ¿Existen ya streams en la tabla `streams` para este activity_id?
#         │
#         ├── NO ──→ ¿Tiene `stream_filename`? (.fit.gz)
#         │               │
#         │               └── Sí ──→ Llamamos a importar_stream_actividad()
#         │                          (Descomprime el FIT, extrae puntos y los guarda en SQLite)
#         │
#         └── SÍ ──→ Ya están cacheados en SQLite, ¡consulta instantánea!
#                       │
#  2. Traer los puntos de pulso, altitud y velocidad de la tabla `streams`.
#                       │
#  3. Renderizar template `templates/activity_detail.html` con las métricas y la gráfica.

@activities_bp.route('/activities/<int:activity_id>')
def detalle_actividad(activity_id):
    actividad = obtener_actividad_por_id(activity_id)
    streams = None
    if not actividad:
        return "Actividad no encontrada", 404
    else:
        streams = _obtener_o_importar_streams(actividad)
    # Preparar datos para la gráfica (con submuestreo para que vuele)
    chart_labels = []
    chart_hr = []
    chart_alt = []

    if streams:
        # Si hay más de 600 puntos, tomamos un salto (step) para quedarnos con ~500 puntos
        paso = max(1, len(streams) // 500)
        puntos_muestreados = streams[::paso]

        for i, p in enumerate(puntos_muestreados):
            # i * paso representa los segundos transcurridos
            segundos = i * paso
            minutos = segundos // 60
            seg_restantes = segundos % 60
            chart_labels.append(f"{minutos}:{seg_restantes:02d}")
            chart_hr.append(p.get('heart_rate'))
            chart_alt.append(round(p['altitude'], 1) if p.get('altitude') is not None else None)

    benchmark_analisis = analizar_sesion_benchmark(actividad, streams) if streams else None
    return render_template(
        'activity_detail.html',
        actividad=actividad,
        streams=streams,
        chart_labels=chart_labels,
        chart_hr=chart_hr,
        chart_alt=chart_alt,
        benchmark_analisis=benchmark_analisis,
        tags_benchmark=obtener_tags_benchmark()
    )

@activities_bp.route('/activities/<int:activity_id>/feedback', methods=['POST'])
def feedback_actividad(activity_id):
    if not obtener_actividad_por_id(activity_id):
        return "Actividad no encontrada", 404

    rpe = request.form.get('rpe', type=int)
    soreness = request.form.get('soreness', type=int)
    soreness_note = (request.form.get('soreness_note') or '').strip() or None

    if (rpe is not None and not (1 <= rpe <= 10)) or (soreness is not None and not (0 <= soreness <= 3)):
        return redirect(url_for('activities.detalle_actividad', activity_id=activity_id, sync_msg='Valores de feedback fuera de rango', sync_status='error'))
    else:
        actualizar_feedback_actividad(activity_id, rpe, soreness, soreness_note)
        return redirect(url_for('activities.detalle_actividad', activity_id=activity_id, sync_msg='Feedback guardado.', sync_status='ok'))

def _obtener_o_importar_streams(actividad):
    streams = obtener_streams_actividad(actividad['id'])
    stream_file = actividad.get('stream_filename')
    if not streams and stream_file:
        # Solo intentamos con FIT por ahora
        if stream_file.endswith('.fit') or stream_file.endswith('.fit.gz'):
            try:
                importar_stream_actividad(actividad['id'], stream_file)
                streams = obtener_streams_actividad(actividad['id'])
            except Exception as e:
                print(f"Error al importar stream {stream_file}: {e}")
    return streams

@activities_bp.route('/activities/<int:activity_id>/benchmark', methods=['POST'])
def etiquetar_benchmark(activity_id):
    if not obtener_actividad_por_id(activity_id):
        return "Actividad no encontrada", 404
    tag_raw = request.form.get('benchmark_tag')
    try: 
        tag = normalizar_benchmark_tag(tag_raw)
        actualizar_benchmark_tag(activity_id, tag)
        return redirect(url_for('activities.detalle_actividad', activity_id=activity_id, sync_msg= f'Benchmark #{tag} guardado.' if tag else 'Etiqueta benchmark eliminada.', sync_status='ok'))
    except ValueError as e:
        return redirect(url_for('activities.detalle_actividad', activity_id=activity_id, sync_msg=str(e), sync_status='error'))


@activities_bp.route('/benchmarks', methods=['GET'])
def ver_benchmarks():
    tags_disponibles = obtener_tags_benchmark()
    tag_param = (request.args.get('tag') or '').strip().lstrip('#').lower()
    if tag_param:
        tag_activo = tag_param
    elif tags_disponibles:
        tag_activo = tags_disponibles[0]
    else:
        tag_activo = None
    limite = max(1, min(12, request.args.get('limite', default=6, type=int)))
    warmup_param = request.args.get('warmup', default='auto')
    if warmup_param in ('0', '5', '10'):
        warmup_min = int(warmup_param)
    else:
        warmup_min = None 
        warmup_param = 'auto'
    if tag_activo:
        actividades = obtener_actividades_benchmark(tag_activo, limite=limite)
        repeticiones = [{'actividad': act, 'streams': _obtener_o_importar_streams(act)} for act in actividades]
        fechas_sig = [(date.fromisoformat(act['start_date'][:10]) + timedelta(days=1)).isoformat() for act in actividades]
        wellness = obtener_wellness_por_fechas(fechas_sig)
        comparativa = comparar_benchmarks(repeticiones, wellness, limite=limite, warmup_min=warmup_min)
    else:
        comparativa = []
    return render_template('benchmarks.html', tags_disponibles=tags_disponibles, tag_activo=tag_activo, warmup_param=warmup_param, limite=limite, comparativa=comparativa)