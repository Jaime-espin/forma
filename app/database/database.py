import sqlite3
import os
from datetime import date, datetime
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../data', 'database.db')

def crear_tablas():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Crear tabla de activities
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS activities (
            id INTEGER PRIMARY KEY NOT NULL,
            name TEXT NOT NULL,
            activity_type TEXT NOT NULL,
            start_date TEXT NOT NULL,
            elapsed_time INTEGER NOT NULL,
            moving_time INTEGER NOT NULL,
            distance REAL,
            elevation_gain REAL,
            elevation_loss REAL,
            avg_speed REAL,
            max_speed REAL,
            avg_heart_rate REAL,
            max_heart_rate REAL,
            calories REAL,
            relative_effort REAL,
            tss REAL,
            stream_filename TEXT,
            description TEXT,
            imported_at TEXT NOT NULL,
            rpe INTEGER, 
            soreness INTEGER, 
            soreness_note TEXT,
            benchmark_tag TEXT,
            UNIQUE(id)
        )
    ''')

    nuevas_columnas = {'elevation_loss': 'REAL', 'rpe': 'INTEGER', 'soreness': 'INTEGER', 'soreness_note': 'TEXT', 'benchmark_tag': 'TEXT'}

    cursor.execute('PRAGMA table_info(activities)')
    columnas = {fila[1] for fila in cursor.fetchall()}
    for columna, tipo in nuevas_columnas.items():
        if columna not in columnas:
            cursor.execute(f'ALTER TABLE activities ADD COLUMN {columna} {tipo}')

    # Crear tabla de sesiones de streams
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS streams (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            activity_id INTEGER NOT NULL,
            timestamp TEXT NOT NULL,
            heart_rate INTEGER,
            velocity REAL,
            latitude REAL,
            longitude REAL,
            altitude REAL,
            cadence INTEGER,
            power INTEGER,
            FOREIGN KEY (activity_id) REFERENCES activities(id)
        )
    ''')

    cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_streams_activity_id 
        ON streams(activity_id)
    ''')

    # Crear tabla de imports
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS imports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            imported_at TEXT NOT NULL,
            source TEXT NOT NULL,
            filename TEXT NOT NULL,
            activities_added INTEGER NOT NULL,
            activities_skipped INTEGER NOT NULL,
            status TEXT NOT NULL,
            notes TEXT
        )
    ''')

    # Crear tabla de daily wellnes
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS daily_wellness (
        date TEXT PRIMARY KEY NOT NULL,
        hrv REAL,
        resting_hr INTEGER,
        avg_sleeping_hr REAL,
        sleep_hours REAL,
        notes TEXT,
        imported_at TEXT NOT NULL
    )
    ''')

    conn.commit()
    conn.close()

def insertar_actividades(actividades,  source='zip', filename='', streams=None):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    imported_at = datetime.now().isoformat(timespec='seconds')
    for actividad in actividades:
        cursor.execute('''
            INSERT OR IGNORE INTO activities (
                id, name, activity_type, start_date, elapsed_time, moving_time,
                distance, elevation_gain, elevation_loss, avg_speed, max_speed, avg_heart_rate,
                max_heart_rate, calories, relative_effort, stream_filename,
                description, imported_at, tss, benchmark_tag
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            actividad.get('id'), actividad.get('name'), actividad.get('activity_type'),
            actividad.get('start_date'), actividad.get('elapsed_time'), actividad.get('moving_time'),
            actividad.get('distance'), actividad.get('elevation_gain'), actividad.get('elevation_loss'), actividad.get('avg_speed'),
            actividad.get('max_speed'), actividad.get('avg_heart_rate'), actividad.get('max_heart_rate'),
            actividad.get('calories'), actividad.get('relative_effort'), actividad.get('stream_filename'),
            actividad.get('description'), imported_at, actividad.get('tss'), actividad.get('benchmark_tag')
        ))

    cambios = conn.total_changes
    # La actividad puede existir ya (por ejemplo, por una importación anterior
    # interrumpida). Guardar sus puntos una sola vez, en la misma transacción.
    if streams is not None and len(actividades) == 1:
        activity_id = actividades[0]['id']
        cursor.execute('SELECT 1 FROM streams WHERE activity_id = ? LIMIT 1', (activity_id,))
        if cursor.fetchone() is None:
            cursor.executemany('''
                INSERT INTO streams (
                    activity_id, timestamp, heart_rate, velocity,
                    latitude, longitude, altitude, cadence, power
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', streams)
    cursor.execute('''
        INSERT INTO imports (
            imported_at, source, filename, activities_added,
            activities_skipped, status, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', (
        imported_at, source, filename, cambios, len(actividades)-cambios, 'success', None
    ))
    conn.commit()
    conn.close()


def insertar_streams(streams_puntos):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.executemany('''
        INSERT INTO streams (
            activity_id, timestamp, heart_rate, velocity,
            latitude, longitude, altitude, cadence, power
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', streams_puntos)
    
    conn.commit()
    conn.close()

def obtener_actividades(limite=50):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute('''
        SELECT * FROM activities
        ORDER BY start_date DESC
        LIMIT ?
    ''', (limite,))
    actividades = [dict(fila) for fila in cursor.fetchall()]

    conn.close()
    return actividades

def obtener_actividad_por_id(activity_id):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM activities WHERE id = ?', (activity_id,))
    activity = cursor.fetchone()
    conn.close()

    if activity is None:
        return None
    return dict(activity)

def obtener_streams_actividad(activity_id):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM streams WHERE activity_id = ? ORDER BY timestamp ASC', (activity_id,))
    stream = cursor.fetchall()
    conn.close()

    return [dict(f) for f in stream]

def obtener_actividades_cronologicas():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM activities ORDER BY start_date ASC')
    actividades = [dict(fila) for fila in cursor.fetchall()]
    conn.close()
    return actividades

def _normalizar_fecha_ref(fecha_referencia = None):
    if not fecha_referencia:
        return date.today().isoformat()
    if isinstance(fecha_referencia, date):
        return fecha_referencia.isoformat()[:10]
    if isinstance(fecha_referencia, str):
        return str(fecha_referencia)[:10]

def obtener_resumen_volumen(dias=28, fecha_referencia=None):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    fecha_ref = _normalizar_fecha_ref(fecha_referencia)
    
    # Filtramos los últimos N días tomando como referencia la fecha de tu última actividad registrada
    cursor.execute('''
        SELECT 
            activity_type, 
            COUNT(*) as sesiones, 
            SUM(distance) as distancia, 
            SUM(moving_time) as tiempo, 
            SUM(elevation_gain) as desnivel 
        FROM activities 
        WHERE date(start_date) >= date(?, ? || ' days')
        AND date(start_date) <= date(?)
        GROUP BY activity_type 
        ORDER BY tiempo DESC
    ''', (fecha_ref, f'-{dias}', fecha_ref))
    
    resumen = [dict(fila) for fila in cursor.fetchall()]
    conn.close()
    return resumen

def obtener_volumen_semanal(num_semanas=16, fecha_referencia=None):
    """
    Agrupa el volumen por semana (km, horas, desnivel y sesiones)
    de las últimas N semanas.
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    fecha_ref = _normalizar_fecha_ref(fecha_referencia)
    dias = num_semanas * 7
    cursor.execute('''
        SELECT 
            strftime('%Y-W%W', start_date) as semana,
            min(date(start_date)) as inicio_semana,
            CASE 
                WHEN activity_type IN ('Ciclismo', 'Gravel / MTB', 'Gravel', 'MTB') THEN 'Ciclismo'
                ELSE activity_type 
            END as deporte,
            count(*) as sesiones,
            round(sum(distance) / 1000.0, 1) as km,
            round(sum(moving_time) / 3600.0, 1) as horas,
            round(sum(elevation_gain), 0) as desnivel
        FROM activities
        WHERE date(start_date) >= date(?, ? || ' days')
        AND date(start_date) <= date(?)
        GROUP BY semana, deporte
        ORDER BY semana ASC
    ''', (fecha_ref, f'-{dias}', fecha_ref))

    semanas = [dict(fila) for fila in cursor.fetchall()]
    conn.close()
    return semanas
    
def obtener_ultima_fecha_actividad():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('SELECT MAX(start_date) FROM activities')
    fila = cursor.fetchone()
    conn.close()
    return fila[0] if fila and fila[0] else None

def upsert_wellness(registros):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    imported_at = datetime.now().isoformat(timespec='seconds')
    for registro in registros:
        cursor.execute('''
            INSERT INTO daily_wellness (
                date, hrv, resting_hr, avg_sleeping_hr, sleep_hours, notes, imported_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(date) DO UPDATE SET
                hrv = COALESCE(excluded.hrv, daily_wellness.hrv),
                resting_hr = COALESCE(excluded.resting_hr, daily_wellness.resting_hr),
                avg_sleeping_hr = COALESCE(excluded.avg_sleeping_hr, daily_wellness.avg_sleeping_hr),
                sleep_hours = COALESCE(excluded.sleep_hours, daily_wellness.sleep_hours),
                notes = COALESCE(excluded.notes, daily_wellness.notes),
                imported_at = excluded.imported_at
        ''', (
            registro['date'],
            registro.get('hrv'),
            registro.get('resting_hr'),
            registro.get('avg_sleeping_hr'),
            registro.get('sleep_hours'),
            registro.get('notes'),
            imported_at,
        ))
    conn.commit()
    conn.close()

def obtener_ultima_fecha_wellness():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('SELECT MAX(date) FROM daily_wellness')
    fila = cursor.fetchone()
    conn.close()
    return fila[0] if fila and fila[0] else None

def obtener_wellness_reciente(dias=30):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute('''
        SELECT * FROM daily_wellness
        ORDER BY date DESC LIMIT ?
    ''', (dias,))
    registros = [dict(fila) for fila in cursor.fetchall()]
    conn.close()
    return registros

def actualizar_feedback_actividad(activity_id, rpe, soreness, soreness_note):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        UPDATE activities
        SET rpe = ?, soreness = ?, soreness_note = ?
        WHERE id = ?
    ''', (rpe, soreness, soreness_note, activity_id))
    conn.commit()
    conn.close()

def actualizar_benchmark_tag(activity_id, tag):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        UPDATE activities
        SET benchmark_tag = ?
        WHERE id = ?
    ''', (tag, activity_id))
    conn.commit()
    conn.close()

def obtener_tags_benchmark():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute('''
        SELECT DISTINCT benchmark_tag FROM activities WHERE benchmark_tag IS NOT NULL ORDER BY benchmark_tag ASC
    ''')
    tags = [fila[0] for fila in cursor.fetchall()]
    conn.close()
    return tags

def obtener_actividades_benchmark(tag, deportes=('Carrera', 'Trail Running'), limite=6):
    if not deportes:
        return []
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    placeholders = ', '.join('?' for _ in deportes)
    cursor.execute(f'''
        SELECT * FROM activities
        WHERE benchmark_tag = ? AND activity_type IN ({placeholders})
        ORDER BY start_date DESC
        LIMIT ?
    ''', (tag, *deportes, limite))
    actividades = list(reversed([dict(fila) for fila in cursor.fetchall()]))
    conn.close()
    return actividades

def obtener_wellness_por_fechas(fechas):
    fechas_unicas = sorted(set(f for f in fechas if f))
    if not fechas_unicas:
        return {}
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    placeholders = ', '.join('?' for _ in fechas_unicas)
    cursor.execute(f'''
        SELECT * FROM daily_wellness
        WHERE date IN ({placeholders})
        ORDER BY date DESC
    ''', (*fechas_unicas,))
    registros = {fila['date']: dict(fila) for fila in cursor.fetchall()}
    conn.close()
    return registros

if __name__ == '__main__':
    crear_tablas()
