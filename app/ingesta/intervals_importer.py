import base64
import gzip
import json
import os
import urllib.error
import urllib.request
from datetime import date, timedelta, datetime, timezone

from app.database.database import insertar_actividades, obtener_ultima_fecha_actividad, obtener_ultima_fecha_wellness, upsert_wellness
from app.ingesta.fit_importer import parsear_fit_bytes

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
API_BASE = 'https://intervals.icu/api/v1'


def cargar_api_key():
    api_key = os.getenv('INTERVALS_API_KEY')
    if api_key:
        return api_key.strip()

    ruta_env = os.path.join(BASE_DIR, '.env')
    if not os.path.exists(ruta_env):
        return None

    with open(ruta_env, 'r', encoding='utf-8') as f:
        for linea in f:
            linea = linea.strip()
            if not linea or linea.startswith('#') or '=' not in linea:
                continue
            clave, valor = linea.split('=', 1)
            if clave.strip() == 'INTERVALS_API_KEY':
                return valor.strip().strip('"').strip("'")
    return None


def _hacer_peticion(url, api_key):
    credenciales = base64.b64encode(f'API_KEY:{api_key}'.encode('utf-8')).decode('ascii')
    req = urllib.request.Request(
        url,
        headers={
            'Authorization': f'Basic {credenciales}',
            'User-Agent': 'FORMA-Training-Lab/1.0',
        },
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.read()

def _a_utc_nave_iso(fecha_str):
    if not fecha_str:
        return None
    else:
        dt = datetime.fromisoformat(fecha_str.replace('Z', '+00:00'))
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt.isoformat(timespec='seconds')

def obtener_actividades_nuevas(api_key, ultima_fecha=None):
    ultima_utc = _a_utc_nave_iso(ultima_fecha)
    url = f'{API_BASE}/athlete/0/activities'
    if ultima_fecha:
        url += f'?oldest={ultima_utc[:10]}'

    actividades = json.loads(_hacer_peticion(url, api_key).decode('utf-8'))
    if not ultima_fecha:
        return list(reversed(actividades))

    nuevas = []
    for act in actividades:
        raw_fecha = act.get('start_date')
        fecha_act = _a_utc_nave_iso(raw_fecha)
        if fecha_act and ultima_utc and fecha_act > ultima_utc:
            nuevas.append(act)

    # Insertamos de más antigua a más reciente
    return list(reversed(nuevas))


def descargar_fit_bytes(activity_id, api_key):
    url = f'{API_BASE}/activity/{activity_id}/file'
    datos = _hacer_peticion(url, api_key)

    # Si viene comprimido en gzip (.fit.gz), descomprimimos primero
    if datos[:2] == b'\x1f\x8b':
        datos = gzip.decompress(datos)

    if len(datos) < 12 or datos[8:12] != b'.FIT':
        return None
    return datos


def sincronizar_intervals():
    api_key = cargar_api_key()
    if not api_key:
        print('Aviso: INTERVALS_API_KEY no encontrada en entorno ni en .env')
        return 0

    ultima_fecha = obtener_ultima_fecha_actividad()
    actividades_nuevas = obtener_actividades_nuevas(api_key, ultima_fecha)

    importadas = 0
    for act in actividades_nuevas:
        icu_id = act.get('id')
        if not icu_id:
            continue
        try:
            fit_bytes = descargar_fit_bytes(icu_id, api_key)
        except urllib.error.HTTPError as e:
            print(f'No se pudo descargar archivo de {icu_id}: HTTP {e.code}')
            continue

        if not fit_bytes:
            print(f'La actividad {icu_id} no tiene archivo FIT válido; se omite.')
            continue

        nombre_archivo = f'{icu_id}.fit'
        actividad, puntos = parsear_fit_bytes(
            fit_bytes,
            nombre_archivo,
            nombre_actividad=act.get('name'),
            descripcion=act.get('description')
        )
        insertar_actividades(
            [actividad],
            source='intervals',
            filename=nombre_archivo,
            streams=puntos,
        )
        importadas += 1

    print('Actividades importadas desde Intervals.icu:', importadas)
    return importadas

def transformar_wellness(item):
    sleep_secs = item.get('sleepSecs')

    return {
        'date': item.get('id'),
        'hrv': item.get('hrv'),
        'resting_hr': item.get('restingHR'),
        'avg_sleeping_hr': item.get('avgSleepingHR'),
        'sleep_hours': round(sleep_secs / 3600.0, 2) if sleep_secs is not None and sleep_secs > 0 else None,
        'notes': item.get('comments'),
    }

def sincronizar_wellness(dias_iniciales=90):
    api_key = cargar_api_key()
    if not api_key:
        print('Aviso: INTERVALS_API_KEY no encontrada en entorno ni en .env')
        return 0

    hoy = date.today()
    ultima_fecha = obtener_ultima_fecha_wellness()
    if ultima_fecha is not None:
        oldest = (date.fromisoformat(ultima_fecha) - timedelta(days=3)).isoformat()
    else:
        oldest = (hoy - timedelta(days=dias_iniciales)).isoformat()

    newest = hoy.isoformat()

    wellness_url = f'{API_BASE}/athlete/0/wellness?oldest={oldest}&newest={newest}'
    datos = json.loads(_hacer_peticion(wellness_url, api_key).decode('utf-8'))

    registros = []
    for item in datos:
        registro = transformar_wellness(item)
        if registro['date'] is not None and any(v is not None for v in (registro['hrv'], registro['resting_hr'], registro['avg_sleeping_hr'], registro['sleep_hours'], registro['notes'])):
            registros.append(registro)

    if registros:
        upsert_wellness(registros)
        return len(registros)
    
    print('Aviso: No hay registros de wellness para importar')
    return 0

if __name__ == '__main__':
    sincronizar_intervals()
    sincronizar_wellness()