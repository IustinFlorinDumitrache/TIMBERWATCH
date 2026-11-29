<p align="center">
  <img src="docs/banner.png" alt="TimberWatch banner" width="100%">
</p>

<h1 align="center">🌲 TimberWatch</h1>

<p align="center">
  <b>Satellite monitoring of illegal logging in Romania's virgin and protected forests</b><br>
  <i>Copernicus Sentinel-2 · change detection · machine learning · automatic updates</i>
</p>

<p align="center">
  <a href="https://timberwatch.swedencentral.cloudapp.azure.com"><img alt="Live demo" src="https://img.shields.io/badge/live%20demo-online-1a7f37?style=for-the-badge"></a>
  <img alt="Copernicus Sentinel-2" src="https://img.shields.io/badge/Copernicus-Sentinel--2-0b3d91?style=for-the-badge">
  <img alt="CASSINI Hackathon" src="https://img.shields.io/badge/CASSINI-Hackathon%2012-f59e0b?style=for-the-badge">
</p>

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white">
  <img alt="openEO" src="https://img.shields.io/badge/openEO-CDSE-2c7be5">
  <img alt="scikit-learn" src="https://img.shields.io/badge/scikit--learn-Random%20Forest-F7931E?logo=scikitlearn&logoColor=white">
  <img alt="Leaflet" src="https://img.shields.io/badge/Leaflet-map-199900?logo=leaflet&logoColor=white">
  <img alt="Vite" src="https://img.shields.io/badge/Vite-6-646CFF?logo=vite&logoColor=white">
  <img alt="Docker" src="https://img.shields.io/badge/Docker-compose-2496ED?logo=docker&logoColor=white">
</p>

<p align="center">
  <a href="#-the-problem">Problem</a> ·
  <a href="#-what-timberwatch-does">Features</a> ·
  <a href="#-how-it-works">How it works</a> ·
  <a href="#-the-model">Model</a> ·
  <a href="#-data-sources">Data</a> ·
  <a href="#-run-it-yourself">Run it</a> ·
  <a href="#-deployment">Deploy</a> ·
  <a href="#-roadmap">Roadmap</a>
</p>

---

## 🌍 The problem

Romania holds some of the **last virgin and quasi-virgin forests in the European Union**: about **72,000 ha**
listed in the national catalogue. Illegal logging is hard to catch: the forests are remote and mountainous,
and a cut is often discovered months after the timber has left.

Free satellite data from **Copernicus Sentinel-2** sees every forest in Romania **every 5 days**. TimberWatch
turns those images into **actionable alerts**: *where* the forest disappeared, *how much*, *how sure we are*,
and *whether it touches a protected virgin forest*.

> **Pilot area:** the Făgăraș Mountains (Argeș · Sibiu · Brașov), one of the largest continuous forest
> landscapes in Romania.

## ✨ What TimberWatch does

| | |
|---|---|
| 🛰️ **Detects forest loss** | Compares cloud-free Sentinel-2 summer composites year over year (NDVI, NBR, NDMI) |
| 🤖 **Filters false alarms** | A Random Forest classifier scores every candidate on 18 spectral, shape and terrain features |
| 🟣 **Flags virgin forests** | Every alert is checked against the official MMAP catalogue of virgin and quasi-virgin forests (4,694 polygons, 72,357 ha) |
| 🔄 **Updates itself** | A Docker service re-runs the analysis every 5 days (the Sentinel-2 revisit time) during the growing season and keeps a full **history** |
| 🗺️ **Shows it on a map** | Web app with alerts, confidence, before/after images, a live satellite layer and a swipe comparison |
| 📄 **Exports a report** | One-click summary of the selected county and period |

<p align="center">
  <img src="docs/confirmed_cuts.jpg" alt="Three clear-cuts detected by TimberWatch, confirmed in Copernicus Browser" width="80%"><br>
  <sub>Three clear-cuts detected by TimberWatch in the Făgăraș Mountains and confirmed visually in Copernicus Browser
  (27 Aug 2025 vs 20 Aug 2026). Contains modified Copernicus Sentinel data.</sub>
</p>

## ⚙️ How it works

```mermaid
flowchart LR
    S2[("🛰️ Sentinel-2 L2A<br/>Copernicus Data Space")] -->|openEO| C["Cloud-free median<br/>composites<br/>(before / after)"]
    C --> I["Indices<br/>NDVI · NBR · NDMI"]
    WC[("ESA WorldCover<br/>Copernicus DEM")] --> CAND
    I --> CAND["Candidates<br/>NDVI drop + forest mask<br/>+ min. area"]
    CAND --> RF{"🤖 Random Forest<br/>18 features"}
    RF -->|p ≥ 0.5| AL["Alerts"]
    VF[("MMAP virgin<br/>forest catalogue")] --> DB
    AL -->|export_to_web.py| WEB["🗺️ Web app<br/>Leaflet + Vite"]
    AL -->|update.py| DB[("🗄️ timberwatch.gpkg<br/>alerts + history")]
    DB -->|export| WEB
```

1. **Download**: [openEO](https://openeo.dataspace.copernicus.eu) on the Copernicus Data Space builds a
   median composite for each period. Clouds, shadows and snow are removed with the Scene Classification
   Layer (SCL).
2. **Find candidates**: pixels that were forest (NDVI before > 0.5) and lost vegetation (NDVI drop), cleaned
   with a morphological closing, grouped into polygons and kept if they sit in forest (ESA WorldCover) and exceed a
   minimum area.
3. **Score**: each candidate gets 18 features (spectral before/after/drop, SWIR bands, area, compactness,
   rectangularity, elevation, slope, forest fraction). A Random Forest returns a probability.
4. **Store and track**: in automatic mode (`update.py`), alerts go into a GeoPackage (SQLite) database. A new detection that overlaps a known
   one updates it (first seen, last seen, number of detections) instead of creating a duplicate.
5. **Publish**: the database is exported as static GeoJSON for the web app. No backend is needed to serve
   the map.

### 🍂 Only in the growing season

Beech forests lose their leaves at slightly different dates every autumn. That drop in NDVI looks exactly
like a clear-cut. Winter adds snow and long shadows. TimberWatch therefore **only runs detection when the
whole 45-day window falls in May–September** and compares it with **the same window one year earlier**.
Outside the season the service only logs the run, so no false alarms and no wasted processing credits.

## 🤖 The model

| | |
|---|---|
| Algorithm | Random Forest (400 trees, balanced class weights) |
| Features | 18: NDVI/NBR/NDMI before, after and drop · B04/B11/B12 after · area · compactness · rectangularity · elevation · slope · forest fraction |
| Validation | 5-fold stratified cross-validation |
| Training set v1 | 239 candidates labelled by the team in a custom labelling tool (`ml_step3_label.py`) |
| **Precision (cuts)** | **0.76** |
| **Recall (cuts)** | **0.73** |

**Labels without humans (experimental).** `ml_train_efda.py` can retrain the model with **no manual labelling**. It runs
the same pipeline on an older period (summer 2019 → summer 2022) and labels every candidate automatically
from the [European Forest Disturbance Atlas](https://zenodo.org/records/13333034) (TU Munich), which maps
annual forest disturbances across Europe up to 2023. The model learns on the past, where the answers are
known, and is then applied to the present.

## 🗂️ Data sources

| Dataset | Use | Provider |
|---|---|---|
| Sentinel-2 L2A | Detection (10–20 m, every 5 days) | Copernicus / ESA, via [CDSE openEO](https://dataspace.copernicus.eu) |
| Sentinel Hub WMS | Live satellite layer and before/after swipe | Copernicus Data Space Ecosystem |
| ESA WorldCover 10 m (2021) | Forest mask | ESA |
| Copernicus DEM GLO-30 | Elevation and slope features | Copernicus |
| Catalogul național al pădurilor virgine și cvasivirgine (ed. 12 May 2023) | Virgin forest layer | [Ministry of Environment (MMAP)](https://mmediu.ro/portal-gis/date-gis/paduri-virgine-si-cvasivirgine/catalogul-national-al-padurilor-virgine-si-cvasivirgine/) |
| European Forest Disturbance Atlas v2.1.1 | Automatic training labels | Viana-Soto & Senf (2024), [Zenodo](https://zenodo.org/records/13333034) |

*Contains modified Copernicus Sentinel data 2023–2026.*

## 🏗️ Architecture

```mermaid
flowchart LR
    U["👤 Visitor"] -->|HTTPS| CA["Caddy<br/>auto TLS"]
    CA --> W["web<br/>nginx + Vite build"]
    P["pipeline<br/>update.py --loop"] -->|every 5 days| CDSE[("Copernicus<br/>openEO")]
    P --> VF[("MMAP virgin forests<br/>in timberwatch.gpkg")]
    P --> D[("data/<br/>timberwatch.gpkg<br/>model.joblib")]
    P -->|GeoJSON + index.json| W
```

Three Docker containers on one small VM:
- **`web`** serves the static site.
- **`pipeline`** wakes up on every satellite revisit, updates the database and writes fresh data for the site.
- **`caddy`** handles HTTPS with an automatic Let's Encrypt certificate (`Caddyfile` + `docker-compose.override.yml`).

## 📁 Repository structure

```
.
├── config.py               # every setting in one place (area, periods, thresholds, paths)
├── ml_step1_download.py    # Sentinel-2 composites + WorldCover + DEM via openEO
├── ml_features.py          # indices, candidates, the 18 features
├── ml_step2_candidates.py  # candidates -> data/ml/candidates.gpkg
├── ml_step3_label.py       # labelling tool (y / n / s / q)
├── ml_step4_train.py       # Random Forest + cross-validation -> model.joblib
├── ml_step5_predict.py     # model -> data/alerts.geojson
├── ml_train_efda.py        # training with automatic labels from EFDA
├── export_to_web.py        # alerts + before/after images -> web/public/data
├── build_db.py             # GeoPackage database + virgin forest catalogue
├── update.py               # automatic updates with history (used in Docker)
├── Dockerfile              # pipeline image
├── docker-compose.yml      # web + pipeline
├── docker-compose.override.yml  # + Caddy (HTTPS)
├── Caddyfile               # domain -> web
└── web/                    # Vite + Tailwind + Leaflet front-end
    ├── src/                # api.js (data contract), map.js, main.js, ...
    └── public/data/        # GeoJSON served to the map
```

## 🚀 Run it yourself

**Requirements:** Python 3.12, Node 20, a free [Copernicus Data Space](https://dataspace.copernicus.eu) account.

```bash
# 1. Python environment
python -m venv venv
source venv/bin/activate            # Windows: venv\Scripts\activate
pip install -r requirements.txt

# 2. Data + detection (the first run opens a Copernicus login link)
python ml_step1_download.py         # 10-30 min, runs on openEO
python ml_step2_candidates.py
python ml_step3_label.py            # optional: label candidates by hand
python ml_step4_train.py            # or: python ml_train_efda.py --efda romania.zip
python ml_step5_predict.py
python export_to_web.py web/public/data

# 3. Virgin forest database (MMAP shapefile from the link above)
python build_db.py --shp catalog_shp.zip --evolutie evolutie_catalog.xlsx --web web/public/data

# 4. Web app
cd web
cp .env.example .env                # add your Sentinel Hub configuration ID
npm install
npm run dev
```

## ☁️ Deployment

```bash
git clone https://github.com/IustinFlorinDumitrache/TIMBERWATCH.git
cd TIMBERWATCH
# put worldcover.tif, dem.tif, model.joblib in ../data/ml and timberwatch.gpkg in ../data
docker compose build
docker compose run --rm pipeline python update.py --login   # one-time Copernicus login
docker compose up -d                                        # site on :8080, updates every 5 days
```

For HTTPS on your own domain, put the domain in `Caddyfile`. Docker Compose picks up
`docker-compose.override.yml` automatically and starts Caddy on ports 80/443.

Useful commands:

```bash
docker compose logs -f pipeline                                              # watch the updates
docker compose run --rm pipeline python update.py --backfill 2026-06-15 2026-09-30 --every 30   # build history
docker compose run --rm pipeline python update.py --reset-istoric           # wipe automatic runs
```

Settings come from environment variables in `docker-compose.yml`:
- `TW_EVERY_DAYS`: days between runs (default 5)
- `TW_FEREASTRA`: length of the composite window in days (default 45)
- `TW_LUNI`: months of the detection season (default `5,6,7,8,9`)

## 🧭 Roadmap

- [ ] **Official ground truth**: compare alerts with logging permits from the national timber tracking system (SUMAL)
- [ ] **Whole country**: run detection beyond the Făgăraș pilot, county by county
- [ ] **Sentinel-1 radar**: detect cuts through clouds, all year round
- [ ] **Field verification**: mobile alerts for rangers, with Galileo positioning (OSNMA-authenticated) as evidence
- [ ] **IoT sensors**: satellite-connected acoustic sensors for chainsaw detection in the most valuable forests
- [ ] **Scale the database**: move the same schema from GeoPackage to PostGIS

## 👥 Team

Built in one weekend at the **12th CASSINI Hackathon: EU Space for Peace & Resilience** (Romania, November 2026).

| | Role |
|---|---|
| Iustin-Florin Dumitrache | Data pipeline, machine learning, deployment & cloud hosting |
| Robert | Web application, QA & Research |
| Cosmin-Robertino Badarau | Machine Learning Model Training & architecture ideas |
| Carlos-Gabriel Tudose | Business Pitch & strategy |   

## 🙏 Acknowledgements

- [Copernicus](https://www.copernicus.eu) and the [Copernicus Data Space Ecosystem](https://dataspace.copernicus.eu) for open Sentinel data and openEO processing
- The **CASSINI Hackathon** organisers and mentors
- The Romanian **Ministry of Environment, Waters and Forests** for the virgin forest catalogue
- **A. Viana-Soto and C. Senf** (TU Munich) for the European Forest Disturbance Atlas

<p align="center"><sub>Contains modified Copernicus Sentinel data (2023–2026), processed by the TimberWatch team.</sub></p>
