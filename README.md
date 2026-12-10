# FORMA

**Personal training-data lab.** Pulls activity history from Strava and native FIT files, applies scientific fitness and fatigue impulse-response models to your own data, and grows toward an AI coach. Data layer first.

---

## What it does

FORMA is a self-hosted training tracker built for learning — not to replace Strava, but to own your data and understand the physiological science behind endurance training.

1. **Import** your full historical data from Strava (ZIP export), daily native `.fit` files via an automated drop folder (`data/incoming/`), and incremental syncs from **Intervals.icu** via its REST API.
2. **Store** it cleanly in your own SQLite database with direct SQL (no ORM overhead), indexing streams (GPS, heart rate, cadence, altitude).
3. **Analyse** training stress using the Banister impulse-response model (hrTSS, 42-day Chronic Training Load / Fitness, 7-day Acute Training Load / Fatigue, Training Stress Balance / Form, and EWMA ACWR injury-risk ratio).
4. **Visualise** long-term progression in an interactive Performance Management Chart (PMC) and weekly multi-sport volume breakdowns.

### Tested on real-world data

- **730+ endurance activities** imported across multiple disciplines (running, trail running, cycling, gravel, MTB, hiking, skiing, strength, padel).
- **1,930+ consecutive days modeled** (August 2021 – present) with zero missing timeline gaps.
- **8,900+ km** of training volume tracked and calculated.
- **Automated incremental sync**: pulls new `.fit` workouts directly in memory from Intervals.icu (`urllib` + `fitparse`) and parses 4,600+ stream points per file directly into SQLite.

---

## Stack

- **Backend:** Python · Flask
- **Database:** SQLite (direct SQL, no ORM)
- **Data ingestion:** `zipfile` · `csv` · `fitparse` · `gzip` · `urllib` (Intervals.icu REST API)
- **Scientific modeling:** Pure Python standard library (`math`, `datetime`) impulse-response differential equations
- **Frontend:** Simple and functional — generated with AI assistance. UI is not the primary focus of this project.

---

## Project structure

```
forma/
├── app/
│   ├── database/        # SQLite schema, migrations, and direct SQL queries
│   ├── ingesta/         # Ingestion pipeline (Strava ZIP, Drop-Folder FIT, Intervals.icu API)
│   │   ├── csv_importer.py
│   │   ├── fit_importer.py
│   │   ├── intervals_importer.py
│   │   ├── stream_importer.py
│   │   └── utils.py
│   ├── models/          # Banister training load models (TSS, CTL, ATL, TSB, ACWR)
│   │   └── training_load.py
│   └── routes/          # Flask blueprints (Dashboard, Activities, Details)
│       └── activities.py
├── docs/                # Architecture docs and assets
│   └── assets/
│       ├── demo.gif
│       └── demo.mp4
├── templates/           # Jinja2 HTML templates
├── tests/               # Unit test suite
├── data/                # Local database, incoming folder, exports (gitignored)
├── RESEARCH.md          # Scientific literature, formulas, and model derivations
├── ROADMAP.md           # Engineering backlog and milestones
├── run.py               # Flask application entry point
└── requirements.txt
```

---

## Getting started

```bash
git clone git@github.com:Jaime-espin/forma.git
cd forma
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### Initial import

Create the local data directory and place your Strava data export ZIP inside (request it from Strava: *Settings → My Account → Download your data*):

```bash
# Ensure local data directories exist
mkdir -p data/incoming/procesados

# Initialise the database schema
python3 -m app.database.database

# Import all historical activities from the export
python3 -m app.ingesta.csv_importer
```

### Ongoing daily ingestion

**Option A — Automated API sync (Intervals.icu / COROS)**

Connect your watch (e.g. COROS) to [Intervals.icu](https://intervals.icu), copy your personal API key from *Settings*, and add it to a local `.env` file in the project root:

```env
INTERVALS_API_KEY=your_api_key_here
```

Sync incrementally from the web UI using the **Sincronizar** button (`POST /sync`), or manually from CLI:

```bash
python3 -m app.ingesta.intervals_importer
```

**Option B — Local Drop Folder**

Drop any native `.fit` file (from Garmin, Coros, Wahoo, etc.) into `data/incoming/`. The system automatically ingests, computes TSS, and archives processed files on dashboard load or via CLI:

```bash
python3 -m app.ingesta.fit_importer
```

### Run the web application

```bash
python3 run.py
```
Open [http://localhost:5000](http://localhost:5000) in your browser.

---

## Demo

[![FORMA Dashboard Demo](docs/assets/demo.gif)](docs/assets/demo.mp4)

> 🎬 *Click the image above to open the full HD video recording ([docs/assets/demo.mp4](docs/assets/demo.mp4)).*

---

## Testing

The physiological load algorithms (Banister impulse-response models, TSS calculations, ACWR, rest day decay), ingestion pipelines (CSV, FIT, Intervals.icu API), and Flask sync routes are covered with unit tests using Python's standard `unittest` framework:

```bash
python3 -m unittest discover tests
```

---

## Status

MVP complete: Ingestion pipeline (Strava ZIP + Drop Folder FIT + Intervals.icu REST API), SQLite database with direct SQL, Banister & ACWR training load models (hrTSS, CTL, ATL, TSB, ACWR), and interactive performance dashboard.  
See [`RESEARCH.md`](RESEARCH.md) for the scientific foundation and [`ROADMAP.md`](ROADMAP.md) for upcoming milestones (heatmaps, AI coach).

---

## Why this project

- **Learn by building:** data pipelines → mathematical modeling → applied AI, in that order.
- **Own your data:** no third-party lock-in, no paywalled analytics, offline-first.
- **Portfolio:** an end-to-end engineering project demonstrating data pipeline robustness, direct database querying, and domain-specific modeling.
