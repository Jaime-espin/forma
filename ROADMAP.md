# FORMA — Roadmap

> Sistema central de toma de decisiones de entrenamiento (enfoque híbrido guiado por datos, estilo Andreas Almgren). **Intervals.icu** actúa como capa ETL de telemetría; **FORMA** aísla variables por bloques, separa carga cardiovascular vs. mecánica y cruza recuperación y eficiencia bajo el *test de la decisión* (*si este dato cambia mañana, ¿modifica mi entrenamiento?*).

---

## Stack

| Pieza | Decisión |
|---|---|
| Lenguaje | Python |
| Framework web | Flask |
| Base de datos | SQLite + SQL directo (sin ORM) |
| Frontend | Minimalista y accionable ("Excel vitaminado") — centrado en decisiones, sin protagonismo visual |
| Ingesta de datos | Export ZIP de Strava (histórico) · Drop Folder `.fit` · API REST de Intervals.icu (ETL diaria con COROS) |

---

## MVP — Dashboard de actividad

La versión mínima: una web que importe el historial de Strava, aplique modelos de carga de entrenamiento y los visualice en un dashboard personal.

### Ingesta de datos
- [x] Leer el export ZIP de Strava directamente en memoria (`zipfile`)
- [x] Parsear `activities.csv` y normalizar datos (fechas ISO 8601, tipos, nulos)
- [x] Importar 714 actividades a SQLite con `INSERT OR IGNORE` (idempotente)
- [x] Log de auditoría automático en tabla `imports`
- [x] Leer archivos `.fit.gz` en memoria (`gzip` + `fitparse`)
- [x] Extraer streams (pulso, GPS, velocidad, altitud) y convertir coordenadas a grados decimales
- [x] Insertar streams en SQLite con `executemany`
- [x] Detección automática del ZIP más reciente en `data/` (`utils.py`)
- [x] Importación de streams bajo demanda (al abrir detalle de actividad)
- [x] Manejo robusto de errores en FIT corruptos o con campos propietarios (`FitParseError`)
- [x] Ingesta para el día a día sin ZIP: Drop Folder (`data/incoming/`) para archivos `.fit` con archivado atómico
- [x] Sincronización incremental vía API REST de Intervals.icu (Basic Auth, `.env`, descarga `.fit`/`.fit.gz` en memoria) y botón **Sincronizar** (`POST /sync`)
- [x] Normalización unificada de deportes entre CSV histórico y `.fit` (separación de `Gravel` y `MTB`, soporte de códigos numéricos modernos como `Pádel`)
- [x] Persistencia de métrica propia: columna `tss` en tabla `activities` calculada y migrada para todo el historial

### Base de datos
- [x] Esquema: `activities`, `streams`, `imports`
- [x] Índice en `streams.activity_id` para acelerar consultas de detalle

### Algoritmos de entrenamiento (Fase 2)
- [x] Estudiar el modelo de Banister (TSS, ATL, CTL, TSB) e investigación científica (`RESEARCH.md`)
- [x] Calcular Training Stress Score (TSS) por actividad a partir de FC y esfuerzo relativo
- [x] Implementar curva de fitness (CTL — Chronic Training Load, 42 días)
- [x] Implementar curva de fatiga (ATL — Acute Training Load, 7 días)
- [x] Calcular forma física (TSB = CTL - ATL)

### Interfaz web (Flask)
- [x] Configurar Flask con Application Factory y Blueprints
- [x] Lista de actividades con métricas clave (distancia, tiempo, desnivel, FC, tipo refinado)
- [x] Detalle de actividad: métricas + gráfica de pulso y altitud con Chart.js (carga bajo demanda del stream)
- [x] Dashboard principal: resumen de volumen de 4 semanas por deporte y métricas clave
- [x] Visualización de curvas CTL/ATL/TSB en el tiempo (Fase 2) con gráfica interactiva PMC y guía de zonas, volumen semanal unificado (`Carrera + Trail`) y botón de sincronización

### Calidad y Testing
- [x] Configuración de GitHub Linguist (`.gitattributes`) para clasificación precisa del lenguaje (Python)
- [x] Suite de pruebas unitarias (`unittest`) para modelos de carga, ingestas (`CSV`, `FIT`, `Intervals.icu`) y ruta `/sync`

---

## Plan activo — Pivote a sistema de decisión (orden estricto)

### Fase 1: Carga mecánica separada + Monotonía y Strain (`app/models/training_load.py`)
- [x] Añadir columna `elevation_loss REAL` a `activities`, actualizar ingesta (`csv_importer.py`, `fit_importer.py`, `database.py`) y migrar histórico
- [x] Implementar carga mecánica / impacto filtrada a `Carrera` y `Trail Running` (ponderando distancia + desnivel negativo) con su propio ACWR aislado del ciclismo/otros deportes
- [x] Implementar cálculo semanal de **Monotonía** ($\mu / \sigma$, alerta $> 2.0$) y **Strain** (modelo de Foster)
- [x] Cubrir toda la nueva lógica matemática y de ingesta con tests en `tests/`

### Fase 2: Capa de recuperación y sensaciones (`app/database/` + `app/ingesta/intervals_importer.py` + `app/routes/`)
- [x] Crear tabla `daily_wellness` y sincronizar endpoint `/wellness` de Intervals.icu (HRV, pulso en reposo, FC nocturna, horas de sueño)
- [x] Añadir registro post-sesión rápido (10 s) en Flask para **RPE (1–10)** y **molestia localizada (`0–3` + `soreness_note`)**

### Fase 3: Comparador de sesiones benchmark (`app/models/benchmarks.py`)
- [x] Columna `benchmark_tag` en `activities`, extracción automática de `#bench_<slug>` desde FIT/Intervals y formulario manual en ficha de actividad
- [x] Analizar *streams* en Carrera y Trail Running (`GAP` de Minetti 2002 suavizado en tramos de `~40 m` con *clamp* `[-0.30, +0.30]` y suelo `0.85`), **Factor de Eficiencia (EF)** y **desacoplamiento cardíaco (`Pa:Hr`)** tras calentamiento adaptativo
- [x] Vista comparativa `/benchmarks` de las últimas repeticiones (fecha, ritmo real/GAP, FC media, `EF`, `Pa:Hr`, `RPE`, molestia y wellness del día siguiente)

### Fase 4: Bloques de entrenamiento y Semáforo anti-lesión (`app/database/` + `templates/`)
- [ ] Crear tabla `training_blocks` (fecha inicio/fin, duración 4–6 semanas, **1 única hipótesis/variable a probar**)
- [ ] Rediseñar la cabecera del dashboard principal con un **semáforo accionable de 3 señales** antes del PMC:
  1. Estado del ACWR de carga mecánica / impacto
  2. Monotonía semanal (aviso si supera `2.0`)
  3. Alerta de molestia localizada o deriva cardíaca / HRV

---

## Backlog pospuesto (aparcado hasta validar Fases 1–4)

### Métricas avanzadas adicionales
- [x] ACWR global (Acute:Chronic Workload Ratio) cardiovascular para picos de carga
- [ ] Soporte para hrTSS zonal por tiempo en zonas o rTSS basado en ritmo

### Heatmap personal *(pospuesto)*
- [ ] Acumular puntos GPS de todos los streams en una cuadrícula de coordenadas
- [ ] Renderizar el heatmap sobre OpenStreetMap (librería Folium o Leaflet.js)
- [ ] Filtrar heatmap por disciplina (carrera, bicicleta, trail...)

### IA — Recomendación diaria y Asistente *(pospuesto)*
- [ ] Recomendación diaria basada en carga mecánica, TSB/ACWR, wellness y molestias
- [ ] Chat con LLM que lee historial, bloques y benchmarks y responde como entrenador

### Integración directa con API de Strava *(pospuesto)*
- [ ] OAuth 2.0 para usuarios con suscripción premium
- [ ] Sync incremental: solo actividades nuevas desde la última sincronización

---

## Decisiones técnicas

| Decisión | Alternativa | Razonamiento |
|---|---|---|
| Flask | FastAPI | Ya conocido; el problema interesante son los datos, no el framework |
| SQLite primero | PostgreSQL | Cero fricción de setup; migración futura enseña algo valioso |
| SQL directo | SQLAlchemy | Ya domina SQL; menos magia, más control |
| Export ZIP + Intervals.icu API | API de Strava | La API de Strava requiere suscripción de pago; Intervals.icu actúa como ETL gratuita desde COROS y expone `.fit` y `/wellness` vía REST |
| Streams bajo demanda | Importación masiva previa | Evita procesar 2M+ puntos de golpe; los datos se cachean en BD al primer acceso |
| Columna `benchmark_tag` (`#bench_<slug>`) + Minetti con suelo `0.85` en Carrera/Trail | Tabla M:N de tags o respaldo por velocidad en bici | Evita tablas extra, separa contextos homogéneos (`#bench_z2`, `#bench_umbral`) y excluye ciclismo sin potenciómetro para no contaminar EF |
| Arquitectura híbrida + Test de la decisión | Añadir features visuales sin impacto | Cada métrica debe responder a «si cambia mañana, ¿modifica mi entrenamiento?»; evita parálisis y sobre-ingeniería |
| Frontend generado con IA | Frontend artesanal | El proyecto muestra valor en datos, fisiología y toma de decisiones, no en diseño UI |

---

## Recursos

- [Strava — Descargar tus datos](https://www.strava.com/athlete/delete_your_account)
- [Formato FIT — Especificación Garmin](https://developer.garmin.com/fit/protocol/)
- [fitparse — Librería Python para FIT](https://github.com/dtcooper/python-fitparse)
- [Modelo de Banister — Training Load](https://www.trainingpeaks.com/learn/articles/the-science-of-the-performance-manager/)
- [Folium — Mapas interactivos en Python](https://python-visualization.github.io/folium/)
- [Strava API Docs](https://developers.strava.com/docs/) *(para fase futura)*
- [Formato GPX](https://www.topografix.com/gpx.asp)
- [Librería fitparse (FIT)](https://github.com/dtcooper/python-fitparse)
