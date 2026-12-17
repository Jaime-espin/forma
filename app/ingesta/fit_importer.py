import os, gzip, fitparse, glob
from datetime import datetime, timezone
from app.ingesta.stream_importer import extraer_puntos_fit
from app.models.training_load import calcular_tss_actividad
from app.database.database import insertar_actividades
from app.models.benchmarks import extraer_benchmark_tag
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

ACTIVIDAD = {
    'ID de actividad': 'id',
    'Fecha de la actividad': 'start_date', 
    'Nombre de la actividad': 'name',
    'Tipo de actividad': 'activity_type', 
    'Descripción de la actividad': 'description',
    'Tiempo transcurrido': 'elapsed_time', 
    'Distancia': 'total_distance', 
    'Frecuencia cardiaca máxima': 'max_heart_rate', 
    'Esfuerzo Relativo': 'relative_effort',  
    'Nombre del archivo': 'stream_filename',  
    'Tiempo en movimiento': 'moving_time', 
    'Velocidad máxima': 'max_speed', 
    'Velocidad promedio': 'avg_speed', 
    'Desnivel positivo': 'elevation_gain', 
    'Frecuencia cardiaca máxima': 'max_heart_rate', 
    'Frecuencia cardiaca promedio': 'avg_heart_rate', 
    'Calorías': 'calories', 
}

"""{'sport': 'cycling', 'sub_sport': 'road', 'start_time': datetime.datetime(2026, 11, 20, 12, 42, 30), 
'timestamp': datetime.datetime(2026, 11, 20, 14, 3, 38), 'total_elapsed_time': 4868.01, 
'total_timer_time': 4633.92, 'total_distance': 31163.86, 'total_calories': 609, 'max_heart_rate': 163, 
'min_heart_rate': 105, 'avg_heart_rate': 137, 'avg_temperature': 23, 'total_moving_time': 4633.92, 
'total_ascent': 319, 'total_descent': 312, 'max_cadence': 0, 'avg_cadence': 0, 'enhanced_max_speed': 13.042, 
'max_speed': 13.042, 'enhanced_avg_speed': 6.725, 'avg_speed': 6.725, 'max_power': 0, 'avg_power': 0, 
'total_work': 0, 'normalized_power': 0}"""

FIT_SPORTS_MAP = {
    'hiking': 'Senderismo',
    'walking': 'Caminata',
    'swimming': 'Natación',
    'alpine_skiing': 'Esquí alpino',
    'cross_country_skiing': 'Esquí de fondo',
    'kayaking': 'Kayak',
    'paddling': 'Piragüa',
    'tennis': 'Tenis',
    'soccer': 'Fútbol',
    'basketball': 'Baloncesto',
    'rowing': 'Remo',
    'mountaineering': 'Alpinismo',
    'rock_climbing': 'Escalada',
    'e_biking': 'E-Bike',
    'generic': 'Entrenamiento',
}

def deducir_tipo_deporte(sport, sub_sport):
    sport_norm = sport.lower() if isinstance(sport, str) else sport
    sub_norm = sub_sport.lower() if isinstance(sub_sport, str) else ''

    if sport_norm == 'running':
        if 'trail' in sub_norm or 'offroad' in sub_norm:
            return 'Trail Running'
        return 'Carrera'

    if sport_norm == 'cycling':
        if 'gravel' in sub_norm:
            return 'Gravel'
        if 'mtb' in sub_norm or 'mountain' in sub_norm:
            return 'MTB'
        return 'Ciclismo'

    if sport_norm == 'training':
        if 'strength' in sub_norm:
            return 'Entrenamiento con pesas'
        if 'yoga' in sub_norm:
            return 'Yoga'
        return 'Entrenamiento'

    # Códigos numéricos recientes del Garmin FIT SDK (fitparse 1.2.0 no los traduce)
    if sport_norm == 64:
        if sub_sport == 85:
            return 'Pádel'
        return 'Deportes de raqueta'

    if sport_norm in FIT_SPORTS_MAP:
        return FIT_SPORTS_MAP[sport_norm]

    if isinstance(sport, str) and sport:
        return sport
    return f'Deporte desconocido ({sport})' if sport is not None else 'Deporte desconocido'

def parsear_fit_bytes(contenido_fit, nombre_archivo, nombre_actividad=None, descripcion=None):
    fitfile = fitparse.FitFile(contenido_fit)
    session_vals = {}
    for msg in fitfile.get_messages('session'):
        session_vals = msg.get_values()
        break

    start_time = session_vals.get('start_time') or datetime.now(timezone.utc).replace(tzinfo=None)
    if start_time.tzinfo is not None:
        start_time = start_time.astimezone(timezone.utc).replace(tzinfo=None)
    activity_id = int(start_time.timestamp())
    start_date_iso = start_time.isoformat()

    nombre_sin_extension = os.path.splitext(nombre_archivo)[0]
    nombre_final = nombre_actividad or nombre_sin_extension

    actividad = {
        'id': activity_id,
        'name': nombre_actividad or nombre_sin_extension,
        'activity_type': deducir_tipo_deporte(session_vals.get('sport'), session_vals.get('sub_sport')),
        'start_date': start_date_iso,
        'elapsed_time': session_vals.get('total_elapsed_time'),
        'moving_time': session_vals.get('total_timer_time'),
        'distance': session_vals.get('total_distance'),
        'elevation_gain': session_vals.get('total_ascent'),
        'elevation_loss': session_vals.get('total_descent'),
        'avg_speed': session_vals.get('enhanced_avg_speed') or session_vals.get('avg_speed'),
        'max_speed': session_vals.get('enhanced_max_speed') or session_vals.get('max_speed'),
        'avg_heart_rate': session_vals.get('avg_heart_rate'),
        'max_heart_rate': session_vals.get('max_heart_rate'),
        'calories': session_vals.get('total_calories'),
        'relative_effort': None,
        'stream_filename': nombre_archivo,
        'description': descripcion,
        'benchmark_tag': extraer_benchmark_tag(nombre_final, descripcion),
    }

    actividad['tss'] = calcular_tss_actividad(actividad)
    puntos = extraer_puntos_fit(contenido_fit, activity_id)
    return actividad, puntos


def parsear_fit(ruta_archivo):
    nombre_archivo = os.path.basename(ruta_archivo)
    with open(ruta_archivo, 'rb') as f:
        contenido_fit = f.read()
    return parsear_fit_bytes(contenido_fit, nombre_archivo)

def sincronizar_incoming():
    incoming_dir = os.path.join(BASE_DIR, 'data/incoming')
    destino = os.path.join(BASE_DIR, 'data/incoming/procesados')
    os.makedirs(destino, exist_ok=True)
    contador = 0
    fit = glob.glob(os.path.join(incoming_dir, '*.fit'))
    if not fit:
        return None
    for f in fit:
        actividad, puntos = parsear_fit(f)
        insertar_actividades([actividad], source='incoming', filename=actividad['stream_filename'], streams=puntos)
        nombre, extension = os.path.splitext(os.path.basename(f))
        ruta_destino = os.path.join(destino, nombre + extension)
        sufijo = 1
        while True:
            try:
                # link no reemplaza un archivo existente, incluso si otra
                # petición está archivando un FIT al mismo tiempo.
                os.link(f, ruta_destino)
                os.unlink(f)
                break
            except FileExistsError:
                ruta_destino = os.path.join(destino, f'{nombre}_{sufijo}{extension}')
                sufijo += 1
        contador += 1
    print("Actividades importadas:", contador)

if __name__ == '__main__':
    #print(parsear_fit('/home/jaime/Escritorio/01Proyecto/forma/data/incoming/Bicicleta_por_la_tarde.fit'))
    sincronizar_incoming()
