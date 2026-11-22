# FORMA

**Personal training-data lab.** Pulls activity history from Strava and native FIT files, applies scientific fitness and fatigue impulse-response models to your own data, and grows toward an AI coach. Data layer first.

---

## What it does

FORMA is a self-hosted training tracker built for learning — not to replace Strava, but to own your data and understand the physiological science behind endurance training.

1. **Import** your full historical data from Strava (ZIP export) and daily native `.fit` files via an automated drop folder (`data/incoming/`).
2. **Store** it cleanly in your own SQLite database with direct SQL (no ORM overhead), indexing streams (GPS, heart rate, cadence, altitude).
3. **Analyse** training stress using the Banister impulse-response model (hrTSS, 42-day Chronic Training Load / Fitness, 7-day Acute Training Load / Fatigue, and Training Stress Balance / Form).
4. **Visualise** long-term progression in an interactive Performance Management Chart (PMC) and weekly multi-sport volume breakdowns.

### Tested on real-world data

- **715+ endurance activities** imported across 5 disciplines (running, cycling, trail running, hiking, skiing).
- **1,900+ consecutive days modeled** (August 2021 – present) with zero missing timeline gaps.
- **8,700+ km** of training volume tracked and calculated.
- **Sub-second drop-folder sync**: parses 4,600+ stream points per native FIT file directly into SQLite.

---

## Stack

- **Backend:** Python · Flask
- **Database:** SQLite (direct SQL, no ORM)
- **Data ingestion:** `zipfile` · `csv` · `fitparse` · `gzip`
- **Scientific modeling:** Pure Python standard library (`math`, `datetime`) impulse-response differential equations
- **Frontend:** Simple and functional — generated with AI assistance. UI is not the primary focus of this project.

---

## Project structure

```
forma/
├── app/
│   ├── database/        # SQLite schema, migrations, and direct SQL queries
│   ├── ingesta/         # Ingestion pipeline (Strava ZIP + Drop-Folder FIT)
│   │   ├── csv_importer.py
│   │   ├── fit_importer.py
│   │   ├── stream_importer.py
│   │   └── utils.py
│   ├── models/          # Banister training load models (TSS, CTL, ATL, TSB)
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

### Ongoing daily ingestion (Drop Folder)

Drop any native `.fit` file (from Garmin, Coros, Wahoo, etc.) into `data/incoming/`. The system automatically ingests, computes TSS, and moves processed files on startup or dashboard reload:

```bash
# Or run manual ingestion from CLI:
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

The physiological load algorithms (Banister impulse-response models, TSS calculations, rest day decay, and edge cases) are covered with unit tests using Python's standard `unittest` framework:

```bash
python3 -m unittest discover tests
```

---

## Status

MVP complete: Ingestion pipeline (Strava ZIP + Drop Folder FIT), SQLite database with direct SQL, Banister training load model (hrTSS, CTL, ATL, TSB), and interactive performance dashboard.  
See [`RESEARCH.md`](RESEARCH.md) for the scientific foundation and [`ROADMAP.md`](ROADMAP.md) for upcoming milestones (ACWR, heatmaps, AI coach).

---

## Why this project

- **Learn by building:** data pipelines → mathematical modeling → applied AI, in that order.
- **Own your data:** no third-party lock-in, no paywalled analytics, offline-first.
- **Portfolio:** an end-to-end engineering project demonstrating data pipeline robustness, direct database querying, and domain-specific modeling.
