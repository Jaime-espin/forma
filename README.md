# FORMA

**Personal training-data lab & decision system.** Pulls activity history from Strava and Intervals.icu (COROS), isolates cardiovascular vs. mechanical load, tracks subjective readiness and benchmark efficiency, and supports structured 4–6 week training blocks.

---

## What it does

FORMA is a self-hosted training decision lab built around a hybrid architecture and a data-driven methodology (inspired by Andreas Almgren's block-based approach): **Intervals.icu** acts as the automated ETL and raw telemetry layer, while **FORMA** serves as a minimalist decision cockpit where every metric must pass the *decision test* .

1. **Import** historical Strava exports (ZIP), local `.fit` files (`data/incoming/`), and automated incremental syncs via the **Intervals.icu** REST API.
2. **Store** structured activities and per-second telemetry streams (GPS, heart rate, cadence, altitude) in SQLite with direct SQL (no ORM overhead).
3. **Separate & Analyse** physiological load using Banister/Coggan models (`hrTSS`, `CTL`, `ATL`, `TSB`, `EWMA ACWR`) alongside isolated mechanical impact stress, weekly **Monotony & Strain** (Foster), and benchmark efficiency metrics.
4. **Decide** with block-level context (4–6 week single-variable training blocks), subjective/wellness tracking (HRV, RHR, sleep, RPE, localized soreness), and an actionable injury-prevention dashboard.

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

- **Live foundation:** Ingestion pipeline (Strava ZIP + Drop Folder FIT + Intervals.icu REST API), SQLite with direct SQL, cardiovascular load models (`hrTSS`, `CTL`, `ATL`, `TSB`, `EWMA ACWR`), interactive dashboard, and **Phase 1** models (isolated mechanical impact load with downhill weighting, Williams 7/28 mechanical ACWR, and Foster Monotony & Strain).
- **Active focus (Decision System Pivot):**
  - *Phase 1:* Isolated mechanical/impact load (`Carrera` + `Trail Running` with `elevation_loss` weighting), mechanical ACWR, and weekly Foster Monotony & Strain.
  - *Phase 2:* `daily_wellness` (Intervals.icu `/wellness` sync) + fast post-session RPE & soreness log.
  - *Phase 3:* Stream-based benchmark comparator (GAP Efficiency Factor & Pa:Hr cardiac decoupling).
  - *Phase 4:* 4–6 week single-variable training blocks + 3-signal injury-prevention traffic light.
  *(Heatmaps and AI coach features are deferred until the physiological and decision layers are validated).*

See [`RESEARCH.md`](RESEARCH.md) for the scientific foundation and [`ROADMAP.md`](ROADMAP.md) for the phased engineering plan.

---

## Why this project

- **Learn by building:** data pipelines → physiological & mechanical modeling → decision-driven experimentation.
- **Decision test first:** no vanity charts; only metrics that change tomorrow's training decision.
- **Own your data:** no third-party lock-in, no paywalled analytics, offline-first.
- **Portfolio:** an end-to-end engineering project demonstrating data pipeline robustness, direct database querying, and domain-specific modeling.
